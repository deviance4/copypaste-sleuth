#!/usr/bin/env python3
"""Records the 복붙 감별소 demo video source from the live deployment (Playwright).

Drives https://weekly-flip-radio.onrender.com the way a person would:
  first screen hook → sample receipt → paste a Kakao-style recommendation →
  검거 영수증 (형광펜·도장·순열 복붙 지수·표면 지문·경보 배지·브랜드) →
  되묻기 질문 3줄 복사(토스트) → 동시 언급·대안 열기 → 영수증 OG 이미지 →
  빈 결과/오류 상태 → 카테고리 원문 링크 → 모바일 390×844 화면 →
  /status (데이터 출처·키 격리·상태 링크).

  python3 scripts/demo_video.py --url https://weekly-flip-radio.onrender.com --out scratch/demo

Requires: pip install playwright && python3 -m playwright install chromium; ffmpeg/ffprobe.
Output: <out>/final-1080p.mp4 (1920×1080 · 25fps · H.264) + raw webm recordings + cards.
The cursor / click ripple / bottom caption bar are recording-only overlays injected by
this script; the site itself has no such overlay.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CAPTION_JS = r"""
(function () {
  if (window.__sleuthInit) return;
  window.__sleuthInit = true;
  function build() {
    if (document.getElementById('__cap_root')) return;
    const root = document.createElement('div');
    root.id = '__cap_root';
    root.innerHTML = `
      <div id="__cap" style="position:fixed;left:0;right:0;bottom:0;height:68px;background:rgba(22,21,19,0.95);color:#FBF8F1;z-index:2147483640;display:flex;align-items:center;justify-content:space-between;padding:0 44px;font-family:'Noto Sans KR','Apple SD Gothic Neo','Malgun Gothic',sans-serif;font-size:27px;letter-spacing:-0.01em;opacity:0;transition:opacity .25s ease;pointer-events:none;">
        <div style="display:flex;align-items:center;gap:16px;white-space:nowrap;overflow:hidden;">
          <span id="__cap_n" style="font-family:Menlo,Consolas,monospace;font-size:18px;color:#161513;background:#FFE27A;padding:4px 12px;border-radius:2px;letter-spacing:.04em;"></span>
          <span id="__cap_t"></span>
        </div>
        <div style="font-family:Menlo,Consolas,monospace;font-size:17px;color:#C9BFAD;white-space:nowrap;">라이브 · weekly-flip-radio.onrender.com</div>
      </div>
      <div id="__ripple" style="position:fixed;z-index:2147483641;pointer-events:none;border:3px solid #C22B2B;border-radius:50%;opacity:0;width:56px;height:56px;left:-100px;top:-100px;"></div>
      <div id="__cur" style="position:fixed;left:1700px;top:900px;z-index:2147483642;pointer-events:none;margin-left:-5px;margin-top:-3px;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35));">
        <svg width="38" height="42" viewBox="0 0 26 28"><path d="M3 2 L3 22.5 L8.6 17.3 L12.2 25.4 L15.6 23.8 L12 15.9 L20 15.6 Z" fill="#FBF8F1" stroke="#161513" stroke-width="1.7" stroke-linejoin="round"/></svg>
      </div>`;
    document.documentElement.appendChild(root);
    const cur = root.querySelector('#__cur');
    document.addEventListener('mousemove', function (e) {
      cur.style.left = e.clientX + 'px'; cur.style.top = e.clientY + 'px';
    }, true);
    document.addEventListener('mousedown', function (e) {
      const r = root.querySelector('#__ripple');
      r.style.transition = 'none'; r.style.left = (e.clientX - 28) + 'px'; r.style.top = (e.clientY - 28) + 'px';
      r.style.opacity = '0.8'; r.style.transform = 'scale(0.35)';
      requestAnimationFrame(function () {
        r.style.transition = 'transform .5s ease-out, opacity .5s ease-out';
        r.style.transform = 'scale(1.3)'; r.style.opacity = '0';
      });
    }, true);
    window.__applyCap && window.__applyCap();
  }
  window.__cap = function (n, t) {
    window.__pendingCap = [n, t];
    window.__applyCap && window.__applyCap();
  };
  window.__applyCap = function () {
    const p = window.__pendingCap, cap = document.getElementById('__cap');
    if (!p || !cap) return;
    cap.querySelector('#__cap_n').textContent = p[0];
    cap.querySelector('#__cap_t').textContent = p[1];
    cap.style.opacity = '1';
  };
  window.__smoothTo = function (y, dur) {
    return new Promise(function (resolve) {
      const startY = window.scrollY, t0 = performance.now();
      const ease = function (t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
      function step(now) {
        const p = Math.min(1, (now - t0) / (dur * 1000));
        window.scrollTo(0, startY + (y - startY) * ease(p));
        if (p < 1) requestAnimationFrame(step); else resolve(true);
      }
      requestAnimationFrame(step);
    });
  };
  window.__scrollToSel = function (sel, offset) {
    const el = document.querySelector(sel);
    if (!el) return null;
    const top = el.getBoundingClientRect().top + window.scrollY - (offset || 120);
    return Math.max(0, Math.min(top, document.documentElement.scrollHeight - window.innerHeight));
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
  else build();
})();
"""


def run(cmd: list[str]) -> None:
    print("$", " ".join(str(c) for c in cmd)[:220], flush=True)
    subprocess.run(cmd, check=True)


def card_png(path: pathlib.Path, kicker: str, title: str, sub: str, stamp: str | None = None,
             stamp_color=(194, 43, 43)) -> None:
    from PIL import Image, ImageDraw
    from server import og as ogmod
    img = Image.new("RGB", (1920, 1080), (251, 248, 241))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 1920, 18], fill=(22, 21, 19))
    d.text((120, 70), "복붙 감별소", font=ogmod._font(ogmod.MONO, 44), fill=(22, 21, 19))
    d.text((1920 - 120 - 330, 76), "검거 영수증", font=ogmod._font(ogmod.MONO, 36), fill=(88, 81, 72))
    d.line([120, 150, 1800, 150], fill=(210, 200, 184), width=3)
    d.text((120, 210), kicker, font=ogmod._font(ogmod.MONO, 36), fill=(194, 43, 43))
    font, lines, size = ogmod._fit(d, title, ogmod.SERIF, 1680, 3, 116, 64)
    y = 290
    for ln in lines:
        d.text((120, y), ln, font=font, fill=(22, 21, 19))
        y += int(size * 1.24)
    if sub:
        sf = ogmod._font(ogmod.SANS, 42)
        y = max(y + 30, 780)
        for ln in ogmod._wrap(d, sub, sf, 1680)[:3]:
            d.text((120, y), ln, font=sf, fill=(88, 81, 72))
            y += 58
    if stamp:
        layer = ogmod._stamp_layer(stamp, None, stamp_color)
        layer = layer.resize((int(layer.width * 1.7), int(layer.height * 1.7)))
        img.paste(layer, (1920 - 120 - layer.width, 760), layer)
    d.line([120, 1000, 1800, 1000], fill=(210, 200, 184), width=3)
    d.text((120, 1022), "출처: GenRank.com · 측정 주 2026-12-27", font=ogmod._font(ogmod.MONO, 30), fill=(22, 21, 19))
    img.save(path, format="PNG")


def args_url(_=None):
    return _BASE_URL


_BASE_URL = ""


class Driver:
    def __init__(self, page, label: str, notes: list[str]):
        self.page = page
        self.label = label
        self.notes = notes
        self.x, self.y = 1500.0, 860.0
        page.add_init_script(CAPTION_JS)

    def cap(self, n: str, t: str) -> None:
        self.notes.append(f"{time.time():.2f} [{self.label}] {n} {t}")
        self.page.evaluate("([n, t]) => window.__cap && window.__cap(n, t)", [n, t])

    def move(self, x: float, y: float, dur: float = 0.6) -> None:
        steps = max(1, int(dur / 0.02))
        x0, y0 = self.x, self.y
        for i in range(1, steps + 1):
            p = i / steps
            e = p * p * (3 - 2 * p)
            self.page.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e)
            time.sleep(0.02)
        self.x, self.y = x, y

    def click_sel(self, sel: str, wait: float = 1.0, settle: str | None = "domcontentloaded") -> None:
        box = self.page.evaluate(
            "(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {x: r.left + r.width/2, y: r.top + r.height/2}; }",
            sel)
        if not box:
            raise RuntimeError("missing selector " + sel)
        self.move(box["x"], box["y"], 0.55)
        self.page.mouse.click(box["x"], box["y"])
        time.sleep(0.15)
        if settle:
            self.page.wait_for_load_state(settle)
        time.sleep(wait)

    def scroll_sel(self, sel: str, offset: int = 110, dur: float = 0.8, wait: float = 1.6) -> None:
        top = self.page.evaluate("(s) => window.__scrollToSel ? window.__scrollToSel(s, 110) : null", sel)
        if top is None:
            top = self.page.evaluate(
                "(a) => { const e = document.querySelector(a.s); if (!e) return null; const r = e.getBoundingClientRect(); return Math.max(0, Math.min(r.top + window.scrollY - a.o, document.documentElement.scrollHeight - window.innerHeight)); }",
                {"s": sel, "o": offset})
        if top is None:
            return
        self.page.evaluate("([y, d]) => window.__smoothTo && window.__smoothTo(y, d)", [float(top), float(dur)])
        time.sleep(dur + wait)

    def scroll_idx(self, sel: str, idx: int = 0, offset: int = 110, dur: float = 0.8, wait: float = 1.6) -> None:
        top = self.page.evaluate(
            "([s, i, o]) => { const els = document.querySelectorAll(s); const el = els[i] || els[0]; if (!el) return null; "
            "return Math.max(0, Math.min(el.getBoundingClientRect().top + window.scrollY - o, document.documentElement.scrollHeight - window.innerHeight)); }",
            [sel, idx, offset])
        if top is None:
            return
        self.page.evaluate("([y, d]) => window.__smoothTo && window.__smoothTo(y, d)", [float(top), float(dur)])
        time.sleep(dur + wait)

    def tap_sel(self, sel: str, wait: float = 1.0, settle: str | None = None) -> None:
        box = self.page.evaluate(
            "(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {x: r.left + r.width/2, y: r.top + r.height/2}; }",
            sel)
        if not box:
            raise RuntimeError("missing selector " + sel)
        self.move(box["x"], box["y"], 0.4)
        self.page.touchscreen.tap(box["x"], box["y"])
        time.sleep(0.15)
        if settle:
            self.page.wait_for_load_state(settle)
        time.sleep(wait)

    def scroll_y(self, y: float, dur: float = 0.8, wait: float = 1.2) -> None:
        self.page.evaluate("([y, d]) => window.__smoothTo && window.__smoothTo(y, d)", [float(y), float(dur)])
        time.sleep(dur + wait)


def record_desktop(browser, url: str, out: pathlib.Path, notes: list[str]):
    global _BASE_URL
    _BASE_URL = url
    ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, locale="ko-KR",
                              record_video_dir=str(out / "raw"), record_video_size={"width": 1920, "height": 1080})
    page = ctx.new_page()
    page.set_default_timeout(120_000)
    d = Driver(page, "desktop", notes)
    t0 = time.time()

    def stamp(step: str) -> None:
        notes.append(f"{time.time():.2f} [{step}] +{time.time() - t0:.1f}s")

    d.cap("01", "복붙 감별소 v2 첫 화면 — 2탭(문장 1개 붙여넣기 / 카톡 대화방 .txt 통째 검거) + 검거하기 + 샘플 3종")
    page.goto(url + "/", wait_until="domcontentloaded", timeout=120_000)
    page.wait_for_selector("#sample-1", timeout=120_000)
    time.sleep(0.6)
    page.evaluate("() => window.__cap && window.__cap('01', '복붙 감별소 v2 첫 화면 — 2탭(문장 1개 / 카톡 대화방 .txt 통째 검거) + 검거하기 + 샘플 3종')")
    time.sleep(4.2)
    d.move(900, 720, 0.5)
    stamp("01 home")

    d.cap("02", "내 검거함 — 무로그인 localStorage · 다음 측정 주 2027-01-03(일) 00:00 KST · D-7")
    d.scroll_sel("#vault", 160, 0.9, 3.6)
    d.move(1000, 640, 0.6)
    stamp("02 vault empty")

    d.cap("03", "샘플 1 지인 카톡 — 형광펜 브랜드 + 「AI 복붙 의심 91%」 도장")
    page.goto(url + "/sample/1", wait_until="domcontentloaded", timeout=120_000)
    page.wait_for_selector(".stamp-row", timeout=60_000)
    time.sleep(0.5)
    page.evaluate("() => window.__cap && window.__cap('03', '샘플 1 지인 카톡 — 형광펜 브랜드 + 「AI 복붙 의심 91%」 도장')")
    d.scroll_idx(".stamp-row", 0, 260, 0.8, 3.2)
    d.move(1180, 700, 0.5)
    stamp("03 stamp")

    d.cap("04", "추천 유통기한 배지 — 이번 주 1위 교체(Deco BE63→ipTIME) · 최근 4주 8→5→3→1 · Deco BE63 1위→2위 ▼1")
    d.scroll_idx(".brand-lines", 0, 180, 0.9, 4.2)
    d.move(1250, 660, 0.6)
    stamp("04 shelf")

    d.cap("05", "[검거함에 보관] 클릭 → 토스트 · [매주 일요일 재검거 알림(.ics)] — 캘린더 반복 일정 + 알람")
    d.scroll_sel(".keep", 170, 0.8, 0.8)
    d.click_sel("#sample-1 [data-vault-save]", wait=0.5, settle=None)
    d.move(800, 650, 0.4)
    time.sleep(3.6)
    stamp("05 vault save")

    d.cap("06", "후속 답장 대조 메모 — GenRank 동시언급 1위(참고 지표) · 관찰 기록만, 복붙 여부를 단정하지 않음")
    d.scroll_sel(".memo", 150, 0.8, 0.6)
    d.click_sel('#sample-1 [data-memo-choice="seen"]', wait=0.4, settle=None)
    time.sleep(3.8)
    d.move(1100, 650, 0.5)
    stamp("06 memo")

    d.cap("07", "첫 화면 내 검거함 — 저장 1건 · 다시 열기 · 매주 일요일 재검거 알림(.ics) · 지우기")
    page.goto(url + "/", wait_until="domcontentloaded", timeout=120_000)
    page.wait_for_selector("#vault-list .vault-item", timeout=30_000)
    time.sleep(0.6)
    page.evaluate("() => window.__cap && window.__cap('07', '첫 화면 내 검거함 — 저장 1건 · 다시 열기 · 매주 일요일 재검거 알림(.ics) · 지우기')")
    d.scroll_sel("#vault", 160, 0.9, 4.0)
    d.move(900, 650, 0.5)
    stamp("07 vault filled")

    d.cap("08", "내 문장 붙여넣기 → 「검거하기」 → 검거 영수증 (형광펜 · 도장 · 순열 복붙 지수)")
    d.scroll_y(0, 0.8, 0.6)
    text = "공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아. 커피는 스타벅스가 낫고."
    box = page.evaluate("() => { const r = document.querySelector('#text').getBoundingClientRect(); return {x: r.left + r.width/2, y: r.top + r.height/2}; }")
    d.move(box["x"], box["y"], 0.4)
    page.click("#text")
    page.keyboard.type(text, delay=10)
    time.sleep(0.3)
    d.click_sel("#sleuth-submit", wait=0.6, settle="domcontentloaded")
    page.wait_for_selector(".stamp-row", timeout=60_000)
    time.sleep(0.8)
    d.move(1180, 700, 0.5)
    time.sleep(3.2)
    stamp("08 paste receipt")

    d.cap("09", "카톡 단톡방 통째 검거 (/chat) — .txt를 브라우저에서만 읽음 · 서버 전송 0B")
    page.goto(url + "/chat", wait_until="domcontentloaded", timeout=120_000)
    time.sleep(0.5)
    page.evaluate("() => window.__cap && window.__cap('09', '카톡 단톡방 통째 검거 (/chat) — .txt를 브라우저에서만 읽음 · 서버 전송 0B')")
    time.sleep(3.4)
    stamp("09 chat page")

    d.cap("10", "[샘플 단톡방 .txt 1초 체험] 클릭 → ① 순위 그대로 나열 4건 · ② 질문→답장 1분 뒤 113자 장문")
    d.click_sel("#chat-sample-btn", wait=0.8, settle=None)
    page.wait_for_selector("#chat-receipt", timeout=60_000)
    time.sleep(0.8)
    d.scroll_idx("#chat-receipt", 0, 60, 0.8, 1.2)
    page.evaluate("() => window.__cap && window.__cap('10', '[샘플 단톡방 .txt 1초 체험] → ① 순위 그대로 나열 4건 · ② 질문→답장 1분 뒤 113자 장문')")
    time.sleep(3.8)
    stamp("10 chat receipt 1")

    d.cap("11", "③ 링크 교차(AI 인용 도메인 vs 제휴·추적 패턴 utm_·coupa.ng·link.coupang.com) · ④ 최다 언급 TOP3 ipTIME 4회")
    d.scroll_idx(".chat-receipt .chat-h2", 2, 120, 0.8, 4.4)
    d.move(1200, 700, 0.5)
    stamp("11 chat receipt 2")

    d.cap("12", "데이터 출처·상태 — 매주 일 02:00 KST 주간 자동 갱신 · 다음 자동 갱신 2027-01-03(일) 02:00 KST (D-7)")
    page.goto(url + "/status", wait_until="domcontentloaded", timeout=120_000)
    time.sleep(0.5)
    page.evaluate("() => window.__cap && window.__cap('12', '데이터 출처·상태 — 매주 일 02:00 KST 주간 자동 갱신 · 다음 자동 갱신 2027-01-03(일) 02:00 KST (D-7)')")
    time.sleep(3.2)
    d.scroll_idx(".refresh-line", 0, 240, 0.7, 3.0)
    stamp("12 status")

    elapsed = time.time() - t0
    path = page.video.path()
    ctx.close()
    notes.append(f"desktop recording {elapsed:.1f}s -> {path}")
    return pathlib.Path(path)


def record_mobile(browser, url: str, out: pathlib.Path, notes: list[str]):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, locale="ko-KR",
                              record_video_dir=str(out / "raw"), record_video_size={"width": 780, "height": 1688})
    page = ctx.new_page()
    page.set_default_timeout(120_000)
    d = Driver(page, "mobile", notes)
    page.goto(url + "/sample/1", wait_until="domcontentloaded", timeout=120_000)
    page.wait_for_selector(".stamp-row", timeout=90_000)
    time.sleep(0.5)
    d.scroll_sel("#sample-1 [data-vault-save]", 200, 0.7, 0.6)
    d.tap_sel("#sample-1 [data-vault-save]", wait=0.5)
    page.goto(url + "/", wait_until="domcontentloaded", timeout=120_000)
    page.wait_for_selector("#vault-list .vault-item", timeout=30_000)
    time.sleep(0.5)
    page.evaluate("() => window.__cap && window.__cap('13', '모바일 390×844 — 첫 화면: 2탭 + 검거하기 + 샘플 3종 (가로 넘침 0 · 터치 44px)')")
    time.sleep(3.4)
    page.evaluate("() => window.__cap && window.__cap('14', '모바일 내 검거함 — 저장 1건 · 다음 측정 주 D-7 · 다시 열기 · .ics')")
    d.scroll_sel("#vault", 120, 0.8, 3.6)
    page.evaluate("() => window.__smoothTo && window.__smoothTo(0, 0.6)")
    time.sleep(1.0)
    page.goto(url + "/chat", wait_until="domcontentloaded", timeout=120_000)
    time.sleep(0.5)
    page.evaluate("() => window.__cap && window.__cap('15', '모바일 /chat — 샘플 단톡방 .txt 1탭 → 브라우저에서만 검거 (서버 전송 0B)')")
    d.scroll_idx("#chat-sample-btn", 0, 240, 0.7, 0.8)
    d.tap_sel("#chat-sample-btn", wait=0.8)
    page.wait_for_selector("#chat-receipt", timeout=60_000)
    time.sleep(0.8)
    page.evaluate("() => { const el = document.querySelector('#chat-receipt'); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 6); }")
    time.sleep(3.8)
    page.evaluate("() => window.__cap && window.__cap('16', '① 순위 그대로 나열 · ② 질문→답장 1분 뒤 113자 · ③ 링크 교차 · ④ 최다 언급 TOP3')")
    d.scroll_idx(".chat-receipt .chat-h2", 2, 100, 0.8, 4.4)
    path = page.video.path()
    ctx.close()
    notes.append(f"mobile recording -> {path}")
    return pathlib.Path(path)


def _encode(src: list[str], out_mp4: pathlib.Path, vf: str, dur: float | None = None,
            ss: float | None = None, speed: float = 1.0) -> None:
    cmd = ["ffmpeg", "-y"]
    if ss:
        cmd += ["-ss", f"{ss}"]
    if dur is not None:
        cmd += ["-loop", "1", "-t", f"{dur}", "-i", src[0]]
    else:
        cmd += ["-i", src[0]]
    if abs(speed - 1.0) > 1e-6:
        vf = vf + f",setpts=PTS/{speed:.3f}"
    cmd += ["-vf", vf, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", "25", "-video_track_timescale", "12800", str(out_mp4)]
    run(cmd)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="https://weekly-flip-radio.onrender.com")
    ap.add_argument("--out", default=str(ROOT / "scratch" / "demo"))
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in (out / "raw").glob("*") if (out / "raw").exists() else []:
        old.unlink()
    (out / "raw").mkdir(exist_ok=True)
    notes: list[str] = []

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        desktop = record_desktop(browser, args.url.rstrip("/"), out, notes)
        mobile = record_mobile(browser, args.url.rstrip("/"), out, notes)
        browser.close()

    # cards
    intro = out / "intro.png"
    outro = out / "outro.png"
    card_png(intro, "GenRank 공모전 2027 개발 트랙 · 복붙 감별소 v2",
             "친구가 카톡으로 보낸 그 추천, AI 복붙임?",
             "문장 1개 또는 카톡 대화방 .txt 통째 — 검거함 · 주간 재검거 .ics · 추천 유통기한 배지 · 브라우저에서만 처리(서버 전송 0B)",
             stamp=None)
    card_png(outro, "복붙 감별소 v2 · weekly-flip-radio.onrender.com",
             "숫자는 모두 GenRank.com 공개 API v2 · 측정 주 2026-12-27",
             "겹침 신호를 재는 추정 지표이며 복붙 여부를 판정하지 않습니다. 출처: GenRank.com",
             stamp=None)

    card_pct = out / "card.txt"
    card_pct.write_text("ok", encoding="utf-8")

    # compose: encode each segment with identical 1920×1080 25fps H.264 settings, then concat
    seg_intro = out / "seg-intro.mp4"
    seg_desktop = out / "seg-desktop.mp4"
    seg_mobile = out / "seg-mobile.mp4"
    seg_outro = out / "seg-outro.mp4"
    _encode([str(intro)], seg_intro, "scale=1920:1080,format=yuv420p,fps=25,setsar=1", dur=2.5)
    _encode([str(desktop)], seg_desktop,
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0xFBF8F1,fps=25,format=yuv420p,setsar=1", speed=1.1)
    # Playwright mobile recording (dsf 2) leaves the 390×844 content at the top-left: crop it, then centre on paper
    _encode([str(mobile)], seg_mobile,
            "crop=390:844:0:0,scale=-2:1080,pad=1920:1080:(ow-iw)/2:0:color=0xFBF8F1,fps=25,format=yuv420p,setsar=1",
            ss=0.4, speed=1.05)
    _encode([str(outro)], seg_outro, "scale=1920:1080,format=yuv420p,fps=25,setsar=1", dur=2.5)
    (out / "concat.txt").write_text(
        f"file '{seg_intro}'\nfile '{seg_desktop}'\nfile '{seg_mobile}'\nfile '{seg_outro}'\n", encoding="utf-8")
    final = out / "final-1080p.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(out / "concat.txt"),
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", "25", "-movflags", "+faststart", "-an", str(final)])
    (out / "events.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")

    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=width,height,r_frame_rate",
                            "-of", "json", str(final)], capture_output=True, text=True)
    info = json.loads(probe.stdout or "{}")
    print("FINAL:", final)
    print(json.dumps(info, ensure_ascii=False))
    (out / "events.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
