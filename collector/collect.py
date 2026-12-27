#!/usr/bin/env python3
"""GenRank.com API v2 collector — rebuilds the SQLite tables behind seed/flips.seed.json.

  GENRANK_API_KEY=… python3 collector/collect.py                   # weekly refresh (full)
  GENRANK_API_KEY=… python3 collector/collect.py --with-s4         # full + S4 (raw answers / citations)
  GENRANK_API_KEY=… python3 collector/collect.py --only-questions  # S4 only (question_results + citations)
  python3 collector/collect.py --print-plan                        # no network — print what would be called

The API key is read only from the GENRANK_API_KEY environment variable (GitHub Actions
Secret `GENRANK_API_KEY` in .github/workflows/weekly-refresh.yml). It is never printed,
stored or written to the seed. Every call goes through collector/genrank_client.py
(ETag 304 cache, 429 Retry-After / backoff, QUOTA_EXCEEDED stops immediately, api_calls log).

Pipeline (weekly-refresh.yml, Sunday 02:00 KST = Saturday 17:00 UTC cron `0 17 * * 6`):
  1. GET /runs?language=ko&weeks=2                  → runs (a newer completed week is required unless --force)
  2. GET /categories?language=ko&limit=1000         → categories (622 keys + leaders)
  3. GET /categories/{key}/rankings?language=ko&limit=10  × tracked 10 → rankings · category_snapshots · flips
  4. GET /entities/{id}/overview?language=ko        × stored overview entities (6) → entity_overviews
  5. (--with-s4 / --only-questions)
     GET /categories/{key}/questions?language=ko&limit=…  × 5 → representative question slugs (16)
     GET /questions/results?slugs=…&language=ko            → question_results (6 surfaces' raw answers + citations)
     GET /categories/{key}/citations?language=ko&limit=20&urls=3 × 11 → category_citations
  6. python3 scripts/build_public_seed.py → seed/flips.seed.json (public tables only, leak scan)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sqlite3
import sys
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collector.genrank_client import BASE_URL, GenRankClient, QuotaExceeded  # noqa: E402
from common import db as dbm  # noqa: E402

TRACKED_KEYS = (
    "content-gaming-console", "products-electronics-networking", "products-electronics-speakers",
    "products-sports-running", "software-entertainment-musicstreaming",
    "products-electronics-peripherals", "products-food-coffee", "products-vehicles-ev",
    "products-pets-cat-food", "products-health-sports-nutrition",
)
# S4 question picks: (category key, questions endpoint limit, slugs to keep)
S4_CATEGORY_PICKS: tuple[tuple[str, int, int], ...] = (
    ("software-productivity", 20, 4),
    ("products-food-coffee", 10, 3),
    ("products-vehicles-ev", 10, 3),
    ("products-pets-cat-food", 10, 3),
    ("products-health-sports-nutrition", 10, 3),
)
REC_WORDS = ("추천", "뭐", "어떤", "좋은", "가성비", "베스트", "고르", "비교", "vs")
MAX_RESPONSE_CHARS = 6000
MAX_CITATIONS = 10


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _call(client: GenRankClient, path: str, params: dict, note: str) -> dict:
    return client.get(path, params, note=note)


# ------------------------------------------------------------------- runs
def refresh_runs(conn: sqlite3.Connection, client: GenRankClient, data: dict | None = None) -> str | None:
    if data is None:
        data = _call(client, "/runs", {"language": "ko", "weeks": 2}, "runs")
    now = utcnow()
    latest_completed = None
    for r in data.get("runs") or []:
        ws = r.get("week_start")
        if not ws:
            continue
        conn.execute(
            "INSERT INTO runs (week_start, run_id, scope, language, status, questions_total, "
            "questions_completed, started_at, completed_at, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(week_start) DO UPDATE SET run_id=excluded.run_id, scope=excluded.scope, "
            "language=excluded.language, status=excluded.status, questions_total=excluded.questions_total, "
            "questions_completed=excluded.questions_completed, started_at=excluded.started_at, "
            "completed_at=excluded.completed_at, fetched_at=excluded.fetched_at",
            (ws, r.get("id"), r.get("scope"), r.get("language"), r.get("status"),
             r.get("questions_total"), r.get("questions_completed"), r.get("started_at"),
             r.get("completed_at"), now),
        )
        if r.get("status") == "completed" and (latest_completed is None or ws > latest_completed):
            latest_completed = ws
    conn.commit()
    return latest_completed


def latest_stored_week(conn: sqlite3.Connection) -> str | None:
    row = conn.execute("SELECT MAX(week_start) AS w FROM runs WHERE status='completed'").fetchone()
    return row[0] if row else None


# ------------------------------------------------------------- categories
def refresh_categories(conn: sqlite3.Connection, client: GenRankClient) -> int:
    data = _call(client, "/categories", {"language": "ko", "limit": 1000}, "categories")
    now = utcnow()
    catalog_week = (data.get("meta") or {}).get("generated_at")
    n = 0
    for c in data.get("categories") or []:
        key = c.get("key")
        if not key:
            continue
        conn.execute(
            "INSERT INTO categories (key, name_ko, name_en, level, parent_key, questions, brands, "
            "leaders_json, catalog_week, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET name_ko=excluded.name_ko, name_en=excluded.name_en, "
            "level=excluded.level, parent_key=excluded.parent_key, questions=excluded.questions, "
            "brands=excluded.brands, leaders_json=excluded.leaders_json, "
            "catalog_week=excluded.catalog_week, updated_at=excluded.updated_at",
            (key, c.get("name_ko"), c.get("name_en"), c.get("level"), c.get("parent_key"),
             c.get("questions"), c.get("brands"), json.dumps(c.get("leaders") or [], ensure_ascii=False),
             catalog_week, now),
        )
        n += 1
    conn.commit()
    return n


# ---------------------------------------------------------------- tracked
def tracked_keys(conn: sqlite3.Connection) -> list[str]:
    rows = [r[0] for r in conn.execute("SELECT key FROM tracked_categories ORDER BY key").fetchall()]
    return rows or list(TRACKED_KEYS)


def _detect_flip(category_key: str, category_name: str, week: str, prev_week: str | None,
                 items: list[dict], now: str) -> dict | None:
    """A #1 change versus the previous kept edition (previous_rank is on every ranking row)."""
    if not items or items[0].get("rank") != 1:
        return None
    leader = items[0]
    if leader.get("previous_rank") == 1:
        return None
    prev1 = next((x for x in items if x.get("previous_rank") == 1 and x.get("rank") != 1), None)
    runner = items[1] if len(items) > 1 else None
    kind = "flip" if prev1 else "new_entry"
    return {
        "week_start": week, "category_key": category_key, "category_name": category_name,
        "kind": kind,
        "new_leader_id": leader.get("id"), "new_leader_slug": leader.get("slug"),
        "new_leader_name": leader.get("name"), "new_leader_score": leader.get("score"),
        "new_leader_prev_rank": leader.get("previous_rank"),
        "prev_leader_id": (prev1 or {}).get("id"), "prev_leader_slug": (prev1 or {}).get("slug"),
        "prev_leader_name": (prev1 or {}).get("name"), "prev_leader_score": (prev1 or {}).get("score"),
        "runner_up_id": (runner or {}).get("id"), "runner_up_slug": (runner or {}).get("slug"),
        "runner_up_name": (runner or {}).get("name"), "runner_up_score": (runner or {}).get("score"),
        "score_gap": (round(leader["score"] - runner["score"], 4)
                      if (runner and leader.get("score") is not None and runner.get("score") is not None) else None),
        "prev_week": prev_week, "detected_at": now,
    }


