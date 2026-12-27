"""Server-side HTML rendering for Weekly Flip Radio (stdlib only, no client-side data fetching).

Editorial radio-schedule look: off-white paper, ink, terracotta accent, monospace
timestamps. Every page carries: title, meta description, og:image, canonical URL,
"출처: GenRank.com", the measurement week, and links to the GenRank.com pages the
numbers come from.
"""
from __future__ import annotations

import html
import json

from common.weekcode import (
    genrank_category_url,
    genrank_edition_category_url,
    genrank_entity_url,
    genrank_home,
    genrank_question_url,
    korean_date,
    week_code,
)

SITE_NAME = "Weekly Flip Radio"


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def score(x) -> str:
    try:
        return f"{float(x):.2f}"
    except (TypeError, ValueError):
        return "—"


def pct(x) -> str:
    try:
        v = round(float(x) * 100, 1)
    except (TypeError, ValueError):
        return "—"
    return f"{v:.1f}".rstrip("0").rstrip(".") + "%"


def short_date(week: str) -> str:
    try:
        y, m, d = week.split("-")
        return f"{int(m)}월 {int(d)}일"
    except Exception:
        return week or ""


def _kind_label(line: dict) -> str:
    k = line.get("kind")
    if k == "intro":
        return "오프닝"
    if k == "flip":
        return "1위 변동"
    if k == "also":
        return "그 밖에"
    if k == "subscribe":
        return "구독 안내"
    if k == "outro":
        return "출처"
    return "대본"


# ------------------------------------------------------------------ chrome
def page_shell(*, title: str, description: str, path: str, og_path: str, site_url: str,
               body: str, active: str = "", extra_head: str = "", og_type: str = "website") -> str:
    base = (site_url or "").rstrip("/")
    canonical = f"{base}{path}"
    og_url = f"{base}{og_path}"
    nav = [("/", "이번 주", "home"), ("/archive", "지난 호", "archive"),
           ("/#subscribe", "구독", "subscribe"), ("/status", "수집 상태", "status")]
    nav_html = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for href, label, key in nav
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="{esc(og_type)}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_url)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(og_url)}">
<meta name="theme-color" content="#F4EFE6">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="/feed.xml">
<link rel="stylesheet" href="/static/style.css">
<script src="/static/player.js" defer></script>
{extra_head}</head>
<body>
<a class="skip" href="#main">본문으로 건너뛰기</a>
<header class="nameplate">
  <div class="nameplate-inner">
    <a class="logo" href="/">Weekly Flip Radio<span class="logo-dot" aria-hidden="true">.</span></a>
    <p class="tagline">일요일 아침 · 출근 전 60초 · AI 추천 1위가 바뀐 카테고리만 듣는 주간 라디오</p>
    <nav class="nav" aria-label="주요 메뉴">{nav_html}</nav>
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="colophon">
  <div class="colophon-inner">
    <p class="source-line">출처: GenRank.com <a href="{genrank_home()}" rel="noopener">원문 열기 ↗</a></p>
    <p>Weekly Flip Radio는 GenRank.com 공개 API v2로 받은 주간 측정 결과를 저장해 다시 보여줍니다. GenRank.com 순위는 AI 서비스 답변에서 이름이 오른 정도를 잰 것이며, 제품의 품질이나 판매 순위가 아닙니다.</p>
    <p class="colophon-links"><a href="/status">수집 상태</a> · <a href="/feed.xml">RSS</a> · <a href="/archive">지난 호</a> · <a href="{genrank_home()}" rel="noopener">GenRank.com 한국어 인덱스</a></p>
  </div>
</footer>
</body>
</html>
"""


# ------------------------------------------------------------------- player
def _clock(seconds: float) -> str:
    s = int(round(float(seconds)))
    return f"{s // 60:02d}:{s % 60:02d}"


def _scale_svg(duration: float = 60) -> str:
    """Tuner-style tick scale: big ticks every 5 s, small ticks every second."""
    duration = float(duration)
    ticks = []
    for s in range(0, int(duration) + 1):
        x = 6 + (s / duration) * 588
        if s % 5 == 0:
            ticks.append(f'<line x1="{x:.1f}" y1="2" x2="{x:.1f}" y2="26" class="tick major"/>')
            if s % 15 == 0:
                ticks.append(f'<text x="{x:.1f}" y="44" text-anchor="middle" class="tick-label">{s // 60}:{s % 60:02d}</text>')
        else:
            ticks.append(f'<line x1="{x:.1f}" y1="12" x2="{x:.1f}" y2="26" class="tick"/>')
    return (f'<svg class="scale" viewBox="0 0 600 50" role="img" aria-label="0초에서 {duration:g}초까지의 눈금">'
            + "".join(ticks) + "</svg>")


def player_console(ep: dict, audio_url: str | None) -> str:
    lines = ep["lines"]
    first = lines[0]["text"] if lines else ""
    audio_tag = ""
    if audio_url:
        audio_tag = f'<audio id="wfr-audio" preload="metadata" src="{esc(audio_url)}"></audio>'
    note = ("음성 파일이 있으면 그대로 재생하고, 없으면 60초 타이머에 맞춰 자막을 따라갑니다."
            if audio_url else "아직 음성 파일이 없어 60초 타이머로 대본을 따라갑니다. 재생을 누르면 자막이 시간에 맞춰 넘어갑니다.")
    dur = float(ep['duration_sec'])
    band = []
    for ln in lines:
        span = max(0.5, float(ln['end']) - float(ln['start']))
        pct_w = span / dur * 100
        band.append(f'<span class="band band-{esc(ln["kind"])}" style="width:{pct_w:.2f}%" '
                    f'title="{esc(ln["start_label"])} {esc(_kind_label(ln))}"></span>')
    return f"""
<section class="console" id="player" aria-label="60초 라디오 플레이어"
         data-duration="{dur:g}" data-has-audio="{'1' if audio_url else '0'}">
  <div class="console-top">
    <span class="onair"><span class="onair-dot" aria-hidden="true"></span> ON AIR · EP.{int(week_code(ep['week_start']).split('-')[1])} <span class="onair-date">· AI 추천 측정 {esc(ep['week_start'])}</span></span>
    <span class="clock" aria-live="off"><span id="clock-now">00:00</span> / <span id="clock-total">{_clock(dur)}</span></span>
  </div>
  <div class="console-main">
    <button id="play" class="play" type="button" aria-label="재생" data-state="paused">
      <svg class="icon-play" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>
      <svg class="icon-pause" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h4v14H7zM13 5h4v14h-4z"/></svg>
      <span class="play-label">재생</span>
    </button>
    <div class="dial">
      <div class="scale-wrap">
        {_scale_svg(dur)}
        <div class="needle" id="needle" aria-hidden="true"></div>
      </div>
      <div class="tape" aria-hidden="true">{''.join(band)}</div>
      <p class="now" id="now-line" aria-live="polite">{esc(first)}</p>
    </div>
  </div>
  <p class="console-note">{esc(note)}</p>
  {audio_tag}
