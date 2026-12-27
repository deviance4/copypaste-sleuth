#!/usr/bin/env python3
"""Weekly Flip Radio — weekly measurement poller (collector).

Reads GenRank.com API v2 into data/flips.db:

  runs       GET /runs?language=ko                       latest completed week
  catalog    GET /categories?language=ko&limit=1000       category directory + current leaders
  collect    GET /categories/{key}/rankings?language=ko    ranking snapshot, detects #1 flips
  scan       catalog-followed bulk collect (tight top-1 races first; for weekday quota 1,000/day)
  evidence   GET /entities/{id}/overview?language=ko       why the new #1 moved (questions, trend…)
  history    GET /categories/{key}/history?language=ko     4-week top-3 for flipped categories
  episode    build the 60-second Korean radio script from the stored facts
  status     print what is stored and how much quota was used

Usage:
  python3 collector/poller.py runs
  python3 collector/poller.py catalog
  python3 collector/poller.py collect --keys products-food-coffee,content-gaming-console --track
  python3 collector/poller.py evidence
  python3 collector/poller.py history
  python3 collector/poller.py episode
  python3 collector/poller.py status

Environment:
  GENRANK_API_KEY   required (server-side only; get one at https://www.genrank.com/api-key)
  WFR_DB            optional path to the SQLite file (default data/flips.db)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from common import db as dbm  # noqa: E402
from collector.genrank_client import ApiError, GenRankClient, QuotaExceeded, utcnow  # noqa: E402
from collector import episode as episode_mod  # noqa: E402

LANG = "ko"


def _today_kst() -> str:
    from datetime import timedelta

    kst = timezone(timedelta(hours=9))
    return datetime.now(kst).strftime("%Y-%m-%d")


# --------------------------------------------------------------------------- runs
def cmd_runs(conn, client, args) -> int:
    data = client.get("/runs", {"language": LANG, "weeks": args.weeks}, note="runs")
    now = utcnow()
    n = 0
    for r in data.get("runs", []):
        conn.execute(
            "INSERT INTO runs (week_start, run_id, scope, language, status, questions_total, "
            "questions_completed, started_at, completed_at, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(week_start) DO UPDATE SET run_id=excluded.run_id, status=excluded.status, "
            "questions_total=excluded.questions_total, questions_completed=excluded.questions_completed, "
            "started_at=excluded.started_at, completed_at=excluded.completed_at, fetched_at=excluded.fetched_at",
            (
                r.get("week_start"), r.get("id"), r.get("scope"), r.get("language"), r.get("status"),
                r.get("questions_total"), r.get("questions_completed"), r.get("started_at"),
                r.get("completed_at"), now,
            ),
        )
        n += 1
    conn.commit()
    latest = data.get("runs", [{}])[0] if data.get("runs") else {}
    print(f"[runs] stored {n} runs; latest={latest.get('week_start')} status={latest.get('status')} "
          f"questions={latest.get('questions_completed')}/{latest.get('questions_total')}")
    lw = latest.get("week_start")
    if lw and latest.get("status") == "completed":
        dbm.set_meta(conn, "latest_completed_week", lw)
    return 0


# ------------------------------------------------------------------------ catalog
def cmd_catalog(conn, client, args) -> int:
    data = client.get("/categories", {"language": LANG, "limit": 1000}, note="catalog")
    now = utcnow()
    gen = (data.get("meta") or {}).get("generated_at") or now
    n = 0
    for c in data.get("categories", []):
        conn.execute(
            "INSERT INTO categories (key, name_ko, name_en, level, parent_key, questions, brands, "
            "leaders_json, catalog_week, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET name_ko=excluded.name_ko, name_en=excluded.name_en, "
            "level=excluded.level, parent_key=excluded.parent_key, questions=excluded.questions, "
            "brands=excluded.brands, leaders_json=excluded.leaders_json, catalog_week=excluded.catalog_week, "
            "updated_at=excluded.updated_at",
            (
                c.get("key"), c.get("name_ko"), c.get("name_en"), c.get("level"), c.get("parent_key"),
                c.get("questions"), c.get("brands"), json.dumps(c.get("leaders") or [], ensure_ascii=False),
                gen, now,
            ),
        )
        n += 1
    conn.commit()
    print(f"[catalog] stored {n} categories (total={data.get('total')}, generated_at={gen})")
    return 0


def _tight_candidates(conn, limit: int, min_brands: int = 25, min_questions: int = 3) -> list[str]:
    """Categories whose top-1 and top-2 scores are closest — the likeliest flips."""
    rows = conn.execute(
        "SELECT key, leaders_json, brands, questions FROM categories WHERE leaders_json IS NOT NULL"
    ).fetchall()
    scored = []
    for r in rows:
        try:
            leaders = json.loads(r["leaders_json"] or "[]")
        except ValueError:
            continue
        if len(leaders) < 2 or (r["brands"] or 0) < min_brands or (r["questions"] or 0) < min_questions:
            continue
        s1, s2 = float(leaders[0]["score"]), float(leaders[1]["score"])
        if s1 <= 0:
            continue
        scored.append(((s1 - s2) / s1, r["key"]))
    scored.sort()
    return [k for _, k in scored[:limit]]


# ------------------------------------------------------------------ collect one
def _entity_url_slug(row: dict) -> str:
    return row.get("slug") or row.get("id") or ""


def collect_key(conn, client, key: str, limit: int = 10, track: bool = False, force_week: str | None = None) -> dict | None:
    """Fetch one category's latest ranking snapshot and record a flip if #1 changed."""
    path = f"/categories/{key}/rankings"
    data = client.get(path, {"language": LANG, "limit": limit}, note=f"rankings:{key}")
    week = data.get("week_start")
    prev_week = data.get("previous_week")
    cat = data.get("category") or {}
    name_ko = cat.get("name_ko") or key
    rankings = data.get("rankings") or []
    now = utcnow()

    if not rankings:
        print(f"[collect] {key}: empty rankings")
        return None
    # A flip is only meaningful for the latest edition; if the API returned a
    # different week than asked, store it under the week the API reported.
    if force_week and week != force_week:
        print(f"[collect] {key}: API returned week {week} (wanted {force_week})")

    conn.execute(
        "INSERT INTO categories (key, name_ko, level, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET name_ko = COALESCE(categories.name_ko, excluded.name_ko), "
        "updated_at = excluded.updated_at",
        (key, name_ko, cat.get("level"), now),
    )
    for r in rankings:
        conn.execute(
            "INSERT INTO rankings (week_start, category_key, entity_id, entity_slug, entity_name, rank, score, "
            "previous_rank, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(week_start, category_key, entity_id) DO UPDATE SET entity_slug=excluded.entity_slug, "
            "entity_name=excluded.entity_name, rank=excluded.rank, score=excluded.score, "
            "previous_rank=excluded.previous_rank, fetched_at=excluded.fetched_at",
            (week, key, r["id"], _entity_url_slug(r), r.get("name"), r.get("rank"), r.get("score"),
             r.get("previous_rank"), now),
        )

    top = rankings[0]
    conn.execute(
        "INSERT INTO category_snapshots (week_start, category_key, category_name, previous_week, "
        "methodology_version, total, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(week_start, category_key) DO UPDATE SET category_name=excluded.category_name, "
        "previous_week=excluded.previous_week, methodology_version=excluded.methodology_version, "
        "total=excluded.total, fetched_at=excluded.fetched_at",
        (week, key, name_ko, prev_week, data.get("methodology_version"), data.get("total"), now),
    )
    conn.commit()
    res = derive_flip(conn, week, key, track=track)
    if res["flip"]:
        prev_name = res.get("prev") or "신규/비교 불가"
        print(f"[collect] {key}: FLIP — {prev_name} → {res.get('new')} "
              f"(prev rank {res.get('prev_rank')}, score {res.get('score')}, gap to #2 {res.get('gap')})")
    else:
        print(f"[collect] {key}: no flip — #1 {res.get('new')} (prev rank {res.get('prev_rank')})")
    return {"key": key, "week": week, **res}