def refresh_rankings(conn: sqlite3.Connection, client: GenRankClient) -> tuple[str | None, int, int]:
    now = utcnow()
    latest_week = None
    flips = 0
    keys = tracked_keys(conn)
    for key in keys:
        data = _call(client, f"/categories/{key}/rankings", {"language": "ko", "limit": 10}, "rankings")
        week = data.get("week_start")
        if not week:
            continue
        latest_week = max(latest_week or week, week)
        items = data.get("rankings") or []
        cat = data.get("category") or {}
        cat_name = cat.get("name_ko") or key
        conn.execute("DELETE FROM rankings WHERE week_start=? AND category_key=?", (week, key))
        for r in items:
            conn.execute(
                "INSERT INTO rankings (week_start, category_key, entity_id, entity_slug, entity_name, rank, "
                "score, previous_rank, fetched_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (week, key, r.get("id"), r.get("slug"), r.get("name"), r.get("rank"), r.get("score"),
                 r.get("previous_rank"), now),
            )
        conn.execute(
            "INSERT INTO category_snapshots (week_start, category_key, category_name, previous_week, "
            "methodology_version, total, fetched_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(week_start, category_key) DO UPDATE SET category_name=excluded.category_name, "
            "previous_week=excluded.previous_week, methodology_version=excluded.methodology_version, "
            "total=excluded.total, fetched_at=excluded.fetched_at",
            (week, key, cat_name, data.get("previous_week"), data.get("methodology_version"),
             data.get("total"), now),
        )
        flip = _detect_flip(key, cat_name, week, data.get("previous_week"), items, now)
        if flip:
            conn.execute(
                "INSERT INTO flips (week_start, category_key, category_name, kind, new_leader_id, "
                "new_leader_slug, new_leader_name, new_leader_score, new_leader_prev_rank, prev_leader_id, "
                "prev_leader_slug, prev_leader_name, prev_leader_score, runner_up_id, runner_up_slug, "
                "runner_up_name, runner_up_score, score_gap, prev_week, detected_at) "
                "VALUES (:week_start, :category_key, :category_name, :kind, :new_leader_id, :new_leader_slug, "
                ":new_leader_name, :new_leader_score, :new_leader_prev_rank, :prev_leader_id, :prev_leader_slug, "
                ":prev_leader_name, :prev_leader_score, :runner_up_id, :runner_up_slug, :runner_up_name, "
                ":runner_up_score, :score_gap, :prev_week, :detected_at) "
                "ON CONFLICT(week_start, category_key) DO UPDATE SET category_name=excluded.category_name, "
                "kind=excluded.kind, new_leader_id=excluded.new_leader_id, new_leader_slug=excluded.new_leader_slug, "
                "new_leader_name=excluded.new_leader_name, new_leader_score=excluded.new_leader_score, "
                "new_leader_prev_rank=excluded.new_leader_prev_rank, prev_leader_id=excluded.prev_leader_id, "
                "prev_leader_slug=excluded.prev_leader_slug, prev_leader_name=excluded.prev_leader_name, "
                "prev_leader_score=excluded.prev_leader_score, runner_up_id=excluded.runner_up_id, "
                "runner_up_slug=excluded.runner_up_slug, runner_up_name=excluded.runner_up_name, "
                "runner_up_score=excluded.runner_up_score, score_gap=excluded.score_gap, "
                "prev_week=excluded.prev_week, detected_at=excluded.detected_at",
                flip,
            )
            flips += 1
    conn.commit()
    return latest_week, len(keys), flips


