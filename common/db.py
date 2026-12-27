"""SQLite helpers shared by the collector and the SSR server (stdlib only)."""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "flips.db"
SCHEMA_PATH = ROOT / "collector" / "schema.sql"
SEED_PATH = ROOT / "seed" / "flips.seed.json"

# Tables that hold only public GenRank.com responses and generated episodes.
# The collector's private working tables (API call log, ETag body cache) are never seeded.
PUBLIC_TABLES = ("runs", "categories", "tracked_categories", "category_snapshots", "rankings",
                 "flips", "entity_overviews", "category_history", "episodes")
PUBLIC_META_KEYS = ("latest_completed_week",)


def db_path(override: str | None = None) -> str:
    return str(override or os.environ.get("WFR_DB") or DEFAULT_DB)


def connect(path: str | None = None) -> sqlite3.Connection:
    p = db_path(path)
    parent = pathlib.Path(p).parent
    if parent and not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(sql)
    # lightweight forward migration for DB files created by an earlier build
    cols = {r[1] for r in conn.execute("PRAGMA table_info(flips)").fetchall()}
    if "runner_up_slug" not in cols:
        conn.execute("ALTER TABLE flips ADD COLUMN runner_up_slug TEXT")
    conn.commit()


def seed_database(path: str | None = None, seed_path: str | pathlib.Path | None = None,
                  force: bool = False) -> bool:
    """Materialize a SQLite store from the public seed JSON when the target has no episodes yet.

    Used by hosted deployments whose disk is ephemeral (Render free instance): the repo only
    carries seed/flips.seed.json (public tables only), so the first boot rebuilds data/flips.db.
    Returns True when rows were written. Existing stores with episodes are left untouched.
    """
    target = db_path(path)
    source = pathlib.Path(seed_path or os.environ.get("WFR_SEED") or SEED_PATH)
    if not source.is_file():
        return False
    try:
        seed = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    tables = seed.get("tables") or {}
    conn = connect(target)
    try:
        init_db(conn)
        if not force:
            if conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]:
                return False
        written = 0
        with conn:
            for table in PUBLIC_TABLES:
                rows = tables.get(table) or []
                if not rows:
                    continue
                for row in rows:
                    cols = [c for c in row.keys() if c.isidentifier()]
                    if not cols:
                        continue
                    sql = (f"INSERT OR REPLACE INTO {table} ({', '.join(cols)}) "
                           f"VALUES ({', '.join('?' for _ in cols)})")
                    conn.execute(sql, [row[c] for c in cols])
                    written += 1
            for k, v in (seed.get("meta") or {}).items():
                if k in PUBLIC_META_KEYS:
                    conn.execute(
                        "INSERT INTO meta (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, str(v)))
        return written > 0
    finally:
        conn.close()


def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    conn.commit()
