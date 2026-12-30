"""복붙 감별소 v5 테스트 — 근거 원재료 집계(인용 행 3,109) · M1 성분표 · M7 카피 교체 · 검거함 기준선 · 기기 기능(share·PWA).

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import re
import shutil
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

from common import db as dbm, findings as findings_mod  # noqa: E402
from server import app as app_mod, render, sleuth  # noqa: E402

WEEK = "2026-12-27"
FORBIDDEN_V5 = ["베꼈", "광고글", "편향", "전염", "조작", "AI 비교", "저품질"]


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


def tearDownModule():
    if _ServerCase._httpd is not None:
        _ServerCase._httpd.shutdown()
        _ServerCase._httpd.server_close()
        shutil.rmtree(_ServerCase._tmp, ignore_errors=True)
        app_mod.Handler.db_file = None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(path: str):
    try:
        with urllib.request.urlopen(_ServerCase._base + path, timeout=25) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def _post(path: str, fields):
    data = urllib.parse.urlencode(fields, doseq=True).encode()
    req = urllib.request.Request(_ServerCase._base + path, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        opener.open(req, timeout=25)
        return 200, {}
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers)


def _findings() -> dict:
    conn = dbm.memory_from_seed()
    try:
        return findings_mod.load_snapshot(conn, WEEK)
    finally:
        conn.close()


def _index():
    conn = dbm.memory_from_seed()
    return conn, sleuth.Index(conn)


class V5Tests(_ServerCase):
    # ------------------------------------------------------------ S1 citation rows
    def test_s1_findings_citation_rows_denominator_and_shares(self):
        f = _findings()
        self.assertEqual(f["cit_rows_total"], 3109)
        self.assertEqual(f["cit_rows_listicle"], 1156)
        self.assertEqual(f["cit_rows_naver"], 826)
        self.assertEqual(f["cit_rows_public"], 10)
        self.assertEqual(f["cit_rows_public_zero_q"], 90)
        self.assertEqual(f["cit_rows_listicle_half_q"], 15)
        self.assertEqual(f["cit_rows_domain_count"], 980)
        self.assertAlmostEqual(f["cit_rows_listicle_share"], round(1156 / 3109, 4), places=4)
        self.assertAlmostEqual(f["cit_rows_naver_share"], round(826 / 3109, 4), places=4)
        self.assertAlmostEqual(f["cit_rows_public_share"], round(10 / 3109, 4), places=4)
        self.assertEqual(len(f["cit_rows_public_questions"]), 10)
        self.assertNotIn("running-shoes-beginners-ko", f["cit_rows_public_questions"])
        ex = f["cit_rows_examples"]
        self.assertEqual([e["slug"] for e in ex],
                         ["running-shoes-beginners-ko", "pets-cat-food-best-wet-food"])
        self.assertEqual((ex[0]["listicle"], ex[0]["n"]), (17, 35))
        self.assertEqual((ex[1]["listicle"], ex[1]["n"]), (15, 31))
        # 기존 고유 URL 기준 지표(43.8%, 402/917)는 /baseline 각주 전용으로 그대로 보존
        self.assertEqual((f["listcle_count"], f["listcle_total"]), (402, 917))
        # 저장 스냅샷이 실제 시드의 인용 행을 그대로 센 값인지 독립 재계산으로 확인
        conn = dbm.memory_from_seed()
        try:
            rows = conn.execute("SELECT citations_json FROM question_results WHERE week_start = ?",
                                (WEEK,)).fetchall()
            total = sum(len(json.loads(r[0] or "[]")) for r in rows)
            self.assertEqual(total, f["cit_rows_total"])
        finally:
            conn.close()

    def test_s1_render_and_findings_have_no_hardcoded_v5_numbers(self):
        src = (ROOT / "server" / "render.py").read_text(encoding="utf-8")
        for lit in ("3,109", "37.2", "26.6", "0.3%", "48.6", "48.4", "1,156", "826", "90/100"):
            self.assertNotIn(lit, src, lit)
        fsrc = (ROOT / "common" / "findings.py").read_text(encoding="utf-8")
        for lit in ("3109", "1156", "980", "0.3718"):
            self.assertNotIn(lit, fsrc, lit)

    # ------------------------------------------------------------ S1 index citation_mix
    def test_s1_index_citation_mix_invariants_for_100_questions(self):
        conn, idx = _index()
        try:
            mixes = idx.citation_mix
            self.assertEqual(len(mixes), 100)
            tot = {"n": 0, "listicle": 0, "naver": 0, "public": 0}
            zero_public = 0
            for slug, m in mixes.items():
                self.assertGreater(m["n"], 0, slug)
                for k in ("listicle", "naver", "public"):
                    self.assertGreaterEqual(m[k], 0, (slug, k))
                    self.assertLessEqual(m[k], m["n"], (slug, k))
                if m["public"] == 0:
                    zero_public += 1
                self.assertLessEqual(len(m["titles"]), 3, slug)
                seen = set()
                for t in m["titles"]:
                    self.assertEqual(set(t.keys()), {"title", "domain", "listicle"})
                    self.assertTrue(t["title"], slug)
                    self.assertLessEqual(len(t["title"]), 45, slug)
                    self.assertNotIn("\n", t["title"])
                    self.assertNotIn("\r", t["title"])
                    self.assertNotIn("\x00", t["title"])
                    self.assertNotIn(t["title"].lower(), ("", t["domain"].lower()), slug)
                    self.assertNotIn(t["title"], seen, slug)
                    seen.add(t["title"])
                for k in tot:
                    tot[k] += m[k]
            self.assertEqual(tot, {"n": 3109, "listicle": 1156, "naver": 826, "public": 10})
            self.assertEqual(zero_public, 90)
            rs = mixes["running-shoes-beginners-ko"]
            self.assertEqual((rs["n"], rs["listicle"], rs["public"]), (35, 17, 0))
            self.assertGreaterEqual(len(rs["titles"]), 1)
            self.assertTrue(rs["titles"][0]["listicle"])
            pets = mixes["pets-cat-food-best-wet-food"]
            self.assertEqual((pets["n"], pets["listicle"]), (31, 15))
        finally:
            conn.close()

    # ------------------------------------------------------------ S1/S2 title normalization + escaping
    def test_title_normalization_and_escaping(self):
        nt = findings_mod.normalize_title
        self.assertEqual(nt(""), "")
        self.assertEqual(nt("   "), "")
        self.assertEqual(nt("blog.naver.com", domain="blog.naver.com"), "")
        self.assertEqual(nt("https://example.com/a"), "")
        t = nt("러닝화 &amp; 신발\n추천\x00 비교")
        self.assertIn("&", t)
        self.assertNotIn("\n", t)
        self.assertNotIn("\x00", t)
        long = nt("가" * 100)
        self.assertLessEqual(len(long), 45)
        self.assertTrue(long.endswith("…"))
        self.assertNotIn("@runner_kim", nt("러닝화 추천 @runner_kim"))
        mix = findings_mod.citation_mix_for([
            {"url": "https://a/1", "domain": "blog.naver.com", "title": "<script>alert(1)</script> 러닝화 추천", "type": "other"},
            {"url": "https://a/1", "domain": "blog.naver.com", "title": "러닝화 추천 중복url", "type": "other"},
            {"url": "https://a/2", "domain": "example.com", "title": "example.com", "type": "other"},
            {"url": "https://a/3", "domain": "gov.kr", "title": "러닝화 가이드", "type": "public"},
            {"url": "https://a/4", "domain": "blog.naver.com", "title": "러닝화 비교 순위", "type": "other"},
        ], max_titles=3)
        self.assertEqual(mix["n"], 5)
        self.assertEqual(mix["listicle"], 3)        # 추천·추천·비교
        self.assertEqual(mix["naver"], 3)
        self.assertEqual(mix["public"], 1)
        self.assertEqual(len(mix["titles"]), 3)     # 중복 URL·도메인뿐 제목 제외
        self.assertNotIn("example.com", [x["title"] for x in mix["titles"]])
        self.assertTrue(all(x["listicle"] for x in mix["titles"][:2]))
        res = {"origin_mix": {"n": 5, "listicle": 3, "naver": 3, "public": 1,
                              "titles": mix["titles"], "slug": "running-shoes-beginners-ko"}}
        html = render._origin_mix_html(res, WEEK)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        # 본문 스니펫 없이 제목만 — 제목 항목은 title·domain·listicle 뿐
        self.assertIn("공공기관 1건(20%)", html)

    # ------------------------------------------------------------ S2 origin mix block
    def test_s2_origin_mix_block_top_of_fold_and_hidden_without_question(self):
        conn, idx = _index()
        try:
            res = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            self.assertIsNotNone(res["origin_mix"])
            self.assertEqual(res["origin_mix"]["slug"], "budget-friendly-wi-fi-routers-ko")
            self.assertEqual(res["origin_mix"]["n"], 31)
            html = _get("/sample/1")[2].decode("utf-8")
            self.assertIn('class="block origin-mix"', html)
            self.assertIn("이 질문에 AI들이 근거로 단 글", html)
            self.assertIn("31건", html)
            self.assertIn("16건(51.6%)", html)
            self.assertIn("네이버 계열", html)
            self.assertIn("공공기관 0건", html)
            self.assertIn("AI 응답에 참고 출처로 달린 공개 문서 제목 예시", html)
            self.assertIn("질문 기준선 →", html)
            self.assertIn("표시된 제목은 측정 시점 AI 응답의 공개 인용 메타데이터이며, "
                          "개별 게시물의 신뢰성이나 상업성을 판단하지 않습니다.", html)
            # 첫 폴드 순서: 도장 → 근거 원재료 → AI 맹점 → 다음 행동 3단 → 접힌 근거 3행 / 참고 지수
            for a, b in (('class="stamp-row', 'class="block origin-mix"'),
                         ('class="block origin-mix"', 'class="blindspot-line"'),
                         ('class="blindspot-line"', 'class="fold-actions"'),
                         ('class="fold-actions"', 'class="ledger-details"'),
                         ('class="fold-actions"', 'class="legacy-score"')):
                self.assertLess(html.index(a), html.index(b), (a, b))
            # 겹침 배수 상세(verdict-sub)는 첫 폴드 밖 접힌 details 안
            self.assertGreater(html.index('class="verdict-sub'), html.index('class="fold-actions"'))
            # 제목은 최대 3개
            block = html[html.index('class="block origin-mix"'):html.index('class="blindspot-line"')]
            self.assertLessEqual(block.count("<li>"), 3)
            # 매칭 질문 없음 → 블록 숨김
            none = sleuth.analyze(idx, "오늘 점심은 김치찌개가 맛있었어")
            self.assertIsNone(none["origin_mix"])
            r_html = render.receipt_html(none, week=WEEK, receipt_url="/r/x", uid="x")
            self.assertNotIn('class="block origin-mix"', r_html)
            # 매칭 질문이 있어도 인용 0건이면 숨김(전체 집계로 메우지 않음)
            fake = dict(res)
            fake["origin_mix"] = {**res["origin_mix"], "n": 0}
            self.assertNotIn('class="block origin-mix"',
                             render.receipt_html(fake, week=WEEK, receipt_url="/r/x", uid="x"))
        finally:
            conn.close()

    # ------------------------------------------------------------ S3 home copy
    def test_s3_home_ticker_teaser_and_hook_copy(self):
        html = _get("/")[2].decode("utf-8")
        for needle in ("추천 문장 붙여넣기 → AI가 근거로 단 글·맹점 영수증 3초", "3,109건", "37.2%", "26.6%",
                       "0.3%(10건)", "러닝화 입문 48.6%", "고양이 습식 48.4%",
                       'href="/question/running-shoes-beginners-ko"', 'href="/question/pets-cat-food-best-wet-food"',
                       "① 인용 3,109건 중 순위·추천글", "37.2% (1,156건)", "질문 15/100은 절반 이상",
                       "0.3% (10건)", "인용 0건 질문 90/100", "600개 AI 응답에 달린 근거 출처 3,109건 중 37.2%가"):
            self.assertIn(needle, html, needle)
        for bad in ("99/100", "14/100", "30/100", "성립하지 않습니다", "43.8", "6표면 1위 완전 합의"):
            self.assertNotIn(bad, html, bad)

    # ------------------------------------------------------------ S3 front metrics removed
    def test_s3_front_pages_have_no_ai_comparison_metrics_or_unique_url_share(self):
        conn, idx = _index()
        try:
            slug = "running-shoes-beginners-ko"
            self.assertTrue(idx.citation_mix.get(slug))
        finally:
            conn.close()
        tok = sleuth.encode_receipt_id(sleuth.SAMPLES[0]["text"])
        for path in ("/", f"/r/{tok}", "/sample/1", "/sample/2", "/sample/3", f"/question/{slug}", "/chat"):
            html = _get(path)[2].decode("utf-8")
            for bad in ("99/100", "14/100", "30/100", "성립하지 않습니다", "43.8", "합의 실측", "1위 제각각"):
                self.assertNotIn(bad, html, (path, bad))
        receipt = _get("/sample/1")[2].decode("utf-8")
        self.assertIn("근거 기준선", receipt)
        self.assertIn("AI 응답 인용 3,109건 중 순위·추천글 37.2%", receipt)
        self.assertIn("공공기관 0.3%(10건)", receipt)

    # ------------------------------------------------------------ S6 question 100
    def test_s6_question_100_have_material_section_and_folded_baseline(self):
        conn, idx = _index()
        try:
            slugs = sorted(idx.question_results)
            self.assertEqual(len(slugs), 100)
            titles = set()
            for slug in slugs:
                out = render.question_body(idx, slug, WEEK)
                self.assertIsNotNone(out, slug)
                body, title, desc = out
                titles.add(title)
                m = idx.citation_mix[slug]
                self.assertIn("근거 원재료", body, slug)
                self.assertIn(f"{m['n']}건", body, slug)
                self.assertIn(f"{m['listicle']}건({render.pct1(m['listicle'], m['n'])})", body, slug)
                self.assertIn("공공기관", body, slug)
                self.assertIn("q-baseline", body, slug)
                self.assertIn("이 질문의 실측 기준선", body, slug)
                self.assertNotIn('class="block origin-mix"', body, slug)   # 질문 페이지는 자체 성분표 절
            self.assertEqual(len(titles), 100)
            body, title, desc = render.question_body(idx, "running-shoes-beginners-ko", WEEK)
            self.assertIn("35건", body)
            self.assertIn("17건(48.6%)", body)
            self.assertIn("6표면 1위 6곳 분산", title)
            self.assertLess(body.index("근거 원재료"), body.index("q-baseline"))
        finally:
            conn.close()
        status, _, raw = _get("/question/running-shoes-beginners-ko")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("17건(48.6%)", html)
        self.assertIn("48.6%", html)
        sitemap = _get("/sitemap.xml")[2].decode("utf-8")
        self.assertGreaterEqual(len(set(re.findall(r"/question/([^<]+)</loc>", sitemap))), 100)

    # ------------------------------------------------------------ S6 chat
    def test_s6_chat_has_material_line_ssr_and_js(self):
        html = _get("/chat")[2].decode("utf-8")
        for needle in ("AI 추천의 원재료", "3,109건", "37.2%", "26.6%", "0.3%", "(10건)"):
            self.assertIn(needle, html, needle)
        js = _get("/static/app.js")[2].decode("utf-8")
        for needle in ("chat-material", "res.material", "dict.material",
                       "이 방의 추천을 가른 AI 근거 출처"):
            self.assertIn(needle, js, needle)
        d = json.loads((ROOT / "server" / "static" / "brand_dict.json").read_text(encoding="utf-8"))
        self.assertEqual(d["material"]["total"], 3109)
        self.assertEqual(d["material"]["listicle"], 1156)
        self.assertEqual(d["material"]["naver"], 826)
        self.assertEqual(d["material"]["public"], 10)

    # ------------------------------------------------------------ S6 baseline
    def test_s6_baseline_material_section_before_demoted_reference(self):
        status, _, raw = _get("/baseline")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        i_mat = html.index("AI 추천의 원재료")
        i_cmp = html.index("참고: AI 간 비교 지표", i_mat)
        self.assertLess(i_mat, i_cmp)
        mat = html[i_mat:i_cmp]
        for needle in ("3,109건", "37.2%", "1,156", "26.6%", "826", "0.3%", "10/3,109", "90/100",
                       "질문별 실측 예", "48.6%", "15/31", "48.4%", "고유 URL 917건", "43.8%", "402건"):
            self.assertIn(needle, mat, needle)
        cmp_part = html[i_cmp:]
        for needle in ("99/100", "14/100", "6표면 1위 완전 합의", "공통 인용 도메인", "질문 기준선 →"):
            self.assertIn(needle, cmp_part, needle)
        # 43.8(고유 URL 기준)은 /baseline 밖으로 새지 않는다
        for path in ("/", "/chat", "/status", "/sample/1"):
            self.assertNotIn("43.8", _get(path)[2].decode("utf-8"), path)

    # ------------------------------------------------------------ S4 vault personal baseline
    def test_s4_vault_payload_carries_origin_and_reply_flag(self):
        conn, idx = _index()
        try:
            res = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            p = sleuth.vault_payload({**res, "id": "tok"})
            self.assertEqual(p["origin_tier"], "hard")
            self.assertEqual(p["origin_confidence"], "확정")
            self.assertFalse(p["reply_checked"])
            self.assertTrue(sleuth.vault_payload({**res, "id": "tok2"}, reply_checked=True)["reply_checked"])
        finally:
            conn.close()
        parent = sleuth.encode_receipt_id(sleuth.SAMPLES[0]["text"])
        reply = "단점은 배터리가 짧아. 가격은 8만원대고 ipTIME BE3600plus 추천해."
        status, headers = _post("/sleuth", {"text": reply, "mode": "reply", "parent": parent})
        self.assertEqual(status, 303)
        html = _get(headers["Location"])[2].decode("utf-8")
        m = re.search(r'data-auto-vault="([^"]+)"', html)
        self.assertIsNotNone(m)
        payload = json.loads(m.group(1).replace("&quot;", '"'))
        self.assertTrue(payload["reply_checked"])
        self.assertIn(payload["origin_tier"], ("hard", "complex", "exclusive", "none"))

    def test_s4_vault_baseline_js_contract(self):
        js = _get("/static/app.js")[2].decode("utf-8")
        for needle in ("vaultBaseline", "baselineText", "BASELINE_MIN",
                       "기준선까지 ", "받은 추천을 검거할수록 내 기준선이 자랍니다",
                       "AI 지문 확정/유력 ", "가장 자주 온 브랜드: ", "답장 보강 확인 ", "vault-baseline",
                       "origin_tier", "reply_checked"):
            self.assertIn(needle, js, needle)
        home = _get("/")[2].decode("utf-8")
        self.assertIn('id="vault-baseline"', home)
        # 개인 기준선은 localStorage 에서만 계산 — 서버 HTML 에 가짜 수치 없음
        vault_html = home[home.index('id="vault-baseline"'):home.index('class="vault-copy"')]
        self.assertNotIn("내 검거함 ", vault_html)
        for path in ("/", "/status", "/baseline", "/chat"):
            self.assertNotIn("내 검거함 3건", _get(path)[2].decode("utf-8"), path)

    # ------------------------------------------------------------ S5 share + PWA manifest
    def test_s5_manifest_icons_head_and_mime(self):
        status, headers, raw = _get("/static/manifest.webmanifest")
        self.assertEqual(status, 200)
        self.assertIn("application/manifest+json", headers.get("Content-Type", ""))
        m = json.loads(raw.decode("utf-8"))
        self.assertEqual(m["name"], "복붙 감별소")
        self.assertEqual(m["short_name"], "복붙 감별소")
        self.assertEqual(m["start_url"], "/")
        self.assertEqual(m["display"], "standalone")
        self.assertEqual(m["background_color"], "#FBF8F1")
        self.assertEqual(m["theme_color"], "#161513")
        stt = m["share_target"]
        self.assertEqual(stt["action"], "/sleuth")
        self.assertEqual(stt["method"], "POST")
        self.assertEqual(stt["enctype"], "application/x-www-form-urlencoded")
        self.assertEqual(stt["params"], {"title": "title", "text": "text", "url": "url"})
        icons = {i["sizes"]: i["src"] for i in m["icons"]}
        self.assertEqual(icons.get("192x192"), "/static/icon-192.png")
        self.assertEqual(icons.get("512x512"), "/static/icon-512.png")
        for size, src in (("192x192", "/static/icon-192.png"), ("512x512", "/static/icon-512.png")):
            st2, h2, body = _get(src)
            self.assertEqual(st2, 200, src)
            self.assertIn("image/png", h2.get("Content-Type", ""))
            self.assertTrue(body.startswith(b"\x89PNG"), src)
            w = int.from_bytes(body[16:20], "big")
            h = int.from_bytes(body[20:24], "big")
            self.assertEqual((w, h), tuple(int(x) for x in size.split("x")), src)
        home = _get("/")[2].decode("utf-8")
        self.assertIn('<link rel="manifest" href="/static/manifest.webmanifest">', home)
        self.assertIn('name="theme-color"', home)

    def test_s5_share_button_css_and_navigator_share_fallback_code(self):
        html = _get("/sample/1")[2].decode("utf-8")
        self.assertIn('data-share="blind-ask-sample-1"', html)
        self.assertIn("카톡으로 보내기", html)
        self.assertIn('data-copy="blind-ask-sample-1"', html)          # 기존 복사 버튼 유지
        self.assertIn("data-share-title=", html)
        self.assertIn('class="loop-ask-btns"', html)
        js = _get("/static/app.js")[2].decode("utf-8")
        for needle in ("navigator.share", "AbortError", "data-share", "data-share-title",
                       "공유 시트를 지원하지 않아 3줄을 복사했습니다"):
            self.assertIn(needle, js, needle)
        css = _get("/static/style.css")[2].decode("utf-8")
        for needle in (".origin-mix", ".origin-mix-titles", ".ledger-details", ".q-baseline",
                       ".vault-baseline", ".loop-ask-btns", "text-overflow: ellipsis"):
            self.assertIn(needle, css, needle)
        self.assertNotIn("linear-gradient", css)
        self.assertNotIn("<table", css)

    def test_s5_sleuth_post_accepts_share_target_url_fallback(self):
        url = "https://blog.naver.com/runner/123"
        status, headers = _post("/sleuth", {"title": "", "text": "", "url": url})
        self.assertEqual(status, 303)
        loc = headers["Location"]
        self.assertTrue(loc.startswith("/r/"), loc)
        self.assertEqual(sleuth.decode_receipt_id(loc[3:]), url)
        status, headers = _post("/sleuth", {"title": "t", "text": "", "url": ""})
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/?state=empty")

    # ------------------------------------------------------------ guardrails
    def test_v5_forbidden_words_absent_on_all_pages(self):
        tok = sleuth.encode_receipt_id(sleuth.SAMPLES[0]["text"])
        reply = "단점은 배터리가 짧고 가격은 8만원대야"
        _, headers = _post("/sleuth", {"text": reply, "mode": "reply", "parent": tok})
        for path in ("/", "/baseline", "/status", "/chat", "/sample/1", "/sample/2", "/sample/3",
                     f"/r/{tok}", headers["Location"], "/question/running-shoes-beginners-ko",
                     "/?state=empty", "/?state=slow", "/?state=error"):
            html = _get(path)[2].decode("utf-8")
            for word in FORBIDDEN_V5:
                self.assertNotIn(word, html, (path, word))
        for fname in ("server/render.py", "server/app.py", "server/sleuth.py", "server/static/app.js"):
            src = (ROOT / fname).read_text(encoding="utf-8")
            for word in ("베꼈", "광고글", "편향", "전염", "조작", "저품질"):
                self.assertNotIn(word, src, (fname, word))


if __name__ == "__main__":
    unittest.main()