# --------------------------------------------------------------- overview
def overview_entities(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT entity_id, slug, name FROM entity_overviews ORDER BY rowid").fetchall()
    return [{"entity_id": r[0], "slug": r[1], "name": r[2]} for r in rows]


def refresh_overviews(conn: sqlite3.Connection, client: GenRankClient) -> int:
    now = utcnow()
    n = 0
    for ent in overview_entities(conn):
        data = _call(client, f"/entities/{ent['entity_id']}/overview", {"language": "ko"}, "overview")
        meta = data.get("meta") or {}
        e = data.get("entity") or {}
        conn.execute(
            "INSERT INTO entity_overviews (entity_id, slug, name, week_start, fetched_at, payload) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(entity_id) DO UPDATE SET slug=excluded.slug, name=excluded.name, "
            "week_start=excluded.week_start, fetched_at=excluded.fetched_at, payload=excluded.payload",
            (ent["entity_id"], ent["slug"] or e.get("slug") or "", ent["name"] or e.get("name") or "",
             meta.get("week_start") or utcnow()[:10], now, json.dumps(data, ensure_ascii=False)),
        )
        n += 1
    conn.commit()
    return n


# --------------------------------------------------------------------- S4
def pick_question_slugs(questions: list[dict], keep: int) -> list[str]:
    """Deterministic pick: active questions first, recommendation-like wording first, then API order."""
    def rank(q: dict) -> tuple:
        text = q.get("text") or ""
        return (0 if q.get("status") == "active" else 1,
                0 if any(w in text for w in REC_WORDS) else 1)
    ordered = sorted(enumerate(questions), key=lambda iq: (rank(iq[1]), iq[0]))
    out: list[str] = []
    for _, q in ordered:
        slug = q.get("slug")
        if slug and slug not in out:
            out.append(slug)
        if len(out) >= keep:
            break
    return out


def overview_question_slugs(conn: sqlite3.Connection) -> list[str]:
    """Question slugs already listed on the stored brand overviews (active first) — no discovery calls."""
    active: list[str] = []
    retired: list[str] = []
    for (payload,) in conn.execute("SELECT payload FROM entity_overviews ORDER BY rowid").fetchall():
        try:
            data = json.loads(payload)
        except (TypeError, ValueError):
            continue
        for q in data.get("questions") or []:
            slug = q.get("slug")
            if not slug or slug in active or slug in retired:
                continue
            (active if q.get("status") == "active" else retired).append(slug)
    return active + retired


def refresh_s4(conn: sqlite3.Connection, client: GenRankClient, *, max_slugs: int = 50) -> dict:
    """S4: raw answers per question surface (GET /questions/results) — quota = number of questions returned."""
    now = utcnow()
    slugs: list[str] = []
    for key, limit, keep in S4_CATEGORY_PICKS:
        data = _call(client, f"/categories/{key}/questions", {"language": "ko", "limit": limit}, "questions")
        for slug in pick_question_slugs(data.get("questions") or [], keep):
            if slug not in slugs:
                slugs.append(slug)
    # tracked brands' own question slugs (already in the seed) — so the samples/user sentences about them also match
    for slug in overview_question_slugs(conn):
        if slug not in slugs:
            slugs.append(slug)
    slugs = slugs[:max_slugs]
    summary = {"slugs": len(slugs), "responses_saved": 0, "questions_returned": 0}
    if not slugs:
        return summary
    data = _call(client, "/questions/results", {"slugs": ",".join(slugs), "language": "ko"}, "question_results")
    results = data.get("results") or []
    summary["questions_returned"] = len(results)
    for res in results:
        q = res.get("question") or {}
        slug = q.get("slug")
        if not slug:
            continue
        q_text = q.get("text") or ""
        week = res.get("week_start") or utcnow()[:10]
        model_names = {m.get("model_id"): (m.get("name") or m.get("model_id")) for m in res.get("models") or []}
        conn.execute("DELETE FROM question_results WHERE slug=? AND week_start=?", (slug, week))
        for r in res.get("responses") or []:
            if r.get("status") != "ok":
                continue
            text = (r.get("response_text") or "").strip()
            if not text:
                continue
            model_id = r.get("model_id") or ""
            if not model_id:
                continue
            ents = [{"id": e.get("id"), "slug": e.get("slug"), "name": e.get("name"), "rank": e.get("rank")}
                    for e in (r.get("entities") or []) if e.get("name")]
            cites = [{"url": c.get("url"), "domain": c.get("domain"), "title": c.get("title"), "type": c.get("type")}
                     for c in (r.get("citations") or [])][:MAX_CITATIONS]
            conn.execute(
                "INSERT INTO question_results (slug, question_text, week_start, model_id, model_name, "
                "response_text, entities_json, citations_json) VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(slug, model_id, week_start) DO UPDATE SET question_text=excluded.question_text, "
                "model_name=excluded.model_name, response_text=excluded.response_text, "
                "entities_json=excluded.entities_json, citations_json=excluded.citations_json",
                (slug, q_text, week, model_id, model_names.get(model_id) or model_id,
                 text[:MAX_RESPONSE_CHARS], json.dumps(ents, ensure_ascii=False),
                 json.dumps(cites, ensure_ascii=False)),
            )
            summary["responses_saved"] += 1
    conn.commit()
    return summary


def refresh_citations(conn: sqlite3.Connection, client: GenRankClient) -> int:
    keys = list(dict.fromkeys(list(tracked_keys(conn)) + ["software-productivity"]))
    n = 0
    for key in keys:
        data = _call(client, f"/categories/{key}/citations",
                     {"language": "ko", "limit": 20, "urls": 3}, "citations")
        week = data.get("week_start")
        if not week:
            continue
        conn.execute("DELETE FROM category_citations WHERE category_key=? AND week_start=?", (key, week))
        for d in data.get("domains") or []:
            domain = d.get("domain")
            if not domain:
                continue
            conn.execute(
                "INSERT INTO category_citations (category_key, week_start, domain, type, responses, questions, "
                "urls_json) VALUES (?,?,?,?,?,?,?)",
                (key, week, domain, d.get("type"), d.get("responses"), d.get("questions"),
                 json.dumps(d.get("urls") or [], ensure_ascii=False)),
            )
            n += 1
    conn.commit()
    return n


# -------------------------------------------------------------------- plan
def print_plan(with_s4: bool, only_questions: bool) -> None:
    lines = []
    if not only_questions:
        lines += ["GET /runs?language=ko&weeks=2",
                  "GET /categories?language=ko&limit=1000"]
        lines += [f"GET /categories/{k}/rankings?language=ko&limit=10" for k in TRACKED_KEYS]
        lines += ["GET /entities/{id}/overview?language=ko × stored overview entities (6)"]
    if with_s4 or only_questions:
        lines += [f"GET /categories/{k}/questions?language=ko&limit={lim}  (keep {keep})"
                  for k, lim, keep in S4_CATEGORY_PICKS]
        lines += ["GET /questions/results?slugs=…&language=ko  (quota = number of questions returned, ≤50)"]
        lines += [f"GET /categories/{k}/citations?language=ko&limit=20&urls=3"
                  for k in list(dict.fromkeys(list(TRACKED_KEYS) + ["software-productivity"]))]
    for ln in lines:
        print(ln)


# -------------------------------------------------------------------- main
def run(conn: sqlite3.Connection, client: GenRankClient, *, force: bool = False, with_s4: bool = False,
        only_questions: bool = False, citations: bool = True, runs_data: dict | None = None) -> dict:
    out: dict = {"calls": 0, "status": "ok"}
    start_ts = utcnow()
    if not only_questions:
        latest_completed = refresh_runs(conn, client, runs_data)
        out["latest_completed_week"] = latest_completed
        out["categories"] = refresh_categories(conn, client)
        out["rankings_week"], out["tracked"], out["flips"] = refresh_rankings(conn, client)
        out["overviews"] = refresh_overviews(conn, client)
    if with_s4 or only_questions:
        out["s4"] = refresh_s4(conn, client)
    if citations and (with_s4 or only_questions):
        out["citations_rows"] = refresh_citations(conn, client)
    calls = conn.execute("SELECT COUNT(*) FROM api_calls WHERE ts >= ?", (start_ts,)).fetchone()[0]
    last = conn.execute("SELECT quota_remaining, quota_limit, quota_month_remaining FROM api_calls "
                        "ORDER BY id DESC LIMIT 1").fetchone()
    out["calls"] = calls
    if last is not None:
        out["quota_remaining"] = last[0]
        out["quota_limit"] = last[1]
        out["quota_month_remaining"] = last[2]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GenRank.com API v2 collector (weekly refresh)")
    ap.add_argument("--db", default=str(dbm.DEFAULT_DB))
    ap.add_argument("--api-base", default=BASE_URL, help="override API base URL (tests use a local mock)")
    ap.add_argument("--force", action="store_true", help="run even when no newer completed week exists")
    ap.add_argument("--with-s4", action="store_true", help="also collect S4 question_results + category citations")
    ap.add_argument("--only-questions", action="store_true", help="S4 only: question_results + category citations")
    ap.add_argument("--no-citations", action="store_true", help="skip /categories/{key}/citations calls")
    ap.add_argument("--print-plan", action="store_true", help="print the planned API calls and exit (no network)")
    args = ap.parse_args(argv)

    if args.print_plan:
        print_plan(args.with_s4, args.only_questions)
        return 0

    db_file = dbm.db_path(args.db)
    if not pathlib.Path(db_file).is_file():
        # hosted / CI checkouts carry only seed/flips.seed.json — bootstrap the SQLite store from it
        dbm.seed_database(db_file)
    conn = dbm.connect(db_file)
    dbm.init_db(conn)
    try:
        cit = not args.no_citations
        if not args.only_questions and not args.force:
            stored_before = latest_stored_week(conn)
            client = GenRankClient(conn, base_url=args.api_base)
            data = client.get("/runs", {"language": "ko", "weeks": 2}, note="runs")
            newest = None
            for r in data.get("runs") or []:
                if r.get("status") == "completed" and r.get("week_start"):
                    newest = max(newest or r["week_start"], r["week_start"])
            if newest and stored_before and newest <= stored_before:
                print(f"[collect] 최신 완료 측정 주 {stored_before} 그대로 — 새 측정 주 없음 (--force 로 강제 가능)")
                return 0
            out = run(conn, client, force=True, with_s4=args.with_s4, only_questions=False,
                      citations=cit, runs_data=data)
        else:
            client = GenRankClient(conn, base_url=args.api_base)
            out = run(conn, client, force=args.force, with_s4=args.with_s4,
                      only_questions=args.only_questions, citations=cit)
        print("[collect] " + json.dumps(out, ensure_ascii=False))
        return 0
    except QuotaExceeded as e:
        print(f"[collect] QUOTA_EXCEEDED — {e.message} (내일 0시 KST에 한도가 리셋됩니다)", file=sys.stderr)
        return 3
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
