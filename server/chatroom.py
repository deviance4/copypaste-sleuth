"""카톡 단톡방 .txt 레퍼런스 파서·분석기 (Python) — server/static/app.js 의 /chat 로직과 같은 규칙.

The browser does all of this locally with FileReader (server transfer 0 B). This module
mirrors the same rules in Python so tests can verify sample-room.txt expectations and
the exact event definitions:

  parse_room(text)            PC / Mac / Android / iPhone / CSV 5 formats, multi-line merge,
                              system lines skipped, minute resolution
  analyze_room(text, dict_)   ① 화자별 '순위 그대로 나열' ② 질문→답장 2분 내 ≥80자·2곳 이상 순서대로
                              ③ 링크 교차(인용 도메인 vs 제휴·추적 패턴) ④ 최다 언급 브랜드 TOP3
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

PC_DATE = re.compile(r"^-{3,}\s*(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일.*-{3,}$")
MAC_DATE = re.compile(r"^(\d{4})년 (\d{1,2})월 (\d{1,2})일 [월화수목금토일]요일$")
PC_MSG = re.compile(r"^\[(.+?)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$")
ANDROID = re.compile(r"^(\d{4})년 (\d{1,2})월 (\d{1,2})일 (오전|오후) (\d{1,2}):(\d{2}), (.+?) : (.*)$")
IPHONE = re.compile(r"^(\d{4})\. (\d{1,2})\. (\d{1,2})\. (오전|오후) (\d{1,2}):(\d{2}), (.+?) : (.*)$")
CSV = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2}),(.+?),(.*)$")

SYSTEM_LINE = re.compile(
    r"^(?:.{0,30}님이 (?:들어왔습니다|나갔습니다)\.?|.{0,30}님을 초대했습니다\.?|"
    r"사진|동영상|이모티콘|파일:.*|삭제된 메시지입니다\.)$")
SYSTEM_CONTENT = re.compile(r"^(?:사진|동영상|이모티콘|파일:.*|삭제된 메시지입니다\.)$")
SQUEEZE = re.compile(r"[^0-9a-z가-힣]+")
URL_RE = re.compile(r"https?://[^\s<>\"']+")
TRACKING_RE = re.compile(r"(utm_[a-z]+|coupa\.ng|link\.coupang\.com|[?&]ref=)", re.I)
QUESTION_WORDS = ("추천", "골라", "뭐가", "어때", "좋은")


def _to24(ampm: str, hour: int) -> int:
    if ampm == "오전":
        return 0 if hour == 12 else hour
    return 12 if hour == 12 else hour + 12


def _yday(y: int, m: int, d: int) -> int:
    from datetime import date
    return date(y, m, d).toordinal()


def parse_room(text: str) -> dict:
    text = (text or "").replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    messages: list[dict] = []
    cur_date: tuple[int, int, int] | None = None
    fmt = "lines"
    skipped = 0
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        m = PC_DATE.match(line) or MAC_DATE.match(line)
        if m:
            cur_date = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            fmt = "pc"
            continue
        msg = None
        m = PC_MSG.match(line)
        if m:
            who, ampm, hh, mm, body = m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), m.group(5)
            y, mo, d = cur_date if cur_date else (0, 0, 0)
            msg = {"speaker": who, "year": y, "month": mo, "day": d, "abs_min":
                   (_yday(y, mo, d) * 1440 if cur_date else None) + _to24(ampm, hh) * 60 + mm,
                   "text": body}
            if fmt == "lines":
                fmt = "pc"
        if msg is None:
            m = ANDROID.match(line)
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                ampm, hh, mm, who, body = m.group(4), int(m.group(5)), int(m.group(6)), m.group(7), m.group(8)
                msg = {"speaker": who, "year": y, "month": mo, "day": d,
                       "abs_min": _yday(y, mo, d) * 1440 + _to24(ampm, hh) * 60 + mm, "text": body}
                fmt = "android"
        if msg is None:
            m = IPHONE.match(line)
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                ampm, hh, mm, who, body = m.group(4), int(m.group(5)), int(m.group(6)), m.group(7), m.group(8)
                msg = {"speaker": who, "year": y, "month": mo, "day": d,
                       "abs_min": _yday(y, mo, d) * 1440 + _to24(ampm, hh) * 60 + mm, "text": body}
                fmt = "iphone"
        if msg is None:
            m = CSV.match(line)
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                hh, mm, who, body = int(m.group(4)), int(m.group(5)), m.group(7), m.group(8)
                msg = {"speaker": who, "year": y, "month": mo, "day": d,
                       "abs_min": _yday(y, mo, d) * 1440 + hh * 60 + mm, "text": body}
                fmt = "csv"
        if msg is not None:
            if SYSTEM_CONTENT.match(msg["text"].strip()):
                skipped += 1
                continue
            messages.append(msg)
            continue
        # not a message line — system notice or a continuation line of the previous message
        if SYSTEM_LINE.match(line):
            skipped += 1
            continue
        if messages:
            messages[-1]["text"] += "\n" + line
    if not messages:
        # fallback: line-by-line plain text (no timestamps or speakers)
        for raw in text.split("\n"):
            line = raw.strip()
            if line and not SYSTEM_LINE.match(line):
                messages.append({"speaker": "", "year": 0, "month": 0, "day": 0, "abs_min": None, "text": line})
        fmt = "lines"
    return {"format": fmt, "messages": messages, "skipped": skipped}


# ----------------------------------------------------------------- matching
def squeeze(s: str) -> str:
    return SQUEEZE.sub("", (s or "").lower())


def _is_ascii_alnum(c: str) -> bool:
    return bool(c) and c.isascii() and c.isalnum()


def _boundary_ok(text: str, start: int, end: int) -> bool:
    if start > 0 and _is_ascii_alnum(text[start - 1]) and _is_ascii_alnum(text[start]):
        return False
    if end < len(text) and _is_ascii_alnum(text[end]) and _is_ascii_alnum(text[end - 1]):
        return False
    return True


def _squeeze_with_map(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    pos: list[int] = []
    for i, ch in enumerate(text):
        c = ch.lower()
        if c.isalnum():
            chars.append(c)
            pos.append(i)
    return "".join(chars), pos


def present_variants(room_squeezed: str, variants: dict) -> list[tuple[str, str]]:
    return sorted([(v, n) for v, n in variants.items() if v in room_squeezed], key=lambda x: (-len(x[0]), x[0]))


def match_brands(text: str, cands: list[tuple[str, str]]) -> list[dict]:
    sq, pos = _squeeze_with_map(text)
    if not sq:
        return []
    found = []
    for v, name in cands:
        start = 0
        while True:
            i = sq.find(v, start)
            if i < 0:
                break
            j = i + len(v)
            ostart, oend = pos[i], pos[j - 1] + 1
            if _boundary_ok(text, ostart, oend):
                while oend < len(text) and text[oend] in ")]）":
                    oend += 1
                found.append((i, j, name, ostart, oend))
            start = i + 1
    found.sort(key=lambda c: (c[0], -(c[1] - c[0])))
    chosen = []
    last_end = -1
    for i, j, name, ostart, oend in found:
        if i < last_end:
            continue
        chosen.append({"brand": name, "start": ostart, "end": oend, "surface": text[ostart:oend]})
        last_end = j
    return chosen


def _cat_runs(matches: list[dict], brands: dict) -> list[dict]:
    """같은 카테고리에서 순위가 1씩 커지는(1→2→3) 가장 긴 연속 구간."""
    per_cat: dict[str, list[dict]] = {}
    seen: set[str] = set()
    for m in matches:
        name = m["brand"]
        meta = brands.get(name)
        if not meta or not meta.get("cat") or meta.get("rank") is None or name in seen:
            continue
        seen.add(name)
        per_cat.setdefault(meta["cat"], []).append(meta)
    runs: list[dict] = []
    for cat_key, items in per_cat.items():
        if len(items) < 2:
            continue
        best: list[dict] = []
        cur = [items[0]]
        for prev, nxt in zip(items, items[1:]):
            if nxt["rank"] == prev["rank"] + 1:
                cur.append(nxt)
            else:
                cur = [nxt]
            if len(cur) > len(best):
                best = list(cur)
        if len(best) >= 2:
            runs.append({"cat": cat_key, "cat_name": best[0]["cat_name"] or cat_key,
                         "brands": [b["name"] for b in best], "ranks": [b["rank"] for b in best],
                         "scores": [b["score"] for b in best]})
    runs.sort(key=lambda r: (-len(r["brands"]), r["ranks"][0]))
    return runs


def analyze_room(text: str, dict_: dict) -> dict:
    parsed = parse_room(text)
    messages = parsed["messages"]
    variants = dict_.get("variants") or {}
    brands = dict_.get("brands") or {}
    citation_domains = set(d.lower().replace("www.", "", 1) if d.lower().startswith("www.") else d.lower()
                           for d in (dict_.get("citation_domains") or []))
    room_sq = squeeze("\n".join(m["text"] for m in messages))
    cands = present_variants(room_sq, variants)

    # anonymous speaker ids A/B/C in order of first appearance
    order: list[str] = []
    per_msg: list[dict] = []
    for idx, m in enumerate(messages):
        sp = m["speaker"] or f"줄{idx + 1}"
        if sp not in order:
            order.append(sp)
        ms = match_brands(m["text"], cands)
        runs = _cat_runs(ms, brands) if ms else []
        per_msg.append({"idx": idx, "speaker": sp, "text": m["text"], "matches": ms, "runs": runs,
                        "abs_min": m["abs_min"], "date": (m["year"], m["month"], m["day"])})
    anon = {sp: ("ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i] if i < 26 else f"S{i + 1}") for i, sp in enumerate(order)}

    # ① 순위 그대로 나열 — one event per message (its best run)
    run_events = []
    for pm in per_msg:
        if pm["runs"]:
            r = pm["runs"][0]
            run_events.append({"idx": pm["idx"], "speaker": anon[pm["speaker"]],
                               "speaker_real": pm["speaker"], "text": pm["text"],
                               "run": r, "matches": pm["matches"]})
    by_speaker = {anon[sp]: 0 for sp in order}
    for e in run_events:
        by_speaker[e["speaker"]] += 1
    rep = max(run_events, key=lambda e: (len(e["run"]["brands"]), e["run"]["ranks"][0])) if run_events else None

    # ② 질문 → 답장 2분 이내 장문 (≥80자) + 같은 카테고리 2곳 이상 순서대로
    qa = []
    for i, pm in enumerate(per_msg):
        if i == 0 or not pm["runs"]:
            continue
        prev = per_msg[i - 1]
        if prev["speaker"] == pm["speaker"]:
            continue
        ptext = prev["text"]
        if not ("?" in ptext or any(w in ptext for w in QUESTION_WORDS)):
            continue
        if pm["abs_min"] is None or prev["abs_min"] is None:
            continue
        diff = pm["abs_min"] - prev["abs_min"]
        if diff < 0 or diff > 2:
            continue
        body = re.sub(r"https?://\S+", "", pm["text"]).strip()
        if len(body) < 80:
            continue
        r = pm["runs"][0]
        qa.append({"ask_speaker": anon[prev["speaker"]], "reply_speaker": anon[pm["speaker"]],
                   "diff_min": diff, "diff_label": "같은 분" if diff == 0 else f"{diff}분 뒤",
                   "chars": len(body), "run": r, "ask_text": ptext, "reply_text": pm["text"],
                   "idx": pm["idx"]})

    # ③ 링크 교차
    cited: list[dict] = []
    tracking: list[dict] = []
    other: list[dict] = []
    for pm in per_msg:
        for url in URL_RE.findall(pm["text"]):
            url = url.rstrip(".,;:!?)〉」']")
            host = (urlsplit(url).hostname or "").lower()
            base = host[4:] if host.startswith("www.") else host
            pats: list[str] = []
            for mm in TRACKING_RE.finditer(url):
                pat = mm.group(1)
                if pat.lower().startswith("utm_"):
                    pat = "utm_"
                if pat not in pats:
                    pats.append(pat)
            if pats:
                tracking.append({"url": url, "domain": base, "pattern": " · ".join(pats)})
            elif base in citation_domains or any(base.endswith("." + d) for d in citation_domains):
                cited.append({"url": url, "domain": base})
            else:
                other.append({"url": url, "domain": base})

    # ④ 최다 언급 브랜드 TOP3
    counts: dict[str, int] = {}
    for pm in per_msg:
        for m in pm["matches"]:
            counts[m["brand"]] = counts.get(m["brand"], 0) + 1
    top = []
    for name, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]:
        meta = brands.get(name) or {}
        top.append({"name": name, "count": cnt, "rank": meta.get("rank"), "score": meta.get("score"),
                    "cat": meta.get("cat"), "cat_name": meta.get("cat_name"), "slug": meta.get("slug")})

    dates = [(pm["date"]) for pm in per_msg if pm["date"] and pm["date"][0]]
    date_from = date_to = None
    if dates:
        date_from = min(dates)
        date_to = max(dates)
    return {
        "format": parsed["format"], "messages": len(messages), "speakers": len(order),
        "skipped_system": parsed["skipped"], "anon": anon,
        "date_from": date_from, "date_to": date_to,
        "present_variants": len(cands),
        "rank_runs": {"total": len(run_events), "by_speaker": by_speaker,
                      "events": run_events, "rep": rep},
        "qa": qa,
        "links": {"cited": cited, "tracking": tracking, "other": other},
        "top": top,
    }
