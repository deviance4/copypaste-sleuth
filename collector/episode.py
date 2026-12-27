"""Builds the 60-second Korean radio script from facts stored in flips.db.

Everything factual in the script comes from GenRank.com API v2 responses in the
database: category names, ranks, scores, question texts, inclusion rates and the
four-week trend. No numbers are written by hand in the copy.

Structure of the 60-second episode (top-3 + 단신 3건, ~320–360 chars):
  1. intro          — what this is, "AI 추천 1위", measurement date
  2. flip segments  — the tightest races first (smallest score gap), up to 3
  3. "단신"          — any remaining flips, one line
  4. subscribe line — what a subscription does next week
  5. outro          — "AI 추천 측정, 출처는 GenRank.com"

Timings are proportional to the spoken text length so that the captions stay in
sync with a TTS track generated from the same lines.

Cross-validation (2026-12-27, Muse + Gemini Neon/높음) changed three things in a
previous draft: (a) say "AI 추천" explicitly, (b) cut the script from ~454 chars
(≈75–80 s spoken) to this shorter top-3 + 단신 layout, (c) name the dethroned
#1 and read brand names unambiguously ("로지텍 버티컬 마우스 Lift").
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from common.anatomy import analyze_flip
from common.weekcode import week_code

DURATION_SEC = 60
MAX_MAIN_SEGMENTS = 3
TARGET_CHARS = 420          # ≈ 380 spoken syllables ≈ 58–62 s at radio pace (TTS ≈ 450 chars/min)
MIN_MAIN_SEGMENTS = 2

# Editorial pronunciation table (only for reading aloud; UI keeps real names).
SPOKEN_CATEGORY = {
    "products-electronics-networking": "공유기",
    "products-electronics-speakers": "스피커·홈오디오",
    "content-gaming-console": "콘솔 게임",
    "products-sports-running": "러닝화",
    "products-electronics-peripherals": "주변기기",
    "software-entertainment-musicstreaming": "음악 앱",
    "products-food-coffee": "커피",
    "products-vehicles-ev": "전기차",
    "products-pets-cat-food": "고양이 사료",
    "products-health-sports-nutrition": "스포츠 영양 보충제",
}
SPOKEN_BRAND = {
    "Lift": "로지텍 버티컬 마우스 Lift",
    "TP-Link Deco BE63": "TP-Link",
    "Logitech MX Keys S": "로지텍 MX Keys S",
    "Spotify": "스포티파이",
    "젤다의 전설: 오카리나 오브 타임": "젤다 오카리나 오브 타임",
    "젤다의 전설: 브레스 오브 더 와일드": "브레스 오브 더 와일드",
}


def _pct(x) -> str:
    v = round(float(x) * 100, 1)
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _num(x) -> str:
    return f"{float(x):.2f}"


def _mmss(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def _has_batchim(word: str) -> bool:
    """True when the last syllable takes the particle 이 (받침 있음)."""
    if not word:
        return False
    ch = word[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - ord("가")) % 28 != 0
    if ch.isdigit():
        return ch in "013678"
    return False


def _iga(word: str) -> str:
    return word + ("이" if _has_batchim(word) else "가")


def _eun(word: str) -> str:
    """word + 은/는 (e.g. '콘솔 게임은', '러닝화는')."""
    return word + ("은" if _has_batchim(word) else "는")


def _spoken_cat(f: dict) -> str:
    return SPOKEN_CATEGORY.get(f["category_key"]) or (f.get("category_name") or f["category_key"]).replace(" 및 ", "·")


def _spoken_brand(name: str | None) -> str:
    if not name:
        return ""
    return SPOKEN_BRAND.get(name, name)


def _korean_date(week_start: str) -> str:
    d = datetime.strptime(week_start, "%Y-%m-%d")
    return f"{d.year}년 {d.month}월 {d.day}일"


def _load_flips(conn, week: str) -> list[dict]:
    from server.queries import evidence_from_overview  # local import: shared shape

    rows = conn.execute(
        "SELECT * FROM flips WHERE week_start = ? ORDER BY COALESCE(score_gap, 1e9) ASC, category_key ASC",
        (week,),
    ).fetchall()
    out = []
    for r in rows:
        f = dict(r)
        ov = conn.execute("SELECT payload FROM entity_overviews WHERE entity_id = ?", (f["new_leader_id"],)).fetchone()
        f["evidence"] = evidence_from_overview(json.loads(ov["payload"]) if ov else None, f["category_key"])
        f["overview"] = {"entity": json.loads(ov["payload"]).get("entity")} if ov else None
        f["anatomy"] = analyze_flip(f)
        out.append(f)
    return out


def _segment_text(f: dict) -> str:
    """One flip in about 9–13 seconds. Evidence angle is chosen by Flip Anatomy."""
    cat = _spoken_cat(f)
    new = _spoken_brand(f["new_leader_name"])
    old = _spoken_brand(f.get("prev_leader_name")) or "신규"
    a = f["anatomy"]
    gap = f.get("score_gap")

    if f.get("kind") != "flip" or not f.get("prev_leader_name"):
        return f"{cat}. {new}{'이' if _has_batchim(new) else '가'} 이번 주 처음 1위에 올랐습니다."
    if a["step_climb"]:
        seq = "·".join(str(r) for r in a["ranks"][:-1])
        return (f"{cat}. {new}{'이' if _has_batchim(new) else '가'} 4주간 {seq}위를 거쳐 "
                f"{_num(gap)}점 차로 {old}{'을' if _has_batchim(old) else '를'} 제쳤습니다.")
    if a["single_question"] and a["top_question"]:
        q = a["top_question"]
        return (f"{cat}. {old}에서 {new}로 {_num(gap)}점 차 역전. "
                f"'{q['text']}' 질문, 최근 4주 AI 답변 {_pct(q['inclusion_rate_4w'])}%가 이 이름을 언급했습니다.")
    if gap is not None:
        return f"{cat}. {new}{'이' if _has_batchim(new) else '가'} {_num(gap)}점 차로 {old}{'을' if _has_batchim(old) else '를'} 제치고 1위가 됐습니다."
    return f"{cat}. 1위가 {old}에서 {new}로 바뀌었습니다."


def _also_text(rest: list[dict]) -> str:
    items = []
    for f in rest:
        cat = _eun(_spoken_cat(f))
        new = _spoken_brand(f["new_leader_name"])
        items.append(f"{cat} {_iga(new)}")
    return "단신입니다. " + ", ".join(items) + " 새로 1위에 올랐습니다."


def _compose(flips: list[dict], week: str, main_n: int) -> list[dict]:
    short_date = _korean_date(week).split(" ", 1)[1]  # "12월 27일"
    lines: list[dict] = [{
        "kind": "intro", "category_key": None, "category_name": None,
        "text": f"일요일 아침 60초. AI 추천 1위가 바뀐 곳만 전합니다. {short_date} 측정.",
    }]
    main = flips[:main_n]
    rest = flips[main_n:]
    for f in main:
        a = f["anatomy"]
        lines.append({
            "kind": "flip", "category_key": f["category_key"], "category_name": f["category_name"],
            "new_leader": f["new_leader_name"], "prev_leader": f.get("prev_leader_name"),
            "text": _segment_text(f),
            "question_slug": (a["top_question"] or {}).get("slug"),
            "question_text": (a["top_question"] or {}).get("text"),
            "tags": a["tags"],
        })
    if rest:
        lines.append({
            "kind": "also", "category_key": None, "category_name": None,
            "category_keys": [f["category_key"] for f in rest],
            "text": _also_text(rest),
        })
    lines.append({
        "kind": "subscribe", "category_key": None, "category_name": None,
        "text": "관심 카테고리를 구독하면 다음 주엔 그곳 변동만 먼저 들려드립니다.",
    })
    lines.append({
        "kind": "outro", "category_key": None, "category_name": None,
        "text": "AI 추천 측정, 출처는 GenRank.com.",
    })
    return lines


def _assign_times(lines: list[dict], duration: float) -> None:
    """Split `duration` seconds across the lines in proportion to spoken characters."""
    weights = [max(1, len(l["text"].replace(" ", ""))) for l in lines]
    total = sum(weights)
    t = 0.0
    for i, (l, w) in enumerate(zip(lines, weights)):
        start = t
        t = t + duration * w / total
        l["i"] = i
        l["start"] = round(start, 2)
        l["end"] = round(duration if i == len(lines) - 1 else t, 2)
        l["start_label"] = _mmss(l["start"])
        l["end_label"] = _mmss(l["end"])
        l["chars"] = len(l["text"])


def retime_episode(ep: dict, duration_sec: float, audio: dict | None = None) -> dict:
    """Re-time captions to the measured TTS track (e.g. 55.87 s from ffprobe).

    The nominal script is laid out for DURATION_SEC (60 s); once a voice track is
    synthesized its real length differs, so every line's start/end/label is rescaled
    proportionally to the same spoken-character weights. The audio metadata is kept
    in the episode JSON so docs and the UI can show what the timings were measured from.
    """
    duration_sec = round(float(duration_sec), 2)
    _assign_times(ep["lines"], duration_sec)
    ep["duration_sec"] = duration_sec
    ep["chars_per_sec"] = round(ep["char_count"] / duration_sec, 2)
    if audio is not None:
        ep["audio"] = audio
    return ep


def build_episode(conn, week_start: str) -> dict:
    flips = _load_flips(conn, week_start)
    if not flips:
        raise ValueError(f"no flips stored for week {week_start}")

    main_n = min(MAX_MAIN_SEGMENTS, len(flips))
    lines = _compose(flips, week_start, main_n)
    while main_n > MIN_MAIN_SEGMENTS and sum(len(l["text"]) for l in lines) > TARGET_CHARS:
        main_n -= 1
        lines = _compose(flips, week_start, main_n)

    _assign_times(lines, DURATION_SEC)
    char_count = sum(len(l["text"]) for l in lines)
    main = flips[:main_n]
    rest = flips[main_n:]
    date_ko = _korean_date(week_start)

    names = [f["category_name"] for f in main]
    names_tail = f" 외 {len(rest)}곳" if rest else ""
    title = f"AI 추천 1위가 바뀐 {len(flips)}곳: {', '.join(names)}{names_tail} — {date_ko} 주간 브리핑"
    heading = f"AI 추천 1위가 바뀐 {len(flips)}곳"
    description = (
        f"{date_ko} 측정. 60초 라디오로 듣는 GenRank.com AI 추천 1위 변동 브리핑. "
        + " / ".join(f"{f['category_name']}: {f.get('prev_leader_name') or '신규'} → {f['new_leader_name']}" for f in flips)
    )

    facts = []
    for f in flips:
        a = f["anatomy"]
        facts.append({
            "category_key": f["category_key"],
            "category_name": f["category_name"],
            "kind": f["kind"],
            "new_leader": f["new_leader_name"],
            "new_leader_id": f["new_leader_id"],
            "new_leader_slug": f.get("new_leader_slug"),
            "new_leader_score": f["new_leader_score"],
            "new_leader_prev_rank": f["new_leader_prev_rank"],
            "prev_leader": f.get("prev_leader_name"),
            "prev_leader_slug": f.get("prev_leader_slug"),
            "prev_leader_score": f.get("prev_leader_score"),
            "runner_up": f.get("runner_up_name"),
            "score_gap": f.get("score_gap"),
            "gap_pct": a["gap_pct"],
            "trend": [{"week_start": p["week_start"], "rank": p["rank"], "total": p.get("total")} for p in a["trend"]],
            "top_question": {"slug": (a["top_question"] or {}).get("slug"),
                             "text": (a["top_question"] or {}).get("text"),
                             "inclusion_rate_4w": (a["top_question"] or {}).get("inclusion_rate_4w"),
                             "mean_rank": (a["top_question"] or {}).get("mean_rank")} if a["top_question"] else None,
            "tags": a["tags"],
        })

    return {
        "week_start": week_start,
        "week_code": week_code(week_start),
        "week_label": f"{date_ko} 측정",
        "title": title,
        "heading": heading,
        "description": description,
        "duration_sec": DURATION_SEC,
        "char_count": char_count,
        "chars_per_sec": round(char_count / DURATION_SEC, 2),
        "main_count": main_n,
        "lines": lines,
        "featured_keys": [f["category_key"] for f in main],
        "also_keys": [f["category_key"] for f in rest],
        "flip_keys": [f["category_key"] for f in flips],
        "facts": facts,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def plain_script(ep: dict) -> str:
    """Transcript as plain text (for docs/episode-*.md and TTS input)."""
    out = [f"# {ep['title']}", "", f"- 측정 주: {ep['week_start']} (주차 코드 {ep['week_code']})",
           f"- 길이: {ep['duration_sec']}초 · {ep['char_count']}자 · 출처: GenRank.com", ""]
    for l in ep["lines"]:
        out.append(f"**[{l['start_label']}–{l['end_label']}]** {l['text']}")
        out.append("")
    return "\n".join(out)
