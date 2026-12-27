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
from common.anatomy import analyze_flip  # noqa: E402
from common.weekcode import week_code  # noqa: E402
from collector.genrank_client import ApiError, GenRankClient, QuotaExceeded  # noqa: E402
from collector.episode import build_episode, retime_episode  # noqa: E402
from collector.poller import derive_flip  # noqa: E402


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


class DeriveTests(unittest.TestCase):
    def test_flip_detected_and_cleared(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        dbm.init_db(conn)
        conn.execute("INSERT INTO category_snapshots (week_start, category_key, category_name, previous_week) "
                     "VALUES ('2026-12-27','cat-a','카테고리 A','2026-12-20')")
        for eid, name, rank, score, prev in [("e1", "New", 1, 50.0, 2), ("e2", "Old", 2, 49.6, 1)]:
            conn.execute("INSERT INTO rankings (week_start, category_key, entity_id, entity_slug, entity_name, rank, "
                         "score, previous_rank) VALUES ('2026-12-27','cat-a',?,?,?,?,?,?)", (eid, eid, name, rank, score, prev))
        res = derive_flip(conn, "2026-12-27", "cat-a")
        self.assertTrue(res["flip"])
        row = conn.execute("SELECT * FROM flips").fetchone()
        self.assertEqual(row["new_leader_name"], "New")
        self.assertEqual(row["prev_leader_name"], "Old")
        self.assertAlmostEqual(row["score_gap"], 0.4)
        # now make the #1 unchanged → flip row is removed
        conn.execute("UPDATE rankings SET previous_rank = 1 WHERE entity_id = 'e1'")
        res2 = derive_flip(conn, "2026-12-27", "cat-a")
        self.assertFalse(res2["flip"])
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM flips").fetchone()[0], 0)


class MiscTests(unittest.TestCase):
    def test_week_code(self):
        self.assertEqual(week_code("2026-12-27"), "2026-53")
        self.assertEqual(week_code("2026-12-20"), "2026-52")
        self.assertEqual(week_code("2026-01-04"), "2026-02")

    def test_anatomy_tags(self):
        f = {"new_leader_score": 100.0, "score_gap": 0.3, "prev_leader_slug": "old",
             "evidence": {"trend": [{"rank": 8}, {"rank": 5}, {"rank": 3}, {"rank": 1}],
                          "questions": [{"text": "Q", "inclusion_rate_4w": 0.92}],
                          "co_mentions": [{"slug": "other"}]}}
        a = analyze_flip(f)
        self.assertTrue(a["step_climb"])
        self.assertTrue(a["single_question"])
        self.assertTrue(a["photo_finish"])       # 0.3% < 1%
        self.assertTrue(a["no_co_mention"])
        self.assertEqual(a["tags"], ["계단식 돌파", "질문 하나 독식", "초박빙", "밀려난 1위와 동시 언급 없음"])

    def test_episode_from_real_db_copy(self):
        src = ROOT / "data" / "flips.db"
        if not src.exists():
            self.skipTest("data/flips.db not built yet (run the collector first)")
        import shutil
        import tempfile
        tmp = Path(tempfile.mkdtemp()) / "flips.db"
        shutil.copy(src, tmp)
        conn = dbm.connect(str(tmp))
        ep = build_episode(conn, "2026-12-27")
        self.assertEqual(ep["duration_sec"], 60)
        self.assertEqual(ep["lines"][0]["start"], 0.0)
        self.assertEqual(ep["lines"][-1]["end"], 60.0)
        for a, b in zip(ep["lines"], ep["lines"][1:]):
            self.assertLessEqual(a["end"], b["start"] + 0.051)
        full = " ".join(l["text"] for l in ep["lines"])
        self.assertIn("AI 추천", full)
        self.assertIn("GenRank.com", full)
        self.assertEqual(ep["char_count"], sum(len(l["text"]) for l in ep["lines"]))
        self.assertLessEqual(ep["char_count"], 420)
        conn.close()

    def test_retime_episode_to_measured_audio(self):
        ep = {"char_count": 30, "duration_sec": 60, "chars_per_sec": 0.5, "lines": [
            {"text": "가나 다라", "chars": 5},
            {"text": "마바 사아", "chars": 5},
            {"text": "자차 카타", "chars": 5},
        ]}
        retime_episode(ep, 55.87, {"duration_sec": 55.87, "voice": "ko-kr-podcaster-9"})
        self.assertEqual(ep["duration_sec"], 55.87)
        self.assertEqual(ep["chars_per_sec"], round(30 / 55.87, 2))
        self.assertEqual(ep["audio"]["voice"], "ko-kr-podcaster-9")
        self.assertEqual(ep["lines"][0]["start"], 0.0)
        self.assertEqual(ep["lines"][-1]["end"], 55.87)
        # equal spoken-character counts split the track equally, with touching edges
        for a, b in zip(ep["lines"], ep["lines"][1:]):
            self.assertAlmostEqual(a["end"], b["start"], places=2)
            self.assertEqual(a["end_label"], b["start_label"])
            self.assertAlmostEqual(a["end"] - a["start"], 55.87 / 3, delta=0.02)
        self.assertEqual(ep["lines"][0]["start_label"], "00:00")
        self.assertEqual(ep["lines"][-1]["end_label"], "00:56")


if __name__ == "__main__":
    unittest.main()
