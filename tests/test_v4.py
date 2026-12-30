"""복붙 감별소 v4 (S1~S7·S9) 테스트 — 행동 우선 첫 화면 · AI 맹점 채우기 2턴 루프 · 새 사실 · 상태·갤러리.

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

FORBIDDEN_V4 = ["<table", "linear-gradient", "radial-gradient", "쌍별", "/matrix", "어느 AI가 더 편향",
                "100% 확정", "적중", "복붙이다", "이어 붙였을 신호", "이어붙였을 신호",
                "동시언급 1위가 답장에 또", "no" + "index"]
WEEK = "2026-12-27"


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


class V4Tests(_ServerCase):
    # ------------------------------------------------------------ S1 first screen
    def test_home_first_screen_is_action_first(self):
        status, _, raw = _get("/")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        hook = html[html.index('<section class="hook">'):html.index("</section>", html.index('<section class="hook">'))]
        self.assertIn("친구가 카톡으로 보낸 그 추천", hook)            # h1 질문 1줄 유지
        self.assertIn('class="hook-action"', hook)                   # 행동+출력 1줄
        self.assertIn("추천 문장 붙여넣기 → AI가 근거로 단 글·맹점 영수증 3초", hook)
        self.assertNotIn("hook-kicker", hook)                        # 설명 블록은 첫 폴드에서 제거
        self.assertNotIn("hook-sub", hook)
        self.assertNotIn("6개 AI 실측 기준선 · 문장 원산지 포렌식", hook)
        self.assertNotIn("감열지 <strong>영수증</strong>으로 찍어드립니다", hook)
        # form → samples → ticker 순서, mode-tabs 는 하단으로 이동
        form_i = html.index('<form class="sleuth-form"')
        tabs_i = html.index('<nav class="sample-tabs"')
        tick_i = html.index('class="fact-ticker"')
        how_i = html.index('<section class="how"')
        self.assertLess(form_i, tabs_i)
        self.assertLess(tabs_i, tick_i)
        self.assertLess(html.index('class="mode-tabs"'), how_i)      # 모드 탭은 하단
        self.assertGreater(html.index('class="mode-tabs"'), tick_i)
        # v5: 티커 — 인용 행 기준 원재료 수치 + 예시 질문 인라인 링크 (수치는 findings 에서 계산)
        f = _findings()
        ticker = html[tick_i:tick_i + 1200]
        self.assertIn("3,109건", ticker)
        self.assertIn("37.2%", ticker)
        self.assertIn("26.6%", ticker)
        self.assertIn("0.3%(10건)", ticker)
        self.assertIn('href="/question/running-shoes-beginners-ko"', ticker)
        self.assertIn("러닝화 입문 48.6%", ticker)
        self.assertIn('href="/question/pets-cat-food-best-wet-food"', ticker)
        self.assertIn("고양이 습식 48.4%", ticker)
        self.assertIn('href="/baseline"', ticker)
        for old in ("성립하지 않습니다", "99/100", "14/100", "30/100", "43.8"):
            self.assertNotIn(old, html, old)
        self.assertEqual(f["cit_rows_total"], 3109)
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)

    def test_css_contracts_v4(self):
        status, _, raw = _get("/static/style.css")
        self.assertEqual(status, 200)
        css = raw.decode("utf-8")
        for needle in (".fact-ticker", ".next-loop", ".loop-step", ".reply-check", ".reply-verify",
                       ".gallery-list", ".empty-form", ".refresh-links", "@media (max-width: 640px)",
                       "min-height: 96px", "-webkit-line-clamp: 2", "word-break: keep-all"):
            self.assertIn(needle, css, needle)
        self.assertNotIn("<table", css)
        self.assertNotIn("linear-gradient", css)
        js = _get("/static/app.js")[2].decode("utf-8")
        for needle in ("data-auto-vault", "autoVault", "cps_sleuth_vault_skip_v1", "data-open-reply", "reply-check"):
            self.assertIn(needle, js, needle)

    # ------------------------------------------------------------ S3 findings
    def test_findings_v4_top1_all_different_and_condition_counts(self):
        f = _findings()
        hist = f["top1_vote_hist"]
        self.assertEqual(sum(hist.values()), f["n_questions"])           # 100
        self.assertEqual(hist["6"], 14)
        self.assertEqual(f["top1_all_different_count"], 14)
        self.assertAlmostEqual(f["top1_all_different_rate"], round(14 / 100, 4), places=4)
        qs = f["top1_all_different_questions"]
        self.assertEqual(len(qs), 14)
        for q in qs:
            self.assertEqual(set(q.keys()), {"slug", "question"})        # 브랜드 이름 목록 없음
            self.assertTrue(q["slug"] and q["question"])
        self.assertEqual(f["cit_zero_questions"], 99)
        self.assertEqual(f["cit_questions"], 100)
        self.assertEqual(f["blindspot_zero_questions"], 30)
        ex = f["examples"]["top1_all_different_examples"]
        self.assertEqual(ex, ["gaming-best-general", "running-shoes-beginners-ko"])
        # 질문별 조건어 카운트 — 시드의 응답 원문에서 같은 규칙으로 재계산해 일치 확인
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            slugs = {r["slug"] for r in conn.execute(
                "SELECT DISTINCT slug FROM question_results WHERE week_start = ?", (WEEK,)).fetchall()}
            for slug in list(slugs)[:20]:
                rows = idx.question_results[slug]
                texts = [r["response_text"] for r in rows]
                exp = {
                    "blind": sum(1 for t in texts if any(w in t for w in findings_mod.BLIND_TERMS)),
                    "price": sum(1 for t in texts if "가격" in t),
                    "taste": sum(1 for t in texts if "취향" in t),
                    "use": sum(1 for t in texts if "용도" in t),
                }
                cond = sleuth.question_conditions(idx, slug)
                self.assertEqual(cond["counts"], exp, slug)
                self.assertEqual(cond["n_answers"], len(rows), slug)
                for v in cond["counts"].values():
                    self.assertLessEqual(v, len(rows))
            c1 = sleuth.question_conditions(idx, "budget-friendly-wi-fi-routers-ko")
            self.assertEqual(c1["counts"], {"blind": 1, "price": 5, "taste": 0, "use": 4})
            self.assertEqual(c1["missing"], ["blind", "taste"])
        finally:
            conn.close()

    def test_render_source_has_no_hardcoded_v4_numbers(self):
        src = (ROOT / "server" / "render.py").read_text(encoding="utf-8")
        for lit in ("14/100", "99/100", "30/100", "0.14", "1/6 · 가격 5/6"):
            self.assertNotIn(lit, src, lit)

    # ------------------------------------------------------------ S2 next loop
    def test_receipt_first_fold_maxloop_and_auto_vault(self):
        text = sleuth.SAMPLES[0]["text"]
        status, headers = _post("/sleuth", {"text": text})
        self.assertEqual(status, 303)
        loc = headers["Location"]
        self.assertTrue(loc.startswith("/r/"), loc)
        token = loc[len("/r/"):]
        status, _, raw = _get(loc)
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in ('class="next-loop"', 'id="blind-ask-r"', 'data-copy="blind-ask-r"',
                       "AI 맹점 되묻기 3줄 복사", 'class="reply-check"', 'name="mode" value="reply"',
                       f'name="parent" value="{token}"', "친구 답장 붙여넣기 — 맹점 보강 확인",
                       "AI가 빠뜨린 조건 되묻기 — 3줄 질문 복사", "자동 보관됨 · 일요일 재검거",
                       "data-vault-remove=", "재검거 알림(.ics)", "다음 행동 — AI 맹점 채우기"):
            self.assertIn(needle, html, needle)
        # 3단 루프는 접힌 참고 지수보다 위(첫 폴드 블록)
        self.assertLess(html.index('class="fold-actions"'), html.index('class="legacy-score"'))
        self.assertIn("이 질문 6개 AI 중 단점 1/6 · 가격 5/6 · 취향 0/6 · 용도 4/6", html)
        self.assertIn("이거 단점은 없어? 실제로 써본 사람 후기엔 어때?", html)   # 빠뜨린 조건 맞춤 되묻기
        self.assertIn("내 취향(예: 디자인·향·크기)에도 맞을까?", html)
        # 자동 보관 payload — 실제 /r/ 만, 샘플 제외
        m = re.search(r'data-auto-vault="([^"]+)"', html)
        self.assertIsNotNone(m)
        payload = json.loads(m.group(1).replace("&quot;", '"'))
        self.assertEqual(payload["token"], token)
        self.assertEqual(payload["saved_week"], WEEK)
        self.assertTrue(payload["items"])
        self.assertTrue(payload["brand_snapshot"])
        self.assertNotIn("data-auto-vault", _get("/sample/1")[2].decode("utf-8"))
        home = _get("/")[2].decode("utf-8")
        self.assertEqual(home.count('<article class="receipt"'), 3)
        self.assertNotIn("data-auto-vault", home)
        # 첫 폴드에 GenRank.com 클릭 링크 2개 이상
        fold = html[html.index('<div class="stamp-row'):html.index('class="legacy-score"')]
        self.assertGreaterEqual(len(re.findall(r'<a [^>]*href="https://www\.genrank\.com/[^"]+"', fold)), 2)
        self.assertIn("https://www.genrank.com/ko-kr/q/budget-friendly-wi-fi-routers-ko", fold)
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)

    def test_sample1_receipt_has_no_auto_vault_but_has_next_loop(self):
        html = _get("/sample/1")[2].decode("utf-8")
        self.assertNotIn("data-auto-vault", html)
        self.assertIn("샘플 영수증은 자동 보관 제외", html)
        self.assertIn('class="next-loop"', html)
        # 기존 되묻기 복사 버튼(하단 바로 할 일)도 같은 맞춤 3줄을 쓴다
        self.assertIn('id="ask-sample-1"', html)
        self.assertIn("이거 단점은 없어? 실제로 써본 사람 후기엔 어때?", html)
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)

    # ------------------------------------------------------------ S2 reply check
    def test_reply_condition_check_fact_only(self):
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            res = sleuth.analyze(idx, sleuth.SAMPLES[0]["text"])
            cond = res["conditions"]
            self.assertTrue(cond["available"])
            self.assertEqual(cond["question"], "가성비 좋은 와이파이 공유기는?")
            rc = sleuth.reply_condition_check("단점은 배터리가 짧고 가격은 8만원이야", cond)
            self.assertEqual(rc["reply"], {"blind": True, "price": True, "taste": False, "use": False})
            self.assertEqual(rc["ai"], {"blind": 1, "price": 5, "taste": 0, "use": 4})
            self.assertEqual(rc["filled"], ["blind", "price"])
            self.assertEqual(rc["missing"], ["taste", "use"])
            empty = sleuth.reply_condition_check("그냥 괜찮던데", cond)
            self.assertEqual(empty["filled"], [])
            # 질문을 특정하지 못한 결과 → available False, 예외 없음
            none = sleuth.reply_condition_check("단점은 별로", {"available": False})
            self.assertFalse(none["available"])
            self.assertEqual(none["filled"], ["blind"])
        finally:
            conn.close()

    def test_reply_post_redirects_to_parent_linked_receipt(self):
        text = sleuth.SAMPLES[0]["text"]
        parent = sleuth.encode_receipt_id(text)
        reply = "단점은 배터리가 짧고 발열이 좀 있어. 가격은 8만원대이고 가성비는 괜찮더라."
        status, headers = _post("/sleuth", {"text": reply, "mode": "reply", "parent": parent})
        self.assertEqual(status, 303)
        loc = headers["Location"]
        self.assertTrue(loc.startswith("/r/"), loc)
        self.assertIn(f"?parent={parent}", loc)
        status, _, raw = _get(loc)
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in ("친구 답장 맹점 보강 확인", "단정하지 않습니다", f'href="/r/{parent}"', "원래 문장 영수증으로",
                       "가성비 좋은 와이파이 공유기는?", "답장 있음 · 이 질문 AI 1/6", "답장 있음 · 이 질문 AI 5/6",
                       "답장 없음 · 이 질문 AI 0/6", "답장 없음 · 이 질문 AI 4/6",
                       "답장이 채운 조건", "단점·주의 · 가격·예산 있음", "취향 · 용도 없음"):
            self.assertIn(needle, html, needle)
        self.assertIn("사실만 판독하며 복붙·이어붙임을 단정하지 않습니다.", html)
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)
        # 잘못된 parent 는 무시하고 일반 영수증으로
        status, headers = _post("/sleuth", {"text": reply, "mode": "reply", "parent": "!!bad!!"})
        self.assertEqual(status, 303)
        self.assertNotIn("parent=", headers["Location"])

    def test_reply_page_with_matched_brand_also_renders_origin_line(self):
        text = sleuth.SAMPLES[0]["text"]
        parent = sleuth.encode_receipt_id(text)
        reply = ("단점은 배터리가 짧아. 가격은 8만원대고 용도는 집에서 쓰기 좋아. "
                 "ipTIME BE3600plus 추천해. [보기](https://a.example/x?utm_source=openai)")
        status, headers = _post("/sleuth", {"text": reply, "mode": "reply", "parent": parent})
        self.assertEqual(status, 303)
        html = _get(headers["Location"])[2].decode("utf-8")
        self.assertIn("친구 답장 맹점 보강 확인", html)
        self.assertIn("답장 원산지 지문", html)
        self.assertIn("원산지 확정", html)
        self.assertIn("data-auto-vault", html)          # 브랜드가 적출된 답장 영수증은 자동 보관
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)

    # ------------------------------------------------------------ S3 baseline / question
    def test_baseline_top_rows_have_new_facts_and_no_brand_list(self):
        status, _, raw = _get("/baseline")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in ("6개 AI 인용 출처 0겹침 질문", "6개 AI 1위 제각각 질문", "99/100", "14/100",
                       "6표면 완전 합의", "요즘 재밌는 게임 추천해 줘", "러닝 입문자에게 좋은 러닝화는?",
                       "GenRank.com 질문 ↗", "질문 기준선 →"):
            self.assertIn(needle, html, needle)
        # 1위 제각각 대표 질문의 1위 브랜드 6개를 나열하지 않는다 (동시 등장 1개 이하)
        conn = dbm.memory_from_seed()
        try:
            rows = conn.execute("SELECT entities_json FROM question_results WHERE week_start = ? AND slug = ?",
                                (WEEK, "gaming-best-general")).fetchall()
            tops = []
            for r in rows:
                ents = json.loads(r["entities_json"] or "[]")
                if ents:
                    tops.append(ents[0].get("name"))
            self.assertGreaterEqual(len(tops), 5)
            hits = [t for t in set(tops) if t and t in html]
            self.assertLessEqual(len(hits), 1, hits)
        finally:
            conn.close()
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)

    def test_question_100_unique_meta_and_distinct6_lead(self):
        conn = dbm.memory_from_seed()
        try:
            idx = sleuth.Index(conn)
            slugs = sorted(idx.question_results)
            self.assertEqual(len(slugs), 100)
            titles, descs = set(), set()
            for slug in slugs:
                out = render.question_body(idx, slug, WEEK)
                self.assertIsNotNone(out, slug)
                body, title, desc = out
                titles.add(title)
                descs.add(desc)
                if slug == "running-shoes-beginners-ko":
                    self.assertEqual(title, "러닝 입문자에게 좋은 러닝화는? — 6표면 1위 6곳 분산 | 복붙 감별소")
                    self.assertIn("6개 AI가 꼽은 1위가 6개 모두 다름", body)
                    self.assertIn("조건 언급", body)
            self.assertEqual(len(titles), 100)
            self.assertEqual(len(descs), 100)
        finally:
            conn.close()
        status, _, raw = _get("/question/running-shoes-beginners-ko")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("<title>러닝 입문자에게 좋은 러닝화는? — 6표면 1위 6곳 분산 | 복붙 감별소</title>", html)
        self.assertIn(f'property="og:image" content="{_ServerCase._base}/og/question-running-shoes-beginners-ko.png"', html)
        self.assertIn(f'<link rel="canonical" href="{_ServerCase._base}/question/running-shoes-beginners-ko">', html)
        self.assertIn("6개 AI가 꼽은 1위가 6개 모두 다름", html)
        html2 = _get("/question/gaming-best-general")[2].decode("utf-8")
        self.assertIn("요즘 재밌는 게임 추천해 줘 — 6표면 1위 6곳 분산 | 복붙 감별소", html2)

    # ------------------------------------------------------------ S4 empty/failure
    def test_empty_match_has_repaste_form_and_states(self):
        status, _, raw = _get("/?state=empty")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("빈 결과 상태", html)
        self.assertIn("매칭된 브랜드가 없어요", html)
        self.assertIn("다시 붙여넣기", html)
        self.assertIn("다시 검거하기", html)
        status, _, raw = _get("/?state=error")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("오류 배너", html)
        self.assertIn("SQLite 폴백", html)
        self.assertIn("폴백", html)
        status, _, raw = _get("/?state=slow")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("지연 안내", html)
        self.assertIn("400ms", html)
        # 매칭 0건 문장 → /r/ 영수증 안에 [다시 붙여넣기] 폼
        status, headers = _post("/sleuth", {"text": "오늘 점심은 김치찌개가 맛있었어"})
        self.assertEqual(status, 303)
        loc = headers["Location"]
        status, _, raw = _get(loc)
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in ("매칭 0건", "매칭된 브랜드가 없어요", "샘플로 보기", "다시 붙여넣기",
                       'class="empty-form"', 'action="/sleuth"', "다시 검거하기"):
            self.assertIn(needle, html, needle)
        # 빈 입력 → ?state=empty
        status, headers = _post("/sleuth", {"text": "   "})
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/?state=empty")
        # 없는 영수증
        status, _, raw = _get("/r/" + urllib.parse.quote("없는토큰!!", safe=""))
        self.assertEqual(status, 404)
        self.assertIn("이 페이지를 찾을 수 없습니다", raw.decode("utf-8"))

    def test_status_has_states_gallery_and_refresh_links(self):
        status, _, raw = _get("/status")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in ('id="states"', 'id="gallery"', "상태 안내", "빈 결과 상태", "오류 배너 · SQLite 폴백",
                       "지연 안내", "다시 붙여넣기", render.WORKFLOW_URL, render.ACTIONS_URL, render.REFRESH_LOG_URL,
                       "GitHub Actions #6"):
            self.assertIn(needle, html, needle)
        shots = sorted(set(re.findall(r'/static/shots/([A-Za-z0-9_.\-]+\.png)', html)))
        self.assertGreaterEqual(len(shots), 5)
        for fn in shots:
            self.assertTrue((ROOT / "server" / "static" / "shots" / fn).is_file(), fn)
            st, hdrs, body = _get(f"/static/shots/{fn}")
            self.assertEqual(st, 200, fn)
            self.assertIn("image/png", hdrs.get("Content-Type", ""))
            self.assertTrue(body.startswith(b"\x89PNG"), fn)
        self.assertEqual(_get("/static/shots/..%2F..%2Fapp.py")[0], 404)
        for w in FORBIDDEN_V4:
            self.assertNotIn(w, html, w)

    # ------------------------------------------------------------ S6 links
    def test_receipt_and_status_expose_workflow_and_actions_links(self):
        text = sleuth.SAMPLES[0]["text"]
        token = sleuth.encode_receipt_id(text)
        html = _get(f"/r/{token}")[2].decode("utf-8")
        for needle in (render.WORKFLOW_URL, render.ACTIONS_URL, render.REFRESH_LOG_URL,
                       "매주 일 02:00 KST 자동 갱신(GitHub Actions #6)"):
            self.assertIn(needle, html, needle)
        home = _get("/")[2].decode("utf-8")
        self.assertIn(render.WORKFLOW_URL, home)
        self.assertIn(render.ACTIONS_URL, home)

    def test_v4_pages_have_no_forbidden_words(self):
        token = sleuth.encode_receipt_id(sleuth.SAMPLES[0]["text"])
        reply = "단점은 배터리가 짧고 가격은 8만원대야"
        _, headers = _post("/sleuth", {"text": reply, "mode": "reply", "parent": token})
        reply_loc = headers["Location"]
        for path in ("/", "/baseline", "/status", "/chat", "/sample/1", "/sample/2", "/sample/3",
                     f"/r/{token}", reply_loc, "/?state=empty", "/?state=slow", "/?state=error",
                     "/question/running-shoes-beginners-ko"):
            html = _get(path)[2].decode("utf-8")
            for w in FORBIDDEN_V4:
                self.assertNotIn(w, html, (path, w))


if __name__ == "__main__":
    unittest.main()
