"""Flip Anatomy — a small deterministic classifier for *how* a #1 flipped.

It turns GenRank.com numbers that already exist in the stored responses into
plain-language findings (no extra API calls):

  계단식 돌파    four-week rank climb of 3+ places, never falling back (e.g. 8→5→3→1)
  질문 하나 독식  the new #1 is named in >=90% of the 4-week AI answers for its top question
  초박빙        the gap to #2 is under 1% of the new #1's score
  동시 언급 없음  the dethroned #1 is not among the new #1's top co-mentioned brands
"""
from __future__ import annotations

from typing import Any

TAG_STEP = "계단식 돌파"
TAG_SINGLE = "질문 하나 독식"
TAG_PHOTO = "초박빙"
TAG_NO_CO = "밀려난 1위와 동시 언급 없음"


def analyze_flip(f: dict[str, Any]) -> dict[str, Any]:
    ev = f.get("evidence") or {}
    top_score = f.get("new_leader_score")
    gap = f.get("score_gap")
    gap_pct = round(float(gap) / float(top_score) * 100, 2) if (gap is not None and top_score) else None

    trend = ev.get("trend") or []
    ranks = [p.get("rank") for p in trend if p.get("rank") is not None]
    step_climb = (
        len(ranks) >= 3
        and ranks[0] >= ranks[-1]
        and (ranks[0] - ranks[-1]) >= 3
        and all(ranks[i] >= ranks[i + 1] for i in range(len(ranks) - 1))
    )

    qs = ev.get("questions") or []
    top_q = qs[0] if qs else None
    single_question = bool(top_q and (top_q.get("inclusion_rate_4w") or 0) >= 0.90)
    photo_finish = bool(gap_pct is not None and gap_pct < 1.0)

    prev_slug = f.get("prev_leader_slug")
    co = ev.get("co_mentions") or []
    prev_in_co = None
    if prev_slug and co:
        prev_in_co = any((c.get("slug") == prev_slug) for c in co)
    no_co = prev_in_co is False

    tags: list[str] = []
    if step_climb:
        tags.append(TAG_STEP)
    if single_question:
        tags.append(TAG_SINGLE)
    if photo_finish:
        tags.append(TAG_PHOTO)
    if no_co:
        tags.append(TAG_NO_CO)

    return {
        "gap_pct": gap_pct,
        "trend": trend,
        "ranks": ranks,
        "step_climb": step_climb,
        "single_question": single_question,
        "photo_finish": photo_finish,
        "top_question": top_q,
        "prev_in_co": prev_in_co,
        "no_co_mention": no_co,
        "tags": tags,
    }