def derive_flip(conn, week: str, key: str, track: bool = False) -> dict:
    """Recompute (or clear) the flip row for one category edition from the stored ranking rows."""
    rows = conn.execute(
        "SELECT entity_id, entity_slug, entity_name, rank, score, previous_rank FROM rankings "
        "WHERE category_key = ? AND week_start = ? ORDER BY rank ASC", (key, week)
    ).fetchall()
    if not rows:
        return {"key": key, "week": week, "flip": False}
    snap = conn.execute(
        "SELECT * FROM category_snapshots WHERE category_key = ? AND week_start = ?", (key, week)
    ).fetchone()
    cat_name = snap["category_name"] if snap else key
    prev_week = snap["previous_week"] if snap else None
    top = rows[0]
    prev_rank = top["previous_rank"]
    if prev_rank == 1:
        conn.execute("DELETE FROM flips WHERE week_start = ? AND category_key = ?", (week, key))
        conn.commit()
        return {"key": key, "week": week, "flip": False, "new": top["entity_name"], "prev_rank": prev_rank}

    kind = "new_entry" if prev_rank is None else "flip"
    prev_leader = next((r for r in rows if r["previous_rank"] == 1), None)
    if prev_leader is None and prev_week:
        prow = conn.execute(
            "SELECT entity_id, entity_slug, entity_name, score FROM rankings "
            "WHERE category_key = ? AND week_start = ? AND rank = 1", (key, prev_week)
        ).fetchone()
        if prow:
            prev_leader = {"entity_id": prow["entity_id"], "entity_slug": prow["entity_slug"],
                           "entity_name": prow["entity_name"], "score": prow["score"]}
    runner = rows[1] if len(rows) > 1 else None
    gap = round(float(top["score"] or 0) - float(runner["score"] or 0), 4) if runner else None
    pl = dict(prev_leader) if prev_leader else {}
    ru = dict(runner) if runner else {}
    now = utcnow()
    conn.execute(
        "INSERT INTO flips (week_start, category_key, category_name, kind, new_leader_id, new_leader_slug, "
        "new_leader_name, new_leader_score, new_leader_prev_rank, prev_leader_id, prev_leader_slug, "
        "prev_leader_name, prev_leader_score, runner_up_id, runner_up_slug, runner_up_name, runner_up_score, "
        "score_gap, prev_week, detected_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(week_start, category_key) DO UPDATE SET category_name=excluded.category_name, "
        "kind=excluded.kind, new_leader_id=excluded.new_leader_id, new_leader_slug=excluded.new_leader_slug, "
        "new_leader_name=excluded.new_leader_name, new_leader_score=excluded.new_leader_score, "
        "new_leader_prev_rank=excluded.new_leader_prev_rank, prev_leader_id=excluded.prev_leader_id, "
        "prev_leader_slug=excluded.prev_leader_slug, prev_leader_name=excluded.prev_leader_name, "
        "prev_leader_score=excluded.prev_leader_score, runner_up_id=excluded.runner_up_id, "
        "runner_up_slug=excluded.runner_up_slug, runner_up_name=excluded.runner_up_name, "
        "runner_up_score=excluded.runner_up_score, score_gap=excluded.score_gap, prev_week=excluded.prev_week, "
        "detected_at=excluded.detected_at",
        (
            week, key, cat_name, kind, top["entity_id"], top["entity_slug"], top["entity_name"],
            top["score"], prev_rank,
            pl.get("entity_id"), pl.get("entity_slug") or pl.get("slug"), pl.get("entity_name") or pl.get("name"),
            pl.get("score"),
            ru.get("entity_id"), ru.get("entity_slug"), ru.get("entity_name"), ru.get("score"),
            gap, prev_week, now,
        ),
    )
    if track:
        conn.execute(
            "INSERT INTO tracked_categories (key, name_ko, source, added_at) VALUES (?, ?, 'auto-flip', ?) "
            "ON CONFLICT(key) DO NOTHING", (key, cat_name, now)
        )
    conn.commit()
    return {
        "key": key, "week": week, "flip": True, "kind": kind,
        "new": top["entity_name"], "prev": pl.get("entity_name") or pl.get("name"),
        "prev_rank": prev_rank, "score": top["score"], "gap": gap,
    }


