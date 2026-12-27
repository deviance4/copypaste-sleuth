"""SSR 사이트 테스트 — seed/flips.seed.json 으로 만든 임시 DB만 사용, 네트워크 호출 없음.

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402
from server import app as app_mod  # noqa: E402
from server import sleuth  # noqa: E402

FORBIDDEN = ["AI " + "기반", "한" + "눈에", "인" + "사이트", "no" + "index",
             "Weekly Flip Radio", "라디오", "방송", "구독", "episode", "linear-gradient"]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.db = cls.tmp / "flips.db"
        dbm.seed_database(str(cls.db), ROOT / "seed" / "flips.seed.json")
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
        app_mod.Handler.db_file = None
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def post(self, path, fields):
        data = urllib.parse.urlencode(fields, doseq=True).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            opener.open(req, timeout=15)
            return 200, {}, b""
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def html(self, path, headers=None):
        status, hdrs, raw = self.get(path, headers)
        self.assertEqual(status, 200, path)
        return raw.decode("utf-8"), hdrs

    def assert_clean(self, html: str, where: str = ""):
        for word in FORBIDDEN:
            self.assertNotIn(word, html, f"{where}: forbidden word {word!r}")

    # ------------------------------------------------------------------ home
    def test_home_has_input_and_three_sample_receipts_ssr(self):
        html, _ = self.html("/")
        self.assertIn("친구가 카톡으로 보낸 그 추천", html)
        self.assertIn('action="/sleuth"', html)
        self.assertIn('name="text"', html)
        self.assertIn("검거하기", html)
        self.assertIn("1초 샘플 체험", html)
        self.assertNotIn("샘플 3종 눌러보기", html)
        # 3 sample receipts are already computed in the first HTML response
        self.assertEqual(html.count('<article class="receipt"'), 3)
        self.assertIn('id="sample-1"', html)
        self.assertIn('id="sample-2"', html)
        self.assertIn('id="sample-3"', html)
        # stamp forms: two suspect + one partial
        self.assertGreaterEqual(html.count("AI 복붙 의심"), 2)
        self.assertIn("일부 겹침", html)
        self.assertIn("형광펜", html)
        self.assertIn('<mark class="hl"', html)
        self.assertIn("순열 복붙 지수", html)
        self.assertIn("표면 지문 1줄", html)
        self.assertIn("경보 배지", html)
        self.assertIn("되묻기 질문 3줄 복사", html)
        self.assertIn("영수증 링크 복사", html)
        self.assertIn("동시 언급·대안 브랜드 열기", html)
        self.assertIn("출처: GenRank.com", html)
        self.assertIn("측정 주 2026-12-27", html)
        self.assertNotIn("<table", html)
        self.assertNotIn("<svg class=\"chart", html)
        # page-specific head
        self.assertRegex(html, r"<title>복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임\?</title>")
        self.assertRegex(html, r'<meta name="description" content="[^"]*GenRank\.com[^"]*">')
        self.assertIn(f'property="og:image" content="{self.base}/og/home.png"', html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/">', html)
        # inline GenRank links next to numbers (category / edition / brand)
        self.assertIn("https://www.genrank.com/ko-kr/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/w/2026-53/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/e/iptime-be3600plus", html)
        self.assertIn("https://www.genrank.com/ko-kr/c/products-sports-running", html)
        self.assert_clean(html, "home")

    def test_mobile_css_and_js_evidence(self):
        css, _ = self.html("/static/style.css")
        self.assertIn("@media (max-width: 640px)", css)
        self.assertIn("overflow-x: hidden", css)
        self.assertIn("min-height: 44px", css)
        self.assertIn("word-break: keep-all", css)
        self.assertNotIn("overflow-wrap: anywhere", css)
        self.assertNotIn("linear-gradient", css)
        self.assertNotIn("radial-gradient", css)
        # 탭 2개 가로 2분할 (모바일에서 세로 2층 박스 금지)
        self.assertIn("flex: 1 1 0", css)
        self.assertNotIn("flex: 1 1 100%; justify-content: center; font-size: 13.5px", css)
        js, _ = self.html("/static/app.js")
        self.assertIn("400", js)
        self.assertIn("slow-note", js)
        self.assertIn("data-copy", js)
        # 단톡방 영수증 리모델링: 판정 도장 · 접힌 파서 로그 · '~위 순서 일치' + 화살표 체인 · 단위 라벨
        for needle in ("chat-stamp", "최다 의심", "chat-debug", "로컬 파싱 상세", "위 순서 일치", "→",
                       "run-evidence", "순위표 근거 보기 (GenRank 점수)", "점</li>", "나머지 ", "모두 보기"):
            self.assertIn(needle, js, needle)
        self.assertNotIn('last + "위 그대로"', js)
        self.assertNotIn("runEvidence(q.run)", js)
        # 초록 배지 제거 → 감열지 3색 팔레트
        self.assertNotIn(".chat-tag-cite { color: var(--green)", css)
        self.assertIn(".chat-tag-cite { color: var(--ink)", css)

    def test_home_fold_diet_markup(self):
        html, _ = self.html("/")
        # 헤더 중복 태그라인 삭제 (H1과 같은 문구 반복 없음) + 검거함(0) 배지
        head, rest = html.split('<header class="site-head">', 1)[1].split("</header>", 1)
        self.assertNotIn('class="tagline"', head)
        self.assertNotIn("친구가 카톡으로 보낸 그 추천", head)
        self.assertIn('id="vault-badge"', head)
        self.assertIn("검거함 (<span class=\"vault-badge-n\" id=\"vault-badge-count\">0</span>)", head)
        # 탭 2개 짧은 라벨 + 전체 문구는 title/aria-label 에 보존
        self.assertIn('<a class="mode-tab" href="/" aria-current="page">문장 1개</a>', rest)
        self.assertIn("카톡 .txt · 로컬 0B</a>", rest)
        self.assertIn('title="카톡 대화방 .txt 통째 검거 · 로컬 0B"', rest)
        # 저장 0건 빈 검거함 점선 박스는 hidden, 안의 내용·기능은 보존
        self.assertIn('<section class="vault" id="vault" hidden', rest)
        self.assertIn('id="vault-list"', rest)
        # 입력창 라벨은 sr-only, 하단 안내는 1줄 마이크로카피
        self.assertIn('<label class="sr-only" for="text">추천 문장</label>', rest)
        self.assertNotIn('class="form-label" for="text"', rest)
        self.assertIn('id="char-count">0/600 · 서버 저장 안 함</span>', rest)
        self.assertNotIn("브랜드·모델 이름이 들어간 추천 문장일수록 정확해요", rest)
        # 첫 폴드에 샘플 1 영수증(형광펜 문장 + 빨간 도장)이 바로 이어짐
        self.assertIn('id="sample-1"', rest)
        self.assertLess(rest.index('id="sample-1"'), rest.index('id="how"'))

    def test_receipt_page_topbar_stamp_summary_and_details(self):
        text = "공유기는 아이피타임 BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아"
        status, headers, _ = self.post("/sleuth", [("text", text)])
        self.assertEqual(status, 303)
        html, _ = self.html(headers["Location"])
        # 바깥 중복 H1/page-head 제거 → 1줄 상단 바
        self.assertNotIn('class="page-head"', html)
        self.assertNotIn("<h1", html)
        self.assertIn('class="topbar"', html)
        self.assertIn("← 다시 검거", html)
        # 최상단 메타 라인 유지
        self.assertRegex(html, r'<p class="receipt-meta mono">NO\.[^<]* · 측정 주 2026-12-27 · 출처: GenRank\.com</p>')
        # 도장 + 지수 1줄 요약으로 통합 (별도 지수 블록 없음)
        self.assertIn('class="stamp-summary"', html)
        self.assertIn("순열 복붙 지수 ", html)
        self.assertNotIn('aria-label="순열 복붙 지수"', html)
        self.assertNotIn('class="block-title">순열 복붙 지수', html)
        self.assertIn('class="block-title">순위 대조 근거</h3>', html)
        # 계산 줄이 도장 지수와 산술적으로 맞음: 54 + 24 + 10 + 다른 카테고리 보정 3 = 91
        self.assertIn("44.965점", html)
        self.assertIn("다른 카테고리 보정 +3", html)
        self.assertIn("= 91", html)
        self.assertIn(">TOP10</span>과", html)
        self.assertNotIn(">TOP10</span>와", html)
        # 면책 5줄은 details 로 접힘
        self.assertIn('<details class="fineprint">', html)
        self.assertIn("판정 기준 및 유의사항", html)
        self.assertIn("복붙했다/안 했다를 단정하지 않는", html)
        self.assertIn("공식 GenRank 점수 아님", html)
        self.assertNotIn('class="stamp-cap"', html)

    # ---------------------------------------------------------------- POST
    def test_post_sleuth_redirects_to_shareable_receipt(self):
        text = "공유기는 아이피타임 BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아"
        status, headers, _ = self.post("/sleuth", [("text", text)])
        self.assertEqual(status, 303)
        loc = headers.get("Location", "")
        self.assertTrue(loc.startswith("/r/"), loc)
        token = loc[len("/r/"):]
        self.assertEqual(sleuth.decode_receipt_id(token), text)

        html, _ = self.html(loc)
        self.assertIn("검거 영수증", html)
        self.assertIn('<mark class="hl"', html)
        self.assertIn("AI 복붙 의심", html)
        self.assertIn("되묻기 질문 3줄 복사", html)
        self.assertIn("영수증 링크 복사", html)
        self.assertIn(f'data-copy-text="{self.base}/r/{token}"', html)
        self.assertIn("동시 언급·대안 브랜드 열기", html)
        self.assertIn("출처: GenRank.com", html)
        self.assertIn("측정 주 2026-12-27", html)
        self.assertIn("https://www.genrank.com/ko-kr/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/w/2026-53/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/e/iptime-be3600plus", html)
        self.assertIn("https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko", html)
        self.assertIn('/question/budget-friendly-wi-fi-routers-ko', html)
        # dynamic head for this receipt
        self.assertRegex(html, r"<title>[^<]*AI 복붙 의심 \d+%[^<]*복붙 감별소</title>")
        self.assertIn(f'property="og:image" content="{self.base}/og/receipt-{token}.png"', html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/r/{token}">', html)
        self.assertIn(f'content="{self.base}/r/{token}"', html)   # og:url
        self.assertNotIn("<table", html)
        self.assert_clean(html, "receipt")
        # OG PNG for the receipt
        png = self.get(f"/og/receipt-{token}.png")[2]
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(len(png), 8_000)

    def test_post_empty_text_goes_to_empty_state(self):
        status, headers, _ = self.post("/sleuth", [("text", "   ")])
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/?state=empty")

    def test_receipt_with_no_matched_brand_shows_empty_state_with_sample_buttons(self):
        status, headers, _ = self.post("/sleuth", [("text", "오늘 점심은 김치찌개가 맛있었어")])
        self.assertEqual(status, 303)
        loc = headers.get("Location")
        html, _ = self.html(loc)
        self.assertIn("매칭된 브랜드가 없어요", html)
        self.assertIn("샘플로 보기", html)
        self.assertIn('href="/sample/1"', html)
        self.assertIn('href="/sample/2"', html)
        self.assertIn('href="/sample/3"', html)
        self.assertIn("판별 불가", html)
        self.assert_clean(html, "empty-receipt")

    # --------------------------------------------------------------- samples
    def test_sample_pages_have_distinct_meta_and_og(self):
        titles, ogs, canons = set(), set(), set()
        for n in (1, 2, 3):
            html, _ = self.html(f"/sample/{n}")
            m = re.search(r"<title>([^<]+)</title>", html)
            self.assertIsNotNone(m)
            titles.add(m.group(1))
            og = re.search(r'property="og:image" content="([^"]+)"', html).group(1)
            ogs.add(og)
            self.assertEqual(og, f"{self.base}/og/sample-{n}.png")
            canon = re.search(r'<link rel="canonical" href="([^"]+)"', html).group(1)
            canons.add(canon)
            self.assertEqual(canon, f"{self.base}/sample/{n}")
            self.assertIn("측정 주 2026-12-27", html)
            self.assert_clean(html, f"sample{n}")
            png = self.get(f"/og/sample-{n}.png")[2]
            self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(len(titles), 3)
        self.assertEqual(len(ogs), 3)
        self.assertEqual(len(canons), 3)

    # ---------------------------------------------------------------- states
    def test_state_empty_slow_error_are_reproducible(self):
        # empty
        html, _ = self.html("/?state=empty")
        self.assertIn("빈 결과 상태", html)
        self.assertIn("매칭된 브랜드가 없어요", html)
        self.assertIn("샘플로 보기", html)
        self.assertIn(f'property="og:image" content="{self.base}/og/state-empty.png"', html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/?state=empty">', html)
        self.assertRegex(html, r"<title>\[빈 결과 상태\]")

        # slow — actually waits > 400ms and explains
        t0 = time.time()
        html, _ = self.html("/?state=slow")
        elapsed = time.time() - t0
        self.assertGreaterEqual(elapsed, 0.4)
        self.assertIn("지연 안내", html)
        self.assertIn("400ms", html)
        self.assertIn("저장본", html)
        self.assertIn(f'property="og:image" content="{self.base}/og/state-slow.png"', html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/?state=slow">', html)

        # error — SQLite fallback still renders the receipts
        html, _ = self.html("/?state=error")
        self.assertIn("오류 배너", html)
        self.assertIn("SQLite 폴백", html)
        self.assertIn("폴백 저장본", html)
        self.assertIn("공개 시드", html)
        self.assertEqual(html.count('<article class="receipt"'), 3)
        self.assertIn(f'property="og:image" content="{self.base}/og/state-error.png"', html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/?state=error">', html)
        for st in ("empty", "slow", "error"):
            png = self.get(f"/og/state-{st}.png")[2]
            self.assertTrue(png.startswith(b"\x89PNG"), st)

    def test_broken_db_falls_back_to_seed_with_error_banner(self):
        old = app_mod.Handler.db_file
        app_mod.Handler.db_file = str(self.tmp)   # a directory -> sqlite cannot open it
        try:
            html, _ = self.html("/")
            self.assertIn("오류 배너", html)
            self.assertIn("폴백", html)
            self.assertEqual(html.count('<article class="receipt"'), 3)
        finally:
            app_mod.Handler.db_file = old

    # ---------------------------------------------------- category/brand/q
    def test_category_page_has_rankings_links_and_dynamic_meta(self):
        html, _ = self.html("/category/products-electronics-networking")
        self.assertIn("공유기 및 네트워크 기기", html)
        self.assertIn("ipTIME BE3600plus", html)
        self.assertIn("44.96", html)
        self.assertIn("TP-Link Deco BE63", html)
        self.assertIn("초박빙", html)
        self.assertIn("https://www.genrank.com/ko-kr/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/w/2026-53/c/products-electronics-networking", html)
        self.assertIn("https://www.genrank.com/ko-kr/e/iptime-be3600plus", html)
        self.assertIn("출처: GenRank.com", html)
        self.assertIn("측정 주 2026-12-27", html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/category/products-electronics-networking">', html)
        self.assertIn(f'property="og:image" content="{self.base}/og/category-products-electronics-networking.png"', html)
        self.assertNotIn("<table", html)
        self.assert_clean(html, "category")
        # category with no TOP3 shows the empty state
        html2, _ = self.html("/category/activities-productivity")
        self.assertIn("TOP3 없음", html2)
        self.assertIn("샘플로 보기", html2)

    def test_brand_page_for_overview_and_plain_brand(self):
        html, _ = self.html("/brand/iptime-be3600plus")
        self.assertIn("ipTIME BE3600plus", html)
        self.assertIn("가장 닮은 말투", html)
        self.assertIn("질문별 최근 4주 언급률", html)
        self.assertIn("함께 언급된 브랜드", html)
        self.assertIn("https://www.genrank.com/ko-kr/e/iptime-be3600plus", html)
        self.assertIn("https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko", html)
        self.assertIn("https://www.genrank.com/ko-kr/e/iptime-ax3000plus", html)
        self.assertIn("출처: GenRank.com", html)
        self.assertIn(f'<link rel="canonical" href="{self.base}/brand/iptime-be3600plus">', html)
        self.assertIn(f'property="og:image" content="{self.base}/og/brand-iptime-be3600plus.png"', html)
        self.assert_clean(html, "brand")
        # a brand without overview data still renders its category records
        html2, _ = self.html("/brand/" + urllib.parse.quote("스타벅스"))
        self.assertIn("스타벅스", html2)
        self.assertIn("1위", html2)
        self.assertIn("overview", html2)

    def test_question_page(self):
        html, _ = self.html("/question/budget-friendly-wi-fi-routers-ko")
        self.assertIn("가성비 좋은 와이파이 공유기는?", html)
        self.assertIn("ipTIME BE3600plus", html)
        self.assertIn("https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko", html)
        self.assertIn("출처: GenRank.com", html)
        self.assertIn(f'property="og:image" content="{self.base}/og/question-budget-friendly-wi-fi-routers-ko.png"', html)
        self.assert_clean(html, "question")

    def test_status_page(self):
        html, _ = self.html("/status")
        self.assertIn("데이터 출처·상태", html)
        self.assertIn("/api/v2/runs", html)
        self.assertIn("/api/v2/categories", html)
        self.assertIn("/api/v2/entities/", html)
        self.assertIn("GENRANK_API_KEY", html)
        self.assertIn("?state=empty", html)
        self.assertIn("?state=slow", html)
        self.assertIn("?state=error", html)
        self.assertIn("요청할 때 GenRank.com API를 호출하지 않습니다", html)
        self.assertIn(f'property="og:image" content="{self.base}/og/status.png"', html)
        self.assert_clean(html, "status")

    # ---------------------------------------------------------- 404/old routes
    def test_404s_and_removed_radio_routes(self):
        for p in ["/nope", "/sample/9", "/sample/abc", "/r/!!bad!!", "/r/abc",
                  "/category/nothing-here", "/brand/nothing-here", "/question/nothing-here",
                  "/archive", "/episode/2026-12-27", "/audio/2026-12-27.mp3", "/feed.xml",
                  "/calendar.ics", "/subscribe", "/static/player.js"]:
            status, _, raw = self.get(p)
            self.assertEqual(status, 404, p)
        self.assertEqual(self.post("/subscribe", [("cat", "x")])[0], 405)
        status, _, raw = self.get("/r/abc")
        self.assertIn("이 페이지를 찾을 수 없습니다", raw.decode("utf-8"))
        self.assertIn('href="/sample/1"', raw.decode("utf-8"))

    def test_robots_sitemap_healthz(self):
        robots = self.get("/robots.txt")[2].decode()
        self.assertIn("Allow: /", robots)
        self.assertIn("Sitemap:", robots)
        self.assertEqual(self.get("/healthz")[2], b'{"ok":true}')
        sitemap = self.get("/sitemap.xml")[2].decode()
        self.assertIn("<urlset", sitemap)
        self.assertIn("/sample/1", sitemap)
        self.assertIn("/category/products-electronics-networking", sitemap)
        self.assertIn("/brand/iptime-be3600plus", sitemap)
        self.assertIn("/question/budget-friendly-wi-fi-routers-ko", sitemap)
        self.assertIn("/r/", sitemap)
        self.assertIn("/status", sitemap)

    def test_og_images_for_all_page_types_are_png_and_distinct(self):
        paths = ["/og/home.png", "/og/status.png", "/og/sample-1.png", "/og/sample-2.png", "/og/sample-3.png",
                 "/og/category-products-electronics-networking.png", "/og/brand-iptime-be3600plus.png",
                 "/og/question/budget-friendly-wi-fi-routers-ko.png".replace("/question/", "/question-"),
                 "/og/state-empty.png", "/og/state-slow.png", "/og/state-error.png"]
        seen = {}
        for p in paths:
            status, headers, body = self.get(p)
            self.assertEqual(status, 200, p)
            self.assertIn("image/png", headers.get("Content-Type", ""))
            self.assertTrue(body.startswith(b"\x89PNG"), p)
            self.assertGreater(len(body), 8_000, p)
            seen[p] = body
        self.assertEqual(len(set(seen.values())), len(paths))
        # dimensions 1200×630 (PNG IHDR bytes 16..24)
        ihdr = seen["/og/home.png"][16:24]
        self.assertEqual(int.from_bytes(ihdr[0:4], "big"), 1200)
        self.assertEqual(int.from_bytes(ihdr[4:8], "big"), 630)
        self.assertEqual(self.get("/og/nope.png")[0], 404)

    # -------------------------------------------------------------- hosting
    def test_public_url_env_and_forwarded_proto(self):
        keys = ("WFR_PUBLIC_URL", "RENDER_EXTERNAL_URL")
        saved = {k: os.environ.pop(k, None) for k in keys}
        try:
            os.environ["RENDER_EXTERNAL_URL"] = "https://weekly-flip-radio.onrender.com/"
            html = self.html("/")[0]
            self.assertIn('content="https://weekly-flip-radio.onrender.com/og/home.png"', html)
            os.environ["WFR_PUBLIC_URL"] = "https://sleuth.example.com"
            html = self.html("/")[0]
            self.assertIn('content="https://sleuth.example.com/og/home.png"', html)
            os.environ.pop("WFR_PUBLIC_URL")
            os.environ.pop("RENDER_EXTERNAL_URL")
            robots = self.get("/robots.txt", {"X-Forwarded-Proto": "https"})[2].decode()
            self.assertIn("Sitemap: https://127.0.0.1:", robots)
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v

    def test_legacy_domain_301_redirects_to_copypaste_sleuth(self):
        """WFR_REDIRECT_TO 가 있으면 구 도메인은 같은 경로로 301, /healthz·/status 는 200 유지."""
        saved = os.environ.get("WFR_REDIRECT_TO")
        os.environ["WFR_REDIRECT_TO"] = "https://copypaste-sleuth.onrender.com"
        opener = urllib.request.build_opener(_NoRedirect)
        target = "https://copypaste-sleuth.onrender.com"

        def raw_get(path, headers=None):
            req = urllib.request.Request(self.base + path, headers=headers or {})
            try:
                with opener.open(req, timeout=15) as r:
                    return r.status, dict(r.headers), r.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()

        try:
            for path in ("/", "/chat", "/sample/1", "/r/abc", "/og/home.png", "/?state=slow"):
                status, headers, _ = raw_get(path)
                self.assertEqual(status, 301, path)
                self.assertEqual(headers.get("Location"), target + path, path)
            self.assertEqual(raw_get("/healthz")[0], 200)
            self.assertEqual(raw_get("/status")[0], 200)
            # POST /sleuth 는 308 로 메서드를 유지한 채 새 도메인으로
            data = urllib.parse.urlencode({"text": "테스트 문장"}).encode()
            req = urllib.request.Request(self.base + "/sleuth", data=data, method="POST",
                                         headers={"Content-Type": "application/x-www-form-urlencoded"})
            try:
                opener.open(req, timeout=15)
                self.fail("POST /sleuth should redirect on the legacy domain")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 308)
                self.assertEqual(e.headers.get("Location"), target + "/sleuth")
            # 이미 새 도메인으로 들어온 요청은 리다이렉트하지 않는다
            status, _, body = raw_get("/", {"Host": "copypaste-sleuth.onrender.com"})
            self.assertEqual(status, 200)
            self.assertIn("복붙 감별소", body.decode("utf-8"))
            # WFR_REDIRECT_TO 를 빼면 평소처럼 200 (로컬·새 서비스 동작)
            os.environ.pop("WFR_REDIRECT_TO", None)
            self.assertEqual(raw_get("/")[0], 200)
        finally:
            if saved is None:
                os.environ.pop("WFR_REDIRECT_TO", None)
            else:
                os.environ["WFR_REDIRECT_TO"] = saved

    def test_bind_from_env_supports_platform_port(self):
        self.assertEqual(app_mod.bind_from_env({}), ("127.0.0.1", 8000))
        self.assertEqual(app_mod.bind_from_env({"PORT": "10000"}), ("0.0.0.0", 10000))
        self.assertEqual(app_mod.bind_from_env({"WFR_PORT": "8787", "WFR_HOST": "127.0.0.1"}),
                         ("127.0.0.1", 8787))
        self.assertEqual(app_mod.bind_from_env({"PORT": "10000", "WFR_PORT": "8787"}),
                         ("0.0.0.0", 10000))


if __name__ == "__main__":
    unittest.main()
