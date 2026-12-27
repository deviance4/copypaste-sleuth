"""Read-only queries the SSR server uses. The server never calls the GenRank API."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from common.anatomy import analyze_flip

KST = timezone(timedelta(hours=9))


def _rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def _one(cur) -> dict | None:
    r = cur.fetchone()
    return dict(r) if r else None


# ----------------------------------------------------------------- episodes
def list_episodes(conn: sqlite3.Connection) -> list[dict]:
    cur = conn.execute(
        "SELECT e.week_start, e.title, e.duration_sec, e.char_count, e.script_json, e.audio_path, e.generated_at, "
        "(SELECT COUNT(*) FROM flips f WHERE f.week_start = e.week_start) AS flip_count "
        "FROM episodes e ORDER BY e.week_start DESC"
    )
    out = []
    for r in _rows(cur):
        ep = json.loads(r.pop("script_json"))
        r["episode"] = ep
        out.append(r)
    return out


def get_episode(conn, week: str | None = None) -> dict | None:
    if week:
        row = _one(conn.execute("SELECT * FROM episodes WHERE week_start = ?", (week,)))
    else:
        row = _one(conn.execute("SELECT * FROM episodes ORDER BY week_start DESC LIMIT 1"))
    if not row:
        return None
    ep = json.loads(row["script_json"])
    ep["audio_path"] = row.get("audio_path")
    return ep


def latest_week(conn) -> str | None:
    r = conn.execute("SELECT MAX(week_start) AS w FROM episodes").fetchone()
    return r["w"] if r else None


def episode_stamp(conn, week: str) -> dict:
    """Collection time (KST) and the next measurement Sunday for the episode header."""
    from datetime import date

    run = _one(conn.execute("SELECT completed_at FROM runs WHERE week_start = ?", (week,)))
    collected_kst = None
    run_kst = None
    if run and run.get("completed_at"):
        try:
            dt = datetime.fromisoformat(run["completed_at"].replace("Z", "+00:00")).astimezone(KST)
            collected_kst = dt.strftime("%Y-%m-%d %H:%M")
            run_kst = dt.strftime("%H:%M")
        except ValueError:
            pass
    try:
        nxt = date.fromisoformat(week) + timedelta(days=7)
        next_week = nxt.isoformat()
    except ValueError:
        next_week = None
    return {"collected_kst": collected_kst, "run_kst": run_kst, "next_week": next_week}


def scope_counts(conn, week: str) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    tracked = conn.execute("SELECT COUNT(DISTINCT category_key) FROM rankings WHERE week_start = ?", (week,)).fetchone()[0]
    return {"total_categories": total, "tracked": tracked}


# -------------------------------------------------------------------- flips
def evidence_from_overview(payload: dict | None, category_key: str | None = None) -> dict | None:
    if not payload:
        return None
    ent = payload.get("entity") or {}
    ss = ent.get("score_summary") or {}
    qs = []
    for q in payload.get("questions") or []:
        qs.append({
            "slug": q.get("slug"), "text": q.get("text"),
            "inclusion_rate_4w": q.get("inclusion_rate_4w"),
            "mean_rank": q.get("mean_rank"), "status": q.get("status"),
        })
    qs.sort(key=lambda q: (-(q.get("inclusion_rate_4w") or 0), q.get("mean_rank") or 99))
    trend = []
    for t in payload.get("trend") or []:
        ck = (t.get("category") or {}).get("key")
        if category_key is None or ck == category_key:
            trend = [{"week_start": p.get("week_start"), "rank": p.get("rank"), "total": p.get("total")}
                     for p in (t.get("points") or [])]
            break
    return {
        "description": ent.get("description"),
        "website": ent.get("website"),
        "score_summary": ss,
        "questions": qs,
        "co_mentions": (payload.get("co_mentions") or [])[:5],
        "sources": (payload.get("sources") or [])[:5],
        "trend": trend,
    }


def get_flips(conn, week: str) -> list[dict]:
    flips = _rows(conn.execute(
        "SELECT * FROM flips WHERE week_start = ? ORDER BY COALESCE(score_gap, 1e9) ASC, category_key ASC", (week,)
    ))
    for f in flips:
        ov = _one(conn.execute("SELECT payload FROM entity_overviews WHERE entity_id = ?", (f["new_leader_id"],)))
        f["evidence"] = evidence_from_overview(json.loads(ov["payload"]) if ov else None, f["category_key"])
        f["anatomy"] = analyze_flip(f)
    return flips


def get_flip(conn, week: str, key: str) -> dict | None:
    f = _one(conn.execute("SELECT * FROM flips WHERE week_start = ? AND category_key = ?", (week, key)))
    if not f:
        return None
    ov = _one(conn.execute("SELECT payload FROM entity_overviews WHERE entity_id = ?", (f["new_leader_id"],)))
    f["evidence"] = evidence_from_overview(json.loads(ov["payload"]) if ov else None, key)
    f["anatomy"] = analyze_flip(f)
    return f


# --------------------------------------------------------------- categories
def get_category(conn, key: str) -> dict | None:
    cat = _one(conn.execute("SELECT * FROM categories WHERE key = ?", (key,)))
    if not cat:
        return None
    snap = _one(conn.execute(
        "SELECT * FROM category_snapshots WHERE category_key = ? ORDER BY week_start DESC LIMIT 1", (key,)
    ))
    week = snap["week_start"] if snap else None
    rankings = []
    if week:
        rankings = _rows(conn.execute(
            "SELECT rank, entity_id, entity_slug, entity_name, score, previous_rank FROM rankings "
            "WHERE category_key = ? AND week_start = ? ORDER BY rank ASC LIMIT 10", (key, week)
        ))
    flip = get_flip(conn, week, key) if week else None
    hist = _one(conn.execute(
        "SELECT payload FROM category_history WHERE category_key = ? ORDER BY week_start DESC LIMIT 1", (key,)
    ))
    history = None
    if hist:
        h = json.loads(hist["payload"])
        history = {"weeks": h.get("weeks") or [], "entities": (h.get("entities") or [])[:3]}
    return {"category": cat, "snapshot": snap, "week": week, "rankings": rankings, "flip": flip,
            "flip_count": conn.execute("SELECT COUNT(*) FROM flips WHERE category_key = ?", (key,)).fetchone()[0],
            "history": history}


def get_tracked(conn, week: str) -> list[dict]:
    """Every category with a stored ranking snapshot in the latest week, flips first."""
    keys = [r["category_key"] for r in _rows(conn.execute(
        "SELECT DISTINCT category_key FROM rankings WHERE week_start = ?", (week,)))]
    flips = {f["category_key"]: f for f in get_flips(conn, week)}
    out = []
    for k in keys:
        top = _rows(conn.execute(
            "SELECT rank, entity_id, entity_slug, entity_name, score, previous_rank FROM rankings "
            "WHERE category_key = ? AND week_start = ? ORDER BY rank ASC LIMIT 2", (k, week)))
        if not top:
            continue
        cat = _one(conn.execute("SELECT * FROM categories WHERE key = ?", (k,))) or {"key": k, "name_ko": k}
        f = flips.get(k)
        out.append({
            "key": k, "name": cat.get("name_ko") or k, "level": cat.get("level"),
            "top": top[0], "second": top[1] if len(top) > 1 else None,
            "flip": f,
            "gap": round(float(top[0]["score"] or 0) - float(top[1]["score"] or 0), 2) if len(top) > 1 else None,
        })
    out.sort(key=lambda t: (0 if t["flip"] else 1, t["flip"]["score_gap"] if t["flip"] else 1e9, t["name"]))
    return out


# ------------------------------------------------------------------- brands
def get_brand(conn, slug_or_id: str) -> dict | None:
    row = _one(conn.execute(
        "SELECT * FROM entity_overviews WHERE entity_id = ? OR slug = ? LIMIT 1", (slug_or_id, slug_or_id)
    ))
    if not row:
        return None
    payload = json.loads(row["payload"])
    ent = payload.get("entity") or {}
    ev = evidence_from_overview(payload, None)
    # the category this brand was collected through (the flip)
    flip = _one(conn.execute(
        "SELECT * FROM flips WHERE new_leader_id = ? ORDER BY week_start DESC LIMIT 1", (row["entity_id"],)))
    # the full trend (all categories) for the brand page
    trend_all = []
    for t in payload.get("trend") or []:
        trend_all.append({
            "category": t.get("category") or {},
            "points": [{"week_start": p.get("week_start"), "rank": p.get("rank"), "total": p.get("total")}
                       for p in (t.get("points") or [])],
        })
    return {"entity_id": row["entity_id"], "slug": row["slug"], "name": row["name"], "week_start": row["week_start"],
            "payload": payload, "entity": ent, "evidence": ev, "flip": flip, "trend_all": trend_all,
            "categories": payload.get("categories") or []}


def get_brand_for_question(conn, slug: str) -> list[dict]:
    out = []
    rows = _rows(conn.execute("SELECT entity_id, slug, name, week_start, payload FROM entity_overviews"))
    for r in rows:
        p = json.loads(r["payload"])
        for q in p.get("questions") or []:
            if q.get("slug") == slug:
                out.append({
                    "question": q, "entity_id": r["entity_id"], "entity_slug": r["slug"], "entity_name": r["name"],
                    "week_start": r["week_start"], "payload": p,
                })
                break
    return out


# ------------------------------------------------------------------- status
def collector_status(conn) -> dict:
    q = lambda sql, *p: conn.execute(sql, p).fetchone()[0]  # noqa: E731
    runs = _rows(conn.execute("SELECT * FROM runs ORDER BY week_start DESC LIMIT 4"))
    last_calls = _rows(conn.execute(
        "SELECT ts, endpoint, status, quota_remaining, quota_limit, quota_month_remaining, duration_ms, note "
        "FROM api_calls ORDER BY id DESC LIMIT 12"))
    start_kst = datetime.now(KST).replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_kst.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today = _one(conn.execute(
        "SELECT COUNT(*) AS n, SUM(CASE WHEN status = 200 THEN 1 ELSE 0 END) AS ok, "
        "SUM(CASE WHEN status = 304 THEN 1 ELSE 0 END) AS nm, SUM(CASE WHEN status = 429 THEN 1 ELSE 0 END) AS rl, "
        "SUM(CASE WHEN status >= 500 THEN 1 ELSE 0 END) AS err FROM api_calls WHERE ts >= ?", (start_utc,)))
    last_ok = _one(conn.execute("SELECT ts, endpoint, status FROM api_calls WHERE status IN (200, 304) ORDER BY id DESC LIMIT 1"))
    last_bad = _one(conn.execute("SELECT ts, endpoint, status FROM api_calls WHERE status NOT IN (200, 304) ORDER BY id DESC LIMIT 1"))
    counts = {
        "categories": q("SELECT COUNT(*) FROM categories"), "rankings": q("SELECT COUNT(*) FROM rankings"),
        "flips": q("SELECT COUNT(*) FROM flips"), "overviews": q("SELECT COUNT(*) FROM entity_overviews"),
        "episodes": q("SELECT COUNT(*) FROM episodes"),
    }
    completed_weeks = [r["week_start"] for r in runs if r["status"] == "completed"]
    latest_run = runs[0] if runs else None
    latest_ep_week = latest_week(conn)
    warnings = []
    if not runs:
        warnings.append("수집 기록이 아직 없습니다. 폴러(`collector/poller.py`)를 먼저 실행해 주세요.")
    elif latest_run and latest_run["status"] != "completed":
        warnings.append(f"{latest_run['week_start']} 주 측정이 아직 진행 중입니다 ({latest_run['status']}). "
                        f"완료 전까지는 {latest_ep_week or '이전'} 회차를 보여드립니다.")
    if completed_weeks and latest_ep_week and completed_weeks[0] != latest_ep_week:
        warnings.append(f"최신 완료 주({completed_weeks[0]})의 방송이 아직 만들어지지 않아 "
                        f"{latest_ep_week} 회차를 보여드립니다.")
    if last_bad and (not last_ok or last_bad["ts"] > last_ok["ts"]) and last_bad["status"] >= 500:
        warnings.append(f"마지막 API 호출이 실패({last_bad['status']})했습니다. 다음 수집 주기에 다시 시도합니다.")
    return {
        "runs": runs, "last_calls": last_calls, "today": today or {}, "last_ok": last_ok, "last_bad": last_bad,
        "counts": counts, "warnings": warnings, "latest_ep_week": latest_ep_week,
        "latest_completed_week": completed_weeks[0] if completed_weeks else None,
        "minute_limit": 10, "daily_limit": 100,
    }
