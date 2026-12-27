#!/usr/bin/env python3
"""Records the Weekly Flip Radio demo video source from the live deployment.

Drives the public site with headless Chromium (Playwright) the way a person
would — presses play on the 55.87-second broadcast, scrolls the six flip cards
as the captions advance, opens a category and a brand page, subscribes to two
categories, views the ?only=subs filter and /status — and records the screen
at 1920x1080 / 25fps.

  python3 scripts/demo_video.py --url https://weekly-flip-radio.onrender.com --out scratch/demo

Requires: pip install playwright && python3 -m playwright install chromium

Output (in --out):
  <hash>.webm   screen recording (VP9, 1920x1080, 25 fps)
  events.json   wall-clock timestamps of key steps (click_play, audio_end, ...)
                — used to start the real TTS audio at the play click when the
                recording is mixed with assets/audio/2026-12-27.mp3 via ffmpeg.

The page overlay (cursor, click ripple, bottom caption bar) is injected by this
script only for the recording; the site itself has no such overlay.
"""
import argparse
import json
import pathlib
import time

from playwright.sync_api import sync_playwright

ZOOM = "1.25"
BASE = ""
REC = pathlib.Path("scratch/demo")

INIT_JS = r"""
(function () {
  if (window.__wfrInit) return;
  window.__wfrInit = true;

  function build() {
    if (document.getElementById('__wfr_overlay')) return;
    const root = document.createElement('div');
    root.id = '__wfr_overlay';
    root.innerHTML = `
      <div id="__wfr_cap" style="position:fixed;left:0;right:0;bottom:0;height:64px;background:rgba(28,25,23,0.95);color:#F4EFE6;z-index:2147483640;display:flex;align-items:center;justify-content:space-between;padding:0 44px;font-family:'Noto Sans CJK KR','Noto Sans KR',sans-serif;font-size:25px;letter-spacing:-0.01em;opacity:0;transition:opacity .3s ease;pointer-events:none;">
        <div style="display:flex;align-items:center;gap:16px;white-space:nowrap;overflow:hidden;">
          <span id="__wfr_cap_n" style="font-family:'Noto Sans Mono CJK KR',monospace;font-size:18px;color:#F4EFE6;background:#B4472A;padding:5px 12px;border-radius:2px;letter-spacing:.04em;"></span>
          <span id="__wfr_cap_t"></span>
        </div>
        <div style="font-family:'Noto Sans Mono CJK KR',monospace;font-size:17px;color:#C9BFAD;white-space:nowrap;">라이브 · weekly-flip-radio.onrender.com</div>
      </div>
      <div id="__wfr_ripple" style="position:fixed;z-index:2147483641;pointer-events:none;border:3px solid #B4472A;border-radius:50%;opacity:0;width:56px;height:56px;left:-100px;top:-100px;"></div>
      <div id="__wfr_cur" style="position:fixed;left:1700px;top:900px;z-index:2147483642;pointer-events:none;margin-left:-5px;margin-top:-3px;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35));">
        <svg width="38" height="42" viewBox="0 0 26 28"><path d="M3 2 L3 22.5 L8.6 17.3 L12.2 25.4 L15.6 23.8 L12 15.9 L20 15.6 Z" fill="#F4EFE6" stroke="#1C1917" stroke-width="1.7" stroke-linejoin="round"/></svg>
      </div>`;
    document.documentElement.appendChild(root);
    document.documentElement.style.scrollBehavior = 'auto';
    const cur = root.querySelector('#__wfr_cur');
    document.addEventListener('mousemove', function (e) {
      cur.style.left = e.clientX + 'px';
      cur.style.top = e.clientY + 'px';
    }, true);
    document.addEventListener('mousedown', function (e) {
      const r = root.querySelector('#__wfr_ripple');
      r.style.transition = 'none';
      r.style.left = (e.clientX - 28) + 'px';
      r.style.top = (e.clientY - 28) + 'px';
      r.style.opacity = '0.75';
      r.style.transform = 'scale(0.35)';
      requestAnimationFrame(function () {
        r.style.transition = 'transform .5s ease-out, opacity .5s ease-out';
        r.style.transform = 'scale(1.3)';
        r.style.opacity = '0';
      });
    }, true);
    window.__wfrApplyCap && window.__wfrApplyCap();
  }

  window.__wfrCap = function (n, t) {
    window.__wfrPendingCap = [n, t];
    window.__wfrApplyCap && window.__wfrApplyCap();
  };
  window.__wfrApplyCap = function () {
    const p = window.__wfrPendingCap;
    const cap = document.getElementById('__wfr_cap');
    if (!p || !cap) return;
    cap.querySelector('#__wfr_cap_n').textContent = p[0];
    cap.querySelector('#__wfr_cap_t').textContent = p[1];
    cap.style.opacity = '1';
  };
  window.__wfrScrollTo = function (y, dur) {
    return new Promise(function (resolve) {
      document.documentElement.style.scrollBehavior = 'auto';
      const startY = window.scrollY;
      const t0 = performance.now();
      const ease = function (t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
      function step(now) {
        const p = Math.min(1, (now - t0) / (dur * 1000));
        window.scrollTo(0, startY + (y - startY) * ease(p));
        if (p < 1) requestAnimationFrame(step); else resolve(true);
      }
      requestAnimationFrame(step);
    });
  };
  window.__wfrZoom = function (z) { if (document.body) document.body.style.zoom = z; };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
  else build();
})();
"""

