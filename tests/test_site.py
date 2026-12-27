"""SSR site tests against a temporary copy of data/flips.db — no network, no GenRank API calls.

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import app as app_mod  # noqa: E402

DB_SRC = ROOT / "data" / "flips.db"
FORBIDDEN = ["AI " + "기반", "한" + "눈에", "인" + "사이트", "no" + "index"]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not DB_SRC.exists():
            raise unittest.SkipTest("data/flips.db not built yet")
        cls.tmp = Path(tempfile.mkdtemp())
        cls.db = cls.tmp / "flips.db"
        shutil.copy(DB_SRC, cls.db)
        app_mod.Handler.db_file = str(cls.db)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), app_mod.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def post(self, path, fields):
        data = urllib.parse.urlencode(fields, doseq=True).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            opener.open(req, timeout=10)
            return 200, {}, b""
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    # ------------------------------------------------------------------ tests
    def test_home_is_ssr_with_all_flips(self):
        status, headers, raw = self.get("/")
        html = raw.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn("AI 추천 1위가 바뀐 6곳", html)
        for name in ["ipTIME BE3600plus", "오디오테크니카 AT-LP60X", "젤다의 전설: 오카리나 오브 타임",
                     "나이키 페가수스 41", "Lift", "Spotify"]:
            self.assertIn(name, html)  # first HTML response already carries the content
        self.assertIn("출처: GenRank.com", html)
        self.assertIn("측정 주 2026-12-27", html)
        self.assertRegex(html, r"<title>[^<]*AI 추천 1위가 바뀐 6곳[^<]*</title>")
        self.assertRegex(html, r'<meta name="description" content="[^"]*(AI 추천 1위|GenRank\.com)[^"]*">')
        self.assertRegex(html, r'property="og:image" content="http://127\.0\.0\.1:\d+/og/episode-2026-12-27\.png"')
        self.assertIn("https://www.genrank.com/ko-kr/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/w/2026-53/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/e/iptime-be3600plus", html)
        self.assertIn("https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko", html)
        self.assertIn('id="player"', html)
        self.assertIn("class=\"finding\"", html)
        for word in FORBIDDEN:
            self.assertNotIn(word, html, f"forbidden word in home: {word}")

    def test_pages_and_og_images(self):
        pages = ["/archive", "/status", "/episode/2026-12-27", "/category/products-electronics-networking",
                 "/category/products-pets-cat-food", "/brand/iptime-be3600plus",
                 "/question/budget-friendly-wi-fi-routers-ko", "/feed.xml", "/sitemap.xml", "/robots.txt",
                 "/calendar.ics"]
        for p in pages:
            status, _, raw = self.get(p)
            self.assertEqual(status, 200, p)
            self.assertTrue(len(raw) > 50, p)
        self.assertEqual(self.get("/healthz")[2], b'{"ok":true}')
        for p in ["/", "/archive", "/status", "/category/products-electronics-networking",
                  "/brand/iptime-be3600plus", "/question/budget-friendly-wi-fi-routers-ko"]:
            _, _, raw = self.get(p)
            html = raw.decode("utf-8")
            self.assertIn("<title>", html, p)
            self.assertRegex(html, r'<meta name="description" content="[^"]+"', p)
            self.assertRegex(html, r'property="og:image" content="http://', p)
            self.assertIn("출처: GenRank.com", html, p)
            self.assertIn("측정 주", html, p)
            for word in FORBIDDEN:
                self.assertNotIn(word, html, f"{p}: forbidden {word}")
        png = self.get("/og/episode-2026-12-27.png")[2]
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(len(png), 10_000)
        robots = self.get("/robots.txt")[2].decode()
        self.assertIn("Allow: /", robots)
        self.assertIn("Sitemap:", robots)

    def test_404s(self):
        for p in ["/nope", "/episode/2026-12-20", "/category/none", "/brand/none", "/question/none"]:
            status, _, raw = self.get(p)
            self.assertEqual(status, 404, p)
            self.assertIn("이 페이지를 찾을 수 없습니다", raw.decode("utf-8"))

    def test_subscribe_cookie_and_only_subs_filter(self):
        status, headers, _ = self.post("/subscribe", [("cat", "content-gaming-console"),
                                                       ("cat", "products-pets-cat-food"), ("next", "/")])
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/?saved=1")
        cookie = headers.get("Set-Cookie", "")
        self.assertIn("wfr_subs=content-gaming-console%2Cproducts-pets-cat-food", cookie)
        # view with the cookie: only the subscribed flip shows + the quiet category notice
        status, _, raw = self.get("/?only=subs", {"Cookie": "wfr_subs=content-gaming-console%2Cproducts-pets-cat-food"})
        html = raw.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn("관심 카테고리 2곳만 보고 있습니다", html)
        self.assertEqual(html.count('<li class="flip"'), 1)
        self.assertIn("구독한 카테고리 중 이번 주 조용한 곳", html)
        self.assertIn("고양이 사료 및 간식", html)
        # without any subscription the page explains how to subscribe instead of hiding everything
        status, _, raw = self.get("/?only=subs")
        self.assertIn("아직 구독한 카테고리가 없습니다", raw.decode("utf-8"))
        # invalid next target is ignored (no open redirect)
        status, headers, _ = self.post("/subscribe", [("cat", "products-food-coffee"), ("next", "//evil.example")])
        self.assertEqual(headers.get("Location"), "/?saved=1")

    def test_feed_and_calendar(self):
        feed = self.get("/feed.xml?cats=content-gaming-console")[2].decode("utf-8")
        self.assertIn("<rss", feed)
        self.assertIn("내 구독", feed)
        ics = self.get("/calendar.ics")[2].decode("utf-8")
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("RRULE:FREQ=WEEKLY;BYDAY=SU", ics)

    def test_empty_db_shows_empty_state(self):
        empty = self.tmp / "empty.db"
        old = app_mod.Handler.db_file
        app_mod.Handler.db_file = str(empty)
        try:
            status, _, raw = self.get("/")
            html = raw.decode("utf-8")
            self.assertEqual(status, 200)
            self.assertIn("아직 첫 브리핑이 올라오기 전입니다", html)
            status, _, raw = self.get("/status")
            self.assertIn("수집 기록이 아직 없습니다", raw.decode("utf-8"))
        finally:
            app_mod.Handler.db_file = old

    def test_audio_range_and_measured_timeline(self):
        # The TTS track lives in data/audio (git-ignored) and is streamed with HTTP Range support.
        if not (ROOT / "data" / "audio" / "2026-12-27.mp3").is_file():
            self.skipTest("data/audio/2026-12-27.mp3 not built yet")
        status, headers, raw = self.get("/audio/2026-12-27.mp3", {"Range": "bytes=0-1"})
        self.assertEqual(status, 206)
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")
        self.assertRegex(headers.get("Content-Range", ""), r"^bytes 0-1/\d+$")
        self.assertEqual(len(raw), 2)
        head = self.get("/audio/2026-12-27.mp3", {"Range": "bytes=0-"})
        self.assertEqual(head[0], 206)
        self.assertIn("audio/mpeg", head[1].get("Content-Type", ""))

        html = self.get("/")[2].decode("utf-8")
        self.assertIn('src="/audio/2026-12-27.mp3"', html)
        self.assertIn('data-has-audio="1"', html)
        self.assertIn('data-duration="55.87"', html)

        c = sqlite3.connect(self.db)
        ep = json.loads(c.execute("SELECT script_json FROM episodes WHERE week_start = '2026-12-27'").fetchone()[0])
        c.close()
        self.assertEqual(ep["audio"]["voice"], "ko-kr-podcaster-9")
        self.assertAlmostEqual(ep["duration_sec"], 55.87)
        self.assertAlmostEqual(ep["lines"][-1]["end"], 55.87)
        self.assertEqual(ep["lines"][0]["start_label"], "00:00")
        self.assertEqual(ep["lines"][-1]["end_label"], "00:56")
        for a, b in zip(ep["lines"], ep["lines"][1:]):
            self.assertAlmostEqual(a["end"], b["start"], places=2)
            self.assertEqual(a["end_label"], b["start_label"])

    def test_stale_warning_when_run_not_completed(self):
        stale = self.tmp / "stale.db"
        shutil.copy(self.db, stale)
        c = sqlite3.connect(stale)
        c.execute("UPDATE runs SET status = 'running' WHERE week_start = '2026-12-27'")
        c.commit()
        c.close()
        old = app_mod.Handler.db_file
        app_mod.Handler.db_file = str(stale)
        try:
            status, _, raw = self.get("/status")
            html = raw.decode("utf-8")
            self.assertEqual(status, 200)
            self.assertIn("아직 진행 중", html)
            self.assertIn("notice-warn", html)
        finally:
            app_mod.Handler.db_file = old

    # ------------------------------------------------- hosting (Render free) support
    def test_public_seed_bootstrap_and_asset_audio(self):
        seed = ROOT / "seed" / "flips.seed.json"
        self.assertTrue(seed.is_file(), "seed/flips.seed.json must be committed")
        fresh = self.tmp / "fresh-from-seed.db"
        from common import db as dbm
        self.assertTrue(dbm.seed_database(str(fresh), seed))
        # an already-populated store is never overwritten on restart
        self.assertFalse(dbm.seed_database(str(fresh), seed))
        c = sqlite3.connect(fresh)
        counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("flips", "episodes", "api_calls", "http_cache")}
        c.close()
        self.assertEqual(counts["flips"], 6)
        self.assertEqual(counts["episodes"], 1)
        self.assertEqual(counts["api_calls"], 0)   # collector log never ships in the seed
        self.assertEqual(counts["http_cache"], 0)  # ETag bodies never ship in the seed

        old_db, old_audio = app_mod.Handler.db_file, app_mod.AUDIO_DIR
        app_mod.Handler.db_file = str(fresh)
        app_mod.AUDIO_DIR = self.tmp / "no-runtime-audio"  # force the committed assets/audio fallback
        try:
            status, _, raw = self.get("/")
            html = raw.decode("utf-8")
            self.assertEqual(status, 200)
            self.assertIn("AI 추천 1위가 바뀐 6곳", html)
            self.assertIn("data-has-audio=\"1\"", html)
            status, headers, body = self.get("/audio/2026-12-27.mp3", {"Range": "bytes=0-99"})
            self.assertEqual(status, 206)
            self.assertEqual(len(body), 100)
            self.assertRegex(headers.get("Content-Range", ""), r"^bytes 0-99/447596$")
        finally:
            app_mod.Handler.db_file = old_db
            app_mod.AUDIO_DIR = old_audio

    def test_bind_from_env_supports_platform_port(self):
        self.assertEqual(app_mod.bind_from_env({}), ("127.0.0.1", 8000))
        self.assertEqual(app_mod.bind_from_env({"PORT": "10000"}), ("0.0.0.0", 10000))
        self.assertEqual(app_mod.bind_from_env({"WFR_PORT": "8787", "WFR_HOST": "127.0.0.1"}),
                         ("127.0.0.1", 8787))
        self.assertEqual(app_mod.bind_from_env({"PORT": "10000", "WFR_PORT": "8787"}),
                         ("0.0.0.0", 10000))

    def test_public_url_prefers_platform_url_and_forwarded_proto(self):
        keys = ("WFR_PUBLIC_URL", "RENDER_EXTERNAL_URL")
        saved = {k: os.environ.pop(k, None) for k in keys}
        try:
            os.environ["RENDER_EXTERNAL_URL"] = "https://weekly-flip-radio.onrender.com/"
            html = self.get("/")[2].decode("utf-8")
            self.assertIn('content="https://weekly-flip-radio.onrender.com/og/episode-2026-12-27.png"', html)
            os.environ["WFR_PUBLIC_URL"] = "https://radio.example.com"
            html = self.get("/")[2].decode("utf-8")
            self.assertIn('content="https://radio.example.com/og/episode-2026-12-27.png"', html)
            os.environ.pop("WFR_PUBLIC_URL")
            os.environ.pop("RENDER_EXTERNAL_URL")
            robots = self.get("/robots.txt", {"X-Forwarded-Proto": "https"})[2].decode("utf-8")
            self.assertIn("Sitemap: https://127.0.0.1:", robots)
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
