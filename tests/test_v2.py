"""복붙 감별소 v2 (S1~S4) 테스트 — 네트워크 호출 없음 (로컬 mock HTTP 서버만).

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# The mock collector tests only talk to a local mock server; CI runners have no real key.
os.environ.setdefault("GENRANK_API_KEY", "test-local-mock-only")

from collector import collect  # noqa: E402
from common import db as dbm  # noqa: E402
from common.weekcode import dday_label, next_refresh_info, next_week_start, week_code  # noqa: E402
from scripts.build_public_seed import scan_leaks  # noqa: E402
from server import app as app_mod, chatroom, ics, sleuth  # noqa: E402

# v3: '원산지 확정' (표면 지문 신뢰도 3단: 확정/유력/참고)은 허용하되 복붙 단정 표현은 금지
FORBIDDEN_V2 = ["100% 확정", "적중", "복붙이다", "linear-gradient", "radial-gradient", "<table",
                "AI " + "기반", "한" + "눈에", "인" + "사이트", "no" + "index"]


class _DispatchServer:
    """Path-dispatching mock GenRank API (records every request path)."""

    def __init__(self, handler):
        self.handler = handler
        self.requests: list[tuple[str, dict]] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                parsed = urllib.parse.urlsplit(self.path)
                qs = urllib.parse.parse_qs(parsed.query)
                outer.requests.append((parsed.path, qs))
                body = outer.handler(parsed.path, qs)
                status = 200
                if isinstance(body, tuple):
                    status, body = body
                payload = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("ETag", '"mock"')
                self.send_header("X-Quota-Remaining", "999")
                self.send_header("X-Quota-Limit", "1000")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                if status != 304:
                    self.wfile.write(payload)

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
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


def _api_handler(new_week: str = "2027-01-03"):
    def handler(path: str, qs: dict):
        if path == "/runs":
            return {"runs": [
                {"id": "run-new", "week_start": new_week, "scope": "national", "language": "ko",
                 "status": "completed", "questions_total": 3000, "questions_completed": 3000,
                 "started_at": "2027-01-02T15:10:00Z", "completed_at": "2027-01-02T16:30:00Z"},
                {"id": "run-old", "week_start": "2026-12-27", "scope": "national", "language": "ko",
                 "status": "completed", "questions_total": 2939, "questions_completed": 2939,
                 "started_at": "2026-12-26T15:10:00Z", "completed_at": "2026-12-26T16:29:00Z"},
            ]}
        if path == "/categories":
            return {"meta": {"generated_at": "2027-01-03T02:34:00Z"}, "total": 1, "categories": [
                {"key": "products-electronics-networking", "name_ko": "공유기 및 네트워크 기기", "name_en": "Routers",
                 "level": 3, "parent_key": None, "questions": 12, "brands": 170,
                 "leaders": [{"id": "e1", "slug": "alpha", "name": "Alpha", "score": 50.0},
                             {"id": "e2", "slug": "beta", "name": "Beta", "score": 49.0}]},
            ]}
        m = re.match(r"^/categories/([^/]+)/rankings$", path)
        if m:
            key = m.group(1)
            return {"meta": {}, "category": {"key": key, "name_ko": f"카테고리 {key}"}, "week_start": new_week,
                    "previous_week": "2026-12-27", "methodology_version": "7.4", "total": 100,
                    "rankings": [
                        {"id": "e1", "slug": "alpha", "name": "Alpha", "rank": 1, "score": 50.0, "previous_rank": 2},
                        {"id": "e2", "slug": "beta", "name": "Beta", "rank": 2, "score": 49.0, "previous_rank": 1},
                        {"id": "e3", "slug": "gamma", "name": "Gamma", "rank": 3, "score": 40.0, "previous_rank": 3},
                    ]}
        m = re.match(r"^/entities/([^/]+)/overview$", path)
        if m:
            return {"meta": {"week_start": new_week}, "entity": {"id": m.group(1), "slug": "iptime-be3600plus",
                                                                  "name": "ipTIME BE3600plus"},
                    "categories": [], "questions": [], "co_mentions": [], "sources": [], "trend": []}
        m = re.match(r"^/categories/([^/]+)/questions$", path)
        if m:
            key = m.group(1)
            return {"questions": [
                {"slug": f"{key}-q1", "text": "요즘 뭐가 좋은가요?", "status": "active"},
                {"slug": f"{key}-q2", "text": "가성비 추천 부탁드려요", "status": "active"},
                {"slug": f"{key}-q3", "text": "비교 좀 해주세요", "status": "active"},
            ]}
        if path == "/questions/results":
            slugs = (qs.get("slugs") or [""])[0].split(",")
            results = []
            for s in slugs:
                if not s:
                    continue
                results.append({
                    "question": {"slug": s, "text": f"질문 {s}", "status": "active"},
                    "week_start": new_week, "models": [{"model_id": "m1", "name": "Model One"}],
                    "responses": [{
                        "model_id": "m1", "status": "ok", "week_start": new_week,
                        "response_text": "Alpha는 가성비가 좋은 공유기로 추천됩니다. 다른 제품은 비쌉니다.",
                        "entities": [{"id": "e1", "slug": "alpha", "name": "Alpha", "rank": 1}],
                        "citations": [{"url": "https://alpha.example/x", "domain": "alpha.example", "title": "t"}],
                    }],
                    "entities": [{"id": "e1", "slug": "alpha", "name": "Alpha"}],
                })
            return {"results": results, "missing": [], "unchanged": []}
        m = re.match(r"^/categories/([^/]+)/citations$", path)
        if m:
            return {"week_start": new_week, "domains": [
                {"domain": "alpha.example", "type": "other", "responses": 3, "questions": 2,
                 "urls": [{"url": "https://alpha.example/x", "title": "t", "responses": 2}]},
            ]}
        return (404, {"code": "NOT_FOUND", "error": "no route " + path})
    return handler


# --------------------------------------------------------------------- shared server
_BASE = ""


def _get(base: str, path: str):
    try:
        with urllib.request.urlopen(base + path, timeout=15) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


class _ServerCase(unittest.TestCase):
    """One seeded SSR server shared by the v2 test classes (no network)."""

    _httpd = None
    _tmp = None

    @classmethod
    def setUpClass(cls):
        global _BASE
        if _BASE:
            return
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "flips.db"
        dbm.seed_database(str(db), ROOT / "seed" / "flips.seed.json")
        app_mod.Handler.db_file = str(db)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app_mod.Handler)
        _ServerCase._httpd = httpd
        _ServerCase._tmp = tmp
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        _BASE = f"http://127.0.0.1:{httpd.server_address[1]}"


def tearDownModule():
    if _ServerCase._httpd is not None:
        _ServerCase._httpd.shutdown()
        _ServerCase._httpd.server_close()
        shutil.rmtree(_ServerCase._tmp, ignore_errors=True)
        app_mod.Handler.db_file = None


# =========================================================================== S1
class S1Tests(_ServerCase):
    def test_readme_top80_has_run_api_mobile_and_refresh(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertLessEqual(len(lines), 160, f"README must be <=160 lines (now {len(lines)})")
        top = "\n".join(lines[:80])
        for needle in ("실행", "API", "@media", "weekly-refresh", "collect.py", "다음 자동 갱신"):
            self.assertIn(needle, top, f"README top 80 lines missing {needle!r}")
        imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", top)
        mobile = [i for i in imgs if "mobile-" in i]
        self.assertGreaterEqual(len(mobile), 4, f"top 80 lines need 4 mobile screenshots: {imgs}")
        for p in mobile:
            self.assertTrue((ROOT / p).is_file(), p)
        self.assertIn("GET /api/v2/questions/results", top)
        self.assertIn("GENRANK_API_KEY", top)

    def test_collector_full_refresh_with_mock_api(self):
        tmp = Path(tempfile.mkdtemp())
        db_file = tmp / "flips.db"
        dbm.seed_database(str(db_file), ROOT / "seed" / "flips.seed.json")
        with _DispatchServer(_api_handler()) as srv:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = collect.main(["--db", str(db_file), "--api-base", srv.base_url])
            self.assertEqual(rc, 0)
            paths = [p for p, _ in srv.requests]
            self.assertEqual(paths[0], "/runs")
            self.assertIn("/categories", paths)
            self.assertEqual(sum(1 for p in paths if p.endswith("/rankings")), 10)
            self.assertEqual(sum(1 for p in paths if p.endswith("/overview")), 6)
        conn = dbm.connect(str(db_file))
        try:
            weeks = [r[0] for r in conn.execute("SELECT week_start FROM runs WHERE status='completed' ORDER BY week_start").fetchall()]
            self.assertIn("2027-01-03", weeks)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rankings WHERE week_start='2027-01-03'").fetchone()[0], 30)
            row = conn.execute("SELECT * FROM rankings WHERE week_start='2027-01-03' AND category_key='products-electronics-networking' "
                               "AND rank=1").fetchone()
            self.assertEqual(row["entity_name"], "Alpha")
            self.assertEqual(row["rank"], 1)
            self.assertEqual(row["previous_rank"], 2)
            flips = conn.execute("SELECT new_leader_name, prev_leader_name, kind FROM flips WHERE week_start='2027-01-03'").fetchall()
            self.assertTrue(any(f["new_leader_name"] == "Alpha" and f["prev_leader_name"] == "Beta" for f in flips))
            ov = conn.execute("SELECT week_start FROM entity_overviews").fetchall()
            self.assertTrue(all(r["week_start"] == "2027-01-03" for r in ov))
            # every call is logged; no secret material is stored
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM api_calls").fetchone()[0], 18)
        finally:
            conn.close()
        # second run with the same mock (no newer week) stops after the /runs probe
        with _DispatchServer(_api_handler()) as srv:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = collect.main(["--db", str(db_file), "--api-base", srv.base_url])
            self.assertEqual(rc, 0)
            self.assertEqual([p for p, _ in srv.requests], ["/runs"])

    def test_collector_only_questions_s4_with_mock_api(self):
        tmp = Path(tempfile.mkdtemp())
        db_file = tmp / "flips.db"
        dbm.seed_database(str(db_file), ROOT / "seed" / "flips.seed.json")
        with _DispatchServer(_api_handler("2027-01-03")) as srv:
            with contextlib.redirect_stdout(io.StringIO()):
                rc = collect.main(["--db", str(db_file), "--api-base", srv.base_url, "--only-questions"])
            self.assertEqual(rc, 0)
            paths = [p for p, _ in srv.requests]
            self.assertEqual(sum(1 for p in paths if p.endswith("/questions")), 5)
            self.assertEqual(paths.count("/questions/results"), 1)
            self.assertEqual(sum(1 for p in paths if p.endswith("/citations")), 11)
            qres = [q for p, q in srv.requests if p == "/questions/results"][0]
            slugs = qres["slugs"][0].split(",")
            self.assertLessEqual(len(slugs), 50)
            self.assertEqual(len(slugs), len(set(slugs)))
            self.assertIn("software-productivity-q2", slugs)   # 추천 wording comes first
            self.assertIn("budget-friendly-wi-fi-routers-ko", slugs)   # tracked brand overview question (0 discovery calls)
        conn = dbm.connect(str(db_file))
        try:
            # the seed now carries its own collected rows; count only what this run wrote
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM question_results WHERE week_start='2027-01-03'").fetchone()[0], len(slugs))
            r = conn.execute("SELECT * FROM question_results WHERE week_start='2027-01-03' LIMIT 1").fetchone()
            self.assertEqual(r["week_start"], "2027-01-03")
            self.assertIn("response_text", r.keys())
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM category_citations WHERE week_start='2027-01-03'").fetchone()[0], 0)
        finally:
            conn.close()

    def test_footer_and_status_next_refresh_dday_is_dynamic(self):
        nri = next_refresh_info("2026-12-27", now=datetime(2026, 12, 27, 8, 30, tzinfo=timezone.utc))  # 17:30 KST
        self.assertEqual(nri["next_week"], "2027-01-03")
        self.assertEqual(nri["next_week_ko"], "2027-01-03(일)")
        self.assertEqual(nri["refresh_at"], "2027-01-03(일) 02:00 KST")
        self.assertEqual(nri["dday"], "D-7")
        self.assertEqual(next_week_start("2026-12-27"), "2027-01-03")
        self.assertEqual(dday_label("2027-01-03", now=datetime(2027, 1, 3, 0, 5, tzinfo=timezone.utc)), "D-day")
        self.assertEqual(dday_label("2027-01-03", now=datetime(2027, 1, 4, 0, 5, tzinfo=timezone.utc)), "D+1")
        self.assertEqual(week_code("2027-01-03"), "2027-02")
        live = next_refresh_info("2026-12-27")
        self.assertIn(f"다음 자동 갱신 {live['refresh_at']} ({live['dday']})", _get(_BASE, "/")[2].decode("utf-8"))
        self.assertIn(f"다음 자동 갱신 {live['refresh_at']} ({live['dday']})", _get(_BASE, "/status")[2].decode("utf-8"))
        self.assertIn("weekly-refresh.yml", _get(_BASE, "/")[2].decode("utf-8"))


# =========================================================================== S2
class S2Tests(_ServerCase):
    def test_watch_ics_is_rfc5545_weekly_with_valarm(self):
        token = sleuth.encode_receipt_id(sleuth.SAMPLES[0]["text"])
        status, headers, body = _get(_BASE, f"/watch/{token}.ics")
        self.assertEqual(status, 200)
        self.assertIn("text/calendar", headers.get("Content-Type", ""))
        raw = body.decode("utf-8")
        self.assertTrue(raw.startswith("BEGIN:VCALENDAR\r\n"))
        text = raw.replace("\r\n ", "")          # RFC 5545 unfolding for content checks
        for line in ("VERSION:2.0", "PRODID:-//CopyPasteSleuth//KO", "CALSCALE:GREGORIAN",
                     f"UID:{token}@weekly.copypaste-sleuth",
                     "DTSTART;TZID=Asia/Seoul:20270103T090000", "DTEND;TZID=Asia/Seoul:20270103T090500",
                     "RRULE:FREQ=WEEKLY;BYDAY=SU", "BEGIN:VALARM", "TRIGGER:-PT0M", "ACTION:DISPLAY",
                     "END:VALARM", "END:VEVENT", "END:VCALENDAR", f"/r/{token}"):
            self.assertIn(line, text, line)
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        for ln in raw.split("\r\n"):
            self.assertLessEqual(len(ln.encode("utf-8")), 75, ln[:80])
        self.assertEqual(_get(_BASE, "/watch/!!bad!!.ics")[0], 404)
        self.assertEqual(_get(_BASE, "/watch/abc.ics")[0], 404)

    def test_home_vault_shelf_badges_and_followup_memo(self):
        html = _get(_BASE, "/")[2].decode("utf-8")
        for needle in ('id="vault"', "내 검거함", "다음 측정 주", "data-vault-save", "검거함에 보관",
                       "매주 일요일 재검거 알림(.ics)", "추천 유통기한", "이번 주 1위 교체",
                       "최근 4주 8→5→3→1", "후속 답장 대조 메모", "GenRank 동시언급 1위:",
                       'data-memo-choice="seen"', 'data-memo-choice="other"', 'data-memo-choice="unchecked"',
                       "단독으로 AI 복붙을 단정하는 근거는 아닙니다", "/watch/"):
            self.assertIn(needle, html, needle)
        nri = next_refresh_info("2026-12-27")
        self.assertIn(nri["dday"], html)
        # localStorage only — never a POST to store the vault
        self.assertNotRegex(html, r'action="/vault')
        # forbidden copy in v2 elements
        for w in FORBIDDEN_V2:
            self.assertNotIn(w, html)

    def test_movement_badges_use_real_seed_data_only(self):
        conn = dbm.memory_from_seed()
        try:
            index = sleuth.Index(conn)
            ip = index.brands["ipTIME BE3600plus"]["records"][0]
            mv = sleuth.movement(index, "ipTIME BE3600plus", ip, index.week)
            self.assertIn("이번 주 1위 교체", mv["flip"])
            self.assertIn("TP-Link Deco BE63", mv["flip"])
            self.assertEqual(mv["trend"], "최근 4주 8→5→3→1")
            terra = index.brands["테라로사"]["records"][0]
            mv2 = sleuth.movement(index, "테라로사", terra, index.week)
            self.assertEqual(mv2["shift"], "추천 유통기한 — 지난 측정 주(2026-12-20) 4위 → 이번 주 3위 ▲1")
            sb = index.brands["스타벅스"]["records"][0]          # 아직 1위 그대로 → 변동 배지 없음
            self.assertIsNone(sleuth.movement(index, "스타벅스", sb, index.week))
            mem = sleuth.co_mention_memo(index, "ipTIME BE3600plus", index.week)
            self.assertEqual(mem["co"], "ipTIME AX3000PLUS")
            self.assertEqual(mem["answers"], 11)
            self.assertIsNone(sleuth.co_mention_memo(index, "스타벅스", index.week))
        finally:
            conn.close()

    def test_vault_copy_and_new_views_have_no_forbidden_words(self):
        token = sleuth.encode_receipt_id(sleuth.SAMPLES[0]["text"])
        for path in ("/", "/chat", "/status", "/sample/1", "/sample/2", "/sample/3", f"/r/{token}"):
            html = _get(_BASE, path)[2].decode("utf-8")
            for w in FORBIDDEN_V2:
                self.assertNotIn(w, html, f"{path}: {w}")


# =========================================================================== S3
class S3Tests(_ServerCase):
    def test_brand_dict_counts_and_no_leak(self):
        raw = (ROOT / "server" / "static" / "brand_dict.json").read_text(encoding="utf-8")
        d = json.loads(raw)
        self.assertEqual(d["week"], "2026-12-27")
        # expected counts come from the current seed index (weekly refresh changes them)
        seed_conn = dbm.memory_from_seed(ROOT / "seed" / "flips.seed.json")
        try:
            idx = sleuth.Index(seed_conn)
            exp_brands = len(set(idx.brands) | set(idx.overviews))
            exp_variants = len({v for v, _ in idx.variant_list})
            exp_cats = sum(1 for c in idx.categories.values() if c["ranked"])
        finally:
            seed_conn.close()
        self.assertEqual(len(d["brands"]), exp_brands)
        self.assertEqual(len(d["variants"]), exp_variants)
        self.assertEqual(len(d["cats"]), exp_cats)
        self.assertGreaterEqual(exp_cats, 500)
        self.assertGreaterEqual(len(d["citation_domains"]), 10)
        self.assertIn("ipTIME BE3600plus", d["variants"].values())
        self.assertEqual(scan_leaks(raw), [])
        self.assertLess(len(raw.encode("utf-8")), 600_000)
        status, headers, body = _get(_BASE, "/static/brand_dict.json")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers.get("Content-Type", ""))

    def test_sample_room_reference_parser_expectations(self):
        d = json.loads((ROOT / "server" / "static" / "brand_dict.json").read_text(encoding="utf-8"))
        text = (ROOT / "server" / "static" / "sample-room.txt").read_text(encoding="utf-8")
        res = chatroom.analyze_room(text, d)
        self.assertEqual(res["format"], "pc")
        self.assertGreaterEqual(res["messages"], 30)
        self.assertEqual(res["speakers"], 3)
        # ① 화자별 순위 그대로 나열
        self.assertGreaterEqual(res["rank_runs"]["total"], 1)
        self.assertEqual(sum(res["rank_runs"]["by_speaker"].values()), res["rank_runs"]["total"])
        self.assertIn([1, 2, 3], [e["run"]["ranks"] for e in res["rank_runs"]["events"]])
        # ② 질문 → 답장 1분 뒤 장문(≥80자) · 러닝화 1·2·3위 순서 그대로
        self.assertGreaterEqual(len(res["qa"]), 1)
        q = res["qa"][0]
        self.assertEqual(q["diff_label"], "1분 뒤")
        self.assertGreaterEqual(q["chars"], 80)
        self.assertEqual(q["run"]["ranks"], [1, 2, 3])
        # ③ 링크 교차 — 인용 도메인 1건 이상, 제휴·추적 패턴 1건 이상
        cited = {c["domain"] for c in res["links"]["cited"]}
        self.assertIn("blog.naver.com", cited)
        self.assertIn("youtube.com", cited)
        patterns = {c["pattern"] for c in res["links"]["tracking"]}
        self.assertTrue(any("coupa.ng" in p for p in patterns), patterns)
        self.assertTrue(any("utm_" in p for p in patterns), patterns)
        # ④ 최다 언급 브랜드
        self.assertEqual(res["top"][0]["name"], "ipTIME BE3600plus")
        self.assertEqual(res["top"][0]["count"], 4)
        self.assertEqual(res["top"][0]["rank"], 1)

    def test_room_parser_formats_multiline_and_system_lines(self):
        android = ("2026년 5월 1일 오후 3:05, 지훈 : 안녕\n"
                   "2026년 5월 1일 오후 11:59, 민서 : 자정 전 마지막\n"
                   "지훈님이 들어왔습니다.\n"
                   "2026년 5월 1일 오후 3:06, 민서 : 첫 줄\n둘째 줄")
        r = chatroom.parse_room(android)
        self.assertEqual(r["format"], "android")
        self.assertEqual(len(r["messages"]), 3)
        self.assertEqual(r["messages"][0]["abs_min"] % 1440, 15 * 60 + 5)
        self.assertEqual(r["messages"][1]["abs_min"] % 1440, 23 * 60 + 59)
        self.assertEqual(r["messages"][2]["text"], "첫 줄\n둘째 줄")
        iphone = "2026. 5. 1. 오후 3:05, 지훈 : 아이폰 형식"
        r2 = chatroom.parse_room(iphone)
        self.assertEqual(r2["format"], "iphone")
        self.assertEqual(r2["messages"][0]["speaker"], "지훈")
        csv = "2026-03-13 13:32:30,홍길동,메시지,쉼표 포함"
        r3 = chatroom.parse_room(csv)
        self.assertEqual(r3["format"], "csv")
        self.assertEqual(r3["messages"][0]["text"], "메시지,쉼표 포함")
        # unknown lines → line-by-line fallback
        r4 = chatroom.parse_room("그냥 텍스트 한 줄\n다른 줄")
        self.assertEqual(r4["format"], "lines")
        self.assertEqual(len(r4["messages"]), 2)

    def test_chat_page_ssr_meta_og_sitemap_and_tabs(self):
        status, _, raw = _get(_BASE, "/chat")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("<title>카톡 단톡방 통째 검거 — 브라우저에서만 처리 · 복붙 감별소</title>", html)
        self.assertIn(f'property="og:image" content="{_BASE}/og/chat.png"', html)
        self.assertIn(f'<link rel="canonical" href="{_BASE}/chat">', html)
        self.assertIn('<meta name="robots" content="index, follow">', html)
        for needle in ("<h1>카톡 단톡방 통째 검거</h1>", 'type="file"', 'accept=".txt,text/plain,text/csv"',
                       "샘플 단톡방 .txt 1초 체험", "서버 전송 0B", "<noscript>", "카톡 대화방 .txt 통째 검거 · 로컬 0B"):
            self.assertIn(needle, html, needle)
        for w in FORBIDDEN_V2:
            self.assertNotIn(w, html, w)
        png = _get(_BASE, "/og/chat.png")[2]
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(len(png), 8_000)
        ihdr = png[16:24]
        self.assertEqual((int.from_bytes(ihdr[0:4], "big"), int.from_bytes(ihdr[4:8], "big")), (1200, 630))
        sitemap = _get(_BASE, "/sitemap.xml")[2].decode("utf-8")
        self.assertIn(f"{_BASE}/chat</loc>", sitemap)
        home = _get(_BASE, "/")[2].decode("utf-8")
        self.assertIn('href="/chat"', home)
        self.assertIn("샘플 단톡방 .txt 1초 체험", home)
        self.assertIn("카톡 대화방 .txt 통째 검거 · 로컬 0B", home)
        for st in ("empty", "slow", "error"):
            self.assertEqual(_get(_BASE, f"/chat?state={st}")[0], 200)
        js = _get(_BASE, "/static/app.js")[2].decode("utf-8")
        self.assertIn("FileReader", js)
        self.assertIn("brand_dict.json", js)
        self.assertIn("sample-room.txt", js)
        self.assertIn("cps_sleuth_vault_v1", js)


# =========================================================================== S4
def _s4_db() -> tuple[str, Path]:
    tmp = Path(tempfile.mkdtemp())
    db_file = tmp / "flips.db"
    dbm.seed_database(str(db_file), ROOT / "seed" / "flips.seed.json")
    conn = dbm.connect(str(db_file))
    try:
        # start from a seed without collected S4 rows so the fixture is the only data
        conn.execute("DELETE FROM question_results")
        conn.execute("DELETE FROM category_citations")
        rows = [
            ("budget-friendly-wi-fi-routers-ko", "가성비 좋은 와이파이 공유기는?", "2026-12-27",
             "serpapi/google-ai-overview", "Google AI Overview",
             "추천 공유기를 정리하면 다음과 같습니다. ipTIME BE3600plus는 Wi-Fi 7 지원과 가성비를 갖춘 모델로 5만원대입니다. "
             "TP-Link Deco BE63은 커버리지가 넓습니다.",
             json.dumps([{"name": "ipTIME BE3600plus", "rank": 1}, {"name": "TP-Link Deco BE63", "rank": 2}], ensure_ascii=False),
             json.dumps([{"url": "https://iptime.com/a", "domain": "iptime.com"},
                         {"url": "https://blog.naver.com/b", "domain": "blog.naver.com"}], ensure_ascii=False)),
            ("budget-friendly-wi-fi-routers-ko", "가성비 좋은 와이파이 공유기는?", "2026-12-27",
             "anthropic/claude-haiku-5.5", "Claude Haiku 5.5",
             "ipTIME BE3600plus 하나만 언급하는 짧은 답변입니다.",
             json.dumps([{"name": "ipTIME BE3600plus", "rank": 1}], ensure_ascii=False),
             json.dumps([{"url": "https://tp-link.com/c", "domain": "tp-link.com"}], ensure_ascii=False)),
            ("unrelated-question-ko", "오늘 점심 추천은?", "2026-12-27",
             "openai/gpt-6-luna", "GPT-6 Luna",
             "김치찌개를 추천합니다.",
             json.dumps([{"name": "김치찌개", "rank": 1}], ensure_ascii=False), "[]"),
        ]
        conn.executemany("INSERT INTO question_results (slug, question_text, week_start, model_id, model_name, "
                         "response_text, entities_json, citations_json) VALUES (?,?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()
    return str(db_file), tmp


class S4Tests(_ServerCase):
    def test_s4_excerpt_selection_is_deterministic(self):
        db_file, tmp = _s4_db()
        conn = dbm.connect(db_file)
        try:
            index = sleuth.Index(conn)
            res = sleuth.analyze(index, sleuth.SAMPLES[0]["text"])
            ex = res["ai_excerpt"]
            self.assertIsNotNone(ex)
            # 표면 1개만: ipTIME이 더 많이 언급된 Google AI Overview
            self.assertEqual(ex["model_name"], "Google AI Overview")
            self.assertEqual(ex["slug"], "budget-friendly-wi-fi-routers-ko")
            self.assertLessEqual(len(ex["excerpt"]), 120)
            self.assertIn("ipTIME BE3600plus", ex["excerpt"])
            self.assertIn("가성비", ex["excerpt"])
            self.assertEqual(ex["domains"], ["iptime.com", "blog.naver.com"])
            res2 = sleuth.analyze(sleuth.Index(conn), sleuth.SAMPLES[0]["text"])
            self.assertEqual(ex, res2["ai_excerpt"])
            # 매칭 브랜드가 없는 문장 → None (블록 생략)
            none = sleuth.analyze(index, "오늘 점심은 김치찌개가 맛있었어")
            self.assertIsNone(none["ai_excerpt"])
            # S4 데이터가 없는 DB → None
            conn2 = dbm.memory_from_seed()
            conn2.execute("DELETE FROM question_results")
            self.assertIsNone(sleuth.analyze(sleuth.Index(conn2), sleuth.SAMPLES[0]["text"])["ai_excerpt"])
            conn2.close()
        finally:
            conn.close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_s4_block_renders_only_with_data_and_has_no_forbidden_words(self):
        # without question_results (stripped seed): block is cleanly omitted
        tmp0 = Path(tempfile.mkdtemp())
        db0 = tmp0 / "flips.db"
        dbm.seed_database(str(db0), ROOT / "seed" / "flips.seed.json")
        c0 = dbm.connect(str(db0))
        c0.execute("DELETE FROM question_results")
        c0.execute("DELETE FROM category_citations")
        c0.commit()
        c0.close()
        old = app_mod.Handler.db_file
        app_mod.Handler.db_file = str(db0)
        httpd0 = ThreadingHTTPServer(("127.0.0.1", 0), app_mod.Handler)
        base0 = f"http://127.0.0.1:{httpd0.server_address[1]}"
        threading.Thread(target=httpd0.serve_forever, daemon=True).start()
        try:
            html = _get(base0, "/sample/1")[2].decode("utf-8")
            self.assertNotIn("실제 AI 답변 원문", html)
        finally:
            httpd0.shutdown()
            httpd0.server_close()
            app_mod.Handler.db_file = old
            shutil.rmtree(tmp0, ignore_errors=True)
        # the live seed (collected S4 rows) renders the block on every sample
        for n in (1, 2, 3):
            live = _get(_BASE, f"/sample/{n}")[2].decode("utf-8")
            self.assertIn("실제 AI 답변 원문 · 인용 출처", live, n)
            self.assertEqual(live.count('class="ai-quote"'), 1, n)
            for w in FORBIDDEN_V2:
                self.assertNotIn(w, live, (n, w))
        # with question_results in a separate server
        db_file, tmp = _s4_db()
        old = app_mod.Handler.db_file
        app_mod.Handler.db_file = db_file
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app_mod.Handler)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            body = _get(base, "/sample/1")[2].decode("utf-8")
            self.assertIn("실제 AI 답변 원문 · 인용 출처", body)
            self.assertIn("가장 닮은 실제 답변: <strong>Google AI Overview</strong>", body)
            self.assertIn("가성비 좋은 와이파이 공유기는?", body)
            self.assertIn("이 답변이 인용한 출처:", body)
            self.assertIn("iptime.com", body)
            self.assertIn("https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko", body)
            self.assertIn('class="ai-quote"', body)
            self.assertEqual(body.count('class="ai-quote"'), 1)     # 표면 1개만
            for w in FORBIDDEN_V2:
                self.assertNotIn(w, body, w)
            # a receipt with no matching brand → no block
            token = sleuth.encode_receipt_id("오늘 점심은 김치찌개가 맛있었어")
            self.assertNotIn("실제 AI 답변 원문", _get(base, f"/r/{token}")[2].decode("utf-8"))
        finally:
            httpd.shutdown()
            httpd.server_close()
            app_mod.Handler.db_file = old
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
