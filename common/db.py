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

# Tables that hold only public GenRank.com responses.
# The collector's private working tables (API call log, ETag body cache) are never seeded.
PUBLIC_TABLES = ("runs", "categories", "tracked_categories", "category_snapshots", "rankings",
                 "flips", "entity_overviews", "category_history", "question_results", "category_citations",
                 # v3 public aggregates (computed by collector from the public API responses above)
                 "category_citation_surfaces", "category_citation_types", "matrix_cells",
                 "source_surfaces", "source_types", "source_domains", "panel_models",
                 "empirical_baselines", "exclusive_brands", "surface_fingerprints",
                 "blindspot_rates", "domain_stats", "domain_bias", "findings_snapshot")
PUBLIC_META_KEYS = ("latest_completed_week",)

# Columns added to v2 tables after the first release (applied to existing stores on init_db)
_COLUMN_MIGRATIONS = (
    ("question_results", "category_key", "TEXT"),
    ("question_results", "categories_json", "TEXT"),
    ("category_citations", "models", "INTEGER"),
    ("category_citations", "by_model_json", "TEXT"),
    # v4: per-question condition counts for the 「AI 맹점 채우기」 2-turn loop (0 API calls)
    ("empirical_baselines", "cond_blind_n", "INTEGER"),
    ("empirical_baselines", "cond_price_n", "INTEGER"),
    ("empirical_baselines", "cond_taste_n", "INTEGER"),
    ("empirical_baselines", "cond_use_n", "INTEGER"),
)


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
    for table, col, decl in _COLUMN_MIGRATIONS:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if cols and col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    conn.commit()


def _load_seed(seed_path: str | pathlib.Path | None = None) -> dict | None:
    source = pathlib.Path(seed_path or os.environ.get("WFR_SEED") or SEED_PATH)
    if not source.is_file():
        return None
    try:
        return json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _insert_seed(conn: sqlite3.Connection, seed: dict) -> int:
    tables = seed.get("tables") or {}
    written = 0
    with conn:
        for table in PUBLIC_TABLES:
            rows = tables.get(table) or []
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
    return written


def seed_database(path: str | None = None, seed_path: str | pathlib.Path | None = None,
                  force: bool = False) -> bool:
    """Materialize a SQLite store from the public seed JSON when the target has no data yet.

    Used by hosted deployments whose disk is ephemeral (Render free instance): the repo only
    carries seed/flips.seed.json (public tables only), so the first boot rebuilds data/flips.db.
    Returns True when rows were written. Existing stores with categories are left untouched.
    """
    target = db_path(path)
    seed = _load_seed(seed_path)
    if seed is None:
        return False
    conn = connect(target)
    try:
        init_db(conn)
        if not force:
            if conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]:
                return False
        return _insert_seed(conn, seed) > 0
    finally:
        conn.close()


def memory_from_seed(seed_path: str | pathlib.Path | None = None) -> sqlite3.Connection:
    """In-memory SQLite copy built straight from the public seed (fallback when the DB fails)."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    seed = _load_seed(seed_path)
    if seed is not None:
        _insert_seed(conn, seed)
    return conn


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