def cmd_derive(conn, client, args) -> int:
    """Recompute flips for stored ranking snapshots without any API call."""
    week = args.week or dbm.get_meta(conn, "latest_completed_week")
    keys = [r["category_key"] for r in conn.execute(
        "SELECT DISTINCT category_key FROM rankings WHERE week_start = ? ORDER BY category_key", (week,)
    ).fetchall()]
    flips = 0
    for k in keys:
        res = derive_flip(conn, week, k, track=args.track)
        flips += 1 if res.get("flip") else 0
        print(f"[derive] {k}: {'FLIP ' + str(res.get('prev')) + ' → ' + str(res.get('new')) if res.get('flip') else 'no flip (' + str(res.get('new')) + ')'}")
    print(f"[derive] week={week} categories={len(keys)} flips={flips}")
    return 0


def cmd_collect(conn, client, args) -> int:
    if getattr(args, "require_new_week", False):
        from datetime import timedelta
        kst = timezone(timedelta(hours=9))
        today = datetime.now(kst).date()
        week_start = (today - timedelta(days=(today.weekday() + 1) % 7)).isoformat()
        latest = dbm.get_meta(conn, "latest_completed_week")
        if not latest or latest < week_start:
            print(f"[collect] newest completed week is {latest}; this week ({week_start}) is not completed yet — skipping")
            return 0
    keys = [k.strip() for k in (args.keys or "").split(",") if k.strip()]
    if not keys:
        rows = conn.execute("SELECT key FROM tracked_categories ORDER BY key").fetchall()
        keys = [r["key"] for r in rows]
    if not keys:
        print("[collect] no keys: pass --keys a,b,c or add tracked categories", file=sys.stderr)
        return 2
    for k in keys:
        try:
            collect_key(conn, client, k, limit=args.limit, track=args.track)
        except QuotaExceeded as e:
            print(f"[collect] QUOTA_EXCEEDED: {e.message}", file=sys.stderr)
            return 3
        except ApiError as e:
            print(f"[collect] {k}: {e}", file=sys.stderr)
        except Exception as e:  # keep going on one bad key
            conn.rollback()
            print(f"[collect] {k}: {type(e).__name__}: {e}", file=sys.stderr)
    return 0


