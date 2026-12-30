#!/usr/bin/env python3
"""Generate the PWA icons (192×192 · 512×512 PNG) for 복붙 감별소 — 감열지 영수증 톤.

  python3 scripts/make_icons.py            # → server/static/icon-192.png · icon-512.png

Same palette and fonts as server/og.py (paper #FBF8F1 · ink #161513 · red stamp #C22B2B).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import og  # noqa: E402

PAPER = og.PAPER
INK = og.INK
RED = og.RED
RULE = og.RULE


def make_icon(size: int) -> "og.Image.Image":
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (size, size), PAPER)
    d = ImageDraw.Draw(img)
    pad = max(10, size // 18)
    # receipt header bar
    d.rectangle([0, 0, size, max(6, size // 40)], fill=INK)
    # dashed rule
    y = int(size * 0.16)
    x = pad
    dash = max(4, size // 40)
    while x < size - pad:
        d.line([(x, y), (min(x + dash, size - pad), y)], fill=RULE, width=max(1, size // 160))
        x += dash * 2
    # red double-border stamp (rotated) with 원재료
    stamp_label = "원재료"
    f_label = og._font(og.SERIF, int(size * 0.17))
    f_sub = og._font(og.SANS, int(size * 0.075))
    layer_w, layer_h = int(size * 0.78), int(size * 0.48)
    layer = Image.new("RGBA", (layer_w, layer_h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    bw = max(4, size // 48)
    ld.rectangle([bw, bw, layer_w - bw - 1, layer_h - bw - 1], outline=RED + (255,), width=bw)
    ld.rectangle([bw * 2 + 2, bw * 2 + 2, layer_w - bw * 2 - 3, layer_h - bw * 2 - 3],
                 outline=RED + (255,), width=max(1, bw // 3))
    lw = ld.textlength(stamp_label, font=f_label)
    ld.text(((layer_w - lw) / 2, int(layer_h * 0.16)), stamp_label, font=f_label, fill=RED + (255,))
    sub = "감별 도장"
    sw = ld.textlength(sub, font=f_sub)
    ld.text(((layer_w - sw) / 2, int(layer_h * 0.62)), sub, font=f_sub, fill=RED + (255,))
    layer = layer.rotate(6, expand=True, resample=Image.BICUBIC)
    img.paste(layer, (int((size - layer.width) / 2), int(size * 0.20)), layer)
    # barcode at the bottom
    by = int(size * 0.80)
    bh = int(size * 0.11)
    bx = pad
    i = 0
    while bx < size - pad:
        w = max(1, (i * 7 + 3) % (max(2, size // 96)))
        d.rectangle([bx, by, bx + w, by + bh], fill=INK)
        bx += w + max(2, size // 90)
        i += 1
    return img


def main() -> int:
    if not og._HAS_PIL:
        print("[icons] Pillow is required", file=sys.stderr)
        return 2
    out_dir = ROOT / "server" / "static"
    for size in (192, 512):
        icon = make_icon(size)
        path = out_dir / f"icon-{size}.png"
        icon.save(path, format="PNG", optimize=True)
        print(f"[icons] wrote {path} ({path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
