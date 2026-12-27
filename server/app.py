#!/usr/bin/env python3
"""Weekly Flip Radio — SSR web server (Python standard library only).

  python3 server/app.py [--host 127.0.0.1] [--port 8787] [--db data/flips.db]

The server reads only the SQLite store written by collector/poller.py; it never
calls the GenRank.com API and never needs the API key.

Routes
  GET  /                     latest 60-second episode (SSR)
  GET  /episode/{week}       one episode by measurement week
  GET  /archive              every episode
  GET  /category/{key}       category: flip evidence + top-10 ranking
  GET  /brand/{slug}         brand record from the stored overview response
  GET  /question/{slug}      question: 4-week mention rate of the flip brands
  GET  /status               collector status, API calls and quota
  POST /subscribe            save the interest categories cookie (works without JS)
  GET  /audio/{week}.mp3     TTS track (data/audio/ first, then the committed assets/audio/)
  GET  /og/…png              Open Graph cards (1200×630)
  GET  /feed.xml             RSS of episodes
  GET  /robots.txt, /sitemap.xml, /healthz
"""
from __future__ import annotations

import argparse
import http.cookies
import os
import pathlib
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common import db as dbm  # noqa: E402
from common.weekcode import genrank_entity_url, week_code  # noqa: E402
from server import og, queries, render  # noqa: E402