</section>"""


# ----------------------------------------------------------------- schedule
def schedule(ep: dict, subs: set[str], only_subs: bool) -> str:
    rows = []
    for line in ep["lines"]:
        keys = set()
        if line.get("category_key"):
            keys.add(line["category_key"])
        keys.update(line.get("category_keys") or [])
        matched = True
        if only_subs and keys:
            matched = bool(keys & subs)
        if not matched:
            continue
        links = []
        if line.get("kind") == "flip" and line.get("category_key"):
            k = line["category_key"]
            links.append(f'<a href="/category/{esc(k)}">{esc(line.get("category_name") or k)} 근거</a>')
            links.append(f'<a href="{genrank_edition_category_url(ep["week_start"], k)}" rel="noopener">GenRank.com {week_code(ep["week_start"])} 에디션 ↗</a>')
        elif line.get("kind") == "also" and line.get("category_keys"):
            for k in line["category_keys"]:
                links.append(f'<a href="/category/{esc(k)}">{esc(_cat_name(k))}</a>')
        link_html = f'<span class="cue-links">{" · ".join(links)}</span>' if links else ""
        rows.append(
            f'<li class="cue" data-kind="{esc(line.get("kind"))}" data-start="{line["start"]}" data-end="{line["end"]}"'
            f'{" data-cats=" + esc(",".join(sorted(keys))) if keys else ""}>'
            f'<button type="button" class="cue-seek" data-start="{line["start"]}">'
            f'<span class="cue-time">{esc(line["start_label"])}</span>'
            f'<span class="cue-kind">{esc(_kind_label(line))}</span>'
            f'<span class="cue-text">{esc(line["text"])}</span>'
            f'</button>{link_html}</li>'
        )
    return "\n".join(rows)


_CAT_NAMES: dict[str, str] = {}


def _cat_name(key: str) -> str:
    return _CAT_NAMES.get(key, key)


def set_cat_names(mapping: dict[str, str]) -> None:
    _CAT_NAMES.clear()
    _CAT_NAMES.update(mapping)


# -------------------------------------------------------------------- trend
def trend_ladder(trend: list[dict]) -> str:
    """Small rank ladder: week -> rank (rank 1 at the top)."""
    if not trend:
        return ""
    pts = trend[-4:]
    n = len(pts)
    w, h = 64 * n, 46
    rows = []
    lo, hi = 1, max([p.get("rank") or 1 for p in pts] + [2])
    for i, p in enumerate(pts):
        r = p.get("rank") or hi
        y = 8 + (0 if hi == 1 else (r - lo) / (hi - lo)) * 26
        x = 32 + i * 64
        rows.append(f'<circle cx="{x}" cy="{y:.1f}" r="4.5" class="ladder-dot"/>')
        rows.append(f'<text x="{x}" y="{y - 10:.1f}" text-anchor="middle" class="ladder-rank">{r}</text>')
        rows.append(f'<text x="{x}" y="{h - 2}" text-anchor="middle" class="ladder-week">{esc(short_date(p.get("week_start") or ""))}</text>')
        if i:
            px = 32 + (i - 1) * 64
            pr = pts[i - 1].get("rank") or hi
            py = 8 + (0 if hi == 1 else (pr - lo) / (hi - lo)) * 26
            rows.append(f'<line x1="{px}" y1="{py:.1f}" x2="{x}" y2="{y:.1f}" class="ladder-line"/>')
    return (f'<svg class="ladder" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="최근 {n}주 순위: {" → ".join(str(p.get("rank")) + "위" for p in pts)}">'
            + "".join(rows) + "</svg>")


def trend_text(trend: list[dict]) -> str:
    if not trend:
        return ""
    return " → ".join(f"{p.get('rank')}위" for p in trend[-4:])


def finding_parts(flip: dict) -> list[str]:
    """Flip Anatomy findings in plain Korean, all from stored GenRank numbers."""
    a = flip.get("anatomy") or {}
    parts = []
    if a.get("step_climb"):
        parts.append("<strong>계단식 돌파</strong> " + "→".join(f"{r}위" for r in a.get("ranks") or []))
    q = a.get("top_question")
    if a.get("single_question") and q:
        parts.append(f"<strong>질문 하나 독식</strong> ‘{esc(q.get('text'))}’ AI 답변의 {pct(q.get('inclusion_rate_4w'))}")
    if a.get("photo_finish"):
        parts.append(f"<strong>초박빙</strong> 2위와 {esc(score(flip.get('score_gap')))}점 차 ({esc(a.get('gap_pct'))}%)")
    if a.get("no_co_mention"):
        parts.append(f"<strong>동시 언급 없음</strong> 밀려난 1위 {esc(flip.get('prev_leader_name') or '')}는 새 1위의 함께 언급 상위 5곳에 없음")
    return parts


def finding_html(flip: dict) -> str:
    parts = finding_parts(flip)
    if not parts:
        return ""
    return '<p class="finding"><span class="finding-label">발견</span>' + ' <span class="sep">·</span> '.join(parts) + "</p>"


def brief_text(flip: dict, week: str) -> str:
    """Three-line summary for sharing (copied as plain text)."""
    a = flip.get("anatomy") or {}
    l1 = (f"① {flip['category_name']}: AI 추천 1위 {flip.get('prev_leader_name') or '신규'} → {flip['new_leader_name']} "
          f"({flip.get('new_leader_prev_rank') or '-'}위→1위, {score(flip.get('new_leader_score'))}점)")
    l2 = (f"② 2위 {flip.get('runner_up_name') or '—'}와 {score(flip.get('score_gap'))}점 차"
          + (f" ({a.get('gap_pct')}%)" if a.get("gap_pct") is not None else ""))
    bits = []
    if a.get("step_climb"):
        bits.append("4주 " + "→".join(str(r) for r in a.get("ranks") or []) + "위")
    q = a.get("top_question")
    if q:
        bits.append(f"‘{q.get('text')}’ AI 답변 {pct(q.get('inclusion_rate_4w'))}")
    l3 = "③ " + (" · ".join(bits) if bits else "순위 변동") + f" — 출처: GenRank.com ({week} 측정)"
    return "\n".join([l1, l2, l3])


# --------------------------------------------------------------- flip items
def question_anchor(week: str, flip: dict) -> str:
    ev = flip.get("evidence") or {}
    qs = ev.get("questions") or []
    if not qs:
        return ""
    q = qs[0]
    inc = q.get("inclusion_rate_4w")
    return (f"가장 강한 질문은 <a href=\"/question/{esc(q['slug'])}\">‘{esc(q['text'])}’</a> — "
            f"최근 4주 답변의 <strong>{pct(inc)}</strong>가 이 이름을 언급했습니다. "
            f"<a class=\"ext\" href=\"{genrank_question_url(q['slug'])}\" rel=\"noopener\">GenRank.com 질문 ↗</a>")


def flip_item(flip: dict, index: int, week: str) -> str:
    ev = flip.get("evidence") or {}
    q_html = question_anchor(week, flip)
    trend = ev.get("trend") or []
    prev_name = flip.get("prev_leader_name") or "신규"
    prev_slug = flip.get("prev_leader_slug")
    new_slug = flip.get("new_leader_slug") or ""
    gap = flip.get("score_gap")
    kind_line = "2위 탈환" if flip.get("new_leader_prev_rank") == 2 else (
        f"{flip.get('new_leader_prev_rank')}위에서 상승" if flip.get("new_leader_prev_rank") else "신규 진입")
    trend_html = ""
    if trend:
        trend_html = f'<div class="trend-wrap">{trend_ladder(trend)}<span class="trend-text">최근 4주 <strong>{esc(trend_text(trend))}</strong></span></div>'
    old_link = (f'<a href="{genrank_entity_url(prev_slug)}" rel="noopener">{esc(prev_name)}</a>' if prev_slug else esc(prev_name))
    brief = brief_text(flip, week)
    return f"""