def cmd_track(conn, client, args) -> int:
    """Seed the categories the weekly radio follows (no API call)."""
    keys = [k.strip() for k in (args.keys or "").split(",") if k.strip()]
    if not keys:
        path = PROJECT_ROOT / "collector" / "seed-categories.txt"
        if path.is_file():
            keys = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()
                    if l.strip() and not l.startswith("#")]
    now = utcnow()
    for k in keys:
        row = conn.execute("SELECT name_ko FROM categories WHERE key = ?", (k,)).fetchone()
        conn.execute(
            "INSERT INTO tracked_categories (key, name_ko, source, added_at) VALUES (?, ?, 'seed', ?) "
            "ON CONFLICT(key) DO NOTHING", (k, row["name_ko"] if row else k, now))
    conn.commit()
    print(f"[track] tracked categories: {[r['key'] for r in conn.execute('SELECT key FROM tracked_categories ORDER BY key')]}")
    return 0


def cmd_scan(conn, client, args) -> int:
    """Bulk scan (weekday quota 1,000/day): tight races first, skip already-collected weeks."""
    latest = dbm.get_meta(conn, "latest_completed_week")
    if not latest:
        print("[scan] run `runs` first (no latest_completed_week in meta)", file=sys.stderr)
        return 2
    done = {
        r["category_key"] for r in conn.execute(
            "SELECT DISTINCT category_key FROM rankings WHERE week_start = ?", (latest,)
        ).fetchall()
    }
    cands = _tight_candidates(conn, args.max + len(done) + 10)
    todo = [k for k in cands if k not in done][: args.max]
    print(f"[scan] week={latest} candidates={len(cands)} todo={len(todo)} (already collected {len(done)})")
    for k in todo:
        try:
            collect_key(conn, client, k, limit=args.limit, track=True)
        except QuotaExceeded as e:
            print(f"[scan] QUOTA_EXCEEDED: {e.message}", file=sys.stderr)
            return 3
        except ApiError as e:
            print(f"[scan] {k}: {e}", file=sys.stderr)
    return 0


