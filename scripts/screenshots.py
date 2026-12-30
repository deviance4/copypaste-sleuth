#!/usr/bin/env python3
"""Takes desktop/mobile screenshots of 복붙 감별소 v5 with headless Chromium (Playwright).

  python3 scripts/screenshots.py [--port 8799] [--out docs/screenshots]
  python3 scripts/screenshots.py --url https://copypaste-sleuth.onrender.com   # live deployment

Exercises: v5 first screen (질문 1줄+행동 1줄 → 입력창 → 검거하기 → 샘플 4칩 → 근거 원재료 티커),
sample receipt (「근거 원재료」 성분표+제목 → AI 맹점 → next-loop 3단 루프 · 자동 보관), friend-reply 맹점 보강 확인,
empty match 다시 붙여넣기 폼, 내 검거함(개인 기준선), states, category, /baseline, /question, /chat, /status#gallery,
at 1440×900 (13장) and 390×844@2x (13장) = 26 PNGs, plus docs/v5-metrics.json (first-fold px 실측).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAMPLE1 = ("공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아.\n"
           "AI 답변으로 정확하지 않은 정보가 포함될 수 있어요.")
NO_BRAND = "오늘 점심은 김치찌개가 맛있었어"
REPLY = "단점은 배터리가 짧고 발열이 좀 있어. 가격은 8만원대이고 가성비는 괜찮더라."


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


MOBILE_FOLD_JS = """() => {
  const q = (s) => document.querySelector(s);
  const rect = (el) => el ? el.getBoundingClientRect() : null;
  const px = (v) => (v == null ? null : Math.round(v));
  const head = q('.site-head'), h1 = q('.hook-title'), act = q('.hook-action');
  const ta = q('#text'), sub = q('#sleuth-submit'), tabs = q('.sample-tabs');
  const tick = q('.fact-ticker'), s1 = q('.samples article.receipt');
  const doc = document.documentElement;
  const out = {
    viewportH: window.innerHeight, viewportW: window.innerWidth,
    headerH: px(rect(head)?.height), h1Top: px(rect(h1)?.top), h1Bottom: px(rect(h1)?.bottom),
    actionBottom: px(rect(act)?.bottom),
    textareaTop: px(rect(ta)?.top), textareaH: px(rect(ta)?.height),
    submitTop: px(rect(sub)?.top), submitH: px(rect(sub)?.height), submitBottom: px(rect(sub)?.bottom),
    samplesTop: px(rect(tabs)?.top), samplesBottom: px(rect(tabs)?.bottom),
    tickerTop: px(rect(tick)?.top), tickerBottom: px(rect(tick)?.bottom),
    sample1ReceiptTop: px(rect(s1)?.top),
    overflowX: doc.scrollWidth > window.innerWidth + 1,
    tickerText: tick ? tick.innerText.trim() : "",
    hookText: q('.hook') ? q('.hook').innerText.trim() : "",
  };
  return out;
}"""

RECEIPT_FOLD_JS = """() => {
  const q = (s) => document.querySelector(s);
  const px = (v) => (v == null ? null : Math.round(v));
  const rec = q('article.receipt'); const nl = q('.next-loop'); const st = q('.stamp');
  const mix = q('.origin-mix'); const bl = q('.blindspot-line'); const ld = q('.ledger-details');
  const doc = document.documentElement;
  return {
    headerH: px(q('.site-head')?.getBoundingClientRect().height),
    receiptTop: px(rec?.getBoundingClientRect().top),
    stampTop: px(st?.getBoundingClientRect().top), stampBottom: px(st?.getBoundingClientRect().bottom),
    originMixTop: px(mix?.getBoundingClientRect().top), originMixBottom: px(mix?.getBoundingClientRect().bottom),
    originMixH: px(mix?.getBoundingClientRect().height),
    originMixTitles: document.querySelectorAll('.origin-mix-titles li').length,
    originMixLine: (q('.origin-mix-line')?.innerText || '').trim(),
    blindspotTop: px(bl?.getBoundingClientRect().top), blindspotBottom: px(bl?.getBoundingClientRect().bottom),
    nextLoopTop: px(nl?.getBoundingClientRect().top), nextLoopBottom: px(nl?.getBoundingClientRect().bottom),
    nextLoopH: px(nl?.getBoundingClientRect().height),
    ledgerTop: px(ld?.getBoundingClientRect().top),
    overflowX: doc.scrollWidth > window.innerWidth + 1,
    hasAutoVault: !!q('[data-auto-vault]'),
    autoVaultState: (q('#auto-vault-state')?.innerText || '').trim(),
  };
}"""

TOUCH_JS = """() => {
  const bad = [];
  document.querySelectorAll('button, .btn, summary, .nav a, .sample-tab, .pager a').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.height > 0 && r.width > 0 && r.height < 43.5) bad.push((el.textContent || el.tagName).trim().slice(0, 28) + ':' + Math.round(r.height));
  });
  return bad;
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    ap.add_argument("--url", default="", help="capture the live deployment instead of a local server")
    ap.add_argument("--metrics", default=str(ROOT / "docs" / "v5-metrics.json"))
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
    metrics: dict = {"base": base}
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

            page.goto(base + "/sample/1", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-03-sample-receipt.png"), full_page=True)

            # paste sample 1 via the real form → /r/{id} (auto-vault saves it locally)
            page.goto(base + "/", wait_until="networkidle")
            page.fill("#text", SAMPLE1)
            page.click("#sleuth-submit")
            page.wait_for_load_state("networkidle")
            receipt_url = page.url
            metrics["desktopReceiptUrl"] = receipt_url
            page.screenshot(path=str(out / "desktop-04-pasted-receipt.png"), full_page=True)
            print("POST →", receipt_url[:110])

            # copy button → toast → reply details opens; share button → navigator.share or clipboard fallback
            page.locator('[data-copy="blind-ask-r"]').first.click()
            page.wait_for_timeout(300)
            print("copy toast:", page.locator("#toast.show").count(), page.inner_text("#toast"))
            page.locator('[data-share="blind-ask-r"]').first.click()
            page.wait_for_timeout(300)
            print("share toast:", page.locator("#toast.show").count(), page.inner_text("#toast"))

            # friend reply → 맹점 보강 확인
            page.fill("#reply-r", REPLY)
            page.locator(".reply-form button[type=submit]").first.click()
            page.wait_for_url("**/r/*?parent=*")
            page.wait_for_load_state("networkidle")
            metrics["desktopReplyUrl"] = page.url
            page.screenshot(path=str(out / "desktop-05-reply-check.png"))
            reply_text = page.inner_text("body")
            print("reply check has fixed line:", "단정하지 않습니다" in reply_text)

            # back to original receipt → open the alternatives <details>
            page.goto(receipt_url, wait_until="networkidle")
            page.click(".alts summary")
            page.wait_for_timeout(150)
            page.screenshot(path=str(out / "desktop-06-receipt-alts.png"), full_page=True)

            page.goto(base + "/?state=error", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-07-state-error.png"))
            page.goto(base + "/?state=empty", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-08-state-empty.png"))
            page.goto(base + "/category/products-electronics-networking", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-09-category.png"), full_page=True)
            page.goto(base + "/status", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-10-status.png"), full_page=True)
            page.goto(base + "/chat", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-11-chat.png"))
            page.click("#chat-sample-btn")
            page.wait_for_selector("#chat-receipt", timeout=30_000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / "desktop-12-chat-receipt.png"), full_page=True)
            page.goto(base + "/question/running-shoes-beginners-ko", wait_until="networkidle")
            page.screenshot(path=str(out / "desktop-13-question.png"))
            ctx.close()

            # ---------------- mobile 390×844 @2x ----------------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            m = mctx.new_page()
            m.set_default_timeout(90_000)
            m.on("pageerror", lambda e: errors.append(f"mobile pageerror: {e}"))
            m.on("console", lambda c: errors.append(f"mobile console.{c.type}: {c.text}") if c.type == "error" else None)
            m.goto(base + "/", wait_until="networkidle")
            fold = m.evaluate(MOBILE_FOLD_JS)
            metrics["mobileHomeFold"] = fold
            m.screenshot(path=str(out / "mobile-00-home-first-fold.png"))
            m.screenshot(path=str(out / "mobile-01-home-full.png"), full_page=True)
            print("mobile home fold:", json.dumps(fold, ensure_ascii=False))

            m.goto(base + "/sample/1", wait_until="networkidle")
            m.screenshot(path=str(out / "mobile-02-sample-receipt-top.png"))

            # paste sample 1 via the form → /r/{id} auto-vault
            m.goto(base + "/", wait_until="networkidle")
            m.fill("#text", SAMPLE1)
            m.click("#sleuth-submit")
            m.wait_for_load_state("networkidle")
            rfold = m.evaluate(RECEIPT_FOLD_JS)
            metrics["mobileReceiptFold"] = rfold
            m.screenshot(path=str(out / "mobile-03-receipt-top.png"))
            m.screenshot(path=str(out / "mobile-05-receipt-full.png"), full_page=True)
            print("mobile receipt fold:", json.dumps(rfold, ensure_ascii=False))
            touch_receipt = m.evaluate(TOUCH_JS)
            metrics["mobileTouchTargetsReceipt"] = touch_receipt

            # reply → 맹점 보강 확인
            m.locator("details.reply-check summary").first.tap()
            m.fill("#reply-r", REPLY)
            m.locator(".reply-form button[type=submit]").first.tap()
            m.wait_for_url("**/r/*?parent=*")
            m.wait_for_load_state("networkidle")
            metrics["mobileReplyUrl"] = m.url
            m.screenshot(path=str(out / "mobile-04-reply-check.png"))

            # vault on home (auto-saved) — includes the personal baseline line
            m.goto(base + "/", wait_until="networkidle")
            m.wait_for_function("document.querySelectorAll('#vault-list .vault-item').length > 0", timeout=15_000)
            m.wait_for_timeout(300)
            metrics["vaultBaselineText"] = m.evaluate("document.getElementById('vault-baseline')?.innerText || ''")
            m.locator("#vault").scroll_into_view_if_needed()
            m.wait_for_timeout(250)
            m.screenshot(path=str(out / "mobile-07-vault.png"))

            # empty match (no brand) → 다시 붙여넣기 form
            m.goto(base + "/", wait_until="networkidle")
            m.fill("#text", NO_BRAND)
            m.click("#sleuth-submit")
            m.wait_for_load_state("networkidle")
            metrics["mobileEmptyMatchUrl"] = m.url
            m.screenshot(path=str(out / "mobile-06-empty-match.png"))

            m.goto(base + "/category/products-electronics-networking", wait_until="networkidle")
            m.screenshot(path=str(out / "mobile-08-category.png"))
            m.goto(base + "/chat", wait_until="networkidle")
            m.screenshot(path=str(out / "mobile-09-chat.png"))
            m.locator("#chat-sample-btn").scroll_into_view_if_needed()
            m.locator("#chat-sample-btn").tap()
            m.wait_for_selector("#chat-receipt", timeout=30_000)
            m.wait_for_timeout(400)
            m.evaluate("window.scrollTo(0, document.querySelector('#chat-receipt').getBoundingClientRect().top + window.scrollY - 8)")
            m.wait_for_timeout(200)
            m.screenshot(path=str(out / "mobile-10-chat-receipt.png"))

            m.goto(base + "/status#gallery", wait_until="networkidle")
            m.wait_for_timeout(300)
            m.evaluate("document.querySelector('#gallery').scrollIntoView()")
            m.wait_for_timeout(300)
            m.screenshot(path=str(out / "mobile-11-status-gallery.png"))

            m.goto(base + "/baseline", wait_until="networkidle")
            m.screenshot(path=str(out / "mobile-12-baseline.png"))

            # touch target audit on home (fresh load, no scroll)
            m.goto(base + "/", wait_until="networkidle")
            touch_home = m.evaluate(TOUCH_JS)
            metrics["mobileTouchTargetsHome"] = touch_home
            overflow = m.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            metrics["mobileHomeOverflow"] = overflow
            print("touch targets <44px home:", touch_home or "none", "receipt:", touch_receipt or "none")
            print("mobile overflow home:", overflow)
            mctx.close()
            browser.close()
            print("js errors:", errors or "none")
            metrics["jsErrors"] = errors
        out_json = pathlib.Path(args.metrics)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        print("metrics written to", out_json)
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