events = {"t_page": None}

cur_x, cur_y = 1700.0, 900.0


def ts(name, page=None):
    events[name] = time.time()
    if page is not None:
        try:
            events[name + "_audio"] = page.evaluate("() => { const a = document.getElementById('wfr-audio'); return a ? a.currentTime : null; }")
        except Exception:
            pass


def zoom(page):
    page.evaluate("(z) => { if (document.body) document.body.style.zoom = z; }", ZOOM)


def cap(page, n, t):
    page.evaluate("([n, t]) => window.__wfrCap(n, t)", [n, t])


def doc_top(page, sel):
    return page.evaluate(
        "(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return r.top + window.scrollY; }",
        sel,
    )


def rect(page, sel):
    return page.evaluate(
        "(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {x: r.left + r.width/2, y: r.top + r.height/2, top: r.top, h: r.height}; }",
        sel,
    )


def ensure_visible(page, sel, lo=130, hi=920, dur=0.45):
    r = rect(page, sel)
    if r is None:
        raise RuntimeError("missing element " + sel)
    if r["y"] < lo or r["y"] > hi:
        top = doc_top(page, sel)
        target = max(0, min(max_scroll(page), top - 430))
        scroll(page, target, dur)
        time.sleep(0.12)
        r = rect(page, sel)
    return r


def scroll(page, y, dur=0.7):
    page.evaluate("([y, d]) => window.__wfrScrollTo(y, d)", [float(y), float(dur)])


def max_scroll(page):
    return page.evaluate("() => document.documentElement.scrollHeight - window.innerHeight")


def move(page, x, y, dur=0.7, tick=0.02):
    global cur_x, cur_y
    x0, y0 = cur_x, cur_y
    steps = max(1, int(dur / tick))
    for i in range(1, steps + 1):
        p = i / steps
        e = p * p * (3 - 2 * p)  # smoothstep
        cx = x0 + (x - x0) * e
        cy = y0 + (y - y0) * e
        page.mouse.move(cx, cy)
        cur_x, cur_y = cx, cy
        time.sleep(tick)


def click(page):
    page.mouse.down()
    time.sleep(0.07)
    page.mouse.up()


def wait_audio(page, t, timeout=90.0):
    t0 = time.time()
    while True:
        st = page.evaluate("() => { const a = document.getElementById('wfr-audio'); return a ? [a.currentTime, a.ended] : [0, false]; }")
        if st[0] >= t or st[1] or (time.time() - t0) > timeout:
            return st[0]
        time.sleep(0.04)


def after_nav(page, url_glob, timeout=40000):
    page.wait_for_url(url_glob, timeout=timeout)
    page.wait_for_load_state("load", timeout=timeout)
    time.sleep(0.15)
    zoom(page)
    time.sleep(0.1)


def main():
    ap = argparse.ArgumentParser(description="Record the Weekly Flip Radio demo flow from the live site")
    ap.add_argument("--url", default="https://weekly-flip-radio.onrender.com")
    ap.add_argument("--out", default="scratch/demo")
    args = ap.parse_args()
    global BASE, REC
    BASE = args.url.rstrip("/")
    REC = pathlib.Path(args.out)
    REC.mkdir(parents=True, exist_ok=True)
    for old in REC.glob("*.webm"):
        old.unlink()
    try:
        _run()
    finally:
        (REC / "events.json").write_text(json.dumps(events, indent=1))
        t0 = events.get("t_page") or time.time()
        for k, v in events.items():
            if isinstance(v, (int, float)) and k != "t_page" and not k.endswith("_audio"):
                aud = events.get(k + "_audio")
                extra = f"  (audio={aud})" if isinstance(aud, (int, float)) and aud >= 0 else ""
                print(f"{k:16s} {v - t0:7.2f}s{extra}", flush=True)


