#!/usr/bin/env python3
"""Build seed/flips.seed.json — the public-only snapshot hosted deployments boot from.

  python3 scripts/build_public_seed.py [--db data/flips.db] [--out seed/flips.seed.json]

Only the public GenRank.com API v2 responses and the generated episode are copied:
  runs · categories · tracked_categories · category_snapshots · rankings · flips ·
  entity_overviews · category_history · episodes
The collector's working tables (API call log, ETag body cache) never leave the machine,
and the output is scanned for key material, e-mail addresses, phone numbers and auth
headers before it is written. Exits non-zero if anything looks sensitive.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402

FORMAT = "wfr-public-seed-v1"

# Patterns are assembled from parts so that a secret-prefix scan of the repo finds no hits in this file.
_LEAK_PATTERNS = (
    ("api key prefix", re.compile("gr" + "k_" + r"[A-Za-z0-9_\-]{8,}")),
    ("bearer header", re.compile(r"Authorization\s*:\s*Bearer", re.I)),
    ("e-mail", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    # Phone numbers stand alone (not embedded in a UUID such as 5a088358-2065-441f-…)
    ("phone", re.compile(r"(?<![0-9A-Za-z\-])(?:01[016789]|0[2-9]\d)[-. ]?\d{3,4}[-. ]?\d{4}(?![0-9A-Za-z\-])")),
    ("resident number", re.compile(r"(?<!\d)\d{6}-\d{7}(?!\d)")),
)


def _rows(conn: sqlite3.Connection, table: str) -> list[dict]:
    cur = conn.execute(f"SELECT * FROM {table} ORDER BY rowid")
    return [dict(r) for r in cur.fetchall()]


def build(conn: sqlite3.Connection) -> dict:
    conn.row_factory = sqlite3.Row
    tables = {}
    for table in dbm.PUBLIC_TABLES:
        tables[table] = _rows(conn, table)
    meta = {}
    for key in dbm.PUBLIC_META_KEYS:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        if row is not None:
            meta[key] = row["value"]
    return {
        "format": FORMAT,
        "note": ("Public GenRank.com API v2 responses and the generated 60-second episode only. "
                 "Collector working tables (API call log, ETag cache) are not included."),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "weeks": sorted({t["week_start"] for t in tables["episodes"]}),
        "tables": tables,
        "meta": meta,
    }


def scan_leaks(text: str) -> list[str]:
    hits = []
    for label, rx in _LEAK_PATTERNS:
        for m in rx.finditer(text):
            start = max(0, m.start() - 24)
            snippet = text[start:m.end() + 24].replace("\n", " ")
            hits.append(f"{label}: …{snippet}…")
            if len(hits) >= 20:
                return hits
    return hits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the public-only seed JSON")
    ap.add_argument("--db", default=str(dbm.DEFAULT_DB))
    ap.add_argument("--out", default=str(dbm.SEED_PATH))
    args = ap.parse_args(argv)

    if not Path(args.db).is_file():
        print(f"[seed] source db missing: {args.db}", file=sys.stderr)
        return 2
    conn = sqlite3.connect(args.db)
    try:
        seed = build(conn)
    finally:
        conn.close()

    payload = json.dumps(seed, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    hits = scan_leaks(payload)
    if hits:
        print(f"[seed] refused: {len(hits)} sensitive-looking match(es)", file=sys.stderr)
        for h in hits:
            print("  - " + h, file=sys.stderr)
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(payload, encoding="utf-8")
    counts = ", ".join(f"{t}={len(seed['tables'][t])}" for t in dbm.PUBLIC_TABLES)
    print(f"[seed] wrote {out} ({len(payload.encode('utf-8')):,} bytes) — {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