<li class="flip" id="flip-{esc(flip['category_key'])}">
  <div class="flip-no" aria-hidden="true">{index:02d}</div>
  <div class="flip-body">
    <h3 class="flip-cat"><a href="/category/{esc(flip['category_key'])}">{esc(flip['category_name'])}</a>
      <span class="flip-week">측정 주 {esc(week)}</span></h3>
    <p class="flip-move"><span class="old">{old_link}</span> <span class="arrow" aria-hidden="true">→</span>
      <strong><a href="{genrank_entity_url(new_slug)}" rel="noopener">{esc(flip['new_leader_name'])}</a></strong></p>
    <p class="flip-facts"><span class="mono">{esc(kind_line)}</span> · <span class="mono">{esc(score(flip.get('new_leader_score')))}점</span> · 2위 {esc(flip.get('runner_up_name') or '—')}와 <span class="mono">{esc(score(gap))}점 차</span></p>
    {finding_html(flip)}
    {trend_html}
    {f'<p class="flip-evidence">{q_html}</p>' if q_html else ''}
    <p class="flip-links">
      <a href="{genrank_category_url(flip['category_key'])}" rel="noopener">GenRank.com 카테고리 페이지 ↗</a>
      <a href="{genrank_edition_category_url(week, flip['category_key'])}" rel="noopener">{week_code(week)} 에디션 페이지 ↗</a>
      <a href="/category/{esc(flip['category_key'])}">근거와 순위 자세히 →</a>
    </p>
    <details class="brief"><summary>3줄 브리핑 복사</summary>
      <p class="brief-text" data-brief>{esc(brief)}</p>
      <button type="button" class="copy-btn" data-copy-brief>복사</button>
    </details>
  </div>
</li>"""


# -------------------------------------------------------------- subscription
def subs_form(tracked: list[dict], subs: set[str], next_path: str, week: str) -> str:
    rows = []
    for t in tracked:
        checked = " checked" if t["key"] in subs else ""
        status = ""
        if t["flip"]:
            status = f'<span class="subs-status"><span class="tag tag-flip">이번 주 1위 변동</span> {esc(t["flip"]["prev_leader_name"] or "신규")} → <strong>{esc(t["top"]["entity_name"])}</strong></span>'
        rows.append(
            f'<li><label class="subs-label"><input type="checkbox" name="cat" value="{esc(t["key"])}"{checked}>'
            f'<span class="subs-name"><a href="/category/{esc(t["key"])}">{esc(t["name"])}</a></span></label>'
            f'{status}</li>'
        )
    cats = ",".join(sorted(subs))
    feed = f"/feed.xml?cats={esc(cats)}" if cats else "/feed.xml"
    return f"""
<section class="subscribe" id="subscribe" aria-labelledby="subs-h">
  <div class="section-head">
    <h2 id="subs-h">관심 카테고리 구독</h2>
    <p class="hint">고른 카테고리에 다음 주 1위 변동이 생기면, 이 라디오에서 먼저 알려드립니다.</p>
  </div>
  <form method="post" action="/subscribe" class="subs-form">
    <input type="hidden" name="next" value="{esc(next_path)}">
    <fieldset>
      <legend class="sr-only">관심 카테고리 고르기 ({esc(week)} 주 기준)</legend>
      <ul class="subs-list">
        {''.join(rows)}
      </ul>
    </fieldset>
    <div class="subs-actions">
      <button type="submit" class="btn">구독 저장</button>
      <span class="subs-count">지금 {len(subs)}곳 구독 중 · 매주 추적 {len(tracked)}곳</span>
    </div>
    <p class="subs-help">선택은 이 브라우저에만 저장됩니다(쿠키). 다음 주 일요일 측정이 끝나면 구독한 카테고리의 변동만 모아 먼저 보여드립니다.</p>
  </form>
  <p class="subs-links">
    <a href="/?only=subs">구독한 곳만 보기</a>
    <a href="{feed}">내 구독 RSS</a>
    <a href="/calendar.ics">매주 일요일 받기 (.ics)</a>
  </p>
