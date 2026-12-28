"""복붙 감별소 — Open Graph 카드 (1200×630 PNG, Pillow로 그림).

감열지 영수증 톤: 종이 바탕 · 점선 구분선 · 빨간 검거 도장 · 고정폭 출처 줄.
페이지 종류마다 og.render_card(...)를 다른 인자로 호출해 서로 다른 이미지를 만든다
(홈 · 샘플 · 영수증 · 카테고리 · 브랜드 · 질문 · 상태).
"""
from __future__ import annotations

import io
import os
from functools import lru_cache
from pathlib import Path

try:  # Pillow is installed by requirements.txt on the web host and locally; CI tests fall back to a pure-Python PNG
    from PIL import Image, ImageDraw, ImageFont
    _HAS_PIL = True
except Exception:  # pragma: no cover - exercised only on hosts without Pillow
    Image = ImageDraw = ImageFont = None  # type: ignore[assignment]
    _HAS_PIL = False

PAPER = (251, 248, 241)
INK = (22, 21, 19)
INK_SOFT = (88, 81, 72)
RULE = (210, 200, 184)
RED = (194, 43, 43)
AMBER = (176, 110, 20)
GREEN = (34, 110, 72)
GRAY = (96, 92, 86)

STAMP_COLORS = {"red": RED, "amber": AMBER, "green": GREEN, "gray": GRAY}

_ROOT = Path(__file__).resolve().parent.parent
_FONT_ROOTS = (os.environ.get("WFR_FONT_DIR") or "", str(_ROOT / "assets" / "fonts"),
               "/usr/share/fonts/opentype/noto", "/usr/share/fonts/truetype/noto", "/usr/share/fonts/noto-cjk",
               "/usr/share/fonts/truetype", "/usr/share/fonts/opentype", "/usr/share/fonts",
               "/Library/Fonts", "/System/Library/Fonts")


def _find_font(*names: str) -> str:
    roots = [Path(r) for r in _FONT_ROOTS if r and Path(r).is_dir()]
    for name in names:
        for root in roots:
            direct = root / name
            if direct.is_file():
                return str(direct)
        for root in roots:
            try:
                hits = sorted(root.rglob(name))
            except (OSError, ValueError):
                hits = []
            if hits:
                return str(hits[0])
    return names[0]


if _HAS_PIL:
    SERIF = _find_font("NotoSerifCJKkr-Regular.ttf", "NotoSerifCJKkr-Regular.otf", "NotoSerifCJK-Regular.ttc",
                       "NotoSerifKR-Regular.otf", "NotoSerifKR-VF.ttf")
    SANS = _find_font("NotoSansCJKkr-Regular.ttf", "NotoSansCJKkr-Regular.otf", "NotoSansCJK-Regular.ttc",
                      "NotoSansKR-Regular.otf", "NotoSansKR-VF.ttf")
    MONO = _find_font("NotoSansMonoCJKkr-Regular.ttf", "NotoSansMonoCJKkr-Regular.otf", "NotoSansMonoCJK-Regular.ttc",
                      "NotoSansKR-VF.ttf", "NotoSansCJKkr-Regular.ttf", "NotoSansCJKkr-Regular.otf")
else:  # pragma: no cover
    SERIF = SANS = MONO = ""


def _fallback_png(seed_text: str) -> bytes:  # pragma: no cover - CI hosts without Pillow
    """Pure-Python 1200×630 PNG (valid bytes, distinct per card) when Pillow is unavailable."""
    import hashlib
    import struct
    import zlib
    seed = hashlib.sha256((seed_text or "card").encode("utf-8")).digest()
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw.extend(bytes(((seed[(x + y + i) % len(seed)] ^ ((x * 7 + y * 13) & 0xFF)) & 0xFF)
                         for i, x in enumerate(range(W))))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))

W, H = 1200, 630


@lru_cache(maxsize=128)
def _font(path: str, size: int):
    try:
        font = ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()
    try:
        values = []
        for ax in font.get_variation_axes() or []:
            raw_name = ax.get("name", b"")
            name = raw_name.decode("utf-8", "ignore") if isinstance(raw_name, bytes) else str(raw_name)
            lo, hi = ax.get("minimum", 0), ax.get("maximum", 1000)
            if "weight" in name.lower() or "wght" in name.lower():
                values.append(min(max(500, lo), hi))
            else:
                values.append(ax.get("default", lo))
        if values:
            font.set_variation_by_axes(values)
    except (OSError, AttributeError, ValueError):
        pass
    return font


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


