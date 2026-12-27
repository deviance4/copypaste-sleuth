"""Week codes and GenRank.com page URLs.

GenRank.com's Korean index starts a week on Sunday 00:00 KST. The edition code
used in permanent edition pages (/ko-kr/w/{YYYY-WW}/c/{category}) is the
Sunday-start week number: the week that contains January 1st is week 1 of that
year. Example: week_start 2026-12-27 -> "2026-53" (checked against
genrank.com/ko-kr/c/orgs-brands, which shows "주차 2026-53" for the
2026-12-27 edition).
"""
from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import quote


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
