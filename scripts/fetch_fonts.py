#!/usr/bin/env python3
"""Fetch the Korean Noto fonts used by the Open Graph card renderer (server/og.py).

  python3 scripts/fetch_fonts.py

Downloads the variable TTFs from the google/fonts repository (SIL Open Font License)
into assets/fonts/ so the hosted build can draw Korean text in /og/*.png without
installing system packages. Runs during the Render build step; safe to run locally.

The script never fails the build: if every mirror is unreachable it prints a warning
and exits 0 (og.py then falls back to whatever font the host has).
"""
from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"

# Target file name -> candidate URLs (tried in order, then mirrors)
FONTS = {
    "NotoSansKR-VF.ttf": [
        "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanskr/NotoSansKR%5Bwght%5D.ttf",
        "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/notosanskr/NotoSansKR%5Bwght%5D.ttf",
    ],
    "NotoSerifKR-VF.ttf": [
        "https://raw.githubusercontent.com/google/fonts/main/ofl/notoserifkr/NotoSerifKR%5Bwght%5D.ttf",
        "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/notoserifkr/NotoSerifKR%5Bwght%5D.ttf",
    ],
}
MIN_BYTES = 1_000_000
TIMEOUT = 90


def fetch(name: str, urls: list[str]) -> bool:
    dest = FONT_DIR / name
    if dest.is_file() and dest.stat().st_size >= MIN_BYTES:
        print(f"[fonts] {name} already present ({dest.stat().st_size:,} bytes)")
        return True
    tmp = dest.with_suffix(dest.suffix + ".part")
    for url in urls:
        try:
            print(f"[fonts] downloading {name} ← {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "weekly-flip-radio-build/1.0"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                data = r.read()
            if len(data) < MIN_BYTES:
                print(f"[fonts] too small ({len(data)} bytes), trying next mirror", file=sys.stderr)
                continue
            tmp.write_bytes(data)
            tmp.replace(dest)
            print(f"[fonts] saved {name} ({len(data):,} bytes)")
            return True
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"[fonts] failed {url}: {e}", file=sys.stderr)
    try:
        tmp.unlink()
    except OSError:
        pass
    return False


def main() -> int:
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for name, urls in FONTS.items():
        if fetch(name, urls):
            ok += 1
    if ok == 0:
        print("[fonts] WARNING: no font could be fetched; OG cards will use a fallback font", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
