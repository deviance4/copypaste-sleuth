#!/usr/bin/env python3
"""Takes desktop/mobile screenshots of 복붙 감별소 with headless Chromium (Playwright).

  python3 scripts/screenshots.py [--port 8799] [--out docs/screenshots]

Starts server/app.py on 127.0.0.1 with a temp DB seeded from seed/flips.seed.json,
exercises the paste form, copy button toast, states and category pages, saves PNGs
into docs/screenshots/, then stops the server. Requires: pip install playwright.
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


def wait_for(url: str, timeout: float = 20.0) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"server did not answer at {url}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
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
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.goto(base + "/", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-01-home-fold.png"))
            page.screenshot(path=str(out / "desktop-02-home-full.png"), full_page=True)

            # sample receipt 1 (kakao) — open the dedicated sample page
            page.goto(base + "/sample/1", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-03-sample-receipt.png"), full_page=True)

            # paste a real sentence through the form
            page.goto(base + "/", wait_until="networkidle")
            page.fill("#text", "공유기는 스타벅스 아니면 모모스커피가 좋대. 러닝화는 페가수스 41 써.")
            page.click("#sleuth-submit")
            page.wait_for_load_state("networkidle")
            receipt_url = page.url
            print("POST →", receipt_url[:90])
            page.screenshot(path=str(out / "desktop-04-pasted-receipt.png"), full_page=True)

            # copy button → toast
            page.click('[data-copy="ask-r"]')
            page.wait_for_timeout(250)
            toast_visible = page.locator("#toast.show").count()
            toast_text = page.inner_text("#toast")
            print("copy toast:", toast_visible, toast_text)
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
            ctx.close()

            # ---------------- mobile 390×844 @2x ----------------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            m = mctx.new_page()
            m.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
            m.goto(base + "/", wait_until="networkidle")
            m.screenshot(path=str(out / "mobile-01-home.png"))
            overflow_home = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.screenshot(path=str(out / "mobile-02-home-full.png"), full_page=True)

            # paste via the form on mobile
            m.fill("#text", "공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아.")
            m.click("#sleuth-submit")
            m.wait_for_load_state("networkidle")
            m.screenshot(path=str(out / "mobile-03-receipt-top.png"))
            m.screenshot(path=str(out / "mobile-04-receipt-full.png"), full_page=True)
            overflow_receipt = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")

            # mobile copy toast
            m.locator('[data-copy="ask-r"]').scroll_into_view_if_needed()
            m.locator('[data-copy="ask-r"]').tap()
            m.wait_for_timeout(250)
            print("mobile toast:", m.locator("#toast.show").count(), m.inner_text("#toast"))
            m.screenshot(path=str(out / "mobile-05-receipt-actions.png"))

            # empty state page (no matched brand via POST)
            m.goto(base + "/", wait_until="networkidle")
            m.fill("#text", "오늘 점심은 김치찌개가 맛있었어")
            m.click("#sleuth-submit")
            m.wait_for_load_state("networkidle")
            m.screenshot(path=str(out / "mobile-06-empty-match.png"))
            overflow_empty = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")

            m.goto(base + "/category/products-electronics-networking", wait_until="networkidle")
            overflow_cat = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            m.screenshot(path=str(out / "mobile-07-category.png"))

            # touch target audit: every button/link inside main should be >= 44px tall
            small = m.evaluate("""() => {
              const bad = [];
              document.querySelectorAll('main button, main .btn, main summary, main .sample-tab, .nav a').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.height > 0 && r.height < 43.5) bad.push((el.textContent || '').trim().slice(0, 24) + ':' + Math.round(r.height));
              });
              return bad;
            }""")
            print("touch targets <44px:", small or "none")
            print("mobile overflow → home:", overflow_home, "receipt:", overflow_receipt,
                  "empty:", overflow_empty, "category:", overflow_cat)
            mctx.close()
            browser.close()
            print("js errors:", errors or "none")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    print("screenshots written to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
