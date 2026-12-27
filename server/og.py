"""Open Graph cards (1200×630 PNG) drawn with Pillow — editorial radio look."""
from __future__ import annotations

import io
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PAPER = (244, 239, 230)
INK = (28, 25, 23)
INK_SOFT = (74, 67, 59)
RULE = (207, 197, 180)
ACCENT = (180, 71, 42)

# Noto CJK KR fonts: set WFR_FONT_DIR, or drop the .ttf files in any folder under
# /usr/share/fonts (Debian/Ubuntu) or /Library/Fonts (macOS).
_FONT_ROOTS = (os.environ.get("WFR_FONT_DIR") or "", "/usr/share/fonts/opentype/noto",
               "/usr/share/fonts/truetype/noto", "/usr/share/fonts/noto-cjk", "/usr/share/fonts/truetype",
               "/usr/share/fonts/opentype", "/usr/share/fonts", "/Library/Fonts", "/System/Library/Fonts")


def _find_font(*names: str) -> str:
    roots = [Path(r) for r in _FONT_ROOTS if r and Path(r).is_dir()]
    for name in names:
        for root in roots:
            direct = root / name
            if direct.is_file():
                return str(direct)
        for root in roots:
            hits = sorted(root.rglob(name))
            if hits:
                return str(hits[0])
    return names[0]


SERIF = _find_font("NotoSerifCJKkr-Regular.ttf", "NotoSerifCJKkr-Regular.otf", "NotoSerifCJK-Regular.ttc", "NotoSerifKR-Regular.otf")
SANS = _find_font("NotoSansCJKkr-Regular.ttf", "NotoSansCJKkr-Regular.otf", "NotoSansCJK-Regular.ttc", "NotoSansKR-Regular.otf")
MONO = _find_font("NotoSansMonoCJKkr-Regular.ttf", "NotoSansMonoCJKkr-Regular.otf", "NotoSansMonoCJK-Regular.ttc")

W, H = 1200, 630


@lru_cache(maxsize=64)
def _font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for para in (text or "").split("\n"):
        cur = ""
        for ch in para:
            trial = cur + ch
            if draw.textlength(trial, font=font) <= max_width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    return lines


def _fit_title(draw, text: str, max_width: int, max_lines: int = 3, start: int = 76, minimum: int = 40):
    for size in range(start, minimum - 1, -4):
        font = _font(SERIF, size)
        lines = _wrap(draw, text, font, max_width)
        if len(lines) <= max_lines:
            return font, lines, size
    font = _font(SERIF, minimum)
    return font, _wrap(draw, text, font, max_width)[:max_lines], minimum


@lru_cache(maxsize=128)
def render_card(kicker: str, title: str, sub: str, week_label: str, footer: str = "출처: GenRank.com") -> bytes:
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    pad = 64

    # masthead: nameplate + week on the right
    d.rectangle([0, 0, W, 14], fill=INK)
    d.text((pad, 44), "WEEKLY FLIP RADIO", font=_font(MONO, 24), fill=INK)
    wk = week_label or ""
    wlen = d.textlength(wk, font=_font(MONO, 22))
    d.text((W - pad - wlen, 46), wk, font=_font(MONO, 22), fill=INK_SOFT)
    d.line([pad, 92, W - pad, 92], fill=INK, width=2)
    d.line([pad, 98, W - pad, 98], fill=RULE, width=1)

    # kicker (terracotta)
    d.text((pad, 126), kicker[:60], font=_font(MONO, 24), fill=ACCENT)

    # title
    font, lines, size = _fit_title(d, title, W - pad * 2)
    y = 176
    for ln in lines:
        d.text((pad, y), ln, font=font, fill=INK)
        y += int(size * 1.28)

    # sub line
    if sub:
        sf = _font(SANS, 26)
        sub_lines = _wrap(d, sub, sf, W - pad * 2)[:2]
        y = max(y + 14, 448)
        for ln in sub_lines:
            if y > 540:
                break
            d.text((pad, y), ln, font=sf, fill=INK_SOFT)
            y += 36

    # footer band
    d.line([pad, H - 96, W - pad, H - 96], fill=RULE, width=2)
    d.rectangle([pad, H - 66, pad + 10, H - 30], fill=ACCENT)
    d.text((pad + 24, H - 68), footer, font=_font(MONO, 26), fill=INK)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
