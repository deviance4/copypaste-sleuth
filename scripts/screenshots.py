#!/usr/bin/env python3
"""Takes desktop/mobile screenshots of the local SSR server with headless Chromium.

  python3 scripts/screenshots.py [--port 8799] [--out docs/screenshots]

Requires: pip install playwright && python3 -m playwright install chromium
Starts server/app.py on 127.0.0.1, exercises the player and the subscribe form,
saves PNGs into docs/screenshots/, then stops the server.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent


def wait_for(url: str, timeout: float = 15.0) -> None:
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
    base = f"http://127.0.0.1:{args.port}"

    proc = subprocess.Popen([sys.executable, str(ROOT / "server" / "app.py"), "--port", str(args.port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for(base + "/healthz")
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            errors = []

            # ---------------- desktop 1440×900 ----------------
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            page.goto(base + "/", wait_until="networkidle")
            page.screenshot(path=str(out / "01-home-desktop-fold.png"))
            page.screenshot(path=str(out / "02-home-desktop-full.png"), full_page=True)

            # player: play 3.5 s, captions must advance to the 공유기 line
            page.click("#play")
            page.wait_for_timeout(3500)
            now_text = page.inner_text("#now-line")
            active = page.locator(".cue.active").count()
            clock = page.inner_text("#clock-now")
            page.screenshot(path=str(out / "03-home-desktop-playing.png"))
            print("desktop play → clock:", clock, "| active cues:", active, "| now:", now_text[:40])

            # seek: click the 3rd cue (스피커 line) → caption switches immediately
            cues = page.locator(".cue-seek")
            cues.nth(2).click()
            page.wait_for_timeout(600)
            print("desktop seek → now:", page.inner_text("#now-line")[:50])
            page.click("#play")  # pause

            # subscribe flow (no JS needed): check two categories, submit, cookie set, banner shown
            page.locator('input[name="cat"][value="content-gaming-console"]').check()
            page.locator('input[name="cat"][value="products-pets-cat-food"]').check()
            page.click(".subs-form .btn")
            page.wait_for_load_state("networkidle")
            print("subscribe → saved banner:", page.locator(".notice-ok").count(),
                  "| cookie has key:", "content-gaming-console" in (page.context.cookies()[0]["value"] if page.context.cookies() else ""))
            page.goto(base + "/?only=subs", wait_until="networkidle")
            page.screenshot(path=str(out / "04-home-desktop-my-subs.png"), full_page=True)
            print("only=subs → flips shown:", page.locator("li.flip").count(),
                  "| quiet list:", page.locator(".quiet").count())

            # category page + status page (desktop)
            page.goto(base + "/category/products-electronics-networking", wait_until="networkidle")
            page.screenshot(path=str(out / "05-category-desktop.png"), full_page=True)
            page.goto(base + "/status", wait_until="networkidle")
            page.screenshot(path=str(out / "06-status-desktop.png"), full_page=True)
            ctx.close()

            # ---------------- mobile 390×844 @2x ----------------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            m = mctx.new_page()
            m.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
            m.goto(base + "/", wait_until="networkidle")
            m.screenshot(path=str(out / "07-home-mobile-fold.png"))
            m.screenshot(path=str(out / "08-home-mobile-full.png"), full_page=True)
            m.click("#play")
            m.wait_for_timeout(2500)
            m.screenshot(path=str(out / "09-home-mobile-playing.png"))
            overflow = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            print("mobile horizontal overflow:", overflow, "| mobile now:", m.inner_text("#now-line")[:40])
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
