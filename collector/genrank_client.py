"""Minimal GenRank.com API v2 client with ETag caching, quota accounting and backoff.

Standard library only (urllib). The API key is read from the server-side
environment variable GENRANK_API_KEY; it is never
written to the database, logs or responses.

Behaviour implemented from https://www.genrank.com/api/v2/docs.md:
  * Authorization: Bearer <key>, language=ko on every data route
  * strong ETag cache: If-None-Match → 304 reuses the stored body
  * 429 RATE_LIMITED / 503 UNAVAILABLE: wait Retry-After (or exponential
    backoff with jitter) and retry, up to max_attempts
  * 429 QUOTA_EXCEEDED: stop immediately (waiting for midnight KST is useless)
  * every HTTP attempt is logged to the api_calls table with the quota headers
"""
from __future__ import annotations

import email.utils
import json
import os
import random
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE_URL = "https://www.genrank.com/api/v2"
USER_AGENT = "WeeklyFlipRadioCollector/0.1 (GenRank API v2 reader)"


class ApiError(RuntimeError):
    def __init__(self, status: int | None, code: str, message: str):
        super().__init__(f"GenRank API error {status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


class QuotaExceeded(ApiError):
    """Daily or monthly quota is used up — do not retry until it resets."""

    def __init__(self, message: str, retry_after: int | None = None):
        super().__init__(429, "QUOTA_EXCEEDED", message)
        self.retry_after = retry_after


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class GenRankClient:
    def __init__(
        self,
        conn: sqlite3.Connection,
        api_key: str | None = None,
        base_url: str = BASE_URL,
        sleep=time.sleep,
        max_attempts: int = 5,
        base_backoff: float = 1.5,
        max_sleep: float = 120.0,
        timeout: float = 30.0,
        opener=None,
    ):
        key = api_key if api_key is not None else os.environ.get("GENRANK_API_KEY", "")
        if not key:
            raise RuntimeError(
                "GENRANK_API_KEY is not set in the server environment "
                "(see README.md → 환경 변수)"
            )
        self._api_key = key
        self.conn = conn
        self.base_url = base_url.rstrip("/")
        self.sleep = sleep
        self.max_attempts = max_attempts
        self.base_backoff = base_backoff
        self.max_sleep = max_sleep
        self.timeout = timeout
        self._open = opener or urllib.request.urlopen

    # ------------------------------------------------------------------ public
    def get(
        self,
        path: str,
        params: dict | None = None,
        note: str = "",
        use_cache: bool = True,
        max_age_sec: float | None = None,
    ) -> dict:
        """GET a route and return the parsed JSON body.

        use_cache       send If-None-Match with the stored ETag (304 → stored body)
        max_age_sec     if the stored body is younger than this, skip the HTTP call
        """
        query = urllib.parse.urlencode(params or {})
        url = f"{self.base_url}{path}" + (f"?{query}" if query else "")

        cached = self._cache_get(url)
        if cached and max_age_sec is not None:
            age = self._age_sec(cached["fetched_at"])
            if age is not None and age < max_age_sec and cached["body"]:
                return json.loads(cached["body"])

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if use_cache and cached and cached["etag"]:
            headers["If-None-Match"] = cached["etag"]

        attempt = 0
        while True:
            attempt += 1
            started = time.monotonic()
            status, resp_headers, raw = self._request(url, headers)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            # Never print or store the Authorization header.
            self._log_call(path, query, status, len(raw), elapsed_ms, resp_headers, note)

            if status == 304 and cached and cached["body"]:
                self._touch_cache(url, cached, 304)
                return json.loads(cached["body"])

            body_json = None
            if raw:
                try:
                    body_json = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    body_json = None

            if status == 200 and body_json is not None:
                self._store_cache(url, resp_headers.get("ETag") or resp_headers.get("etag"), raw.decode("utf-8"), 200)
                return body_json

            code = (body_json or {}).get("code", "")
            message = (body_json or {}).get("error", raw[:200].decode("utf-8", "ignore") if raw else "")

            if status == 429 and code == "QUOTA_EXCEEDED":
                raise QuotaExceeded(message, retry_after=self._retry_after(resp_headers, body_json))

            if status in (429, 503, 500, 502, 504) and attempt < self.max_attempts:
                wait = self._wait_seconds(status, resp_headers, body_json, attempt)
                self.sleep(wait)
                continue

            if status == 429:
                raise ApiError(status, code or "RATE_LIMITED", message)
            raise ApiError(status, code or "HTTP_ERROR", message or f"HTTP {status}")

    # ----------------------------------------------------------------- helpers
    def _request(self, url: str, headers: dict) -> tuple[int, dict, bytes]:
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self._open(req, timeout=self.timeout) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as e:
            try:
                raw = e.read()
            except Exception:
                raw = b""
            return e.code, dict(e.headers.items()) if e.headers else {}, raw
        except urllib.error.URLError as e:
            # network problem: treat like 503 so the caller backs off
            return 503, {}, json.dumps({"error": f"network: {e.reason}", "code": "NETWORK"}).encode()

    @staticmethod
    def _retry_after(resp_headers: dict, body_json: dict | None) -> int | None:
        for k, v in resp_headers.items():
            if k.lower() == "retry-after":
                try:
                    return max(0, int(float(v)))
                except ValueError:
                    pass
        if body_json and body_json.get("retry_after_seconds") is not None:
            try:
                return max(0, int(body_json["retry_after_seconds"]))
            except (TypeError, ValueError):
                pass
        return None

    def _wait_seconds(self, status: int, resp_headers: dict, body_json: dict | None, attempt: int) -> float:
        retry_after = self._retry_after(resp_headers, body_json)
        if retry_after is not None:
            # A 429 refused for the minute is safe to retry right after Retry-After.
            wait = retry_after + 0.5
        else:
            # exponential backoff with jitter: base, 2×base, 4×base ...
            wait = self.base_backoff * (2 ** (attempt - 1)) * (1.0 + random.random() * 0.25)
        return max(0.1, min(wait, self.max_sleep))

    def _cache_get(self, url: str):
        row = self.conn.execute("SELECT * FROM http_cache WHERE url = ?", (url,)).fetchone()
        return dict(row) if row else None

    def _store_cache(self, url: str, etag: str | None, body: str, status: int) -> None:
        self.conn.execute(
            "INSERT INTO http_cache (url, etag, body, status, fetched_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(url) DO UPDATE SET etag = excluded.etag, body = excluded.body, "
            "status = excluded.status, fetched_at = excluded.fetched_at",
            (url, etag, body, status, utcnow()),
        )
        self.conn.commit()

    def _touch_cache(self, url: str, cached: dict, status: int) -> None:
        self.conn.execute("UPDATE http_cache SET fetched_at = ?, status = ? WHERE url = ?", (utcnow(), status, url))
        self.conn.commit()

    @staticmethod
    def _age_sec(fetched_at: str | None) -> float | None:
        if not fetched_at:
            return None
        try:
            dt = datetime.strptime(fetched_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
        return (datetime.now(timezone.utc) - dt).total_seconds()

    def _log_call(self, path: str, query: str, status: int, size: int, elapsed_ms: int, headers: dict, note: str) -> None:
        h = {k.lower(): v for k, v in headers.items()}

        def as_int(name):
            v = h.get(name)
            try:
                return int(v) if v is not None else None
            except ValueError:
                return None

        self.conn.execute(
            "INSERT INTO api_calls (ts, endpoint, query, status, bytes, duration_ms, etag, "
            "quota_remaining, quota_limit, quota_month_remaining, rate_remaining, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                utcnow(), path, query, status, size, elapsed_ms,
                h.get("etag"),
                as_int("x-quota-remaining"), as_int("x-quota-limit"),
                as_int("x-quota-month-remaining"), as_int("x-ratelimit-remaining"),
                note or None,
            ),
        )
        self.conn.commit()
