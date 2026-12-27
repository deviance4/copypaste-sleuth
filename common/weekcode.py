"""Week codes and GenRank.com page URLs.

GenRank.com's Korean index starts a week on Sunday 00:00 KST. The edition code
used in permanent edition pages (/ko-kr/w/{YYYY-WW}/c/{category}) is the
Sunday-start week number: the week that contains January 1st is week 1 of that
year. Example: week_start 2026-12-27 -> "2026-53" (checked against
genrank.com/ko-kr/c/orgs-brands, which shows "주차 2026-53" for the
2026-12-27 edition).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

try:  # Python 3.9+ standard library
    from zoneinfo import ZoneInfo

    KST = ZoneInfo("Asia/Seoul")
except Exception:  # pragma: no cover - fallback when tzdata is missing
    KST = timezone(timedelta(hours=9))

WEEKDAYS_KO = ("월", "화", "수", "목", "금", "토", "일")


def week_code(week_start: str) -> str:
    d = date.fromisoformat(week_start)
    thursday = d + timedelta(days=4)  # the year the week belongs to (ISO-like rule)
    year = thursday.year
    jan1 = date(year, 1, 1)
    days_since_sunday = (jan1.weekday() + 1) % 7  # Monday=0 .. Sunday=6
    week1_sunday = jan1 - timedelta(days=days_since_sunday)
    number = (d - week1_sunday).days // 7 + 1
    return f"{year}-{number:02d}"


def korean_date(week_start: str) -> str:
    d = date.fromisoformat(week_start)
    return f"{d.year}년 {d.month}월 {d.day}일"


def weekday_ko(d: date) -> str:
    return WEEKDAYS_KO[d.weekday()]


def next_week_start(week_start: str) -> str:
    """The GenRank week after `week_start` (weeks start Sunday 00:00 KST)."""
    return (date.fromisoformat(week_start) + timedelta(days=7)).isoformat()


def seoul_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(KST)
    return now.astimezone(KST) if now.tzinfo is not None else now.replace(tzinfo=KST)


def dday_label(target_date: str, now: datetime | None = None) -> str:
    """D-n label counted in KST calendar days (never hard-coded)."""
    n = (date.fromisoformat(target_date) - seoul_now(now).date()).days
    if n > 0:
        return f"D-{n}"
    if n == 0:
        return "D-day"
    return f"D+{-n}"


def next_refresh_info(week_start: str, now: datetime | None = None) -> dict:
    """Next measurement week / weekly-refresh schedule for the given seed week.

    Weekly measurement completes Sunday 01:29-01:36 KST, so the GitHub Actions
    refresh runs every Sunday 02:00 KST (Saturday 17:00 UTC)."""
    nxt = date.fromisoformat(next_week_start(week_start))
    wd = weekday_ko(nxt)
    nxt_ko = f"{nxt.isoformat()}({wd})"
    return {
        "next_week": nxt.isoformat(),
        "next_week_ko": nxt_ko,
        "next_week_at": f"{nxt_ko} 00:00 KST",
        "refresh_at": f"{nxt_ko} 02:00 KST",
        "dday": dday_label(nxt.isoformat(), now),
        "line": f"다음 자동 갱신 {nxt_ko} 02:00 KST ({dday_label(nxt.isoformat(), now)})",
    }


def genrank_home() -> str:
    return "https://www.genrank.com/ko-kr"


def genrank_category_url(key: str) -> str:
    return f"https://www.genrank.com/ko-kr/c/{quote(key, safe='')}"


def genrank_edition_category_url(week_start: str, key: str) -> str:
    return f"https://www.genrank.com/ko-kr/w/{week_code(week_start)}/c/{quote(key, safe='')}"


def genrank_entity_url(slug: str) -> str:
    return f"https://www.genrank.com/ko-kr/e/{quote(slug, safe='')}"


def genrank_question_url(slug: str) -> str:
    return f"https://www.genrank.com/ko-kr/q/{quote(slug, safe='')}"