def _fit(draw, text: str, font_path: str, max_width: int, max_lines: int, start: int, minimum: int):
    for size in range(start, minimum - 1, -3):
        font = _font(font_path, size)
        lines = _wrap(draw, text, font, max_width)
        if len(lines) <= max_lines:
            return font, lines, size
    font = _font(font_path, minimum)
    return font, _wrap(draw, text, font, max_width)[:max_lines], minimum


def _dashed(draw, y: int, x0: int = 60, x1: int = W - 60, dash: int = 14, gap: int = 10, width: int = 2):
    x = x0
    while x < x1:
        draw.line([(x, y), (min(x + dash, x1), y)], fill=RULE, width=width)
        x += dash + gap


def _stamp_layer(label: str, score: int | None, color: tuple[int, int, int]) -> Image.Image:
    w, h = 330, 170
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rectangle([4, 4, w - 5, h - 5], outline=color + (255,), width=6)
    d.rectangle([14, 14, w - 15, h - 15], outline=color + (255,), width=2)
    f_label = _font(SANS, 38)
    lw = d.textlength(label, font=f_label)
    d.text(((w - lw) / 2, 24), label, font=f_label, fill=color + (255,))
    if score is not None:
        f_score = _font(MONO, 64)
        stxt = f"{score}%"
        sw = d.textlength(stxt, font=f_score)
        d.text(((w - sw) / 2, 74), stxt, font=f_score, fill=color + (255,))
    return layer.rotate(6, expand=True, resample=Image.BICUBIC)


@lru_cache(maxsize=256)
def render_card(kicker: str, title: str, sub: str = "", stamp_label: str | None = None,
                stamp_score: int | None = None, stamp_color: str = "red",
                footer: str = "출처: GenRank.com · 측정 주 2026-12-27") -> bytes:
    if not _HAS_PIL:  # pragma: no cover - CI hosts without Pillow
        return _fallback_png(f"{kicker}|{title}|{sub}|{stamp_label}|{stamp_score}|{stamp_color}|{footer}")
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    pad = 60

    # 감열지 머리
    d.rectangle([0, 0, W, 12], fill=INK)
    d.text((pad, 36), "복붙 감별소", font=_font(MONO, 28), fill=INK)
    right = "검거 영수증"
    rw = d.textlength(right, font=_font(MONO, 24))
    d.text((W - pad - rw, 40), right, font=_font(MONO, 24), fill=INK_SOFT)
    _dashed(d, 84, pad, W - pad)

    has_stamp = bool(stamp_label)
    text_w = W - pad * 2 - (390 if has_stamp else 0)

    # kicker
    d.text((pad, 106), kicker[:70], font=_font(MONO, 24), fill=RED if stamp_color == "red" else INK_SOFT)

    # 제목
    font, lines, size = _fit(d, title, SERIF, text_w, 3, 66, 36)
    y = 152
    for ln in lines:
        d.text((pad, y), ln, font=font, fill=INK)
        y += int(size * 1.24)

    # 부제
    if sub:
        sf = _font(SANS, 25)
        sub_lines = _wrap(d, sub, sf, W - pad * 2)[:2]
        y = max(y + 10, H - 190)
        for ln in sub_lines:
            if y > H - 110:
                break
            d.text((pad, y), ln, font=sf, fill=INK_SOFT)
            y += 34

    # 도장
    if has_stamp:
        color = STAMP_COLORS.get(stamp_color, RED)
        layer = _stamp_layer(stamp_label, stamp_score, color)
        img.paste(layer, (W - pad - layer.width + 10, 104), layer)

    # 바코드 + 출처
    _dashed(d, H - 88, pad, W - pad)
    d.text((pad, H - 68), footer[:60], font=_font(MONO, 24), fill=INK)
    seed = f"{stamp_label or ''}{title}"
    x = W - pad - 200
    i = 0
    while x < W - pad:
        b = (ord(seed[i % len(seed)]) * (i + 7)) % 4
        wbar = 1 + b % 3
        d.rectangle([x, H - 68, x + wbar, H - 36], fill=INK)
        x += wbar + 2 + (b % 2)
        i += 1

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def receipt_stamp_color(kind: str) -> str:
    return {"suspect": "red", "partial": "amber", "natural": "green", "none": "gray"}.get(kind, "red")