</section>"""


# --------------------------------------------------------------- home/episode
def episode_body(ep: dict, flips: list[dict], tracked: list[dict], subs: set[str], only_subs: bool,
                 *, is_home: bool, saved: bool = False, stamp: dict | None = None,
                 scope: dict | None = None) -> str:
    week = ep["week_start"]
    stamp = stamp or {}
    scope = scope or {}
    only_active = only_subs and bool(subs)
    browsed = [f for f in flips if (not only_active or f["category_key"] in subs)]
    hidden = len(flips) - len(browsed)
    audio_url = f"/audio/{esc(week)}.mp3" if ep.get("audio_path") else None

    if saved:
        banner = '<p class="notice notice-ok" role="status">구독을 저장했습니다. 다음 주 측정이 끝나면 구독한 카테고리 변동만 먼저 보여드립니다.</p>'
    else:
        banner = ""

    sub_banner = ""
    if only_active:
        sub_banner = (f'<p class="notice" role="status">관심 카테고리 {len(subs)}곳만 보고 있습니다 — '
                      f'이번 주 변동 {len(browsed)}건' + (f', 그 밖에 {hidden}건은 숨김' if hidden else '') +
                      ' · <a href="/">전체 방송 보기</a></p>')
    elif only_subs:
        sub_banner = ('<p class="notice" role="status">아직 구독한 카테고리가 없습니다. 아래 <a href="#subscribe">관심 카테고리 구독</a>에서 '
                      '고르고 저장하면, 다음 주엔 구독한 곳의 변동만 먼저 모아 보여드립니다.</p>')

    flip_items = "\n".join(flip_item(f, i + 1, week) for i, f in enumerate(browsed))

    # subscribed categories with no flip this week
    quiet = []
    if subs:
        for t in tracked:
            if t["key"] in subs and not t["flip"]:
                quiet.append(f'<li><a href="/category/{esc(t["key"])}">{esc(t["name"])}</a> — 1위 <strong>{esc(t["top"]["entity_name"])}</strong> 유지'
                             f' (2위 {esc(t["second"]["entity_name"]) if t["second"] else "—"}와 {esc(score(t["gap"]))}점 차)'
                             f' · <a href="{genrank_category_url(t["key"])}" rel="noopener">GenRank.com ↗</a></li>')
    quiet_html = ""
    if subs:
        if quiet:
            quiet_html = ('<div class="quiet"><h3>구독한 카테고리 중 이번 주 조용한 곳</h3><ul>' + "".join(quiet) + "</ul></div>")
        else:
            quiet_html = '<div class="quiet"><h3>구독한 카테고리 중 이번 주 조용한 곳</h3><p>구독한 카테고리 모두에서 1위가 바뀌었습니다.</p></div>'

    lead = ("일요일 아침, 출근 준비 전 60초. GenRank.com 주간 측정에서 <strong>AI 추천 1위가 바뀐 카테고리</strong>만 골라 들려드립니다."
            f" 이번 주는 {len(flips)}곳에서 1위가 바뀌었습니다.")
    if only_active:
        lead = f"구독한 카테고리 {len(subs)}곳 중 이번 주 AI 추천 1위가 바뀐 곳은 {len(browsed)}곳입니다."

    archive_link = "" if is_home else f'<a class="back" href="/">← 이번 주 방송으로</a>'
    stamp_bits = []
    if stamp.get("collected_kst"):
        stamp_bits.append(f"최근 수집 {esc(stamp['collected_kst'])} KST")
    if stamp.get("next_week"):
        stamp_bits.append(f"다음 갱신 {esc(stamp['next_week'])} (일)")
    stamp_bits.append("저장본 제공 · 요청 시 GenRank.com 호출 없음")
    stamp_line = f'<p class="stamp mono">{" · ".join(stamp_bits)}</p>' if is_home else ""
    return f"""
<article class="episode">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">측정 주 {esc(week)}</span><span class="kicker-sep">·</span>EP.{int(week_code(week).split('-')[1])}<span class="kicker-sep">·</span>{esc(korean_date(week))} (일) 측정<span class="kicker-sep">·</span><span class="source-inline">출처: GenRank.com</span></p>
    <h1>{esc(ep.get('heading') or ep.get('title'))}</h1>
    <p class="lead">{lead}</p>
    {stamp_line}
    {archive_link}
    {banner}
    {sub_banner}
  </header>

  {player_console(ep, audio_url)}

  <section class="schedule" aria-labelledby="sched-h">
    <div class="section-head">
      <h2 id="sched-h">이번 주 편성표 <span class="h2-sub">{float(ep['duration_sec']):g}초 · {len(ep['lines'])}개 대목 · {ep['char_count']}자</span></h2>
      <p class="hint">타임스탬프를 누르면 그 대목부터 이어서 재생됩니다.</p>
    </div>
    <ol class="rundown">
      {schedule(ep, subs, only_active)}
    </ol>
  </section>

  <section class="flips" id="flips" aria-labelledby="flips-h">
    <div class="section-head">
      <h2 id="flips-h">이번 주 AI 추천 1위가 바뀐 곳 <span class="h2-sub">{len(browsed)}곳 · 가장 아슬아슬한 순</span></h2>
      <p class="hint">점수는 AI 답변에서 더 자주, 더 앞에서 이름이 오른 정도를 합산한 GenRank.com 점수입니다. 측정 주 {esc(week)}.</p>
    </div>
    <ol class="flip-list">
      {flip_items}
    </ol>
    {quiet_html}
  </section>

  {subs_form(tracked, subs, "/?only=subs" if False else "/", week)}

  <section class="method">
    <h2>이 방송은 어떻게 만들어지나</h2>
    <ol>
      <li>일요일 00:00(KST)에 시작한 GenRank.com 주간 측정이 끝나면(이번 주는 {esc(stamp.get('run_kst') or '01:29')} 완료) 수집기가 새 주를 확인합니다.</li>
      <li>카테고리 순위를 받아 지난주 1위와 비교해, <strong>AI 추천 1위가 바뀐 곳</strong>만 남깁니다.</li>
      <li>바뀐 1위 브랜드의 최근 4주 순위와 질문별 답변 언급률을 근거로 붙여 60초 대본을 만듭니다.</li>
      <li>측정 주마다 새 회차가 올라오며, 지난 회차는 <a href="/archive">지난 호</a>에 그대로 남습니다.</li>
    </ol>
    <p class="hint">추적 범위: GenRank.com 한국 인덱스 {esc(scope.get('total_categories', '—'))}개 카테고리 중 이번 주 <strong>{esc(scope.get('tracked', len(tracked)))}곳</strong>(관심 카테고리 표본)을 추적했습니다. 표본은 매주 넓혀 갑니다. 수집 기록은 <a href="/status">수집 상태</a>에서 볼 수 있습니다.</p>
  </section>
</article>"""


def empty_home(site_url: str, status_warnings: list[str]) -> str:
    warn = "".join(f"<li>{esc(w)}</li>" for w in status_warnings)
    body = f"""