def _run():
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        ctx = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            device_scale_factor=1,
            record_video_dir=str(REC),
            record_video_size={"width": 1920, "height": 1080},
        )
        ctx.add_init_script(INIT_JS)
        page = ctx.new_page()
        events["t_page"] = time.time()

        page.goto(BASE + "/", wait_until="load", timeout=60000)
        time.sleep(0.3)
        events["t_loaded"] = time.time()
        zoom(page)
        time.sleep(0.5)

        # ---------- S1: home, intro caption, move to play ----------
        cap(page, "01 홈", "이번 주 AI 추천 1위가 바뀐 6곳 — 열면 바로 재생할 수 있는 라디오 콘솔")
        time.sleep(0.85)
        play = rect(page, "#play")
        move(page, play["x"], play["y"], 0.55)
        time.sleep(0.15)

        # ---------- S2: play -> 55.87s broadcast ----------
        ts("pre_click")
        click(page)
        ts("click_play", page)
        time.sleep(0.4)
        ts("after_click", page)
        cap(page, "02 재생", "60초 한국어 음성(55.87초)이 재생되고, 자막이 실측 타임스탬프에 맞춰 넘어갑니다")

        wait_audio(page, 5.4)
        ts("flip1_start", page)
        cap(page, "03 변동 카드", "공유기 — ipTIME BE3600plus가 8→5→3→1위 계단식 돌파, 0.13점 차")
        t1 = doc_top(page, "#flip-products-electronics-networking")
        scroll(page, t1 - 150, 0.9)
        r = rect(page, "#flip-products-electronics-networking .flip-move")
        move(page, r["x"], min(r["y"], 900), 0.6)
        r = rect(page, "#flip-products-electronics-networking .finding")
        move(page, r["x"], min(r["y"], 900), 0.9)

        wait_audio(page, 15.7)
        ts("flip2_start", page)
        t2 = doc_top(page, "#flip-products-electronics-speakers")
        scroll(page, t2 - 150, 0.8)
        r = rect(page, "#flip-products-electronics-speakers .flip-move")
        move(page, r["x"], min(r["y"], 900), 0.7)

        wait_audio(page, 31.7)
        ts("brief_start", page)
        cap(page, "04 단신 4곳", "콘솔 게임 · 러닝화 · 주변기기 · 음악 앱 — 나머지 변동도 같은 카드 형식으로")
        t3 = doc_top(page, "#flip-content-gaming-console")
        scroll(page, t3 - 130, 0.8)
        r = rect(page, "#flip-content-gaming-console .finding")
        move(page, r["x"], min(r["y"], 880), 0.8)

        wait_audio(page, 36.4)
        t5 = doc_top(page, "#flip-products-electronics-peripherals")
        scroll(page, t5 - 130, 0.8)
        r = rect(page, "#flip-products-electronics-peripherals .finding")
        move(page, r["x"], min(r["y"], 880), 0.8)

        wait_audio(page, 45.8)
        ts("subscribe_start", page)
        cap(page, "05 구독", "관심 카테고리를 구독하면 다음 주엔 그곳 변동만 먼저 — 이 브라우저 쿠키에 저장")
        tsub = doc_top(page, "#subscribe")
        scroll(page, tsub - 120, 0.9)
        r = rect(page, "#subscribe .subs-actions")
        move(page, r["x"], min(r["y"], 900), 0.8)

        wait_audio(page, 51.8)
        ts("footer_start", page)
        cap(page, "06 출처", "출처: GenRank.com — 데이터마다 측정 주와 GenRank 원문 페이지 링크를 표기")
        scroll(page, max_scroll(page), 0.9)

        wait_audio(page, 55.5)
        ts("audio_end", page)
        time.sleep(0.35)

        # ---------- S3: category page ----------
        ts("goto_cat", page)
        cap(page, "07 카테고리", "카드를 눌러 근거 페이지로 — 질문별 언급률 · 함께 언급된 브랜드 · 4주 추이 · 상위 10 순위")
        t1 = doc_top(page, "#flip-products-electronics-networking")
        scroll(page, t1 - 150, 0.35)
        time.sleep(0.2)
        link = ensure_visible(page, "#flip-products-electronics-networking .flip-cat a", dur=0.35)
        move(page, link["x"], link["y"], 0.4)
        time.sleep(0.08)
        click(page)
        after_nav(page, "**/category/**")
        ts("cat_loaded", page)
        cap(page, "07 카테고리", "카드를 눌러 근거 페이지로 — 질문별 언급률 · 함께 언급된 브랜드 · 4주 추이 · 상위 10 순위")
        time.sleep(0.55)
        scroll(page, 640, 0.4)
        move(page, 1150, 780, 0.5)
        time.sleep(0.55)
        scroll(page, 1180, 0.4)
        time.sleep(0.65)
        blk = ensure_visible(page, "a[href^='/brand/']", lo=200, hi=880, dur=0.35)
        time.sleep(0.08)
        move(page, blk["x"], blk["y"], 0.4)
        time.sleep(0.08)
        click(page)
        after_nav(page, "**/brand/**")
        ts("brand_loaded", page)

        # ---------- S4: brand page ----------
        cap(page, "08 브랜드", "이 브랜드가 이름을 올린 카테고리와 최근 4주 순위 추이")
        time.sleep(0.65)
        scroll(page, 300, 0.4)
        time.sleep(0.45)
        scroll(page, 0, 0.35)
        time.sleep(0.12)
        nav = ensure_visible(page, "nav.nav a[href='/']", lo=20, hi=120, dur=0.3)
        move(page, nav["x"], nav["y"], 0.35)
        time.sleep(0.08)
        click(page)
        after_nav(page, BASE + "/")
        ts("home2_loaded", page)

        # ---------- S5: subscribe -> saved ----------
        cap(page, "09 구독", "관심 카테고리 2곳 선택 → 구독 저장 (로그인 없이 쿠키에 저장)")
        time.sleep(0.45)
        tsub = doc_top(page, "#subscribe")
        scroll(page, tsub - 120, 0.55)
        time.sleep(0.25)
        cb1 = ensure_visible(page, "input[name=cat][value='products-electronics-networking']", lo=120, hi=900, dur=0.3)
        move(page, cb1["x"], cb1["y"], 0.4)
        time.sleep(0.08)
        click(page)
        time.sleep(0.25)
        cb2 = ensure_visible(page, "input[name=cat][value='products-electronics-speakers']", lo=120, hi=900, dur=0.3)
        move(page, cb2["x"], cb2["y"], 0.4)
        time.sleep(0.08)
        click(page)
        time.sleep(0.25)
        btn = ensure_visible(page, ".subs-form button[type=submit]", lo=120, hi=900, dur=0.3)
        move(page, btn["x"], btn["y"], 0.4)
        time.sleep(0.08)
        click(page)
        after_nav(page, "**saved=1**")
        ts("saved_loaded", page)

        # ---------- S6: saved banner -> only=subs ----------
        cap(page, "09 구독", "구독을 저장했습니다 — 지금 2곳 구독 중")
        time.sleep(0.5)
        tsub = doc_top(page, "#subscribe")
        scroll(page, tsub - 120, 0.5)
        time.sleep(0.3)
        cap(page, "10 내 구독만", "‘구독한 곳만 보기’ — 내 관심 카테고리만으로 방송을 다시 편성")
        lnk = ensure_visible(page, "a[href='/?only=subs']", lo=120, hi=900, dur=0.3)
        move(page, lnk["x"], lnk["y"], 0.4)
        time.sleep(0.08)
        click(page)
        after_nav(page, "**only=subs**")
        ts("onlysubs_loaded", page)

        # ---------- S7: only=subs page ----------
        cap(page, "10 내 구독만", "관심 카테고리 2곳만 보고 있습니다 — 이번 주 변동 2건, 그 밖에 4건은 숨김")
        time.sleep(0.55)
        tf = doc_top(page, "#flips")
        scroll(page, tf + 40, 0.5)
        time.sleep(0.95)
        scroll(page, 0, 0.35)
        time.sleep(0.12)
        nav = ensure_visible(page, "nav.nav a[href='/status']", lo=20, hi=120, dur=0.3)
        move(page, nav["x"], nav["y"], 0.35)
        time.sleep(0.08)
        click(page)
        after_nav(page, "**/status")
        ts("status_loaded", page)

        # ---------- S8: status page ----------
        cap(page, "11 수집 상태", "주간 측정 실행 · 오늘의 API 사용 · 저장된 자료 — 요청 시 GenRank.com을 호출하지 않음")
        time.sleep(0.5)
        scroll(page, 560, 0.45)
        time.sleep(0.95)
        scroll(page, max_scroll(page), 0.45)
        time.sleep(0.95)
        ts("end", page)

        ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
