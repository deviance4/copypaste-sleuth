#!/usr/bin/env python3
"""복붙 감별소 — SSR web server (Python standard library only).

  python3 server/app.py [--host 127.0.0.1] [--port 8787] [--db data/flips.db]

The server reads only the SQLite seed written by the collector; it never calls
the GenRank.com API and never needs the API key.

Routes
  GET  /                    검거소 첫 화면 (입력창 + 샘플 검거 영수증 3장, SSR)
  POST /sleuth              추천 문장 검거 → 303 /r/{id}
  GET  /r/{id}              검거 영수증 (문장을 압축한 무상태 ID — 서버에 원문 저장 안 함)
  GET  /sample/{1|2|3}      샘플 검거 영수증 페이지
  GET  /category/{key}      카테고리: GenRank.com 순위 TOP3/TOP10 + 경보
  GET  /brand/{slug}        브랜드 기록
  GET  /question/{slug}     질문: 4주 언급률
  GET  /status              데이터 출처·상태 (시드 현황, API 경로, 상태 재현 링크)
  GET  /baseline            이번 주 감별 기준선 전표 (v3 실측 기준선, 표·차트 없음)
  GET  /chat                카톡 단톡방 .txt 통째 로컬 검거 (브라우저에서만 파싱 · 서버 전송 0B)
  GET  /watch/{id}.ics      매주 일요일 09:00 KST 재검거 알림 일정 (RFC 5545, VALARM)
  GET  /og/…png             Open Graph 카드 (1200×630 PNG, 페이지별로 다름)
  GET  /?state=empty|slow|error   빈 결과 · 지연(>400ms) · 오류 폴백 상태 재현
  GET  /robots.txt, /sitemap.xml, /healthz
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common import db as dbm  # noqa: E402
from common.weekcode import genrank_category_url, genrank_entity_url, genrank_home, week_code  # noqa: E402
from server import ics as ics_mod, og, render, sleuth  # noqa: E402

STATIC_DIR = PROJECT_ROOT / "server" / "static"
MIME = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8", ".ics": "text/calendar; charset=utf-8",
        ".webmanifest": "application/manifest+json; charset=utf-8",
        ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8"}
STATES = ("empty", "slow", "error")
SLOW_DELAY_SEC = 0.45   # >400ms 지연 안내를 실제로 재현하기 위한 지연
_INDEX_CACHE: dict[str, "sleuth.Index"] = {}   # 시드는 정적이라 프로세스 안에서 색인을 한 번만 만든다


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CopyPasteSleuth/1.0"
    db_file: str | None = None

    # ------------------------------------------------------------ utilities
    def _conn(self):
        return dbm.connect(self.db_file)

    # 구 도메인 인스턴스에서 200을 유지하는 경로(헬스체크·상태 페이지)
    LEGACY_PASS_PATHS = ("/healthz", "/status")

    def _legacy_redirect_target(self, path: str) -> str | None:
        """WFR_REDIRECT_TO 가 설정된 구 도메인 인스턴스에서 같은 경로로 301 보낼 주소.

        예) weekly-flip-radio.onrender.com → https://copypaste-sleuth.onrender.com
        `/healthz`·`/status` 는 200 OK 로 남겨 Render 헬스체크와 상태 확인을 통과시킨다.
        대상 호스트로 들어온 요청은 되돌리지 않는다(리다이렉트 루프 방지).
        """
        target = os.environ.get("WFR_REDIRECT_TO", "").strip().rstrip("/")
        if not target:
            return None
        parts = urllib.parse.urlsplit(target)
        if not parts.scheme or not parts.netloc:
            return None
        host = (self.headers.get("Host") or "").split(":")[0].strip().lower()
        if host and host == (parts.hostname or "").lower():
            return None
        if path in self.LEGACY_PASS_PATHS:
            return None
        raw = self.path if self.path.startswith("/") else "/" + self.path
        return target + raw

    def _site_url(self) -> str:
        for key in ("WFR_PUBLIC_URL", "RENDER_EXTERNAL_URL"):
            env = os.environ.get(key, "").strip()
            if env:
                return env.rstrip("/")
        host = self.headers.get("Host") or f"127.0.0.1:{self.server.server_address[1]}"
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip() or "http"
        return f"{proto}://{host}"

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

    def _html(self, status: int, html: str, *, head_only: bool = False, cache: str = "no-cache") -> None:
        self._send(status, html.encode("utf-8"), "text/html; charset=utf-8", cache=cache, head_only=head_only)

    def _redirect(self, location: str, status: int = 303) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _not_found(self, message: str, *, week: str = render.WEEK, head_only: bool = False) -> None:
        html = render.error_page(self._site_url(), 404, "이 페이지를 찾을 수 없습니다", message, week=week)
        self._html(404, html, head_only=head_only)

    def _state_meta(self, state: str) -> tuple[str, str, str]:
        return render.STATE_META.get(state, ("", "", ""))

    # ---------------------------------------------------------- GET/HEAD
    def do_GET(self) -> None:  # noqa: N802
        self._handle(head_only=False)

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle(head_only=True)

    def _handle(self, head_only: bool) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        qs = urllib.parse.parse_qs(parsed.query)
        state = (qs.get("state", [""])[0] or "").strip().lower()
        if state not in STATES:
            state = ""
        conn = None
        try:
            # ---- 구 도메인 인스턴스면 DB를 열기 전에 같은 경로로 301 영구 이동
            redir = self._legacy_redirect_target(path)
            if redir is not None:
                return self._redirect(redir, 301)
            if path.startswith("/static/"):
                return self._serve_static(path, head_only)
            # ---- DB 열기 (+ ?state=error 나 실제 DB 오류면 공개 시드 폴백)
            fallback = state == "error"
            if not fallback:
                try:
                    conn = self._conn()
                    dbm.init_db(conn)
                    conn.execute("SELECT COUNT(*) FROM categories").fetchone()
                except Exception:
                    traceback.print_exc()
                    fallback = True
                    try:
                        if conn is not None:
                            conn.close()
                    except Exception:
                        pass
                    conn = None
            if fallback:
                conn = dbm.memory_from_seed()
            eff_state = "error" if fallback else state
            if state == "slow":
                time.sleep(SLOW_DELAY_SEC)
            if eff_state == "error" and state != "error":
                # 실제 장애로 폴백한 경우도 오류 배너를 띄운다
                state = "error"
                eff_state = "error"
            cache_key = "seed-memory" if fallback else f"db:{self.db_file}"
            index = _INDEX_CACHE.get(cache_key)
            if index is None:
                index = sleuth.Index(conn)
                _INDEX_CACHE[cache_key] = index
            render.WEEK = index.week
            site = self._site_url()

            if path.startswith("/og/"):
                return self._serve_og(index, path, head_only)
            if path == "/healthz":
                return self._send(200, b'{"ok":true}', "application/json; charset=utf-8", cache="no-store",
                                  head_only=head_only)
            if path == "/robots.txt":
                body = f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n"
                return self._send(200, body.encode("utf-8"), "text/plain; charset=utf-8",
                                  cache="public, max-age=3600", head_only=head_only)
            if path == "/sitemap.xml":
                return self._sitemap(index, site, head_only)
            if path in ("/", ""):
                return self._home(index, site, state, head_only)
            if path.startswith("/sample/"):
                return self._sample(index, site, path[len("/sample/"):].strip("/"), state, head_only)
            if path.startswith("/r/"):
                return self._receipt(index, site, path[len("/r/"):].strip("/"), state, head_only)
            if path.startswith("/category/"):
                return self._category(index, site, path[len("/category/"):].strip("/"), state, head_only)
            if path.startswith("/brand/"):
                return self._brand(index, site, path[len("/brand/"):].strip("/"), state, head_only)
            if path.startswith("/question/"):
                return self._question(index, site, path[len("/question/"):].strip("/"), state, head_only)
            if path == "/status":
                return self._status(index, conn, site, state, head_only)
            if path in ("/baseline", "/baseline/"):
                return self._baseline(index, site, state, head_only)
            if path in ("/chat", "/chat/"):
                return self._chat(index, site, state, head_only)
            if path.startswith("/watch/") and path.endswith(".ics"):
                return self._watch_ics(index, site, path[len("/watch/"):-len(".ics")], head_only)
            return self._not_found("주소가 바뀌었거나 없는 영수증입니다. 첫 화면에서 문장을 붙여넣거나 샘플로 열어보세요.",
                                   week=index.week, head_only=head_only)
        except Exception:
            traceback.print_exc()
            try:
                body = render.error_page(self._site_url(), 500, "화면을 그리는 중 문제가 생겼습니다",
                                         "잠시 뒤 다시 열어 주세요. 데이터 출처·상태 페이지에서 저장본 현황을 확인할 수 있습니다.",
                                         week=render.WEEK)
                self._html(500, body, head_only=head_only)
            except Exception:
                pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    # ----------------------------------------------------------- pages
    def _state_meta_override(self, state: str, title: str, desc: str, og_path: str, path: str):
        if state in render.STATE_META:
            st_title, st_desc, og_name = render.STATE_META[state]
            short = st_title.split(" — ")[0]
            return (f"[{short}] {title}", desc, f"/og/{og_name}.png", f"{path}?state={state}")
        return title, desc, og_path, path

    def _home(self, index, site: str, state: str, head_only: bool) -> None:
        week = index.week
        samples = [(s, sleuth.analyze(index, s["text"])) for s in sleuth.SAMPLES]
        body = render.home_body(index, samples, week, state=state, site_url=site)
        title = "복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?"
        f = index.findings or {}
        desc = (f"친구가 카톡으로 보낸 그 추천, 어느 AI가 쓴 문장일까? 600개 AI 응답에 달린 근거 출처 "
                f"{int(f.get('cit_rows_total') or 0):,}건 중 {render.pct_round(f.get('cit_rows_listicle_share'))}가 '계급도·TOP·추천' 순위글, "
                f"네이버 계열 {render.pct_round(f.get('cit_rows_naver_share'))}, 공공기관은 {render.pct_round(f.get('cit_rows_public_share'))}({f.get('cit_rows_public')}건)뿐입니다. "
                f"추천 문장의 원재료(AI들이 근거로 단 글)를 역추적해 영수증으로 찍어드립니다. 출처: GenRank.com · 측정 주 {week}.")
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, "/og/home.png", "/")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, active="home", week=week, state=state)
        self._html(200, html, head_only=head_only, cache="public, max-age=60")

    def _sample(self, index, site: str, n_raw: str, state: str, head_only: bool) -> None:
        if not n_raw.isdigit() or int(n_raw) not in sleuth.SAMPLE_BY_N:
            return self._not_found("샘플은 1·2·3번만 있습니다.", week=index.week, head_only=head_only)
        n = int(n_raw)
        sample = sleuth.SAMPLE_BY_N[n]
        res = sleuth.analyze(index, sample["text"])
        week = index.week
        body = render.sample_page_body(sample, res, week, site_url=site)
        title = f"샘플 {n} · {sample['title']} — 복붙 감별소"
        o = res.get("origin") or {}
        desc = (f"“{sample['text'][:70]}…” 샘플 원산지 감정 전표 — {o.get('stamp_label') or ''} "
                f"{o.get('stamp_surface') or ''} · {res['stamp']['label']} {res['stamp']['score']}% (참고). "
                f"출처: GenRank.com · 측정 주 {week}.")
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, f"/og/sample-{n}.png", f"/sample/{n}")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, active="sample", week=week, state=state, og_type="article")
        self._html(200, html, head_only=head_only, cache="public, max-age=60")

    def _receipt(self, index, site: str, token: str, state: str, head_only: bool) -> None:
        text = sleuth.decode_receipt_id(token)
        if text is None:
            return self._not_found("영수증 주소가 올바르지 않거나 문장이 너무 깁니다. 문장을 다시 붙여넣어 검거해 보세요.",
                                   week=index.week, head_only=head_only)
        res = sleuth.analyze(index, text)
        week = index.week
        # v4 (S2): 친구 답장 맹점 보강 확인 — ?parent={원문 토큰}으로 원문 질문의 실측 조건 카운트와 나란히 판독
        parent = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("parent", [""])[0] or "").strip()
        parent_res = None
        parent_token = None
        if parent and parent != token:
            ptext = sleuth.decode_receipt_id(parent)
            if ptext is not None:
                parent_res = sleuth.analyze(index, ptext)
                parent_token = parent
        body = render.receipt_page_body(res, week, state=state, site_url=site,
                                        parent_res=parent_res, parent_token=parent_token)
        if res["matched_count"] > 0:
            key_brand = res["brands"][0]["name"]
            title = f"{res['stamp']['label']} {res['stamp']['score']}% · {key_brand} 추천 문장 검거 영수증 — 복붙 감별소"
        else:
            title = "매칭 0건 · 추천 문장 검거 영수증 — 복붙 감별소"
        if parent_res is not None:
            title = "친구 답장 맹점 보강 확인 · " + title
        o = res.get("origin") or {}
        v = res.get("verdict") or {}
        mult_txt = (f" · 실측 기준선 대비 {v['mult']:g}배 겹침" if v.get("mult") is not None else "")
        desc = (f"“{text[:64]}…” 원산지 감정 전표 — {o.get('stamp_label') or ''} {o.get('stamp_surface') or ''}"
                f"{mult_txt} · 참고 순열 복붙 지수 {res['echo']}/100, {res['stamp']['label']}. "
                f"되묻기 질문 3줄·동시 언급 대안 포함. 출처: GenRank.com · 측정 주 {week}.")
        cpath = f"/r/{token}" + (f"?parent={parent_token}" if parent_token else "")
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, f"/og/receipt-{token}.png", cpath)
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, active="home", week=week, state=state, og_type="article")
        self._html(200, html, head_only=head_only, cache="public, max-age=300")

    def _category(self, index, site: str, key: str, state: str, head_only: bool) -> None:
        cat = index.categories.get(key)
        if not cat:
            return self._not_found("저장된 순위가 없는 카테고리입니다. 첫 화면이나 영수증에서 브랜드를 열어보세요.",
                                   week=index.week, head_only=head_only)
        multi = []
        for r in cat["top3"]:
            b = index.brands.get(r["name"])
            if b and len(b["records"]) >= 2:
                multi.append({"brand": r["name"], "n": len(b["records"]),
                              "cats": [x["category_name"] for x in b["records"][:4]]})
        body = render.category_body(cat, index.flips.get(key), index.week, multi, site)
        top = cat["ranked"][0] if cat["ranked"] else None
        if top:
            title = f"{cat['name']} AI 추천 1위 {top['name']} ({render.num(top['score'])}) — 측정 주 {index.week} | 복붙 감별소"
            desc = (f"측정 주 {index.week} GenRank.com {cat['name']} AI 추천 순위 TOP{len(cat['ranked'])}. "
                    f"1위 {top['name']} {render.num(top['score'])}점"
                    + (f", 2위와 {cat['gap']:.2f}점 차." if cat.get("gap") is not None else ".")
                    + " 출처: GenRank.com.")
        else:
            title = f"{cat['name']} — TOP3 없음 | 복붙 감별소"
            desc = f"GenRank.com {cat['name']} 카테고리 — 저장된 TOP3 순위가 아직 없습니다."
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, f"/og/category-{key}.png", f"/category/{key}")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, week=index.week, state=state)
        self._html(200, html, head_only=head_only)

    def _brand(self, index, site: str, slug: str, state: str, head_only: bool) -> None:
        name = None
        for bname, b in index.brands.items():
            if b["slug"] == slug or bname == slug:
                name = bname
                break
        if name is None:
            for oname, ov in index.overviews.items():
                if ov["slug"] == slug or oname == slug:
                    name = oname
                    break
        if name is None:
            return self._not_found("이 브랜드의 기록이 없습니다. 영수증에서 형광펜 브랜드를 눌러 열어보세요.",
                                   week=index.week, head_only=head_only)
        body = render.brand_body(index, name, index.week, site)
        ov = index.overviews.get(name)
        bs = index.brands.get(name)
        real_slug = (bs["slug"] if bs and bs["slug"] else (ov["slug"] if ov else slug))
        title = f"{name} — GenRank.com AI 추천 순위·질문별 언급률 (측정 주 {index.week}) | 복붙 감별소"
        desc = f"{name}의 GenRank.com AI 추천 카테고리 순위, 질문별 최근 4주 언급률, 함께 언급된 브랜드. 출처: GenRank.com."
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, f"/og/brand-{real_slug}.png",
                                                               f"/brand/{real_slug}")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, week=index.week, state=state)
        self._html(200, html, head_only=head_only)

    def _question(self, index, site: str, slug: str, state: str, head_only: bool) -> None:
        out = render.question_body(index, slug, index.week)
        if out is None:
            return self._not_found("이 질문의 기록이 없습니다. 영수증의 표면 지문·경보 배지에서 질문을 열어보세요.",
                                   week=index.week, head_only=head_only)
        body, title, desc = out
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, f"/og/question-{slug}.png",
                                                               f"/question/{slug}")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, week=index.week, state=state)
        self._html(200, html, head_only=head_only)

    def _baseline(self, index, site: str, state: str, head_only: bool) -> None:
        week = index.week
        body = render.baseline_body(index, week)
        title = "이번 주 감별 기준선 전표 — 복붙 감별소"
        f = index.findings or {}
        desc = (f"GenRank.com 공개 API v2 실측 기준선 전표(측정 주 {week}) — 600개 AI 응답에 달린 인용 "
                f"{int(f.get('cit_rows_total') or 0):,}건 중 순위·추천글 {render.pct_round(f.get('cit_rows_listicle_share'))} · "
                f"네이버 계열 {render.pct_round(f.get('cit_rows_naver_share'))} · 공공기관 {render.pct_round(f.get('cit_rows_public_share'))}"
                f"({f.get('cit_rows_public')}건, 인용 0건 질문 {f.get('cit_rows_public_zero_q')}/{f.get('n_questions')}). "
                "표면·맹점 실측과 참고: AI 간 비교 지표는 전표 행으로만.")
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, "/og/baseline.png", "/baseline")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, active="", week=week, state=state)
        self._html(200, html, head_only=head_only, cache="public, max-age=60")

    def _status(self, index, conn, site: str, state: str, head_only: bool) -> None:
        body = render.status_body(index, conn, index.week, state=state)
        title = "데이터 출처·상태 — 복붙 감별소"
        desc = (f"복붙 감별소가 읽는 GenRank.com 공개 API v2 데이터(측정 주 {index.week})와 저장 범위, "
                "빈 결과·지연·오류 상태 재현 경로.")
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, "/og/status.png", "/status")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, active="status", week=index.week, state=state)
        self._html(200, html, head_only=head_only)

    def _chat(self, index, site: str, state: str, head_only: bool) -> None:
        """S3: 카톡 단톡방 .txt 통째 로컬 검거 페이지 (파일은 브라우저에서만 읽는다 — 서버 전송 0B)."""
        week = index.week
        body = render.chat_page_body(week, site, findings=index.findings)
        title = "카톡 단톡방 통째 검거 — 브라우저에서만 처리 · 복붙 감별소"
        desc = ("카톡 대화방 내보내기(.txt)를 브라우저 안에서만 읽어 화자별 순위 그대로 나열·질문→답장 2분 내 장문·"
                f"링크 패턴·최다 언급 브랜드를 GenRank.com AI 추천 순위와 대조한 검거 영수증으로 찍습니다. 서버 전송 0B. 출처: GenRank.com · 측정 주 {week}.")
        title, desc, og_path, cpath = self._state_meta_override(state, title, desc, "/og/chat.png", "/chat")
        html = render.page_shell(title=title, description=desc, og_path=og_path, path=cpath, site_url=site,
                                 body=body, active="chat", week=week, state=state)
        self._html(200, html, head_only=head_only, cache="public, max-age=60")

    def _watch_ics(self, index, site: str, token: str, head_only: bool) -> None:
        """GET /watch/{id}.ics — 매주 일요일 09:00 KST 반복 일정 + VALARM (RFC 5545)."""
        token = token.strip("/")
        text = sleuth.decode_receipt_id(token)
        if text is None:
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store",
                              head_only=head_only)
        body = ics_mod.build_watch_ics(token, site, index.week)
        self._send(200, body.encode("utf-8"), "text/calendar; charset=utf-8",
                   cache="public, max-age=300", head_only=head_only,
                   extra_headers={"Content-Disposition": 'inline; filename="copypaste-sleuth-weekly.ics"'})

    # ---------------------------------------------------------- POST /sleuth
    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        redir = self._legacy_redirect_target(path)
        if redir is not None:
            # 308 Permanent Redirect: POST 본문·메서드를 유지한 채 새 도메인으로
            return self._redirect(redir, 308)
        if path not in ("/sleuth", "/sleuth/"):
            return self._send(405, b"method not allowed", "text/plain; charset=utf-8", cache="no-store")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            length = max(0, min(length, 64 * 1024))
            raw = self.rfile.read(length).decode("utf-8", "replace")
            form = urllib.parse.parse_qs(raw, keep_blank_values=True)
            text = (form.get("text", [""])[0] or "").replace("\r\n", "\n").replace("\r", "\n").strip()
            # PWA share_target: 공유 시트가 text 없이 url만 보내는 경우 url을 문장으로 받는다
            if not text:
                text = (form.get("url", [""])[0] or "").strip()
                if text and not (text.startswith("http://") or text.startswith("https://")):
                    text = (form.get("title", [""])[0] or "").strip() + " " + text
                text = text.strip()
            text = text[:sleuth.MAX_TEXT_LEN]
            mode = (form.get("mode", [""])[0] or "").strip()
            parent = (form.get("parent", [""])[0] or "").strip()
            if not text:
                return self._redirect("/?state=empty", 303)
            token = sleuth.encode_receipt_id(text)
            # v4 (S2): 친구 답장은 원문 영수증과 짝지어 303 → /r/{reply}?parent={original}
            if mode == "reply" and parent and sleuth.decode_receipt_id(parent) is not None:
                loc = f"/r/{token}?parent={urllib.parse.quote(parent, safe='')}"
                return self._redirect(loc, 303)
            return self._redirect(f"/r/{token}", 303)
        except Exception:
            traceback.print_exc()
            self._send(400, b"bad request", "text/plain; charset=utf-8", cache="no-store")

    # -------------------------------------------------------------- static
    def _serve_static(self, path: str, head_only: bool) -> None:
        rel = urllib.parse.unquote(path[len("/static/"):]).lstrip("/")
        parts = [x for x in rel.split("/") if x]
        if not parts or ".." in parts or "\\" in rel:
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        base = STATIC_DIR.resolve()
        f = (base / rel).resolve()
        if base not in f.parents or not f.is_file():
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        ctype = MIME.get(f.suffix, "application/octet-stream")
        self._send(200, f.read_bytes(), ctype, cache="public, max-age=300", head_only=head_only)

    # ------------------------------------------------------------------ OG
    def _serve_og(self, index, path: str, head_only: bool) -> None:
        name = path[len("/og/"):]
        if not name.endswith(".png") or "/" in name:
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        stem = name[:-4]
        week = index.week
        footer = f"출처: GenRank.com · 측정 주 {week}"
        try:
            if stem == "home":
                card = og.render_card(f"측정 주 {week} · 문장 포렌식 영수증",
                                      "친구가 카톡으로 보낸 그 추천, AI 복붙임?",
                                      "추천 문장을 붙여넣으면 형광펜·검거 도장·되묻기 질문 3줄 영수증",
                                      None, None, "red", footer)
            elif stem == "chat":
                card = og.render_card(f"측정 주 {week} · 로컬 처리 · 서버 전송 0B",
                                      "카톡 단톡방 통째 검거",
                                      "대화방 .txt를 브라우저에서만 읽어 순위 그대로 나열·질문→답장 2분 내 장문·링크 패턴을 영수증으로",
                                      None, None, "green", footer)
            elif stem == "status":
                nq = (index.findings or {}).get("n_questions")
                nr = (index.findings or {}).get("n_responses")
                n_ranked = sum(1 for c in index.categories.values() if c["ranked"])
                card = og.render_card(f"측정 주 {week} · 데이터 출처", "복붙 감별소 데이터 출처·상태",
                                      f"GenRank.com 공개 API v2 · {n_ranked}개 카테고리 TOP3 · 추적 10곳 TOP10 · 실측 {nq}질문 {nr}응답",
                                      None, None, "green", footer)
            elif stem == "baseline":
                f = index.findings or {}
                card = og.render_card(f"측정 주 {week} · 감별 기준선 전표",
                                      f"6표면 1위 합의 {render.pct_round(f.get('top1_unanimous_rate'))} · "
                                      f"공통 인용 도메인 0개 {f.get('cit_zero_questions')}/{f.get('cit_questions')}",
                                      f"한 표면에만 오른 TOP3 브랜드 {render.pct_round(f.get('top3_single_surface_share'))} · "
                                      f"TOP10 순위 변동 {render.pct_round(f.get('weekly_movement_rate'))}",
                                      None, None, "red", footer)
            elif stem.startswith("state-"):
                st = stem[len("state-"):]
                if st not in STATES:
                    raise KeyError(stem)
                st_title, _, _ = render.STATE_META[st]
                label = {"empty": "매칭 0건", "slow": "지연 400ms+", "error": "오류 폴백"}[st]
                card = og.render_card(f"상태 재현 · ?state={st}", st_title, st_title and "" or "저장된 공개 시드로 표시",
                                      label, None, {"empty": "gray", "slow": "amber", "error": "red"}[st], footer)
            elif stem.startswith("sample-"):
                n = int(stem[len("sample-"):])
                s = sleuth.SAMPLE_BY_N[n]
                r = sleuth.analyze(index, s["text"])
                o = r.get("origin") or {}
                card = og.render_card(f"샘플 {n} · {s['label']} · 원산지 감정 전표", s["text"],
                                      _verdict_sub(r),
                                      o.get("stamp_label") or r["stamp"]["label"], None,
                                      _origin_color(o), footer)
            elif stem.startswith("receipt-"):
                token = stem[len("receipt-"):]
                text = sleuth.decode_receipt_id(token)
                if text is None:
                    raise KeyError(stem)
                r = sleuth.analyze(index, text)
                o = r.get("origin") or {}
                kicker = f"원산지 감정 전표 · 측정 주 {week} · 참고 순열 복붙 지수 {r['echo']}/100"
                card = og.render_card(kicker, text, _verdict_sub(r),
                                      o.get("stamp_label") or r["stamp"]["label"], None,
                                      _origin_color(o), footer)
            elif stem.startswith("category-"):
                key = stem[len("category-"):]
                cat = index.categories.get(key)
                if not cat or not cat["ranked"]:
                    raise KeyError(stem)
                top = cat["ranked"][0]
                sub = " · ".join(f"{r['rank']}위 {r['name']} {render.num(r['score'])}" for r in cat["ranked"][:3])
                card = og.render_card(f"측정 주 {week} · 카테고리 · TOP{len(cat['ranked'])}", cat["name"], sub,
                                      None, None, "red", footer)
            elif stem.startswith("brand-"):
                slug = stem[len("brand-"):]
                bname = None
                for n_, b in index.brands.items():
                    if b["slug"] == slug or n_ == slug:
                        bname = n_
                        break
                if bname is None:
                    for n_, ov in index.overviews.items():
                        if ov["slug"] == slug or n_ == slug:
                            bname = n_
                            break
                if bname is None:
                    raise KeyError(slug)
                recs = index.brands[bname]["records"] if bname in index.brands else []
                sub = " · ".join(f"{r['category_name']} {r['rank']}위" for r in recs[:3])
                ov = index.overviews.get(bname)
                if ov and ov["top_question"]:
                    sub = (sub + " · " if sub else "") + f"‘{ov['top_question']['text']}’ 4주 언급률 " + \
                          render.pct_txt(ov["top_question"].get("inclusion_rate_4w"))
                card = og.render_card(f"측정 주 {week} · 브랜드", bname, sub, None, None, "red", footer)
            elif stem.startswith("question-"):
                slug = stem[len("question-"):]
                items = []
                qt = None
                for oname, ov in index.overviews.items():
                    for q in ov["questions"]:
                        if q["slug"] == slug:
                            qt = q["text"]
                            items.append(f"{oname} {render.pct_txt(q.get('inclusion_rate_4w'))}")
                b = index.baselines.get(slug) or {}
                if qt is None:
                    rows = index.question_results.get(slug) or []
                    if rows:
                        qt = rows[0].get("question_text")
                    elif b.get("question_text"):
                        qt = b["question_text"]
                if qt is None:
                    raise KeyError(slug)
                sub = " · ".join(items[:3]) if items else (
                    f"6표면 1위 합의 {render.pct_round(b.get('top3_jaccard_mean'))} Jaccard · "
                    f"공통 인용 도메인 {b.get('cit_intersection') or 0}개 · 맹점 {b.get('blindspot_surfaces')}/6") if b else ""
                card = og.render_card(f"측정 주 {week} · 질문 실측 기준선", f"“{qt}”", sub,
                                      None, None, "red", footer)
            else:
                raise KeyError(stem)
        except (KeyError, ValueError):
            return self._send(404, b"not found", "text/plain; charset=utf-8", cache="no-store")
        self._send(200, card, "image/png", cache="public, max-age=300", head_only=head_only)

    # -------------------------------------------------------------- sitemap
    def _sitemap(self, index, site: str, head_only: bool) -> None:
        base = site.rstrip("/")
        urls = [f"{base}/", f"{base}/chat", f"{base}/status", f"{base}/baseline"]
        for s in sleuth.SAMPLES:
            urls.append(f"{base}/sample/{s['n']}")
            urls.append(f"{base}/r/{sleuth.encode_receipt_id(s['text'])}")
        seen = set()
        for key, cat in index.categories.items():
            if cat["ranked"] and key not in seen:
                seen.add(key)
                urls.append(f"{base}/category/{key}")
        for oname, ov in index.overviews.items():
            if ov["slug"]:
                urls.append(f"{base}/brand/{ov['slug']}")
            for q in ov["questions"]:
                if q.get("slug") and q["slug"] not in seen:
                    seen.add(q["slug"])
                    urls.append(f"{base}/question/{q['slug']}")
        for slug in index.question_results:
            if slug not in seen:
                seen.add(slug)
                urls.append(f"{base}/question/{slug}")
        self._send(200, render.sitemap(urls).encode("utf-8"), "application/xml; charset=utf-8",
                   cache="public, max-age=300", head_only=head_only)

    def log_message(self, fmt, *args):  # concise access log
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def _verdict_sub(r: dict) -> str:
    v = r.get("verdict") or {}
    if v.get("available") and v.get("mult") is not None:
        return f"실측 평균 대비 {v['mult']:g}배 겹침 · 이 문장 {render.pct_round(v.get('a'))} / 기준선 {render.pct_round(v.get('b'))}"
    if v.get("available"):
        return f"이 문장 {render.pct_round(v.get('a'))} · 실측 기준선 대비 겹침"
    return "매칭 브랜드 없음"


def _origin_color(origin: dict) -> str:
    tier = (origin or {}).get("tier")
    return {"hard": "red", "complex": "amber", "exclusive": "green"}.get(tier, "gray")


def bind_from_env(environ=None) -> tuple[str, int]:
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
    ap = argparse.ArgumentParser(description="복붙 감별소 SSR server")
    ap.add_argument("--host", default=default_host)
    ap.add_argument("--port", type=int, default=default_port)
    ap.add_argument("--db", default=None, help="SQLite path (default: $WFR_DB or data/flips.db)")
    args = ap.parse_args(argv)
    Handler.db_file = dbm.db_path(args.db)
    if dbm.seed_database(Handler.db_file):
        print(f"[seed] initialized {Handler.db_file} from {dbm.SEED_PATH}", flush=True)
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    print(f"복붙 감별소 SSR server on http://{args.host}:{args.port} (db={Handler.db_file})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
