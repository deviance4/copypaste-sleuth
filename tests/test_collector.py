"""Collector unit tests — no real GenRank.com calls (local mock HTTP server only).

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sqlite3
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402
from common.weekcode import (genrank_category_url, genrank_edition_category_url, genrank_entity_url,  # noqa: E402
                             genrank_question_url, week_code)
from collector.genrank_client import ApiError, GenRankClient, QuotaExceeded  # noqa: E402


class _MockServer:
    """Tiny scripted HTTP server: responses are popped in order."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                outer.requests.append({"path": self.path, "if_none_match": self.headers.get("If-None-Match"),
                                       "auth": self.headers.get("Authorization")})
                status, headers, body = outer.script.pop(0) if outer.script else (500, {}, b"{}")
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                payload = body if isinstance(body, bytes) else body.encode()
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if status != 304:
                    self.wfile.write(payload)

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        dbm.init_db(self.conn)
        self.sleeps = []

    def client(self, server):
        return GenRankClient(self.conn, api_key="test-key", base_url=server.base_url, sleep=self.sleeps.append,
                             max_attempts=4, max_sleep=5)

    def test_200_stores_etag_and_then_304_reuses_body(self):
        body = json.dumps({"ok": True})
        with _MockServer([
            (200, {"ETag": '"abc"', "X-Quota-Remaining": "95", "Content-Type": "application/json"}, body),
            (304, {"ETag": '"abc"'}, b""),
        ]) as srv:
            c = self.client(srv)
            self.assertEqual(c.get("/runs", {"language": "ko"}), {"ok": True})
            self.assertEqual(c.get("/runs", {"language": "ko"}), {"ok": True})  # 304 → cached body
            self.assertEqual(srv.requests[1]["if_none_match"], '"abc"')
            self.assertEqual(srv.requests[0]["auth"], "Bearer test-key")
            rows = self.conn.execute("SELECT status, quota_remaining FROM api_calls ORDER BY id").fetchall()
            self.assertEqual([r["status"] for r in rows], [200, 304])
            self.assertEqual(rows[0]["quota_remaining"], 95)

    def test_429_rate_limited_waits_retry_after_and_retries(self):
        with _MockServer([
            (429, {"Retry-After": "2"}, json.dumps({"code": "RATE_LIMITED", "error": "slow down"})),
            (200, {"ETag": '"x"'}, json.dumps({"runs": []})),
        ]) as srv:
            c = self.client(srv)
            self.assertEqual(c.get("/runs", {"language": "ko"}), {"runs": []})
            self.assertEqual(len(srv.requests), 2)
            self.assertEqual(self.sleeps, [2.5])  # Retry-After 2 + 0.5 s cushion

    def test_429_quota_exceeded_stops_immediately(self):
        with _MockServer([
            (429, {"Retry-After": "3600"}, json.dumps({"code": "QUOTA_EXCEEDED", "error": "daily quota used up"})),
        ]) as srv:
            c = self.client(srv)
            with self.assertRaises(QuotaExceeded):
                c.get("/runs", {"language": "ko"})
            self.assertEqual(len(srv.requests), 1)  # no retry
            self.assertEqual(self.sleeps, [])

    def test_503_uses_exponential_backoff(self):
        with _MockServer([
            (503, {}, json.dumps({"code": "UNAVAILABLE", "error": "busy"})),
            (503, {}, json.dumps({"code": "UNAVAILABLE", "error": "busy"})),
            (200, {"ETag": '"y"'}, json.dumps({"ok": 1})),
        ]) as srv:
            c = self.client(srv)
            self.assertEqual(c.get("/runs", {"language": "ko"}), {"ok": 1})
            self.assertEqual(len(self.sleeps), 2)
            self.assertGreater(self.sleeps[1], self.sleeps[0])  # 1.5·2^(n-1) with jitter

    def test_other_4xx_raises_api_error(self):
        with _MockServer([(404, {}, json.dumps({"code": "NOT_FOUND", "error": "no such category"}))]) as srv:
            c = self.client(srv)
            with self.assertRaises(ApiError) as cm:
                c.get("/categories/nope/rankings", {"language": "ko"})
            self.assertEqual(cm.exception.status, 404)
            self.assertEqual(cm.exception.code, "NOT_FOUND")

    def test_missing_key_raises(self):
        with self.assertRaises(RuntimeError):
            GenRankClient(self.conn, api_key="")


class MiscTests(unittest.TestCase):
    def test_week_code(self):
        self.assertEqual(week_code("2026-12-27"), "2026-53")
        self.assertEqual(week_code("2026-12-20"), "2026-52")
        self.assertEqual(week_code("2026-01-04"), "2026-02")

    def test_genrank_public_url_patterns(self):
        # 2026-12-27 에 실제로 200 이 열리는 것을 확인한 GenRank.com 공개 페이지 형식
        self.assertEqual(genrank_category_url("products-electronics-networking"),
                         "https://www.genrank.com/ko-kr/c/products-electronics-networking")
        self.assertEqual(genrank_edition_category_url("2026-12-27", "products-electronics-networking"),
                         "https://www.genrank.com/ko-kr/w/2026-53/c/products-electronics-networking")
        self.assertEqual(genrank_entity_url("iptime-be3600plus"),
                         "https://www.genrank.com/ko-kr/e/iptime-be3600plus")
        self.assertEqual(genrank_question_url("budget-friendly-wi-fi-routers-ko"),
                         "https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko")

    def test_seed_database_schema_roundtrip(self):
        from common import db as dbm2
        tmp = Path(__import__("tempfile").mkdtemp()) / "seed-test.db"
        self.assertTrue(dbm2.seed_database(str(tmp), ROOT / "seed" / "flips.seed.json"))
        seed = json.loads((ROOT / "seed" / "flips.seed.json").read_text(encoding="utf-8"))
        expected_cats = len(seed["tables"]["categories"])  # tracks the weekly seed, not a frozen count
        conn = dbm2.connect(str(tmp))
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0], expected_cats)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM entity_overviews").fetchone()[0], 6)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM flips WHERE week_start='2026-12-27'").fetchone()[0], 6)
            # private collector tables never come from the seed
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM api_calls").fetchone()[0], 0)
        finally:
            conn.close()
        mem = dbm2.memory_from_seed()
        self.assertEqual(mem.execute("SELECT COUNT(*) FROM categories").fetchone()[0], expected_cats)
        mem.close()


if __name__ == "__main__":
    unittest.main()
