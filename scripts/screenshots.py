#!/usr/bin/env python3
"""Takes desktop/mobile screenshots of 복붙 감별소 v2 with headless Chromium (Playwright).

  python3 scripts/screenshots.py [--port 8799] [--out docs/screenshots]
  python3 scripts/screenshots.py --url https://copypaste-sleuth.onrender.com   # live deployment

Without --url it starts server/app.py on 127.0.0.1 with a temp DB seeded from
seed/flips.seed.json. Exercises: first screen (2 tabs + 내 검거함) → sample receipt
(추천 유통기한 배지·.ics·후속 답장 메모·검거함에 보관) → vault on home → /chat
sample-room.txt local receipt → states → category → /status, on desktop 1440×900
and mobile 390×844 @2x. Saves PNGs into docs/screenshots/.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent


def wait_for(url: str, timeout: float = 90.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"server did not answer at {url}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    ap.add_argument("--url", default="", help="capture the live deployment instead of a local server")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()

    proc = None
    if args.url:
        base = args.url.rstrip("/")
    else:
        base = f"http://127.0.0.1:{args.port}"
        tmp_db = pathlib.Path(tempfile.mkdtemp()) / "flips.db"
        proc = subprocess.Popen([sys.executable, str(ROOT / "server" / "app.py"), "--port", str(args.port),
                                 "--db", str(tmp_db)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for(base + "/healthz")
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            errors: list[str] = []

            # ---------------- desktop 1440×900 ----------------
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR")
            page = ctx.new_page()
            page.set_default_timeout(90_000)
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

            page.goto(base + "/", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-01-home-fold.png"))
            page.screenshot(path=str(out / "desktop-02-home-full.png"), full_page=True)

            # sample receipt 1 (kakao) — shelf badges · .ics · 후속 답장 메모
            page.goto(base + "/sample/1", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-03-sample-receipt.png"), full_page=True)

            # save sample 1 into 내 검거함 (localStorage) — fold action + full action both carry data-vault-save
            page.locator("article.receipt [data-vault-save]").first.scroll_into_view_if_needed()
            page.locator("article.receipt [data-vault-save]").first.click()
            page.wait_for_timeout(250)
            print("vault save toast:", page.inner_text("#toast"))

            # paste a real sentence through the form
            page.goto(base + "/", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-13-vault-filled.png"))
            page.fill("#text", "공유기는 스타벅스 아니면 모모스커피가 좋대. 러닝화는 페가수스 41 써.")
            page.click("#sleuth-submit")
            page.wait_for_load_state("networkidle")
            receipt_url = page.url
            print("POST →", receipt_url[:90])
            page.screenshot(path=str(out / "desktop-04-pasted-receipt.png"), full_page=True)

            # copy button → toast
            page.locator('[data-copy="ask-r"]').first.click()
            page.wait_for_timeout(250)
            print("copy toast:", page.locator("#toast.show").count(), page.inner_text("#toast"))
            page.screenshot(path=str(out / "desktop-05-receipt-toast.png"))

            # open the alternatives <details>
            page.click(".alts summary")
            page.wait_for_timeout(150)
            page.screenshot(path=str(out / "desktop-06-receipt-alts.png"), full_page=True)

            # states
            page.goto(base + "/?state=error", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-07-state-error.png"))
            page.goto(base + "/?state=empty", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-08-state-empty.png"))
            page.goto(base + "/category/products-electronics-networking", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-09-category.png"), full_page=True)
            page.goto(base + "/status", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-10-status.png"), full_page=True)

            # /chat — sample-room.txt 1-click local receipt
            page.goto(base + "/chat", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-11-chat.png"))
            net_before = []
            page.on("request", lambda r: net_before.append(r.url))
            page.click("#chat-sample-btn")
            page.wait_for_selector("#chat-receipt", timeout=30_000)
            page.wait_for_timeout(400)
            print("chat status:", page.inner_text("#chat-status"))
            print("chat requests after click:", [u.replace(base, "") for u in net_before])
            page.screenshot(path=str(out / "desktop-12-chat-receipt.png"), full_page=True)
            ctx.close()

            # ---------------- mobile 390×844 @2x ----------------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            m = mctx.new_page()
            m.set_default_timeout(90_000)
            m.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
            m.on("console", lambda c: errors.append(f"mobile console.{c.type}: {c.text}") if c.type == "error" else None)
            m.goto(base + "/", wait_until="networkidle")
            overflow_home = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.screenshot(path=str(out / "mobile-01-home.png"))
            m.screenshot(path=str(out / "mobile-02-home-full.png"), full_page=True)

            # sample 1 on mobile → 보관 → home vault
            m.goto(base + "/sample/1", wait_until="networkidle")
            m.locator("article.receipt [data-vault-save]").first.scroll_into_view_if_needed()
            m.locator("article.receipt [data-vault-save]").first.tap()
            m.wait_for_timeout(250)
            m.goto(base + "/", wait_until="networkidle")
            m.wait_for_function("document.querySelectorAll('#vault-list .vault-item').length > 0", timeout=15_000)
            m.locator("#vault").scroll_into_view_if_needed()
            m.screenshot(path=str(out / "mobile-11-vault.png"))
            m.goto(base + "/", wait_until="networkidle")

            # paste via the form on mobile
            m.fill("#text", "공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아.")
            m.click("#sleuth-submit")
            m.wait_for_load_state("networkidle")
            fold = m.evaluate("""() => {
              const rec = document.querySelector('article.receipt');
              const fa = document.querySelector('.fold-actions');
              const head = document.querySelector('.site-head');
              if (!rec || !fa) return null;
              return {headerH: Math.round(head.getBoundingClientRect().height),
                      receiptFirstBlockPx: Math.round(fa.getBoundingClientRect().bottom - rec.getBoundingClientRect().top),
                      foldBottomInViewport: Math.round(fa.getBoundingClientRect().bottom),
                      viewportH: window.innerHeight};
            }""")
            print("mobile first fold:", fold)
            m.screenshot(path=str(out / "mobile-03-receipt-top.png"))
            m.screenshot(path=str(out / "mobile-04-receipt-full.png"), full_page=True)
            overflow_receipt = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")

            # mobile copy toast
            m.locator('[data-copy="ask-r"]').first.scroll_into_view_if_needed()
            m.locator('[data-copy="ask-r"]').first.tap()
            m.wait_for_timeout(250)
            print("mobile toast:", m.locator("#toast.show").count(), m.inner_text("#toast"))
            m.screenshot(path=str(out / "mobile-05-receipt-actions.png"))

            # empty state page (no matched brand via POST)
            m.goto(base + "/", wait_until="networkidle")
            m.fill("#text", "오늘 점심은 김치찌개가 맛있었어")
            m.click("#sleuth-submit")
            m.wait_for_load_state("networkidle")
            overflow_empty = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.screenshot(path=str(out / "mobile-06-empty-match.png"))

            m.goto(base + "/category/products-electronics-networking", wait_until="networkidle")
            overflow_cat = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.screenshot(path=str(out / "mobile-07-category.png"))

            # /chat on mobile — sample-room.txt
            m.goto(base + "/chat", wait_until="networkidle")
            m.screenshot(path=str(out / "mobile-08-chat.png"))
            m.locator("#chat-sample-btn").scroll_into_view_if_needed()
            m.locator("#chat-sample-btn").tap()
            m.wait_for_selector("#chat-receipt", timeout=30_000)
            m.wait_for_timeout(400)
            overflow_chat = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.evaluate("window.scrollTo(0, document.querySelector('#chat-receipt').getBoundingClientRect().top + window.scrollY - 8)")
            m.wait_for_timeout(200)
            m.screenshot(path=str(out / "mobile-09-chat-receipt.png"))
            m.screenshot(path=str(out / "mobile-10-chat-receipt-full.png"), full_page=True)

            m.goto(base + "/status", wait_until="networkidle")
            overflow_status = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.screenshot(path=str(out / "mobile-12-status.png"))

            # touch target audit: every button/link/control inside main should be >= 44px tall
            small = m.evaluate("""() => {
              const bad = [];
              document.querySelectorAll('main button, main .btn, main summary, main .sample-tab, .nav a, main .mode-tab').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.height > 0 && r.height < 43.5) bad.push((el.textContent || '').trim().slice(0, 24) + ':' + Math.round(r.height));
              });
              return bad;
            }""")
            print("touch targets <44px:", small or "none")
            print("mobile overflow → home:", overflow_home, "receipt:", overflow_receipt,
                  "empty:", overflow_empty, "category:", overflow_cat, "chat:", overflow_chat,
                  "status:", overflow_status)
            mctx.close()
            browser.close()
            print("js errors:", errors or "none")
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    print("screenshots written to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