<article class="episode empty">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">첫 방송 준비 중</span></p>
    <h1>아직 첫 브리핑이 올라오기 전입니다</h1>
    <p class="lead">일요일 한 주가 시작되면 GenRank.com 주간 측정이 끝나는 대로, <strong>AI 추천 1위가 바뀐 카테고리만</strong> 골라 60초 라디오로 전해드립니다.</p>
  </header>
  <section class="method">
    <h2>지금 무엇을 기다리나요</h2>
    <ul>{warn or '<li>첫 측정 결과를 수집하면 이 화면에 이번 주 방송이 표시됩니다.</li>'}</ul>
    <p><a href="/status">수집 상태 보기 →</a></p>
  </section>
</article>"""
    return page_shell(title="아직 첫 방송 전 — Weekly Flip Radio",
                      description="일요일 아침 60초, GenRank.com 주간 측정에서 AI 추천 1위가 바뀐 카테고리만 듣는 주간 라디오. 출처: GenRank.com.",
                      path="/", og_path="/og/default.png", site_url=site_url, body=body, active="home")


def error_page(site_url: str, code: int, title: str, message: str) -> str:
    body = f"""
<article class="episode error-page">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">{code}</span></p>
    <h1>{esc(title)}</h1>
    <p class="lead">{esc(message)}</p>
    <p><a class="back" href="/">← 이번 주 방송으로</a> · <a href="/archive">지난 호</a> · <a href="/status">수집 상태</a></p>
  </header>
</article>"""
    return page_shell(title=f"{code} {title} — Weekly Flip Radio", description=message, path="/",
                      og_path="/og/default.png", site_url=site_url, body=body)


# ------------------------------------------------------------------- archive
def archive_body(episodes: list[dict], site_url: str) -> str:
    items = []
    for i, e in enumerate(episodes):
        ep = e["episode"]
        flip_keys = ep.get("flip_keys") or []
        names = " · ".join((_cat_name(k) or k) for k in flip_keys[:4])
        more = f" 외 {len(flip_keys) - 4}곳" if len(flip_keys) > 4 else ""
        items.append(
            f'<li class="issue"><a class="issue-link" href="/episode/{esc(e["week_start"])}">'
            f'<span class="issue-week"><span class="week-badge">측정 주 {esc(e["week_start"])}</span> 제{int(week_code(e["week_start"]).split("-")[1])}주</span>'
            f'<span class="issue-title">{esc(ep.get("heading") or ep["title"])} — {esc(korean_date(e["week_start"]))}</span>'
            f'<span class="issue-desc">{esc(names + more)}</span>'
            f'<span class="issue-meta mono">{float(e["duration_sec"]):g}초 · {e["char_count"]}자 · 변동 {len(flip_keys)}건</span>'
            f'</a></li>'
        )
    body = f"""
<article class="episode archive">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">지난 호</span><span class="kicker-sep">·</span>매주 일요일 새 회차</p>
    <h1>지난 호</h1>
    <p class="lead">측정 주마다 한 편씩 쌓입니다. 지난 주에 1위가 바뀐 곳이 어디였는지 다시 들어보세요.</p>
  </header>
  <ol class="issue-list">{''.join(items) if items else '<li>아직 지난 호가 없습니다.</li>'}</ol>
