"""RFC 5545 calendar builder for the weekly re-sleuth reminder (GET /watch/{id}.ics).

One VEVENT per receipt: repeats every Sunday 09:00 KST (Asia/Seoul) — the weekly
GenRank measurement starts Sunday 00:00 KST and finishes around 01:30 KST, so 09:00
has the new week's numbers — with a VALARM display reminder at the start time.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from common.weekcode import next_week_start

PRODID = "-//CopyPasteSleuth//KO"


def _escape(value: str) -> str:
    v = (value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return v.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _fold(line: str, limit: int = 75) -> str:
    """Fold a content line to <=75 octets per RFC 5545 §3.1 (continuation starts with a space)."""
    if len(line.encode("utf-8")) <= limit:
        return line
    parts: list[str] = []
    cur: list[str] = []
    cur_bytes = 0
    max_bytes = limit
    for ch in line:
        cb = len(ch.encode("utf-8"))
        if cur_bytes + cb > max_bytes and cur:
            parts.append("".join(cur))
            cur = []
            cur_bytes = 0
            max_bytes = limit - 1  # leading space on continuation lines
        cur.append(ch)
        cur_bytes += cb
    if cur:
        parts.append("".join(cur))
    return "\r\n ".join(parts)


def build_watch_ics(token: str, site_url: str, week: str, *, now: datetime | None = None) -> str:
    """Weekly re-sleuth reminder for the receipt `token` (receipt URL {site}/r/{token})."""
    nxt = date.fromisoformat(next_week_start(week))
    start = f"{nxt.strftime('%Y%m%d')}T090000"
    end = f"{nxt.strftime('%Y%m%d')}T090500"
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = (site_url or "").rstrip("/")
    url = f"{base}/r/{token}"
    uid = f"{token}@weekly.copypaste-sleuth"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VTIMEZONE",
        "TZID:Asia/Seoul",
        "BEGIN:STANDARD",
        "DTSTART:19700101T000000",
        "TZOFFSETFROM:+0900",
        "TZOFFSETTO:+0900",
        "TZNAME:KST",
        "END:STANDARD",
        "END:VTIMEZONE",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{stamp}",
        f"DTSTART;TZID=Asia/Seoul:{start}",
        f"DTEND;TZID=Asia/Seoul:{end}",
        "RRULE:FREQ=WEEKLY;BYDAY=SU",
        f"SUMMARY:{_escape('복붙 감별소 — 내 검거함 다시 검거 (측정 주 갱신)')}",
        f"DESCRIPTION:{_escape('친구 추천 다시 검거 → ' + url)}",
        f"URL:{url}",
        "BEGIN:VALARM",
        "TRIGGER:-PT0M",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_escape('새 측정 주가 나왔어요 — 내 검거함 다시 검거')}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    body = "\r\n".join(_fold(ln) for ln in lines) + "\r\n"
    return body