STATIC_DIR = PROJECT_ROOT / "server" / "static"
AUDIO_DIR = PROJECT_ROOT / "data" / "audio"          # runtime TTS output (git-ignored)
ASSET_AUDIO_DIR = PROJECT_ROOT / "assets" / "audio"   # public fallback shipped with the repo
COOKIE_NAME = "wfr_subs"
COOKIE_MAX_AGE = 180 * 24 * 3600
MIME = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "WeeklyFlipRadio/0.1"
    db_file: str | None = None

    # ------------------------------------------------------------ utilities
    def _conn(self):
        conn = dbm.connect(self.db_file)
        return conn

    def _site_url(self) -> str:
        # Explicit override, then Render's own external URL (https://…onrender.com), then the request.
        for key in ("WFR_PUBLIC_URL", "RENDER_EXTERNAL_URL"):
            env = os.environ.get(key, "").strip()
            if env:
                return env.rstrip("/")
        host = self.headers.get("Host") or f"127.0.0.1:{self.server.server_address[1]}"
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip() or "http"
        return f"{proto}://{host}"

    def _cookies(self) -> dict:
        raw = self.headers.get("Cookie") or ""
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(raw)
        except http.cookies.CookieError:
            return {}
        return {k: v.value for k, v in jar.items()}

    def _subs(self, conn) -> set[str]:
        val = self._cookies().get(COOKIE_NAME, "")
        if not val:
            return set()
        keys = {k.strip() for k in urllib.parse.unquote(val).split(",") if k.strip()}
        if not keys:
            return set()
        cat_keys = {r["key"] for r in conn.execute("SELECT key FROM categories").fetchall()}
        return {k for k in keys if k in cat_keys}

    def _send(self, status: int, body: bytes, ctype: str, *, cache: str = "no-cache",
              extra_headers: dict | None = None, head_only: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if not head_only:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _html(self, status: int, html: str, *, head_only: bool = False) -> None:
        self._send(status, html.encode("utf-8"), "text/html; charset=utf-8", cache="public, max-age=60",
                   head_only=head_only)

    def _redirect(self, location: str, status: int = 303, extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()

    def _not_found(self, conn, message: str, head_only: bool = False) -> None:
        body = render.error_page(self._site_url(), 404, "이 페이지를 찾을 수 없습니다", message)
        self._html(404, body, head_only=head_only)

    # ------------------------------------------------------------ GET routes
    def do_GET(self) -> None:  # noqa: N802
        self._handle(head_only=False)

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle(head_only=True)

    def _handle(self, head_only: bool) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        qs = urllib.parse.parse_qs(parsed.query)
        conn = None
        try:
            conn = self._conn()
            dbm.init_db(conn)
            if path.startswith("/static/"):
                return self._serve_static(path, head_only)
            if path.startswith("/og/"):
                return self._serve_og(conn, path, head_only)
            if path.startswith("/audio/"):
                return self._serve_audio(path, head_only)
            if path == "/healthz":
                return self._send(200, b'{"ok":true}', "application/json; charset=utf-8", cache="no-store",
                                  head_only=head_only)
            if path == "/robots.txt":
                site = self._site_url()
                body = f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n"
                return self._send(200, body.encode("utf-8"), "text/plain; charset=utf-8", cache="public, max-age=3600",
                                  head_only=head_only)
            if path == "/feed.xml":
                eps = queries.list_episodes(conn)
                cats = [c.strip() for c in (qs.get("cats", [""])[0] or "").split(",") if c.strip()]
                if cats:
                    eps = [e for e in eps if set(e["episode"].get("flip_keys") or []) & set(cats)]
                return self._send(200, render.rss_feed(eps, self._site_url(), cats).encode("utf-8"),
                                  "application/rss+xml; charset=utf-8", cache="public, max-age=300", head_only=head_only)
            if path == "/calendar.ics":
                return self._send(200, self._ics(conn).encode("utf-8"), "text/calendar; charset=utf-8",
                                  cache="public, max-age=3600", head_only=head_only)
            if path == "/sitemap.xml":
                return self._sitemap(conn, head_only)
            if path == "/status":
                st = queries.collector_status(conn)
                return self._html(200, render.status_body(st, self._site_url()), head_only=head_only)
            if path == "/archive":
                eps = queries.list_episodes(conn)
                return self._html(200, render.archive_body(eps, self._site_url()), head_only=head_only)
            if path == "/subscribe":
                return self._redirect("/#subscribe", 302)
            if path == "/" or path == "":
                return self._home(conn, qs, head_only)
            if path.startswith("/episode/"):
                week = path[len("/episode/"):].strip("/")
                return self._episode(conn, week, qs, head_only, is_home=False, active="archive")
            if path.startswith("/category/"):
                key = path[len("/category/"):].strip("/")
                return self._category(conn, key, head_only)
            if path.startswith("/brand/"):
                slug = path[len("/brand/"):].strip("/")
                return self._brand(conn, slug, head_only)
            if path.startswith("/question/"):
                slug = path[len("/question/"):].strip("/")
                return self._question(conn, slug, head_only)
            return self._not_found(conn, "주소가 바뀌었거나 없는 페이지입니다. 이번 주 방송이나 지난 호 목록에서 찾아보세요.",
                                   head_only=head_only)
        except Exception:
            traceback.print_exc()
            try:
                body = render.error_page(self._site_url(), 500, "화면을 그리는 중 문제가 생겼습니다",
                                         "잠시 뒤에 다시 열어 주세요. 수집 상태 페이지에서 최근 수집 기록을 확인할 수 있습니다.")
                self._html(500, body, head_only=head_only)
            except Exception:
                pass
        finally:
            if conn is not None:
                conn.close()

    # ----------------------------------------------------------- page routes
    def _context(self, conn, week: str | None):
        cats = {r["key"]: r["name_ko"] for r in conn.execute("SELECT key, name_ko FROM categories").fetchall()}
        render.set_cat_names(cats)
        subs = self._subs(conn)
        return cats, subs

    def _home(self, conn, qs: dict, head_only: bool) -> None:
        _, subs = self._context(conn, None)
        ep = queries.get_episode(conn, None)
        if not ep:
            st = queries.collector_status(conn)
            body = render.empty_home(self._site_url(), st["warnings"])
            return self._html(200, body, head_only=head_only)
        only_subs = qs.get("only", [""])[0] == "subs"
        saved = qs.get("saved", [""])[0] == "1"
        body = self._episode_html(conn, ep, subs, only_subs, saved=saved, is_home=True)
        self._html(200, body, head_only=head_only)

    def _episode(self, conn, week: str, qs: dict, head_only: bool, *, is_home: bool, active: str) -> None:
        _, subs = self._context(conn, week)
        ep = queries.get_episode(conn, week)
        if not ep:
            return self._not_found(conn, f"{week} 측정 주의 방송이 아직 없습니다. 지난 호 목록에서 다른 회차를 골라보세요.",
                                   head_only=head_only)
        only_subs = qs.get("only", [""])[0] == "subs"
        saved = qs.get("saved", [""])[0] == "1"
        self._html(200, self._episode_html(conn, ep, subs, only_subs, saved=saved, is_home=is_home), head_only=head_only)

    def _episode_html(self, conn, ep: dict, subs: set[str], only_subs: bool, *, saved: bool, is_home: bool) -> str:
        week = ep["week_start"]
        flips = queries.get_flips(conn, week)
        tracked = queries.get_tracked(conn, week)
        stamp = queries.episode_stamp(conn, week)
        scope = queries.scope_counts(conn, week)
        body = render.episode_body(ep, flips, tracked, subs, only_subs, is_home=is_home, saved=saved,
                                   stamp=stamp, scope=scope)
        path = "/" if is_home else f"/episode/{week}"
        desc = ep.get("description") or "일요일 아침 60초, GenRank.com AI 추천 1위가 바뀐 카테고리만 듣는 주간 라디오. 출처: GenRank.com"
        title = f"{ep['title']} — Weekly Flip Radio"
        return render.page_shell(title=title, description=desc, path=path, og_path=f"/og/episode-{week}.png",
                                 site_url=self._site_url(), body=body, active="home" if is_home else "archive",
                                 og_type="article")

    def _category(self, conn, key: str, head_only: bool) -> None:
        _, subs = self._context(conn, None)
        data = queries.get_category(conn, key)
        if not data:
            return self._not_found(conn, "저장된 순위가 없는 카테고리입니다. 이번 주 방송에서 바뀐 곳을 골라보세요.",
                                   head_only=head_only)
        body = render.category_body(data, subs, self._site_url())
        self._html(200, body, head_only=head_only)

    def _brand(self, conn, slug: str, head_only: bool) -> None:
        b = queries.get_brand(conn, slug)
        if not b:
            return self._not_found(conn, "이 브랜드의 근거 기록이 아직 없습니다. 이번 주 1위가 바뀐 브랜드부터 열람할 수 있습니다.",
                                   head_only=head_only)
        body = render.brand_body(b, None, self._site_url())
        self._html(200, body, head_only=head_only)

    def _question(self, conn, slug: str, head_only: bool) -> None:
        hits = queries.get_brand_for_question(conn, slug)
        if not hits:
            return self._not_found(conn, "이 질문의 기록이 없습니다. 이번 주 변동 근거에 실린 질문만 열려 있습니다.",
                                   head_only=head_only)
        body = render.question_body(slug, hits, self._site_url())
        self._html(200, body, head_only=head_only)

    # ---------------------------------------------------------- POST /subscribe
    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        if path != "/subscribe":
            return self._send(405, b"method not allowed", "text/plain; charset=utf-8", cache="no-store")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            length = max(0, min(length, 64 * 1024))
            raw = self.rfile.read(length).decode("utf-8", "replace")
            form = urllib.parse.parse_qs(raw, keep_blank_values=True)
            chosen = form.get("cat", [])
            nxt = (form.get("next", ["/"])[0] or "/").strip()
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = "/"
            conn = self._conn()
            try:
                dbm.init_db(conn)
                valid = {r["key"] for r in conn.execute("SELECT key FROM categories").fetchall()}
                chosen = [c for c in dict.fromkeys(chosen) if c in valid]
            finally:
                conn.close()
            value = urllib.parse.quote(",".join(chosen), safe="")
            sep = "&" if "?" in nxt else "?"
            location = f"{nxt}{sep}saved=1"
            cookie = f"{COOKIE_NAME}={value}; Path=/; Max-Age={COOKIE_MAX_AGE}; SameSite=Lax; HttpOnly"
            self._redirect(location, 303, {"Set-Cookie": cookie})
        except Exception:
            traceback.print_exc()
            self._send(400, b"bad request", "text/plain; charset=utf-8", cache="no-store")

    # -------------------------------------------------------------- resources
    def _serve_static(self, path: str, head_only: bool) -> None:
        rel = path[len("/static/"):]
        if ".." in rel or "/" in rel:
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        f = STATIC_DIR / rel
        if not f.is_file():
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        ctype = MIME.get(f.suffix, "application/octet-stream")
        self._send(200, f.read_bytes(), ctype, cache="public, max-age=300", head_only=head_only)

    def _serve_audio(self, path: str, head_only: bool) -> None:
        name = path[len("/audio/"):]
        if ".." in name or "/" in name:
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        f = next((d / name for d in (AUDIO_DIR, ASSET_AUDIO_DIR) if (d / name).is_file()), None)
        if f is None:
            return self._send(404, b"audio not ready", "text/plain; charset=utf-8", cache="no-store", head_only=head_only)
        data = f.read_bytes()
        total = len(data)
        cache = "public, max-age=300"
        rng = self.headers.get("Range")
        if rng:
            parsed = self._parse_range(rng, total)
            if parsed is None:
                return self._send(416, b"", "audio/mpeg", cache="no-store",
                                  extra_headers={"Accept-Ranges": "bytes", "Content-Range": f"bytes */{total}"},
                                  head_only=head_only)
            start, end = parsed
            return self._send(206, data[start:end + 1], "audio/mpeg", cache=cache,
                              extra_headers={"Accept-Ranges": "bytes",
                                             "Content-Range": f"bytes {start}-{end}/{total}"},
                              head_only=head_only)
        self._send(200, data, "audio/mpeg", cache=cache, extra_headers={"Accept-Ranges": "bytes"},
                   head_only=head_only)

    @staticmethod
    def _parse_range(header: str, total: int) -> tuple[int, int] | None:
        """Single 'bytes=' range (what <audio> sends while seeking); None when unsatisfiable."""
        unit, _, spec = header.strip().partition("=")
        if unit.lower() != "bytes" or "," in spec:
            return None
        start_s, sep, end_s = spec.strip().partition("-")
        if not sep:
            return None
        try:
            if start_s == "":
                suffix = int(end_s)
                if suffix <= 0:
                    return None
                start, end = max(0, total - suffix), total - 1
            else:
                start = int(start_s)
                end = int(end_s) if end_s else total - 1
        except ValueError:
            return None
        if total == 0 or start < 0 or start >= total or end < start:
            return None
        return start, min(end, total - 1)

    def _serve_og(self, conn, path: str, head_only: bool) -> None:
        name = path[len("/og/"):]
        if not name.endswith(".png"):
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        stem = name[:-4]
        week_label = ""
        try:
            if stem == "default":
                card = og.render_card("일요일 출근 전 60초 · 주간 라디오", "1위가 바뀐 카테고리만, 60초로.",
                                      "GenRank.com 주간 측정에서 1위 변동만 골라 전하는 라디오", "", "출처: GenRank.com")
            elif stem.startswith("episode-"):
                week = stem[len("episode-"):]
                ep = queries.get_episode(conn, week)
                if not ep:
                    raise KeyError(week)
                card = og.render_card(f"측정 주 {week} · 제{int(week_code(week).split('-')[1])}주 · AI 추천",
                                      ep.get("heading") or ep["title"],
                                      " · ".join(f["new_leader_name"] for f in queries.get_flips(conn, week)[:3]),
                                      f"{week} 측정")
            elif stem.startswith("category-"):
                key = stem[len("category-"):]
                data = queries.get_category(conn, key)
                if not data:
                    raise KeyError(key)
                cat = data["category"]
                f = data.get("flip")
                sub = (f"{f['prev_leader_name'] or '신규'} → {f['new_leader_name']}" if f
                       else f"1위 {data['rankings'][0]['entity_name'] if data['rankings'] else '—'} 유지")
                card = og.render_card(f"측정 주 {data.get('week') or '—'} · 카테고리",
                                      cat.get("name_ko") or key, sub, f"{data.get('week') or ''} 측정")
            elif stem.startswith("brand-"):
                slug = stem[len("brand-"):]
                b = queries.get_brand(conn, slug)
                if not b:
                    raise KeyError(slug)
                ev = b.get("evidence") or {}
                qs = ev.get("questions") or []
                sub = (f"질문 '{qs[0]['text']}' 4주 답변 언급률 {render.pct(qs[0].get('inclusion_rate_4w'))}" if qs else "")
                card = og.render_card(f"측정 주 {b.get('week_start') or '—'} · 브랜드", b["name"], sub,
                                      f"{b.get('week_start') or ''} 측정")
            elif stem.startswith("question-"):
                slug = stem[len("question-"):]
                hits = queries.get_brand_for_question(conn, slug)
                if not hits:
                    raise KeyError(slug)
                q = hits[0]["question"]
                card = og.render_card(f"측정 주 {hits[0].get('week_start') or '—'} · 질문",
                                      f"“{q.get('text')}”",
                                      " · ".join(f"{h['entity_name']} {render.pct(h['question'].get('inclusion_rate_4w'))}" for h in hits[:3]),
                                      f"{hits[0].get('week_start') or ''} 측정")
            else:
                raise KeyError(stem)
        except KeyError:
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        self._send(200, card, "image/png", cache="public, max-age=300", head_only=head_only)

    def _ics(self, conn) -> str:
        """Weekly Sunday reminder as a calendar file (no account needed)."""
        from datetime import date, timedelta
        week = queries.latest_week(conn) or date.today().isoformat()
        try:
            nxt = date.fromisoformat(week) + timedelta(days=7)
        except ValueError:
            nxt = date.today() + timedelta(days=(6 - date.today().weekday()) % 7)
        ymd = nxt.strftime("%Y%m%d")
        site = self._site_url()
        return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Weekly Flip Radio//KO\r\nCALSCALE:GREGORIAN\r\n"
                "BEGIN:VEVENT\r\nUID:weekly-flip-radio@wfr\r\n"
                "DTSTART;TZID=Asia/Seoul:" + ymd + "T073000\r\n"
                "DTEND;TZID=Asia/Seoul:" + ymd + "T074500\r\n"
                "RRULE:FREQ=WEEKLY;BYDAY=SU\r\n"
                "SUMMARY:Weekly Flip Radio — AI 추천 1위가 바뀐 카테고리 60초\r\n"
                "DESCRIPTION:GenRank.com 주간 측정에서 AI 추천 1위가 바뀐 카테고리만 듣는 60초 라디오. 출처: GenRank.com\r\n"
                "URL:" + site + "/\r\n"
                "BEGIN:VALARM\r\nTRIGGER:-PT10M\r\nACTION:DISPLAY\r\nDESCRIPTION:Weekly Flip Radio\r\nEND:VALARM\r\n"
                "END:VEVENT\r\nEND:VCALENDAR\r\n")

    def _sitemap(self, conn, head_only: bool) -> None:
        eps = queries.list_episodes(conn)
        keys = [r["category_key"] for r in conn.execute("SELECT DISTINCT category_key FROM rankings ORDER BY category_key")]
        brands = [r["slug"] for r in conn.execute("SELECT slug FROM entity_overviews WHERE slug IS NOT NULL")]
        qs = set()
        for r in conn.execute("SELECT payload FROM entity_overviews"):
            import json
            for q in json.loads(r["payload"]).get("questions") or []:
                if q.get("slug"):
                    qs.add(q["slug"])
        body = render.sitemap(eps, keys, brands, sorted(qs), self._site_url())
        self._send(200, body.encode("utf-8"), "application/xml; charset=utf-8", cache="public, max-age=300",
                   head_only=head_only)

    def log_message(self, fmt, *args):  # concise access log
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def bind_from_env(environ=None) -> tuple[str, int]:
    """Host/port defaults from the environment.

    Hosting platforms (Render) inject PORT and expect 0.0.0.0; locally the server stays on
    127.0.0.1. PORT wins over WFR_PORT; with neither set the default is 8000.
    """
    env = os.environ if environ is None else environ
    raw_port = (env.get("PORT") or env.get("WFR_PORT") or "8000").strip()
    try:
        port = int(raw_port)
    except ValueError:
        port = 8000
    host = (env.get("WFR_HOST") or "").strip()
    if not host:
        host = "0.0.0.0" if env.get("PORT") else "127.0.0.1"
    return host, port


def main(argv=None) -> int:
    default_host, default_port = bind_from_env()
    ap = argparse.ArgumentParser(description="Weekly Flip Radio SSR server")
    ap.add_argument("--host", default=default_host)
    ap.add_argument("--port", type=int, default=default_port)
    ap.add_argument("--db", default=None, help="SQLite path (default: $WFR_DB or data/flips.db)")
    args = ap.parse_args(argv)
    Handler.db_file = dbm.db_path(args.db)
    # Ephemeral hosts (Render free) start with no data/flips.db: rebuild it from the public seed.
    if dbm.seed_database(Handler.db_file):
        print(f"[seed] initialized {Handler.db_file} from {dbm.SEED_PATH}", flush=True)
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    print(f"Weekly Flip Radio SSR server on http://{args.host}:{args.port} (db={Handler.db_file})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