</article>"""
    return page_shell(title="지난 호 — Weekly Flip Radio",
                      description="매주 일요일 AI 추천 1위가 바뀐 카테고리만 60초로 전하는 Weekly Flip Radio의 지난 방송 목록.",
                      path="/archive", og_path="/og/default.png", site_url=site_url, body=body, active="archive")


# ------------------------------------------------------------------ category
def category_body(data: dict, subs: set[str], site_url: str) -> str:
    cat = data["category"]
    key = cat["key"]
    name = cat.get("name_ko") or key
    week = data.get("week")
    flip = data.get("flip")
    rankings = data["rankings"]
    ev = (flip or {}).get("evidence") or {}

    subscribed = key in subs
    sub_btn = f"""
  <form method="post" action="/subscribe" class="subs-inline">
    <input type="hidden" name="next" value="/category/{esc(key)}">
    <input type="hidden" name="cat" value="{esc(key)}">
    <button type="submit" class="btn btn-secondary">{'구독 해제' if subscribed else '이 카테고리 구독'}</button>
    <span class="subs-count">{'지금 구독 중' if subscribed else '구독하면 다음 주 변동을 먼저 알려드립니다'}</span>
  </form>""" if True else ""

    # Ranking table
    rank_rows = []
    for r in rankings:
        move = ""
        pr = r.get("previous_rank")
        if pr is None:
            move = '<span class="mv mv-new">신규</span>'
        elif pr == r["rank"]:
            move = '<span class="mv mv-same">유지</span>'
        elif pr > r["rank"]:
            move = f'<span class="mv mv-up">▲ {pr - r["rank"]}</span>'
        else:
            move = f'<span class="mv mv-down">▼ {r["rank"] - pr}</span>'
        rank_rows.append(
            f'<tr{" class=leader" if r["rank"] == 1 else ""}>'
            f'<td class="mono">{r["rank"]}</td>'
            f'<td><a href="{genrank_entity_url(r["entity_slug"] or "")}" rel="noopener">{esc(r["entity_name"])}</a></td>'
            f'<td class="mono num">{esc(score(r["score"]))}</td>'
            f'<td class="mono">{esc(str(pr) if pr is not None else "—")}</td><td>{move}</td></tr>'
        )

    if flip:
        trend = ev.get("trend") or []
        qs = ev.get("questions") or []
        q_rows = "".join(
            f'<li><a href="/question/{esc(q["slug"])}">{esc(q["text"])}</a> '
            f'<span class="mono">{pct(q.get("inclusion_rate_4w"))}</span> '
            f'<span class="muted">· 평균 {esc(q.get("mean_rank"))}위</span> '
            f'<a class="ext" href="{genrank_question_url(q["slug"])}" rel="noopener">GenRank.com ↗</a></li>'
            for q in qs[:6])
        co = "".join(f'<li><a href="{genrank_entity_url(c.get("slug") or "")}" rel="noopener">{esc(c.get("name"))}</a> '
                     f'<span class="mono muted">{c.get("answers")}개 답변</span></li>' for c in ev.get("co_mentions") or [])
        src = "".join(f'<li><span class="mono">{esc(s.get("domain"))}</span> <span class="muted">답변 {s.get("answers")}개</span></li>'
                      for s in ev.get("sources") or [])
        ss = ev.get("score_summary") or {}
        flip_block = f"""
  <section class="cat-flip" aria-labelledby="cf-h">
    <div class="section-head">
      <h2 id="cf-h">이번 주 1위 변동 <span class="h2-sub">측정 주 {esc(week)}</span></h2>
      <p class="hint">GenRank.com 순위 응답의 지난주 순위와 이번 주 점수, 그리고 브랜드 개요(overview) 응답에서 뽑은 근거입니다.</p>
    </div>
    <p class="flip-move big"><span class="old">{esc(flip.get('prev_leader_name') or '신규')}</span> <span class="arrow" aria-hidden="true">→</span>
      <strong><a href="{genrank_entity_url(flip.get('new_leader_slug') or '')}" rel="noopener">{esc(flip['new_leader_name'])}</a></strong></p>
    <p class="flip-facts"><span class="mono">{'2위→1위' if flip.get('new_leader_prev_rank') == 2 else str(flip.get('new_leader_prev_rank')) + '위→1위'}</span> ·
      <span class="mono">{esc(score(flip.get('new_leader_score')))}점</span> · 2위 {esc(flip.get('runner_up_name') or '—')}와
      <span class="mono">{esc(score(flip.get('score_gap')))}점 차</span>
      {f'· 지난주 1위 점수 <span class="mono">{esc(score(flip.get("prev_leader_score")))}점</span>' if flip.get('prev_leader_score') is not None else ''}</p>
    {finding_html(flip)}
    {f'<div class="trend-wrap">{trend_ladder(trend)}<span class="trend-text">최근 4주 순위 <strong>{esc(trend_text(trend))}</strong></span></div>' if trend else ''}
    <dl class="ev">
      <dt>질문별 언급률 (최근 4주)</dt><dd><ul class="plain">{q_rows or '<li>질문 근거가 없습니다.</li>'}</ul></dd>
      <dt>함께 언급된 브랜드</dt><dd><ul class="inline">{co or '<li>—</li>'}</ul></dd>
      <dt>AI 답변이 인용한 출처</dt><dd><ul class="inline">{src or '<li>—</li>'}</ul></dd>
      <dt>4주 집계</dt><dd class="mono">답변 {ss.get('trials_4w', '—')}개 중 {ss.get('mentions_4w', '—')}개에서 언급 · 포함률 {pct(ss.get('inclusion_rate_4w'))} · 질문 {ss.get('questions', '—')}개{p(' · ' + esc(ev.get('description')) if ev.get('description') else '')}</dd>
    </dl>
    <p class="flip-links">
      <a href="{genrank_category_url(key)}" rel="noopener">GenRank.com 카테고리 페이지 ↗</a>
      <a href="{genrank_edition_category_url(week, key)}" rel="noopener">{week_code(week)} 에디션 페이지 ↗</a>
      <a href="/brand/{esc(flip.get('new_leader_slug') or flip['new_leader_id'])}">이 브랜드 기록 보기 →</a>
    </p>
  </section>"""
        title = f"{name} 1위 변동: {flip.get('prev_leader_name') or '신규'} → {flip['new_leader_name']} ({week}) — Weekly Flip Radio"
        desc = (f"{week} 측정 GenRank.com {name} 카테고리에서 {flip['new_leader_name']}가 "
                f"{flip.get('new_leader_prev_rank')}위에서 1위로 올랐습니다. 2위와 {score(flip.get('score_gap'))}점 차. 근거와 최근 4주 순위.")
        h1 = name
    else:
        top = rankings[0] if rankings else None
        gap = None
        if len(rankings) > 1:
            gap = round(float(rankings[0]["score"] or 0) - float(rankings[1]["score"] or 0), 2)
        flip_block = f"""
  <section class="cat-flip" aria-labelledby="cf-h">
    <div class="section-head">
      <h2 id="cf-h">이번 주 1위 변동 없음 <span class="h2-sub">측정 주 {esc(week or '—')}</span></h2>
    </div>
    <p class="flip-move big"><strong>{esc(top['entity_name']) if top else '—'}</strong> <span class="old">1위 유지</span></p>
    {f'<p class="flip-facts">2위 {esc(rankings[1]["entity_name"])}와 <span class="mono">{esc(score(gap))}점 차</span> · 이번 주는 1위가 바뀌지 않아 방송 대목에 들어가지 않았습니다.</p>' if top and len(rankings) > 1 else ''}
    <p class="flip-links"><a href="{genrank_category_url(key)}" rel="noopener">GenRank.com 카테고리 페이지 ↗</a>
      {f'<a href="{genrank_edition_category_url(week, key)}" rel="noopener">{week_code(week)} 에디션 페이지 ↗</a>' if week else ''}</p>
  </section>"""
        title = f"{name} — 1위·순위 (측정 주 {week or '—'}) — Weekly Flip Radio"
        desc = f"측정 주 {week or '—'} GenRank.com {name} 카테고리 순위와 1위 변동 여부. 출처: GenRank.com."
        h1 = name

    body = f"""
<article class="episode category">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">측정 주 {esc(week or '—')}</span><span class="kicker-sep">·</span>카테고리<span class="kicker-sep">·</span><span class="source-inline">출처: GenRank.com</span></p>
    <h1>{esc(h1)}</h1>
    <p class="lead">{esc(cat.get('name_en') or '')} · GenRank.com 카테고리 <span class="mono">{esc(key)}</span>{f" · 질문 {cat.get('questions')}개 · 브랜드 {cat.get('brands')}개" if cat.get('questions') else ''}</p>
    {sub_btn}
  </header>
  {flip_block}
  <section class="rankings" aria-labelledby="rk-h">
    <div class="section-head">
      <h2 id="rk-h">이번 주 순위 상위 10 <span class="h2-sub">측정 주 {esc(week or '—')}</span></h2>
      <p class="hint">‘전주’는 지난 측정 주의 순위입니다. 브랜드 이름은 GenRank.com 브랜드 페이지로 이어집니다.</p>
    </div>
    <table class="rank-table">
      <thead><tr><th scope="col">순위</th><th scope="col">브랜드</th><th scope="col" class="num">점수</th><th scope="col">전주</th><th scope="col">변화</th></tr></thead>
      <tbody>{''.join(rank_rows) or '<tr><td colspan="5">순위 데이터가 없습니다.</td></tr>'}</tbody>
    </table>
    <p class="hint">GenRank.com 점수는 같은 카테고리·같은 주 안에서만 비교할 수 있습니다. 출처: <a href="{genrank_category_url(key)}" rel="noopener">GenRank.com — {esc(name)}</a></p>
  </section>
