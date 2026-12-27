"""SQLite helpers shared by the collector and the SSR server (stdlib only)."""
from __future__ import annotations

import os
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "flips.db"
SCHEMA_PATH = ROOT / "collector" / "schema.sql"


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
