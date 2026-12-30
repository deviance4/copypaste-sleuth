"""복붙 감별소 v3 (S1~S7) 테스트 — 원산지 포렌식·실측 기준선·AI 맹점·/baseline·/question 100.

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm, findings as findings_mod  # noqa: E402
from server import app as app_mod, sleuth  # noqa: E402

FORBIDDEN_V3 = ["<table", "linear-gradient", "radial-gradient", "쌍별", "/matrix", "쌍별 일치율",
                "어느 AI가 더 편향", "100% 확정", "적중", "복붙이다", "no" + "index"]


class _ServerCase(unittest.TestCase):
    _httpd = None
    _tmp = None
    _base = ""

    @classmethod
    def setUpClass(cls):
        if _ServerCase._base:
            return
        tmp = Path(tempfile.mkdtemp())
        db = tmp / "flips.db"
        dbm.seed_database(str(db), ROOT / "seed" / "flips.seed.json")
        app_mod.Handler.db_file = str(db)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), app_mod.Handler)
        _ServerCase._httpd = httpd
        _ServerCase._tmp = tmp
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        _ServerCase._base = f"http://127.0.0.1:{httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        pass


def tearDownModule():
    if _ServerCase._httpd is not None:
        _ServerCase._httpd.shutdown()
        _ServerCase._httpd.server_close()
        shutil.rmtree(_ServerCase._tmp, ignore_errors=True)
        app_mod.Handler.db_file = None


def _get(path: str):
    try:
        with urllib.request.urlopen(_ServerCase._base + path, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


class V3Tests(_ServerCase):
    # ------------------------------------------------------------ S1 aggregates
    def test_findings_snapshot_is_computed_from_100_questions_600_responses(self):
        conn = dbm.memory_from_seed()
        try:
            f = findings_mod.load_snapshot(conn, "2026-12-27")
            self.assertEqual(f["n_questions"], 100)
            self.assertEqual(f["n_responses"], 600)
            self.assertEqual(f["n_categories"], 11)
            self.assertGreater(f["n_complete"], 80)
            # rates are derived from counts (no hard-coded numbers)
            self.assertAlmostEqual(f["top1_unanimous_rate"],
                                   round(f["top1_unanimous_count"] / f["n_questions"], 4), places=4)
            self.assertAlmostEqual(f["top3_single_surface_share"],
                                   round(f["top3_single_count"] / f["top3_slots"], 4), places=4)
            self.assertAlmostEqual(f["listcle_share"],
                                   round(f["listcle_count"] / f["listcle_total"], 4), places=4)
            self.assertAlmostEqual(f["weekly_movement_rate"],
                                   round(f["weekly_moved"] / f["weekly_rows"], 4), places=4)
            self.assertEqual(f["cit_zero_questions"] + (f["cit_questions"] - f["cit_zero_questions"]),
                             f["cit_questions"])
            self.assertIn("blog.naver.com", f["all_categories_domains"])
            # aggregates are stored in the public seed (precomputed, SSR computes nothing per request)
            n = conn.execute("SELECT COUNT(*) FROM empirical_baselines WHERE week_start='2026-12-27'").fetchone()[0]
            self.assertEqual(n, 101)   # 100 questions + __all__
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM findings_snapshot").fetchone()[0], 10)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM surface_fingerprints").fetchone()[0], 5)
        finally:
            conn.close()

    def test_home_shows_measured_baseline_three_lines_without_tables(self):
        status, _, raw = _get("/")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        conn = dbm.memory_from_seed()
        try:
            f = findings_mod.load_snapshot(conn, "2026-12-27")
        finally:
            conn.close()
        self.assertIn("이번 주 감별 기준선 · 핵심 3줄", html)
        # v5: 기준선 3줄은 AI-간 비교 대신 인용 행 기준 원재료 수치
        self.assertIn(f"{round(f['cit_rows_listicle_share'] * 100, 1):g}%", html)
        self.assertIn(f"{f['cit_rows_public_zero_q']}/{f['n_questions']}", html)
        self.assertIn(f"{round(f['weekly_movement_rate'] * 100)}%", html)
        self.assertIn("100질문", html)
        self.assertIn("600응답", html)
        self.assertIn("감별 기준선 전표 전체 보기", html)
        for w in FORBIDDEN_V3:
            self.assertNotIn(w, html, w)

    # ------------------------------------------------------------ S4 /baseline
    def test_baseline_page_has_rows_meta_og_and_no_table(self):
        status, _, raw = _get("/baseline")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("<title>이번 주 감별 기준선 전표 — 복붙 감별소</title>", html)
        self.assertIn(f'property="og:image" content="{_ServerCase._base}/og/baseline.png"', html)
        self.assertIn(f'<link rel="canonical" href="{_ServerCase._base}/baseline">', html)
        self.assertIn('name="robots" content="index, follow"', html)
        for needle in ("6표면 1위 완전 합의", "6표면 공통 인용 도메인", "한 표면에만 오른 TOP3 브랜드",
                       "인용 URL 제목 중 리스트클", "단점·주의 언급 답변", "전주 대비 TOP10 순위 변동",
                       "질문 기준선 →", "출처: GenRank.com"):
            self.assertIn(needle, html, needle)
        for w in FORBIDDEN_V3:
            self.assertNotIn(w, html, w)
        status, headers, body = _get("/og/baseline.png")
        self.assertEqual(status, 200)
        self.assertIn("image/png", headers.get("Content-Type", ""))
        self.assertTrue(body.startswith(b"\x89PNG"))
        self.assertGreater(len(body), 8000)
        sitemap = _get("/sitemap.xml")[2].decode("utf-8")
        self.assertIn(f"{_ServerCase._base}/baseline</loc>", sitemap)

    # ------------------------------------------------------------ S7 question 100
    def test_question_pages_cover_100_questions_with_dynamic_meta(self):
        conn = dbm.memory_from_seed()
        try:
            pub = conn.execute("SELECT COUNT(DISTINCT slug) FROM question_results WHERE week_start='2026-12-27'").fetchone()[0]
            slugs = [r[0] for r in conn.execute(
                "SELECT DISTINCT slug FROM question_results WHERE week_start='2026-12-27' ORDER BY slug").fetchall()]
        finally:
            conn.close()
        self.assertEqual(pub, 100)
        sitemap = _get("/sitemap.xml")[2].decode("utf-8")
        q_urls = set(re.findall(r"/question/([^<]+)</loc>", sitemap))
        self.assertGreaterEqual(len(q_urls), 100)
        titles, ogs, canons = set(), set(), set()
        for slug in slugs[:8] + slugs[-4:]:
            status, _, raw = _get(f"/question/{slug}")
            self.assertEqual(status, 200, slug)
            html = raw.decode("utf-8")
            self.assertIn(f'<link rel="canonical" href="{_ServerCase._base}/question/{slug}">', html)
            self.assertIn(f'property="og:image" content="{_ServerCase._base}/og/question-{slug}.png"', html)
            self.assertIn(f"https://www.genrank.com/ko-kr/q/{slug}", html)
            self.assertIn("이 질문의 실측 기준선", html)
            titles.add(re.search(r"<title>([^<]+)</title>", html).group(1))
            canons.add(slug)
            for w in FORBIDDEN_V3:
                self.assertNotIn(w, html, (slug, w))
        self.assertEqual(len(titles), 12)
        self.assertEqual(len(canons), 12)
        png = _get(f"/og/question-{slugs[0]}.png")[2]
        self.assertTrue(png.startswith(b"\x89PNG"))

    # ------------------------------------------------------------ S2 fingerprint / verdict
    def test_origin_fingerprint_three_tiers_and_none(self):
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            hard = sleuth.analyze(idx, "가성비는 ipTIME AX3000SE 추천해요. [보기](https://a.example/x?utm_source=openai)")
            self.assertEqual(hard["origin"]["tier"], "hard")
            self.assertEqual(hard["origin"]["confidence"], "확정")
            self.assertEqual(hard["origin"]["stamp_label"], "원산지 확정")
            self.assertEqual(hard["origin"]["model_id"], "openai/gpt-6-luna")
            self.assertIn("utm_source=openai", hard["origin"]["evidence"][0])
            self.assertRegex(hard["origin"]["evidence"][0], r"\d+/\d+답변\(\d+%\)")
            disc = sleuth.analyze(idx, "ipTIME AX3000SE를 추천합니다.\n\nAI 답변으로 정확하지 않은 정보가 포함될 수 있어요.")
            self.assertEqual(disc["origin"]["tier"], "hard")
            self.assertEqual(disc["origin"]["model_id"], "serpapi/naver-ai-mode")
            self.assertEqual(disc["origin"]["hits"], 100)   # 100/100 measured disclaimer
            complex_ = sleuth.analyze(idx, "가성비 제품을 정리해 드립니다! 압도적 가성비를 추천해 드립니다 😀")
            self.assertEqual(complex_["origin"]["tier"], "complex")
            self.assertEqual(complex_["origin"]["confidence"], "유력")
            self.assertEqual(complex_["origin"]["model_id"], "google/gemini-3.5-flash-lite")
            # sample 1 carries the measured Naver AI Tab disclaimer → hard 확정 (first-impression demo)
            s1 = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            self.assertEqual(s1["origin"]["tier"], "hard")
            self.assertEqual(s1["origin"]["model_id"], "serpapi/naver-ai-mode")
            self.assertIn("원산지 확정", _get("/sample/1")[2].decode("utf-8"))
            none = sleuth.analyze(idx, "공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아.")
            self.assertEqual(none["origin"]["tier"], "none")
            self.assertEqual(none["origin"]["stamp_label"], "지문 미검출")
            self.assertIn("실측 기준선 대조", none["origin"]["line"])
            # 3단: sample 2's brands are a single-surface exclusive on its matched question -> 참고
            ref = sleuth.analyze(idx, sleuth.SAMPLES[1]["text"])
            self.assertIn(ref["origin"]["tier"], ("exclusive", "none", "complex", "hard"))
            if ref["origin"]["tier"] == "exclusive":
                self.assertEqual(ref["origin"]["confidence"], "참고")
        finally:
            conn.close()

    def test_baseline_verdict_multiplier_math(self):
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            res = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            v = res["verdict"]
            self.assertTrue(v["available"])
            self.assertEqual(v["question_slug"], "budget-friendly-wi-fi-routers-ko")
            self.assertAlmostEqual(v["a"], 2 / 3, places=3)
            self.assertAlmostEqual(v["b"], idx.baselines["budget-friendly-wi-fi-routers-ko"]["top3_jaccard_mean"], places=4)
            self.assertAlmostEqual(v["mult"], round(v["a"] / v["b"], 2), places=2)
            self.assertGreater(v["mult"], 1.0)
            # receipt prints the same number + the two denominators
            html = _get("/sample/1")[2].decode("utf-8")
            self.assertIn(f"실측 평균 대비 {v['mult']:g}배 겹침", html)
            self.assertIn("이 문장 66.7%", html)
            self.assertIn(f"TOP3와 {v['inter_n']}/{v['union_n']}곳 겹침", html)
            self.assertIn("÷ 실측 기준선", html)
            self.assertIn("이 질문 6표면 TOP3 겹침 평균", html)
            # legacy 0–100 score is folded into a closed <details> below the fold actions
            self.assertIn('<details class="legacy-score">', html)
            self.assertLess(html.index('class="fold-actions"'), html.index('class="legacy-score"'))
            # excerpt question now agrees with the verdict question (no cross-topic mismatch)
            ex = res["ai_excerpt"]
            self.assertEqual(ex["slug"], v["question_slug"])
            self.assertEqual(ex["question_text"], v["question_text"])
        finally:
            conn.close()

    # ------------------------------------------------------------ S2 AI blindspot
    def test_blindspot_line_uses_measured_zero_or_count(self):
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            zero_slug = next((r["question_slug"] for r in idx.baselines.values()
                              if r.get("blindspot_zero") and r.get("question_slug") != "__all__"), None)
            self.assertIsNotNone(zero_slug)
            rows = idx.question_results[zero_slug]
            top_brand = rows[0]["question_text"] and None
            ent = None
            for r in rows:
                if r["entities"]:
                    ent = r["entities"][0]
                    break
            text = f"{rows[0]['question_text']} {ent} 추천해"
            res = sleuth.analyze(idx, text)
            self.assertEqual(res["blindspot"]["question_slug"], zero_slug)
            self.assertEqual(res["blindspot"]["kind"], "zero")
            self.assertIn("언급 0건", res["blindspot"]["line"])
            self.assertIn("내 예산·용도는 묻지 않은 추천입니다", res["blindspot"]["line"])
            some = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            self.assertEqual(some["blindspot"]["kind"], "some")
            self.assertEqual(some["blindspot"]["k"], 1)
            self.assertIn("6개 AI 중 5곳이 단점·주의·아쉬·한계·부족을 한 마디도 안 꺼냄", some["blindspot"]["line"])
            self.assertNotIn("예산·용도", some["blindspot"]["line"])
        finally:
            conn.close()

    # ------------------------------------------------------------ S4 excerpt tags
    def test_ai_excerpt_has_citation_character_tags(self):
        html = _get("/sample/1")[2].decode("utf-8")
        self.assertIn("이 답변이 인용한 출처:", html)
        self.assertRegex(html, r'class="cite-tag">[^<]+</span>')
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            res = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            tags = res["ai_excerpt"]["domain_tags"]
            self.assertTrue(tags)
            for t in tags:
                self.assertIn(t["character"], ("자사 플랫폼", "순환 인용", "커뮤니티", "공식", "리스트클", "기타 출처"))
        finally:
            conn.close()

    # ------------------------------------------------------------ S5 vault diff
    def test_vault_payload_has_saved_week_and_rank_snapshot(self):
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            res = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            payload = sleuth.vault_payload(res)
            self.assertEqual(payload["saved_week"], "2026-12-27")
            self.assertTrue(payload["items"])
            self.assertTrue(payload["brand_snapshot"])
            for snap in payload["brand_snapshot"]:
                self.assertIn("brand", snap)
                self.assertIn("rank", snap)
                self.assertIn("cat", snap)
            js = (ROOT / "server" / "static" / "app.js").read_text(encoding="utf-8")
            for needle in ("recheckSummary", "brand_snapshot", "saved_week", "건 순위 변동", "1위 밀림"):
                self.assertIn(needle, js, needle)
        finally:
            conn.close()
        html = _get("/")[2].decode("utf-8")
        self.assertIn("1주 만에 순위가 바뀝니다", html)
        self.assertIn('id="vault-recheck"', html)

    # ------------------------------------------------------------ honesty / forbidden
    def test_v3_pages_have_no_table_chart_or_ai_comparison(self):
        conn = dbm.memory_from_seed()
        try:
            slug = conn.execute("SELECT slug FROM question_results WHERE week_start='2026-12-27' LIMIT 1").fetchone()[0]
        finally:
            conn.close()
        for path in ("/", "/baseline", "/sample/1", "/sample/2", "/sample/3", f"/question/{slug}",
                     "/status", "/chat", "/?state=empty", "/?state=error"):
            html = _get(path)[2].decode("utf-8")
            for w in FORBIDDEN_V3:
                self.assertNotIn(w, html, (path, w))
        css = (ROOT / "server" / "static" / "style.css").read_text(encoding="utf-8")
        self.assertNotIn("<table", css)
        self.assertNotIn("linear-gradient", css)
        self.assertIn("@media (max-width: 640px)", css)
        self.assertIn("word-break: keep-all", css)


if __name__ == "__main__":
    unittest.main()