</article>"""
    return page_shell(title=title, description=desc, path=f"/category/{key}",
                      og_path=f"/og/category-{key}.png", site_url=site_url, body=body)


def p(markup: str) -> str:
    return markup


# --------------------------------------------------------------------- brand
def brand_body(b: dict, week: str | None, site_url: str) -> str:
    ent = b["entity"] or {}
    name = b.get("name") or ent.get("name") or b["slug"]
    slug = b.get("slug") or ""
    ev = b.get("evidence") or {}
    cats = b.get("categories") or []
    qs = ev.get("questions") or []
    ss = ev.get("score_summary") or {}
    flip = b.get("flip")

    cat_rows = "".join(
        f'<li><a href="/category/{esc(c.get("key"))}">{esc(c.get("name_ko"))}</a> '
        f'<span class="mono">{c.get("rank")}위 / {c.get("total")}개</span> · 점수 <span class="mono">{esc(score(c.get("score")))}</span> · '
        f'4주 <span class="mono">{c.get("mentions_4w")}회</span> · <a class="ext" href="{genrank_category_url(c.get("key") or "")}" rel="noopener">GenRank.com ↗</a></li>'
        for c in cats[:4])
    q_rows = "".join(
        f'<li><a href="/question/{esc(q["slug"])}">{esc(q["text"])}</a> <span class="mono">{pct(q.get("inclusion_rate_4w"))}</span> '
        f'<span class="muted">· 평균 {esc(q.get("mean_rank"))}위</span> · <a class="ext" href="{genrank_question_url(q["slug"])}" rel="noopener">GenRank.com ↗</a></li>'
        for q in qs[:8])
    trend_rows = ""
    for t in b.get("trend_all") or []:
        cat = t.get("category") or {}
        pts = t.get("points") or []
        if not pts:
            continue
        trend_rows += (f'<li><a href="/category/{esc(cat.get("key"))}">{esc(cat.get("name_ko"))}</a> '
                       f'<span class="mono">{esc(" → ".join(str(p.get("rank")) + "위" for p in pts))}</span></li>')
    co = "".join(f'<li><a href="{genrank_entity_url(c.get("slug") or "")}" rel="noopener">{esc(c.get("name"))}</a> '
                 f'<span class="mono muted">{c.get("answers")}개 답변</span></li>' for c in ev.get("co_mentions") or [])
    src = "".join(f'<li><span class="mono">{esc(s.get("domain"))}</span> <span class="muted">답변 {s.get("answers")}개</span></li>'
                  for s in ev.get("sources") or [])
    flip_line = ""
    if flip:
        flip_line = (f'<p class="notice">측정 주 <strong>{esc(flip["week_start"])}</strong>에 '
                     f'<a href="/category/{esc(flip["category_key"])}">{esc(flip["category_name"])}</a>에서 '
                     f'<strong>1위</strong>로 올랐습니다. 지난주 순위 {esc(str(flip.get("new_leader_prev_rank")))}위 · '
                     f'{esc(score(flip.get("new_leader_score")))}점 · 2위와 {esc(score(flip.get("score_gap")))}점 차.</p>')
    body = f"""
<article class="episode brand">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">측정 주 {esc(b.get('week_start') or week or '—')}</span><span class="kicker-sep">·</span>브랜드<span class="kicker-sep">·</span><span class="source-inline">출처: GenRank.com</span></p>
    <h1>{esc(name)}</h1>
    <p class="lead">{esc(ent.get('description') or '')}</p>
    {flip_line}
    <p class="flip-links"><a href="{genrank_entity_url(slug)}" rel="noopener">GenRank.com 브랜드 페이지 ↗</a></p>
  </header>
  <section class="rankings" aria-labelledby="bq-h">
    <div class="section-head"><h2 id="bq-h">이 브랜드가 이름을 올린 카테고리</h2></div>
    <ul class="plain">{cat_rows or '<li>—</li>'}</ul>
    <div class="section-head"><h2>최근 4주 순위 추이</h2></div>
    <ul class="plain">{trend_rows or '<li>—</li>'}</ul>
    <div class="section-head"><h2>질문별 최근 4주 언급률</h2></div>
    <ul class="plain">{q_rows or '<li>—</li>'}</ul>
    <dl class="ev">
      <dt>함께 언급된 브랜드</dt><dd><ul class="inline">{co or '<li>—</li>'}</ul></dd>
      <dt>AI 답변이 인용한 출처</dt><dd><ul class="inline">{src or '<li>—</li>'}</ul></dd>
      <dt>4주 집계</dt><dd class="mono">답변 {ss.get('trials_4w', '—')}개 중 {ss.get('mentions_4w', '—')}개 언급 · 포함률 {pct(ss.get('inclusion_rate_4w'))} · 질문 {ss.get('questions', '—')}개</dd>
    </dl>
  </section>
</article>"""
    title = f"{name} — GenRank.com 순위·질문별 언급률 (측정 주 {b.get('week_start') or week or '—'}) — Weekly Flip Radio"
    desc = f"{name}가 GenRank.com에서 1위로 오른 근거: 최근 4주 순위, 질문별 답변 언급률, 함께 언급된 브랜드. 출처: GenRank.com."
    return page_shell(title=title, description=desc, path=f"/brand/{slug}", og_path=f"/og/brand-{slug}.png",
                      site_url=site_url, body=body)


# ------------------------------------------------------------------ question
def question_body(slug: str, hits: list[dict], site_url: str) -> str:
    q0 = hits[0]["question"]
    text = q0.get("text") or slug
    rows = "".join(
        f'<li><span class="mono">{pct(h["question"].get("inclusion_rate_4w"))}</span> · 평균 <span class="mono">{esc(h["question"].get("mean_rank"))}위</span> · '
        f'<a href="/brand/{esc(h["entity_slug"])}">{esc(h["entity_name"])}</a> '
        f'<a class="ext" href="{genrank_entity_url(h["entity_slug"])}" rel="noopener">GenRank.com ↗</a></li>'
        for h in hits)
    body = f"""
<article class="episode question">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">측정 주 {esc(hits[0].get('week_start') or '—')}</span><span class="kicker-sep">·</span>질문<span class="kicker-sep">·</span><span class="source-inline">출처: GenRank.com</span></p>
    <h1>“{esc(text)}”</h1>
    <p class="lead">이 질문에 대한 AI 답변에서, 이번 주 1위로 오른 브랜드가 얼마나 자주 이름을 올렸는지 보여줍니다. (최근 4주 집계)</p>
    <p class="flip-links"><a href="{genrank_question_url(slug)}" rel="noopener">GenRank.com 질문 페이지 ↗</a></p>
  </header>
  <section class="rankings">
    <div class="section-head"><h2>이 질문에서 기록된 브랜드</h2></div>
    <ul class="plain">{rows}</ul>
  </section>