# ---------------------------------------------------------------------- evidence
def cmd_evidence(conn, client, args) -> int:
    week = args.week or dbm.get_meta(conn, "latest_completed_week")
    if not week:
        print("[evidence] no week", file=sys.stderr)
        return 2
    rows = conn.execute(
        "SELECT f.* FROM flips f LEFT JOIN entity_overviews e ON e.entity_id = f.new_leader_id "
        "WHERE f.week_start = ? AND e.entity_id IS NULL ORDER BY f.score_gap ASC", (week,)
    ).fetchall()
    if args.keys:
        wanted = {k.strip() for k in args.keys.split(",") if k.strip()}
        rows = [r for r in rows if r["category_key"] in wanted]
    if args.limit:
        rows = rows[: args.limit]
    print(f"[evidence] week={week} flips without overview: {len(rows)}")
    for r in rows:
        try:
            data = client.get(f"/entities/{r['new_leader_id']}/overview", {"language": LANG},
                              note=f"overview:{r['category_key']}")
        except QuotaExceeded as e:
            print(f"[evidence] QUOTA_EXCEEDED: {e.message}", file=sys.stderr)
            return 3
        except ApiError as e:
            print(f"[evidence] {r['category_key']}: {e}", file=sys.stderr)
            continue
        ent = data.get("entity") or {}
        conn.execute(
            "INSERT INTO entity_overviews (entity_id, slug, name, week_start, fetched_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(entity_id) DO UPDATE SET slug=excluded.slug, "
            "name=excluded.name, week_start=excluded.week_start, fetched_at=excluded.fetched_at, "
            "payload=excluded.payload",
            (r["new_leader_id"], ent.get("slug") or r["new_leader_slug"], ent.get("name") or r["new_leader_name"],
             week, utcnow(), json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()
        qn = len((data.get("entity") or {}).get("questions") or data.get("questions") or [])
        print(f"[evidence] {r['category_key']}: overview stored for {ent.get('name')} (questions={qn}, "
              f"partial={data.get('partial')})")
    return 0


# ----------------------------------------------------------------------- history
def cmd_history(conn, client, args) -> int:
    week = args.week or dbm.get_meta(conn, "latest_completed_week")
    if args.keys:
        keys = [k.strip() for k in args.keys.split(",") if k.strip()]
    else:
        keys = [r["category_key"] for r in conn.execute(
            "SELECT category_key FROM flips WHERE week_start = ? ORDER BY score_gap ASC", (week,)
        ).fetchall()]
    if args.limit:
        keys = keys[: args.limit]
    print(f"[history] week={week} keys={len(keys)}")
    for k in keys:
        try:
            data = client.get(f"/categories/{k}/history", {"language": LANG, "weeks": args.weeks, "top": 3},
                              note=f"history:{k}")
        except QuotaExceeded as e:
            print(f"[history] QUOTA_EXCEEDED: {e.message}", file=sys.stderr)
            return 3
        except ApiError as e:
            print(f"[history] {k}: {e}", file=sys.stderr)
            continue
        conn.execute(
            "INSERT INTO category_history (category_key, week_start, fetched_at, payload) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(category_key, week_start) DO UPDATE SET fetched_at=excluded.fetched_at, "
            "payload=excluded.payload",
            (k, week, utcnow(), json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()
        print(f"[history] {k}: weeks={len(data.get('weeks') or [])} entities={len(data.get('entities') or [])}")
    return 0


# ----------------------------------------------------------------------- episode
def cmd_episode(conn, client, args) -> int:
    week = args.week or dbm.get_meta(conn, "latest_completed_week")
    if not week:
        print("[episode] no week", file=sys.stderr)
        return 2
    ep = episode_mod.build_episode(conn, week)
    conn.execute(
        "INSERT INTO episodes (week_start, title, duration_sec, char_count, script_json, audio_path, generated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(week_start) DO UPDATE SET title=excluded.title, "
        "duration_sec=excluded.duration_sec, char_count=excluded.char_count, script_json=excluded.script_json, "
        "generated_at=excluded.generated_at",
        (ep["week_start"], ep["title"], ep["duration_sec"], ep["char_count"],
         json.dumps(ep, ensure_ascii=False), ep.get("audio_path"), ep["generated_at"]),
    )
    conn.commit()
    print(f"[episode] {ep['week_start']} '{ep['title']}' lines={len(ep['lines'])} chars={ep['char_count']} "
          f"duration={ep['duration_sec']}s flips={len(ep.get('flips') or [])}")
    return 0


# ------------------------------------------------------------------------ status
def cmd_status(conn, client, args) -> int:
    q = lambda sql, *p: conn.execute(sql, p).fetchone()[0]  # noqa: E731
    print("== Weekly Flip Radio DB ==")
    print("categories:", q("SELECT COUNT(*) FROM categories"),
          "| rankings rows:", q("SELECT COUNT(*) FROM rankings"),
          "| flips:", q("SELECT COUNT(*) FROM flips"),
          "| overviews:", q("SELECT COUNT(*) FROM entity_overviews"),
          "| histories:", q("SELECT COUNT(*) FROM category_history"),
          "| episodes:", q("SELECT COUNT(*) FROM episodes"))
    print("latest completed week (meta):", dbm.get_meta(conn, "latest_completed_week"))
    for r in conn.execute("SELECT week_start, status, questions_completed, questions_total FROM runs ORDER BY week_start DESC LIMIT 3"):
        print("  run", r["week_start"], r["status"], f"{r['questions_completed']}/{r['questions_total']}")
    print("flips by week:")
    for r in conn.execute("SELECT week_start, COUNT(*) n FROM flips GROUP BY week_start ORDER BY week_start DESC"):
        print("  ", r["week_start"], r["n"])
    today = _today_kst()
    # api_calls.ts is UTC; compute KST date boundary
    from datetime import timedelta
    kst = timezone(timedelta(hours=9))
    start_kst = datetime.now(kst).replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_kst.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = conn.execute(
        "SELECT COUNT(*) n, SUM(CASE WHEN status = 200 THEN 1 ELSE 0 END) ok, "
        "SUM(CASE WHEN status = 304 THEN 1 ELSE 0 END) nm, "
        "SUM(CASE WHEN status = 429 THEN 1 ELSE 0 END) rl "
        "FROM api_calls WHERE ts >= ?", (start_utc,)
    ).fetchone()
    last = conn.execute(
        "SELECT ts, endpoint, status, quota_remaining, quota_limit, quota_month_remaining, rate_remaining "
        "FROM api_calls ORDER BY id DESC LIMIT 1"
    ).fetchone()
    print(f"API calls today (KST {today}): {row['n']} (200:{row['ok'] or 0}, 304:{row['nm'] or 0}, 429:{row['rl'] or 0})")
    if last:
        print(f"  last: {last['ts']} {last['endpoint']} -> {last['status']} | quota remaining "
              f"{last['quota_remaining']}/{last['quota_limit']} (month {last['quota_month_remaining']}) "
              f"per-minute left {last['rate_remaining']}")
    print("last overviews:", [dict(r) for r in conn.execute(
        "SELECT name, category_key, fetched_at FROM entity_overviews e JOIN flips f ON f.new_leader_id = e.entity_id "
        "ORDER BY e.fetched_at DESC LIMIT 8").fetchall()])
    return 0


# -------------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Weekly Flip Radio collector")
    ap.add_argument("--db", default=None, help="SQLite path (default: $WFR_DB or data/flips.db)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("runs"); p.add_argument("--weeks", type=int, default=4)
    sub.add_parser("catalog")
    p = sub.add_parser("collect")
    p.add_argument("--keys", default=""); p.add_argument("--limit", type=int, default=10); p.add_argument("--track", action="store_true")
    p.add_argument("--require-new-week", action="store_true")
    p = sub.add_parser("track"); p.add_argument("--keys", default="")
    p = sub.add_parser("scan")
    p.add_argument("--max", type=int, default=50); p.add_argument("--limit", type=int, default=5)
    p = sub.add_parser("evidence"); p.add_argument("--week", default=None); p.add_argument("--keys", default=""); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("derive"); p.add_argument("--week", default=None); p.add_argument("--track", action="store_true")
    p = sub.add_parser("history"); p.add_argument("--week", default=None); p.add_argument("--keys", default=""); p.add_argument("--weeks", type=int, default=4); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("episode"); p.add_argument("--week", default=None)
    sub.add_parser("status")
    p.add_argument("--sleep-scale", type=float, default=1.0, help="multiply backoff sleeps (1.0 = real)")

    args, _ = ap.parse_known_args(argv)
    conn = dbm.connect(args.db)
    dbm.init_db(conn)

    if args.cmd == "status":
        return cmd_status(conn, None, args)

    client = GenRankClient(conn)

    dispatch = {
        "runs": cmd_runs, "catalog": cmd_catalog, "collect": cmd_collect, "scan": cmd_scan,
        "evidence": cmd_evidence, "history": cmd_history, "episode": cmd_episode, "derive": cmd_derive,
        "track": cmd_track,
    }
    try:
        return dispatch[args.cmd](conn, client, args)
    except ApiError as e:
        print(f"[{args.cmd}] {e}", file=sys.stderr)
        return 3
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