</article>"""
    return page_shell(title=f"“{text}” — GenRank.com 질문별 언급률 — Weekly Flip Radio",
                      description=f"GenRank.com 질문 ‘{text}’의 최근 4주 답변 언급률과 순위. 출처: GenRank.com.",
                      path=f"/question/{slug}", og_path=f"/og/question-{slug}.png", site_url=site_url, body=body)


# -------------------------------------------------------------------- status
def status_body(st: dict, site_url: str) -> str:
    warn = "".join(f'<li class="notice notice-warn">{esc(w)}</li>' for w in st["warnings"])
    runs = "".join(
        f'<tr><td class="mono">{esc(r["week_start"])}</td><td>{esc(r["status"])}</td>'
        f'<td class="mono num">{r["questions_completed"]}/{r["questions_total"]}</td>'
        f'<td class="mono">{esc((r["completed_at"] or "")[:16].replace("T", " "))} UTC</td></tr>'
        for r in st["runs"])
    calls = "".join(
        f'<tr><td class="mono">{esc(c["ts"][11:19])}Z</td><td class="mono">{esc(c["endpoint"])}</td>'
        f'<td class="mono">{c["status"]}</td><td class="mono num">{c["quota_remaining"] if c["quota_remaining"] is not None else "—"}</td>'
        f'<td class="mono num">{c["duration_ms"] if c["duration_ms"] is not None else "—"}ms</td></tr>'
        for c in st["last_calls"])
    t = st["today"] or {}
    last_quota = next((c["quota_remaining"] for c in st["last_calls"] if c["quota_remaining"] is not None), None)
    last_limit = next((c["quota_limit"] for c in st["last_calls"] if c["quota_limit"] is not None), None)
    body = f"""
<article class="episode status">
  <header class="episode-head">
    <p class="kicker"><span class="week-badge">수집 상태</span><span class="kicker-sep">·</span>폴러가 마지막으로 남긴 기록</p>
    <h1>수집 상태</h1>
    <p class="lead">이 화면은 웹 서버가 아니라 <strong>수집기(collector)</strong>가 API v2에서 받아 SQLite에 남긴 기록입니다. 웹 서버는 요청할 때 GenRank.com을 호출하지 않습니다.</p>
  </header>
  {f'<ul class="warnings">{warn}</ul>' if warn else '<p class="notice notice-ok">수집 지연 없음 — 최신 완료 주의 방송이 올라와 있습니다.</p>'}
  <section class="rankings">
    <div class="section-head"><h2>주간 측정 실행</h2><p class="hint">마지막으로 확인한 /runs 응답</p></div>
    <table class="rank-table"><thead><tr><th scope="col">측정 주</th><th scope="col">상태</th><th scope="col" class="num">완료/전체 질문</th><th scope="col">완료 시각</th></tr></thead>
    <tbody>{runs or '<tr><td colspan="4">기록 없음</td></tr>'}</tbody></table>
    <div class="section-head"><h2>오늘의 API 사용</h2>
      <p class="hint">KST 하루 기준 · 마지막 응답의 오늘 남은 한도 {last_quota if last_quota is not None else '—'} / {last_limit if last_limit is not None else '—'}</p></div>
    <p class="mono">호출 {t.get('n', 0)}건 (200: {t.get('ok') or 0} · 304: {t.get('nm') or 0} · 429: {t.get('rl') or 0} · 5xx: {t.get('err') or 0})</p>
    <table class="rank-table"><thead><tr><th scope="col">시각(UTC)</th><th scope="col">엔드포인트</th><th scope="col">상태</th><th scope="col" class="num">남은 일 한도</th><th scope="col" class="num">소요</th></tr></thead>
    <tbody>{calls or '<tr><td colspan="5">기록 없음</td></tr>'}</tbody></table>
    <div class="section-head"><h2>저장된 자료</h2></div>
    <p class="mono">카테고리 {st['counts']['categories']} · 순위 행 {st['counts']['rankings']} · 1위 변동 {st['counts']['flips']} · 근거(overview) {st['counts']['overviews']} · 방송 {st['counts']['episodes']}</p>
    <p class="hint">최신 완료 주: {esc(st['latest_completed_week'] or '—')} · 방송 중인 주: {esc(st['latest_ep_week'] or '—')}</p>
  </section>
</article>"""
    return page_shell(title="수집 상태 — Weekly Flip Radio",
                      description="GenRank.com 주간 측정 수집 상태, API 사용량, 저장된 자료 현황.",
                      path="/status", og_path="/og/default.png", site_url=site_url, body=body, active="status")


# --------------------------------------------------------------- feed/misc
def rss_feed(episodes: list[dict], site_url: str, cats: list[str] | None = None) -> str:
    base = (site_url or "").rstrip("/")
    cats = cats or []
    names = ", ".join(_cat_name(c) or c for c in cats)
    suffix = f" — 내 구독: {names}" if cats else ""
    items = []
    for e in episodes[:30]:
        ep = e["episode"]
        link = f"{base}/episode/{e['week_start']}"
        items.append(
            f"<item><title>{esc(ep['title'] + suffix)}</title><link>{esc(link)}</link>"
            f"<guid isPermaLink=\"true\">{esc(link)}</guid>"
            f"<pubDate>{_rfc2822(e['generated_at'])}</pubDate>"
            f"<description>{esc(ep.get('description') or '')}</description></item>")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>Weekly Flip Radio{esc(suffix)}</title>
<link>{esc(base)}/</link>
<description>일요일 아침 60초, GenRank.com AI 추천 1위가 바뀐 카테고리만 듣는 주간 라디오. 출처: GenRank.com</description>
<language>ko</language>
{''.join(items)}
</channel></rss>"""


def _rfc2822(iso: str) -> str:
    from email.utils import format_datetime
    from datetime import datetime, timezone
    try:
        dt = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return format_datetime(dt)
    except Exception:
        return "Sun, 27 Dec 2026 00:00:00 +0000"


def sitemap(episodes: list[dict], category_keys: list[str], brand_slugs: list[str], question_slugs: list[str],
            site_url: str) -> str:
    base = (site_url or "").rstrip("/")
    urls = [f"{base}/", f"{base}/archive", f"{base}/status"]
    urls += [f"{base}/episode/{e['week_start']}" for e in episodes]
    urls += [f"{base}/category/{k}" for k in category_keys]
    urls += [f"{base}/brand/{s}" for s in brand_slugs]
    urls += [f"{base}/question/{s}" for s in question_slugs]
    body = "".join(f"<url><loc>{esc(u)}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
