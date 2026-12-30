"""복붙 감별소 — SSR HTML 렌더링 (표준 라이브러리만, 클라이언트 데이터 요청 없음).

감열지 영수증 톤: 종이(#FBF8F1) · 검정 잉크 · 빨간 도장 · 형광펜 <mark> · 점선 구분선.
표·대시보드·막대그래프·6개 AI 나란히 비교표 없이, 원문(형광펜) + 도장 + 영수증 한 장으로만 보여줍니다.

모든 페이지는
  · render_head(title, description, og_image, canonical) 로 페이지마다 다른 head(meta/og/canonical)를
    첫 SSR HTML에 출력하고
  · 수치 블록 곁에 평문 "출처: GenRank.com · 측정 주 2026-12-27" 과 GenRank.com 원문 링크
    (카테고리 /ko-kr/c/{key} · 에디션 /ko-kr/w/{week}/c/{key} · 브랜드 /ko-kr/e/{slug} · 질문 /ko-kr/q/{slug})
    를 인라인으로 붙입니다.
"""
from __future__ import annotations

import hashlib
import html
import json

from common.weekcode import (
    genrank_category_url,
    genrank_edition_category_url,
    genrank_entity_url,
    genrank_home,
    genrank_question_url,
    korean_date,
    next_refresh_info,
    next_week_start,
    week_code,
)
from server import sleuth as sleuth_mod

SITE_NAME = "복붙 감별소"
HOOK = "친구가 카톡으로 보낸 그 추천, AI 복붙임?"
WEEK = "2026-12-27"  # 기본값 — 페이지 렌더 시 시드의 측정 주로 덮어쓴다

# v4 (S6): weekly auto-refresh evidence links shown next to the numbers
WORKFLOW_URL = "https://github.com/deviance4/copypaste-sleuth/blob/main/.github/workflows/weekly-refresh.yml"
ACTIONS_URL = "https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314"
REFRESH_LOG_URL = "https://github.com/deviance4/copypaste-sleuth/blob/main/docs/refresh-log.md"
# v4 (S5): static live captures served from /static/shots/ and shown on /status#gallery
GALLERY_SHOTS = (
    ("mobile-00-home-first-fold.png", "모바일 390×844 첫 화면 — 설명 블록 0 · 질문 1줄+행동 1줄 → 입력창 → 검거하기 → 샘플 4칩 → 근거 원재료 티커"),
    ("mobile-03-receipt-top.png", "모바일 390×844 영수증 첫 폴드 — 원산지 도장·배수 → 「근거 원재료」 성분표+제목 → AI 맹점 → 다음 행동 3단"),
    ("mobile-04-reply-check.png", "모바일 390×844 친구 답장 맹점 보강 확인 — 단점·가격·취향·용도 있음/없음 나란히(사실만)"),
    ("mobile-06-empty-match.png", "모바일 390×844 매칭 0건 빈 결과 — 샘플로 보기 + 바로 입력하는 다시 붙여넣기 폼"),
    ("desktop-07-state-error.png", "데스크톱 1440×900 오류 폴백 — SQLite 오류 배너 + 공개 시드 폴백"),
    ("desktop-08-state-empty.png", "데스크톱 1440×900 빈 결과 상태 — ?state=empty 배너"),
)
STATE_SHOTS = (
    ("desktop-08-state-empty.png", "빈 결과 상태 (?state=empty) — ‘빈 결과 상태’ 배너"),
    ("desktop-07-state-error.png", "오류 폴백 (?state=error) — ‘오류 배너 · SQLite 폴백’ 배너"),
    ("mobile-06-empty-match.png", "매칭 0건 영수증 — ‘매칭된 브랜드가 없어요’ + [샘플로 보기] + [다시 붙여넣기] 폼"),
)


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def esc_nl(value) -> str:
    return esc(value).replace("\n", "<br>")


def num(x, digits: int = 2) -> str:
    try:
        return f"{float(x):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def pct_txt(x) -> str:
    try:
        return f"{round(float(x) * 100, 1):g}%"
    except (TypeError, ValueError):
        return "—"


def pct_round(x, digits: int = 1) -> str:
    try:
        return f"{round(float(x) * 100, digits):g}%"
    except (TypeError, ValueError):
        return "—"


def source_line(week: str) -> str:
    return f'<span class="src">출처: GenRank.com · 측정 주 {esc(week)}</span>'


def _ext(url: str, label: str, cls: str = "ext") -> str:
    return f'<a class="{cls}" href="{esc(url)}" target="_blank" rel="noopener">{esc(label)}</a>'


# --------------------------------------------------------------------- head
def render_head(title: str, description: str, og_image: str, canonical: str, *,
                og_type: str = "website", extra: str = "") -> str:
    """페이지마다 다른 title · description · og:image · canonical 을 첫 HTML의 <head>에 출력한다."""
    return f"""<meta charset="utf-8">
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
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(og_image)}">
<meta name="robots" content="index, follow">
<meta name="theme-color" content="#FBF8F1">
<link rel="manifest" href="/static/manifest.webmanifest">
<link rel="stylesheet" href="/static/style.css">
<script src="/static/app.js" defer></script>
{extra}"""


STATE_META = {
    "empty": ("빈 결과 상태 — 매칭 0건", "추천 문장에서 GenRank.com AI 추천 순위에 기록된 브랜드를 찾지 못했을 때의 빈 결과 화면입니다.", "state-empty"),
    "slow": ("지연 상태 — 400ms 초과 저장본 우선 표시", "응답이 400ms를 넘으면 저장된 시드로 먼저 보여주고 지연 안내를 띄우는 상태 화면입니다.", "state-slow"),
    "error": ("오류 폴백 상태 — SQLite 시드로 표시", "SQLite 저장소를 읽지 못하면 공개 시드로 폴백하고 오류 배너를 띄우는 상태 화면입니다.", "state-error"),
}


def state_banner(state: str, week: str) -> str:
    if state == "slow":
        return ('<p class="notice notice-slow" role="status"><strong>지연 안내</strong> — 응답이 400ms를 넘어 '
                f'저장본(측정 주 {esc(week)} 공개 시드)을 먼저 보여드립니다. 표시된 수치는 그대로예요.</p>')
    if state == "error":
        return ('<p class="notice notice-error" role="alert"><strong>오류 배너 · SQLite 폴백</strong> — 저장소(SQLite)를 읽지 못해 '
                f'저장된 공개 시드(seed/flips.seed.json, 측정 주 {esc(week)})로 만든 폴백 저장본으로 표시 중입니다. '
                'GenRank.com API는 요청 시 호출하지 않습니다.</p>')
    if state == "empty":
        return ('<p class="notice notice-empty" role="status"><strong>빈 결과 상태</strong> — 추천 문장에서 GenRank.com 순위에 '
                '기록된 브랜드를 찾지 못했어요. 아래 <strong>샘플로 보기</strong>로 바로 열어볼 수 있어요.</p>')
    return ""


# ------------------------------------------------------------------- shell
def page_shell(*, title: str, description: str, og_path: str, path: str, site_url: str, body: str,
               active: str = "", og_type: str = "website", week: str = WEEK, state: str = "",
               extra_head: str = "") -> str:
    base = (site_url or "").rstrip("/")
    og_image = f"{base}{og_path}"
    canonical = f"{base}{path}"
    nav = [("/", "검거소", "home"), ("/chat", "단톡방", "chat"), ("/baseline", "기준선", "baseline"),
           ("/sample/1", "샘플", "sample"), ("/status", "데이터 출처", "status")]
    def _nav_link(href: str, label: str, key: str) -> str:
        cur = ' aria-current="page"' if key == active else ""
        return f'<a href="{href}"{cur}>{label}</a>'

    nav_html = "".join(_nav_link(href, label, key) for href, label, key in nav)
    nri = next_refresh_info(week)
    head = render_head(title, description, og_image, canonical, og_type=og_type, extra=extra_head)
    vault_href = "#vault" if active == "home" else "/#vault"
    return f"""<!doctype html>
<html lang="ko">
<head>
{head}
</head>
<body>
<a class="skip" href="#main">본문으로 건너뛰기</a>
<header class="site-head">
  <div class="site-head-inner">
    <a class="logo" href="/">복붙 감별소<span class="logo-dot" aria-hidden="true">.</span></a>
    <nav class="nav" aria-label="주요 메뉴">{nav_html}</nav>
    <a class="vault-badge" id="vault-badge" href="{vault_href}" aria-label="내 검거함">검거함 (<span class="vault-badge-n" id="vault-badge-count">0</span>)</a>
  </div>
</header>
<main id="main">
{state_banner(state, week)}
{body}
</main>
<footer class="colophon">
  <div class="colophon-inner">
    <p class="source-line">출처: GenRank.com · 측정 주 {esc(week)} · 다음 자동 갱신 {esc(nri['refresh_at'])} ({esc(nri['dday'])}) · GitHub Actions <span class="mono">weekly-refresh.yml</span> · {_ext(genrank_home(), "GenRank.com 한국어 인덱스 ↗")}</p>
    <p>복붙 감별소는 GenRank.com 공개 API v2로 받은 AI 추천 순위·표면 언급 기록과 붙여넣은 문장을 대조해 <strong>의심 신호</strong>를 보여줍니다. 복붙 여부를 단정하지 않으며, GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것으로 제품의 품질이나 판매 순위가 아닙니다.</p>
    <p class="colophon-links"><a href="/baseline">감별 기준선 전표</a> · <a href="/status">데이터 출처·상태</a> · <a href="/chat">카톡 단톡방 .txt 검거</a> · <a href="/sample/1">샘플 1</a> · <a href="/sample/2">샘플 2</a> · <a href="/sample/3">샘플 3</a> · <a href="/?state=empty">빈 결과 상태</a> · <a href="/?state=error">오류 폴백 상태</a></p>
  </div>
</footer>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
</body>
</html>
"""


# --------------------------------------------------------------- highlight
def highlight(text: str, matches: list[dict]) -> str:
    """원문에서 감지된 브랜드 이름에 형광펜(<mark>)을 칠한다."""
    out: list[str] = []
    cur = 0
    for m in sorted(matches, key=lambda x: (x["start"], x["end"])):
        if m["start"] < cur:
            continue
        out.append(esc_nl(text[cur:m["start"]]))
        out.append(f'<mark class="hl" title="{esc(m["brand"])}">{esc_nl(text[m["start"]:m["end"]])}</mark>')
        cur = m["end"]
    out.append(esc_nl(text[cur:]))
    return "".join(out)


def barcode_svg(seed_text: str) -> str:
    digest = hashlib.sha256((seed_text or "receipt").encode("utf-8")).digest()
    bars = []
    x = 0
    i = 0
    while x < 210:
        b = digest[i % len(digest)]
        w = 1 + (b % 3)
        gap = 1 + ((b >> 2) % 2)
        bars.append(f'<rect x="{x}" y="0" width="{w}" height="30" fill="#161513"/>')
        x += w + gap
        i += 1
    return (f'<svg class="barcode" viewBox="0 0 {x} 30" role="img" aria-label="영수증 바코드">'
            + "".join(bars) + "</svg>")


# ------------------------------------------------------------ empty state
def empty_match_block(uid: str = "empty") -> str:
    return f"""
<section class="empty-match" id="{esc(uid)}" aria-label="매칭 0건 빈 결과">
  <p class="empty-stamp">매칭 0건</p>
  <h2>매칭된 브랜드가 없어요</h2>
  <p class="empty-desc">붙여넣은 문장에서 GenRank.com AI 추천 순위(카테고리 635개 TOP3 · 추적 10곳 TOP10)에 기록된 <strong>브랜드 이름이나 모델명</strong>을 찾지 못했어요. 브랜드 이름이 들어간 추천 문장으로 다시 시도해 보세요.</p>
  <div class="empty-actions">
    <span class="empty-actions-label">샘플로 보기</span>
    <a class="btn" href="/sample/1">1. 지인 카톡</a>
    <a class="btn" href="/sample/2">2. 협찬 의심 블로그</a>
    <a class="btn" href="/sample/3">3. 대행사 사내 툴 제안서</a>
  </div>
  <form class="empty-form" method="post" action="/sleuth" aria-label="다시 붙여넣기">
    <label class="form-label" for="text-{esc(uid)}"><strong>다시 붙여넣기</strong> — 브랜드 이름이 들어간 추천 문장을 여기에 바로 넣어 보세요</label>
    <textarea id="text-{esc(uid)}" name="text" rows="2" maxlength="600" required placeholder="받은 추천 문장을 그대로 붙여넣기"></textarea>
    <button type="submit" class="btn btn-primary">다시 검거하기</button>
  </form>
</section>"""


# ---------------------------------------------------------------- receipt
def _evidence_lines(res: dict, week: str) -> str:
    if not res["categories"]:
        return ""
    best = res["categories"][0]
    rank_lines = []
    for p in best["pairs"]:
        flag = ""
        if p["rank"] == 1 and best["photo"]:
            flag = ' <span class="flag flag-photo">초박빙 1위</span>'
        elif p["rank"] == 2 and best["photo"]:
            flag = ' <span class="flag flag-photo">초박빙 2위</span>'
        if p["rank"] == 1 and best["dominant"]:
            flag += f' <span class="flag flag-dom">독주 {best["dominance"]:.1f}%</span>'
        rank_lines.append(
            f'<li><span class="rk mono">{p["rank"]}위</span> '
            f'<a href="{esc(genrank_entity_url(p["brand_slug"]))}" target="_blank" rel="noopener">{esc(p["brand"])}</a> '
            f'<span class="score mono">{num(p["score"], 3)}점</span>{flag}</li>'
        )
    others = ""
    if len(res["categories"]) > 1:
        bits = []
        for c in res["categories"][1:4]:
            names = ", ".join(f'{esc(p["brand"])} {p["rank"]}위' for p in c["pairs"])
            bits.append(f'<li><a href="/category/{esc(c["key"])}">{esc(c["name"])}</a> '
                        f'<span class="mono">{c["score"]}점</span> · {names} '
                        f'{_ext(genrank_category_url(c["key"]), "GenRank.com ↗")}</li>')
        others = f'<p class="other-title">다른 카테고리에서도 겹침</p><ul class="other-cats">{"".join(bits)}</ul>'
    # 계산 줄: 1위 카테고리 점수 + 다른 카테고리 보정(10%·5%) + 상한 96 → 도장 지수와 암산이 맞도록
    calc_parts = list(best["parts"])
    cat_list = res["categories"]
    extra = 0
    if len(cat_list) > 1:
        extra = round(0.10 * cat_list[1]["score"] + (0.05 * cat_list[2]["score"] if len(cat_list) > 2 else 0))
        extra_bits = [f'{cat_list[1]["name"]} {cat_list[1]["score"]}점 × 10%']
        if len(cat_list) > 2:
            extra_bits.append(f'{cat_list[2]["name"]} {cat_list[2]["score"]}점 × 5%')
        calc_parts.append(f'다른 카테고리 보정 +{extra} ({" · ".join(extra_bits)})')
    subtotal = best["raw"] + extra
    calc_text = " · ".join(calc_parts) + f" = {subtotal}"
    if res["echo"] < subtotal:
        calc_text += f" → 상한 {res['echo']}"
    top_label = f"TOP{len(best['ranked'])}"
    top_josa = sleuth_mod.josa(top_label, "와", "과")
    return f"""
  <div class="cat-match">
    <p class="cat-match-head">
      <a href="/category/{esc(best['key'])}"><strong>{esc(best['name'])}</strong></a>
      <span class="mono">{top_label}</span>{top_josa}
      <span class="nowrap"><strong>같은 순서 {best['lis']}/{best['n']}</strong> 일치</span>
    </p>
    <ol class="rank-lines">{''.join(rank_lines)}</ol>
    <p class="calc mono">계산: {esc(calc_text)}</p>
    <p class="match-links">
      {_ext(genrank_category_url(best['key']), f"GenRank.com {best['name']} →")}
      {_ext(genrank_edition_category_url(week, best['key']), f"{week_code(week)} 에디션 →")}
      <span class="src">출처: GenRank.com · 측정 주 {esc(week)}</span>
    </p>
    {others}
  </div>"""


def _badges_html(res: dict, week: str) -> str:
    if not res["alerts"]:
        return '<p class="muted">해당 경보 배지 없음 — 실제 수치가 기준을 넘은 배지가 없어요.</p>'
    items = []
    for b in res["alerts"]:
        if b["kind"] in ("photo", "dominant") and b.get("cat_key"):
            link = (f'<a href="/category/{esc(b["cat_key"])}">{esc(res_cat_name(res, b["cat_key"]))}</a> '
                    + _ext(genrank_category_url(b["cat_key"]), "GenRank.com ↗"))
        elif b.get("brand"):
            slug = next((x["slug"] for x in res["brands"] if x["name"] == b["brand"]), "")
            link = (_ext(genrank_entity_url(slug), "GenRank.com 브랜드 ↗") if slug else
                    _ext(genrank_category_url(b.get("cat_key") or ""), "GenRank.com ↗"))
        else:
            link = ""
        detail = f' <span class="badge-detail">({esc(b["detail"])})</span>' if b.get("detail") else ""
        items.append(f'<li class="badge badge-{esc(b["kind"])}"><span class="badge-kind">{esc(b["label"])}</span> '
                     f'<span class="badge-text">{esc(b["text"])}</span>{detail} {link}</li>')
    return (f'<ul class="badges">{"".join(items)}</ul>'
            f'<p class="src">출처: GenRank.com · 측정 주 {esc(week)}</p>')


def res_cat_name(res: dict, cat_key: str) -> str:
    for c in res["categories"]:
        if c["key"] == cat_key:
            return c["name"]
    return cat_key


def _brand_lines(res: dict, week: str) -> str:
    if not res["brands"]:
        return ""
    items = []
    for b in res["brands"]:
        recs = b["records"]
        if recs:
            r = recs[0]
            rec_html = (f'<a href="/category/{esc(r["category_key"])}">{esc(r["category_name"])}</a> '
                        f'<span class="mono">{r["rank"]}위 · {num(r["score"], 3)}점</span>')
            links = (_ext(genrank_entity_url(r["slug"]), "GenRank.com 브랜드 ↗") + " "
                     + _ext(genrank_category_url(r["category_key"]), "카테고리 ↗"))
            if len(recs) > 1:
                rec_html += f' <span class="muted">외 {len(recs) - 1}개 분야</span>'
        else:
            rec_html = '<span class="muted">순위 기록 없음</span>'
            links = ""
        ov_link = f' <a href="/brand/{esc(b["slug"])}">브랜드 기록 →</a>' if b.get("slug") else ""
        mv = b.get("movement") or {}
        flags = ""
        if mv.get("flip"):
            flags += f' <span class="flag flag-shelf">{esc(mv["flip"])}</span>'
        elif mv.get("shift"):
            flags += f' <span class="flag flag-shelf">{esc(mv["shift"])}</span>'
        if mv.get("trend"):
            flags += f' <span class="flag flag-trend">{esc(mv["trend"])}</span>'
        items.append(
            f'<li><mark class="hl">{esc(b["surface"])}</mark> → <strong>{esc(b["name"])}</strong> · {rec_html} '
            f'{links}{ov_link}{flags}</li>'
        )
    return (f'<ol class="brand-lines">{"".join(items)}</ol>'
            f'<p class="src">출처: GenRank.com · 측정 주 {esc(week)}</p>')


def _ai_excerpt_html(res: dict, week: str) -> str:
    """S4: 실제 AI 답변 원문 1문장 발췌 + 인용 출처 성격 태그 + 질문 원문 링크 — 표면 1개만, 없으면 블록 생략."""
    ex = res.get("ai_excerpt")
    if not ex:
        return ""
    doms = ex.get("domains") or []
    details = ex.get("domain_tags") or [{"domain": d, "character": ""} for d in doms]
    dom_html = (f'<p class="ai-domains">이 답변이 인용한 출처: '
                + " · ".join(
                    f'<span class="nowrap"><span class="mono">{esc(d["domain"])}</span>'
                    + (f' <span class="cite-tag">{esc(d["character"])}</span>' if d.get("character") else "")
                    + "</span>" for d in details) + "</p>") if details else ""
    q_url = genrank_question_url(ex["slug"])
    return f"""
  <section class="block ai-excerpt" aria-label="실제 AI 답변 원문 · 인용 출처">
    <h3 class="block-title">실제 AI 답변 원문 · 인용 출처 <span class="label-sub">측정 주 {esc(ex.get('week') or week)}</span></h3>
    <p class="ai-src-line">가장 닮은 실제 답변: <strong>{esc(ex["model_name"])}</strong> — 「{esc(ex["question_text"])}」</p>
    <blockquote class="ai-quote">“{esc(ex["excerpt"])}”</blockquote>
    {dom_html}
    <p class="match-links"><a href="/question/{esc(ex['slug'])}">이 질문 실측 기준선 →</a> <a href="{esc(q_url)}" target="_blank" rel="noopener">GenRank 질문 원문 →</a> <span class="src">출처: GenRank.com · 측정 주 {esc(ex.get('week') or week)}</span></p>
  </section>"""


def _actions_html(res: dict, *, week: str, receipt_url: str, receipt_id: str, uid: str,
                  show_open: bool = True, reply_checked: bool = False) -> str:
    qs = (res.get("blind_ask") or {}).get("lines") or res["follow_ups"]
    ask_ol = "".join(f"<li>{esc(q)}</li>" for q in qs)
    ask_plain = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(qs))
    alts_html = ""
    if res["alternatives"]:
        blocks = []
        for a in res["alternatives"]:
            rows = []
            for c in a["co"]:
                rows.append(f'<li><span class="alt-tag">함께 언급</span> '
                            f'<a href="{esc(genrank_entity_url(c["slug"]))}" target="_blank" rel="noopener">{esc(c["name"])}</a> '
                            f'{_ext(genrank_entity_url(c["slug"]), "GenRank.com ↗")}</li>')
            for c in a["cat_alts"]:
                rows.append(f'<li><span class="alt-tag">{esc(c["cat_name"])} {c["rank"]}위</span> '
                            f'<a href="{esc(genrank_entity_url(c["slug"]))}" target="_blank" rel="noopener">{esc(c["name"])}</a> '
                            f'<span class="mono">{num(c["score"])}</span> '
                            f'<a href="/category/{esc(c["cat_key"])}">카테고리</a> '
                            f'{_ext(genrank_category_url(c["cat_key"]), "GenRank.com ↗")}</li>')
            blocks.append(f'<div class="alt-group"><p class="alt-brand"><strong>{esc(a["brand"])}</strong> 대안·동시 언급</p>'
                          f'<ul class="alt-list">{"".join(rows)}</ul></div>')
        alts_html = "".join(blocks)
    else:
        alts_html = '<p class="muted">동시 언급·대안 브랜드 기록이 없어요.</p>'
    open_btn = (f'<a class="btn btn-ghost" href="{esc(receipt_url)}">이 영수증 주소 열기</a>'
                if (receipt_url and show_open) else "")
    payload = sleuth_mod.vault_payload({**res, "id": receipt_id}, reply_checked=reply_checked)
    vault_json = esc(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    nri = next_refresh_info(week)
    memo_html = ""
    cm = res.get("co_memo")
    if cm:
        co = cm["co"]
        br = cm["brand"]
        memo_html = f"""
    <div class="memo" data-memo-token="{esc(receipt_id)}">
      <p class="action-title">⑤ 후속 답장 대조 메모 <span class="action-sub">GenRank 동시언급 1위 · 참고 지표</span></p>
      <p class="memo-text">GenRank 동시언급 1위: <strong>{esc(co)}</strong> — {esc(cm['week'])} 측정 기준, AI 답변에서 {esc(br)}{sleuth_mod.josa(br, '와', '과')} 가장 자주 함께 언급된 브랜드입니다(함께 언급 {esc(cm['answers'])}회). 되묻기 질문을 보냈을 때 친구 답장에도 {esc(co)}{sleuth_mod.josa(co, '가', '이')} 이어지는지 관찰해 아래에 기록해 두세요. (단독으로 AI 복붙을 단정하는 근거는 아닙니다.)</p>
      <div class="memo-btns" role="group" aria-label="후속 답장 관찰 기록">
        <button type="button" class="btn btn-sm" data-memo-choice="seen" aria-pressed="false">후속 답장 등장</button>
        <button type="button" class="btn btn-sm" data-memo-choice="other" aria-pressed="false">다른 브랜드 언급</button>
        <button type="button" class="btn btn-sm" data-memo-choice="unchecked" aria-pressed="true">확인 전</button>
      </div>
      <p class="memo-state mono" data-memo-state>기록: 확인 전 (이 기기에만 저장)</p>
    </div>"""
    return f"""
  <section class="block actions" aria-label="바로 할 일">
    <h3 class="block-title">바로 할 일</h3>
    <div class="ask">
      <p class="action-title">① 되묻기 질문 3줄 <span class="action-sub">카톡 답장용 — 진짜 써봤는지 찔러보기</span></p>
      <ol class="ask-list">{ask_ol}</ol>
      <textarea id="ask-{esc(uid)}" class="copy-src" readonly hidden>{esc(ask_plain)}</textarea>
      <button type="button" class="btn btn-primary" data-copy="ask-{esc(uid)}" data-toast="되묻기 질문 3줄을 복사했습니다">되묻기 질문 3줄 복사</button>
    </div>
    <div class="share-row">
      <p class="action-title">② 검거 영수증 공유 <span class="action-sub">링크를 열면 같은 영수증이 나옵니다</span></p>
      <div class="share-btns">
        <button type="button" class="btn" data-copy-text="{esc(receipt_url)}" data-toast="영수증 링크를 복사했습니다">영수증 링크 복사</button>
        <a class="btn" href="/og/receipt-{esc(receipt_id)}.png" target="_blank" rel="noopener">영수증 이미지 (1200×630)</a>
        {open_btn}
      </div>
      <p class="share-url mono">{esc(receipt_url)}</p>
    </div>
    <details class="alts">
      <summary>③ 동시 언급·대안 브랜드 열기</summary>
      {alts_html}
    </details>
    <div class="keep">
      <p class="action-title">④ 보관 · 매주 재검거 알림 <span class="action-sub">무로그인 · 이 기기 브라우저(localStorage)에만 저장 · 서버 전송 0</span></p>
      <div class="share-btns">
        <button type="button" class="btn btn-primary" data-vault-save data-vault="{vault_json}" data-toast="검거함에 보관했습니다 — 첫 화면 내 검거함에서 다시 볼 수 있어요">검거함에 보관</button>
        <a class="btn" href="/watch/{esc(receipt_id)}.ics" download="copypaste-sleuth-weekly.ics">매주 일요일 재검거 알림(.ics)</a>
      </div>
      <p class="form-hint">.ics를 열면 매주 일요일 09:00 KST 반복 일정과 알림이 캘린더에 등록됩니다 · 다음 측정 주 {esc(nri['next_week_ko'])} ({esc(nri['dday'])})</p>
    </div>
    {memo_html}
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)}</p>
  </section>"""


def _fineprint_html(week: str) -> str:
    """방어적 면책·판정 기준 5줄은 <details>로 접어 둔다(기능 삭제 0, 첫 화면은 도장·질문만)."""
    return f"""
  <details class="fineprint">
    <summary>\u24d8 판정 기준 및 유의사항</summary>
    <ul class="fineprint-list">
      <li>복붙했다/안 했다를 단정하지 않는 <strong>겹침 신호</strong>예요. 원산지 도장은 지문 일치 신호(확정/유력/참고)이며 복붙 판정이 아닙니다.</li>
      <li>겹침 배수 = 문장이 지목한 브랜드(최대 3)와 가장 가까운 카테고리 TOP3의 <strong>Jaccard 겹침률 A</strong> ÷ 그 질문의 6표면 TOP3 Jaccard 평균 <strong>실측 기준선 B</strong>. 질문을 특정할 수 없으면 전체(100질문) 기준선과 비교합니다.</li>
      <li>표면 지문은 6개 AI를 나란히 비교하는 표가 아니라, 붙여넣은 문장 1건의 원산지를 추정하는 3단 지문(하드 → 복합 양식 → 단일 표면 독점 브랜드)이고 표면 <strong>하나만</strong> 적습니다.</li>
      <li>참고 순열 복붙 지수(0~100, 추정)는 도장 칸 85 이상 AI 복붙 의심 · 50 이상 일부 겹침 · 그 아래 자연 추천으로, 주인공에서 내린 보조 참고 지표예요(공식 GenRank 점수 아님). 경보 배지는 독주(상위 3곳 점수의 1위 점유율 ≥55%) · 초박빙(1·2위 차 &lt;1%) · 문어발(2개 이상 분야 TOP3) · 질문 하나 독식(최상위 질문 4주 언급률 ≥90%) 중 실제 수치가 있을 때만 붙습니다.</li>
      <li>GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것으로 제품 품질·판매 순위가 아닙니다. 측정 주 {esc(week)} 공개 API 응답에서 코드로 계산했습니다. 출처: GenRank.com.</li>
    </ul>
  </details>"""


def _origin_stamp_class(origin: dict) -> str:
    return {"hard": "stamp-origin-hard", "complex": "stamp-origin-complex",
            "exclusive": "stamp-origin-exclusive"}.get((origin or {}).get("tier"), "stamp-none")


def _next_loop_html(res: dict, *, week: str, receipt_id: str, uid: str, is_sample: bool) -> str:
    """v4 (S2) 영수증 첫 폴드의 「다음 행동 — AI 맹점 채우기」 3단 루프 (모바일 첫 폴드 예산 안)."""
    ask = res.get("blind_ask") or {}
    lines = ask.get("lines") or res.get("follow_ups") or []
    basis = ask.get("basis") or ""
    ask_plain = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(lines))
    basis_html = f'<p class="loop-basis">{esc(basis)}</p>' if basis else ""
    nri = next_refresh_info(week)
    if is_sample:
        step3 = (f'<li class="loop-step"><span class="step-n" aria-hidden="true">3</span><div class="loop-step-body">'
                 f'<p class="loop-step-title">매주 일요일 재검거 — 다음 측정 주 {esc(nri["next_week_ko"])} ({esc(nri["dday"])})</p>'
                 f'<p class="loop-sub">샘플 영수증은 자동 보관 제외 — 내 문장 <span class="mono">/r/</span> 영수증은 이 기기 검거함에 자동 보관</p>'
                 f'<div class="loop-btns"><a class="btn btn-sm" href="/watch/{esc(receipt_id)}.ics" download="copypaste-sleuth-weekly.ics">일요일 재검거 알림(.ics)</a></div>'
                 f'</div></li>')
    else:
        step3 = (f'<li class="loop-step"><span class="step-n" aria-hidden="true">3</span><div class="loop-step-body">'
                 f'<p class="loop-step-title">자동 보관됨 · 일요일 재검거 ({esc(nri["dday"])})</p>'
                 f'<p class="loop-sub" id="auto-vault-state">이 기기 자동 보관 · 서버 전송 0 · 다음 {esc(nri["next_week_ko"])} <span id="auto-vault-note"></span></p>'
                 f'<div class="loop-btns"><a class="btn btn-sm" href="/watch/{esc(receipt_id)}.ics" download="copypaste-sleuth-weekly.ics">재검거 알림(.ics)</a>'
                 f'<button type="button" class="btn btn-sm" data-vault-remove="{esc(receipt_id)}">보관 빼기</button></div>'
                 f'</div></li>')
    return f"""
  <div class="fold-actions" role="group" aria-label="다음 행동 — AI 맹점 채우기">
    <div class="next-loop">
      <p class="next-loop-head">다음 행동 — AI 맹점 채우기</p>
      <ol class="loop-steps">
        <li class="loop-step"><span class="step-n" aria-hidden="true">1</span><div class="loop-step-body">
          <p class="loop-step-title">AI가 빠뜨린 조건 되묻기 — 3줄 질문 복사</p>
          {basis_html}
          <textarea id="blind-ask-{esc(uid)}" class="copy-src" readonly hidden>{esc(ask_plain)}</textarea>
          <div class="loop-ask-btns">
            <button type="button" class="btn btn-primary btn-big" data-copy="blind-ask-{esc(uid)}" data-open-reply="1" data-toast="AI 맹점 되묻기 3줄을 복사했습니다">AI 맹점 되묻기 3줄 복사</button>
            <button type="button" class="btn btn-big" data-share="blind-ask-{esc(uid)}" data-share-title="복붙 감별소 — AI 맹점 되묻기 3줄" data-toast="카톡 공유 시트로 보냈습니다">카톡으로 보내기</button>
          </div>
        </div></li>
        <li class="loop-step"><span class="step-n" aria-hidden="true">2</span><div class="loop-step-body">
          <details class="reply-check">
            <summary>친구 답장 붙여넣기 — 맹점 보강 확인</summary>
            <form method="post" action="/sleuth" class="reply-form">
              <input type="hidden" name="mode" value="reply">
              <input type="hidden" name="parent" value="{esc(receipt_id)}">
              <label class="sr-only" for="reply-{esc(uid)}">친구 답장</label>
              <textarea id="reply-{esc(uid)}" name="text" rows="2" maxlength="600" required placeholder="친구 답장을 그대로 붙여넣기"></textarea>
              <button type="submit" class="btn">맹점 보강 확인</button>
            </form>
          </details>
        </div></li>
        {step3}
      </ol>
    </div>
  </div>"""


def _reply_verify_html(reply_check: dict, parent_token: str) -> str:
    """v4 (S2): 친구 답장 맹점 보강 확인 — 사실만 나란히 적는다(복붙·이어붙임 단정 0)."""
    rc = reply_check or {}
    reply = rc.get("reply") or {}
    ai = rc.get("ai") or {}
    n = rc.get("n_answers") or 0
    q_txt = rc.get("question") or ""
    label = {"blind": "단점·주의", "price": "가격·예산", "taste": "취향", "use": "용도"}
    rows = []
    for k in ("blind", "price", "taste", "use"):
        has = bool(reply.get(k))
        ai_v = ai.get(k)
        ai_txt = f"이 질문 AI {ai_v}/{n}" if (ai_v is not None and n) else "이 질문 AI 기록 없음"
        rows.append(
            f'<li><span class="ledger-k">{esc(label[k])}</span><span class="ledger-dots" aria-hidden="true"></span>'
            f'<span class="ledger-v">답장 {"있음" if has else "없음"} · {esc(ai_txt)}</span></li>')
    filled = [label[k] for k in ("blind", "price", "taste", "use") if reply.get(k)]
    missing = [label[k] for k in ("blind", "price", "taste", "use") if not reply.get(k)]
    if rc.get("available") and q_txt:
        lead = (f'원래 문장이 가리킨 질문 ‘{esc(q_txt)}’ 기준 — 친구 답장에 AI가 빠뜨린 조건이 들어갔는지 '
                '사실만 나란히 적었어요.')
    else:
        lead = '원래 문장의 질문을 특정하지 못해 AI 조건 카운트 없이, 친구 답장에 들어간 조건 단어만 적었어요.'
    filled_txt = (" · ".join(filled) + " 있음") if filled else "없음"
    missing_txt = (" · ".join(missing) + " 없음") if missing else "없음 (네 가지 조건 모두 들어감)"
    origin_html = ""
    if rc.get("origin_available"):
        origin_html = (f'<p class="reply-origin"><strong>답장 원산지 지문</strong>: '
                       f'{esc(rc.get("origin_label") or "")}'
                       + (f' — {esc(rc.get("origin_evidence") or "")}' if rc.get("origin_evidence") else "")
                       + '</p>')
    back = (f'<p class="reply-back"><a href="/r/{esc(parent_token)}">← 원래 문장 영수증으로</a></p>'
            if parent_token else "")
    return f"""
  <section class="reply-verify" aria-label="친구 답장 맹점 보강 확인">
    {back}
    <h2 class="reply-title">친구 답장 맹점 보강 확인</h2>
    <p class="reply-lead">{lead}</p>
    <ul class="ledger reply-ledger">{''.join(rows)}</ul>
    <p class="reply-facts"><strong>답장이 채운 조건</strong> {esc(filled_txt)}<br><strong>답장에 없는 조건</strong> {esc(missing_txt)}</p>
    {origin_html}
    <p class="reply-fixed">사실만 판독하며 복붙·이어붙임을 단정하지 않습니다.</p>
  </section>"""


def pct1(k, n) -> str:
    try:
        return f"{round(k / n * 100, 1):g}%" if n else "—"
    except (TypeError, ZeroDivisionError):
        return "—"


def _origin_mix_html(res: dict, week: str) -> str:
    """v5 (S2) M1 「근거 원재료」 성분표 — 영수증 첫 폴드 상단. 매칭 질문이나 인용 행이 없으면 숨긴다."""
    mix = res.get("origin_mix")
    if not mix or not mix.get("n") or not mix.get("slug"):
        return ""
    n = int(mix.get("n") or 0)
    k = int(mix.get("listicle") or 0)
    nv = int(mix.get("naver") or 0)
    pub = int(mix.get("public") or 0)
    pub_txt = f"공공기관 {pub}건" + (f"({pct1(pub, n)})" if pub else "")
    titles = [t for t in (mix.get("titles") or []) if isinstance(t, dict) and t.get("title")][:3]
    titles_html = ""
    if titles:
        items = "".join(
            f'<li>「{esc(t["title"])}」'
            + (f' <span class="mix-dom mono">{esc(t.get("domain") or "")}</span>' if t.get("domain") else "")
            + "</li>" for t in titles)
        titles_html = ('<p class="origin-mix-label">AI 응답에 참고 출처로 달린 공개 문서 제목 예시</p>'
                       f'<ol class="origin-mix-titles">{items}</ol>')
    return f"""
  <section class="block origin-mix" aria-label="근거 원재료">
    <p class="origin-mix-line"><strong>근거 원재료</strong> · 이 질문에 AI들이 근거로 단 글 <span class="mono">{n}건</span> 중 순위·추천글 <span class="mono">{k}건({pct1(k, n)})</span> · 네이버 계열 <span class="mono">{nv}건({pct1(nv, n)})</span> · {esc(pub_txt)}</p>
    {titles_html}
    <p class="origin-mix-links"><a href="/question/{esc(mix['slug'])}">질문 기준선 →</a> <span class="src">측정 주 {esc(week)} · 출처: GenRank.com</span></p>
    <p class="origin-mix-note">표시된 제목은 측정 시점 AI 응답의 공개 인용 메타데이터이며, 개별 게시물의 신뢰성이나 상업성을 판단하지 않습니다.</p>
  </section>"""


def _v3_top_block(res: dict, *, week: str, receipt_id: str, uid: str, is_sample: bool = False) -> str:
    """v5 첫 폴드: 원산지 도장 + 기준선 배수 판정 1줄 + 「근거 원재료」 성분표 + AI 맹점 1줄 + 다음 행동 3단.
    겹침 배수 상세(verdict-sub)는 접힌 상세로, 감정 근거 3행은 접힌 <details>로 내려 첫 폴드(390×844)를 지킨다."""
    stamp = res.get("stamp") or {}
    verdict = res.get("verdict") or {}
    origin = res.get("origin") or {}
    blind = res.get("blindspot") or {}
    corpus = res.get("corpus") or {}
    echo = res.get("echo", 0)
    o_label = origin.get("stamp_label") or "지문 미검출"
    o_surface = origin.get("stamp_surface") or ""
    if verdict.get("available") and verdict.get("mult") is not None:
        v_line = f"실측 평균 대비 {verdict['mult']:g}배 겹침"
    elif verdict.get("available"):
        v_line = "실측 기준선 대비 겹침 산출 불가"
    else:
        v_line = "매칭 브랜드 없음"
    if verdict.get("available"):
        v_sub = f"이 문장 {pct_round(verdict.get('a'))}"
        if verdict.get("inter_n") is not None:
            v_sub += f" (TOP3와 {verdict.get('inter_n')}/{verdict.get('union_n')}곳 겹침)"
        v_sub += f" ÷ 실측 기준선 {pct_round(verdict.get('b'))} (이 질문 6표면 TOP3 겹침 평균)"
        if verdict.get("question_text"):
            v_sub += f" · ‘{verdict['question_text']}’ 기준"
        else:
            v_sub += " · 질문 특정 없이 전체 기준선 대비"
    else:
        v_sub = "카테고리 TOP3와 겹치는 브랜드가 없어 기준선 대조를 생략했습니다."
    surface_html = f'<span class="stamp-sub">{esc(o_surface)}</span>' if o_surface else ""
    blind_line = (blind or {}).get("line") or ""
    blind_html = f'<p class="blindspot-line" role="note">{esc(blind_line)}</p>' if blind_line else ""
    if origin.get("available") and origin.get("evidence"):
        o_val = f"{origin.get('confidence')} · {origin['evidence'][0]}"
    else:
        o_val = "지문 미검출 — 실측 기준선 대조만"
    # v5: 합의 실측(AI-간 비교) 행은 /baseline 「참고: AI 간 비교 지표」로 내리고, 인용행 기준 근거 기준선으로 교체
    c_total = int(corpus.get("cit_rows_total") or 0)
    c_val = (f"AI 응답 인용 {c_total:,}건 중 순위·추천글 {pct_round(corpus.get('cit_rows_listicle_share'))}"
             f" · 네이버 계열 {pct_round(corpus.get('cit_rows_naver_share'))}"
             f" · 공공기관 {pct_round(corpus.get('cit_rows_public_share'))}({corpus.get('cit_rows_public', 0)}건)")
    brands = res.get("brands") or []
    moved = sum(1 for b in brands if (b.get("movement") or {}).get("flip") or (b.get("movement") or {}).get("shift"))
    s_val = (f"적출 브랜드 {moved}/{len(brands)}곳 이번 주 순위 변동"
             f" · 전체 TOP10 순위 변동 {pct_round(corpus.get('weekly_movement_rate'))}")
    ledger = f"""
  <details class="ledger-details">
    <summary>감정 근거 3행 펼치기 <span class="label-sub">지문 근거 · 근거 기준선 · 유통기한</span></summary>
    <section class="block ledger-block" aria-label="감정 근거 3행">
      <ul class="ledger">
        <li><span class="ledger-k">지문 근거</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{esc(o_val)}</span></li>
        <li><span class="ledger-k">근거 기준선</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{esc(c_val)}</span></li>
        <li><span class="ledger-k">유통기한</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{esc(s_val)}</span></li>
      </ul>
    </section>
  </details>"""
    verdict_slug = verdict.get("question_slug")
    verdict_cat = verdict.get("category_key")
    q_links = ""
    if verdict_slug:
        ext_q = _ext(genrank_question_url(verdict_slug), "GenRank.com ↗")
        ext_c = _ext(genrank_category_url(verdict_cat), "GenRank.com 카테고리 ↗") if verdict_cat else ""
        q_links = (f'<p class="verdict-links"><a href="/question/{esc(verdict_slug)}">이 질문 실측 기준선 →</a> '
                   f'{ext_q} <span class="ext-cat">{ext_c}</span></p>')
    elif verdict.get("available") and verdict_cat:
        q_links = (f'<p class="verdict-links">{_ext(genrank_category_url(verdict_cat), "GenRank.com 카테고리 ↗")}</p>')
    legacy_score = (f'<details class="legacy-score"><summary>참고 지수·겹침 배수 상세 펼치기</summary>'
                    f'<p class="verdict-sub mono">{esc(v_sub)}</p>'
                    f'<p class="stamp-summary"><span class="mono">참고 순열 복붙 지수 {echo}/100 · '
                    f'{esc(stamp.get("label"))}</span></p>'
                    f'<p class="legacy-note">기존 v2 추정 지수(0–100, 공식 GenRank 점수 아님) — '
                    f'이 영수증의 주인공 판정은 위 원산지 도장과 실측 기준선 배수입니다.</p></details>')
    mix_html = _origin_mix_html(res, week)
    actions = _next_loop_html(res, week=week, receipt_id=receipt_id, uid=uid, is_sample=is_sample)
    return f"""
  <div class="stamp-row origin-row">
    <div class="stamp origin-stamp {_origin_stamp_class(origin)}" role="img" aria-label="원산지 판정 도장: {esc(o_label)} {esc(o_surface)}">
      <span class="stamp-label">{esc(o_label)}</span>
      {surface_html}
    </div>
    <div class="verdict-col">
      <p class="verdict-line"><strong>{esc(v_line)}</strong></p>
      {q_links}
    </div>
  </div>
  {mix_html}
  {blind_html}
  {actions}
  {ledger}
  {legacy_score}"""


def _receipt_refresh_html(week: str) -> str:
    nri = next_refresh_info(week)
    return (f'<p class="refresh-line mono">측정 주 {esc(week)} · 매주 일 02:00 KST 자동 갱신(GitHub Actions #6) · '
            f'다음 {esc(nri["refresh_at"])} ({esc(nri["dday"])})</p>'
            f'<p class="refresh-links"><a href="{esc(WORKFLOW_URL)}" target="_blank" rel="noopener">weekly-refresh.yml ↗</a> · '
            f'<a href="{esc(ACTIONS_URL)}" target="_blank" rel="noopener">Actions #6 성공 ↗</a> · '
            f'<a href="{esc(REFRESH_LOG_URL)}" target="_blank" rel="noopener">refresh-log ↗</a></p>')


def receipt_html(res: dict, *, week: str, receipt_url: str, uid: str, is_sample: bool = False,
                 sample: dict | None = None, show_open_link: bool = True,
                 reply_check: dict | None = None, parent_token: str | None = None) -> str:
    """검거 영수증 한 장 (v4: 원산지 포렌식 전표 + AI 맹점 채우기 3단 루프 + 자동 보관). res 는 sleuth.analyze() 결과."""
    rid = res.get("id") or ""
    short = rid[:8] if rid else "sample"
    stamp = res["stamp"]
    auto_attr = ""
    if not is_sample and rid and res.get("matched_count", 0) > 0:
        payload = sleuth_mod.vault_payload({**res, "id": rid}, reply_checked=reply_check is not None)
        auto_attr = f' data-auto-vault="{esc(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))}"'
    reply_html = _reply_verify_html(reply_check, parent_token or "") if reply_check is not None else ""
    if res["matched_count"] == 0:
        return f"""
<article class="receipt receipt-empty" id="{esc(uid)}" aria-label="검거 영수증 — 매칭 0건"{auto_attr}>
  <header class="receipt-top">
    <p class="receipt-brand">복붙 감별소 <span>원산지 감정 전표</span></p>
    <p class="receipt-meta mono">NO. {esc(short)} · 감정 전표 #0847 · 측정 주 {esc(week)} · 출처: GenRank.com</p>
  </header>
  <hr class="dash">
  {reply_html}
  <section class="receipt-quote">
    <p class="receipt-label">붙여넣은 문장</p>
    <p class="quote-text">{esc_nl(res["text"])}</p>
  </section>
  {empty_match_block(uid + "-empty")}
  <footer class="receipt-foot">
    {_receipt_refresh_html(week)}
  </footer>
</article>"""

    origin = res.get("origin") or {}
    corpus = res.get("corpus") or {}
    n_resp = corpus.get("n_responses") or 0
    sample_note = ""
    if is_sample and sample:
        sample_note = (f'<p class="sample-note">샘플 {sample["n"]} · {esc(sample["label"])} — '
                       f'<a href="/sample/{sample["n"]}">이 샘플만 따로 열기 →</a></p>')
    qid = f"quote-expand-{uid}"
    return f"""
<article class="receipt" id="{esc(uid)}" aria-label="원산지 감정 전표 — {esc(origin.get('stamp_label') or stamp['label'])}"{auto_attr}>
  <div class="receipt-tear" aria-hidden="true"></div>
  <header class="receipt-top">
    <p class="receipt-brand">복붙 감별소 <span>원산지 감정 전표</span></p>
    <p class="receipt-meta mono">NO. {esc(short)} · 감정 전표 #0847 · {n_resp}응답 기준 · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    {sample_note}
  </header>
  <hr class="dash">
  {reply_html}
  <section class="receipt-quote{' quote-long' if len(res['text']) > 96 else ''}" aria-label="붙여넣은 문장">
    <p class="receipt-label">붙여넣은 문장 <span class="label-sub">형광펜 = GenRank.com 순위에 기록된 브랜드</span></p>
    <input type="checkbox" id="{esc(qid)}" class="quote-toggle" hidden>
    <p class="quote-text quote-clamp">{highlight(res["text"], res["matches"])}</p>
    <label class="quote-expand" for="{esc(qid)}" data-open="전체 보기" data-close="접기"></label>
    <p class="quote-count mono">적출 브랜드 {res["matched_count"]}곳 · 형광펜 {len(res["matches"])}곳</p>
  </section>
  {_v3_top_block(res, week=week, receipt_id=rid, uid=uid, is_sample=is_sample)}
  <hr class="dash">
  {_ai_excerpt_html(res, week)}
  <hr class="dash">
  <section class="block" aria-label="적출 브랜드">
    <h3 class="block-title">적출 브랜드 {res["matched_count"]}곳</h3>
    {_brand_lines(res, week)}
  </section>
  <hr class="dash">
  <section class="block" aria-label="순위 대조 근거">
    <h3 class="block-title">순위 대조 근거</h3>
    {_evidence_lines(res, week)}
  </section>
  <hr class="dash">
  <section class="block" aria-label="원산지 표면 지문 1줄">
    <h3 class="block-title">원산지 표면 지문 1줄</h3>
    <p class="fingerprint">{esc(origin.get("line") or "")}</p>
    <ul class="origin-evidence">{''.join(f'<li>{esc(e)}</li>' for e in (origin.get("evidence") or []))}</ul>
    <p class="block-note">지문 일치는 원산지 추정 신호이며 복붙 여부를 판정하지 않습니다. 지문은 표면 하나만 적고, 6개 AI를 나란히 견주는 비교표가 아닙니다.</p>
    <p class="match-links"><a href="/baseline">이번 주 감별 기준선 전표 →</a> <span class="src">출처: GenRank.com · 측정 주 {esc(week)}</span></p>
  </section>
  <hr class="dash">
  <section class="block" aria-label="경보 배지">
    <h3 class="block-title">경보 배지</h3>
    {_badges_html(res, week)}
  </section>
  <hr class="dash">
  {_actions_html(res, week=week, receipt_url=receipt_url, receipt_id=rid, uid=uid, show_open=show_open_link, reply_checked=reply_check is not None)}
  {_fineprint_html(week)}
  <footer class="receipt-foot">
    {_receipt_refresh_html(week)}
    {barcode_svg(rid or res["text"])}
    <p class="mono">복붙 감별소 · 출처: GenRank.com · 측정 주 {esc(week)}</p>
  </footer>
</article>"""


# -------------------------------------------------------------------- home
def home_body(index, sample_results: list[tuple[dict, dict]], week: str, state: str = "",
              site_url: str = "") -> str:
    """첫 화면: 입력창 + 샘플 3종 버튼 + 샘플 검거 영수증 3장(이미 계산된 결과)."""
    empty = empty_match_block("empty-home") if state == "empty" else ""
    receipts = []
    for sample, res in sample_results:
        url = f"{(site_url or '').rstrip('/')}/sample/{sample['n']}"
        receipts.append(receipt_html(res, week=week, receipt_url=url, uid=f"sample-{sample['n']}",
                                     is_sample=True, sample=sample, show_open_link=True))
    tabs = "".join(
        f'<a class="sample-tab" href="#sample-{s["n"]}"><span class="sample-n mono">0{s["n"]}</span> {esc(s["label"])}</a>'
        for s, _ in sample_results
    )
    nri = next_refresh_info(week)
    mode_tabs = f"""
<nav class="mode-tabs" aria-label="검거 방식 선택">
  <a class="mode-tab" href="/" aria-current="page">문장 1개</a>
  <a class="mode-tab" href="/chat" title="카톡 대화방 .txt 통째 검거 · 로컬 0B" aria-label="카톡 대화방 .txt 통째 검거 · 로컬 0B">카톡 .txt · 로컬 0B</a>
</nav>"""
    _f0 = index.findings or {}
    vault_html = f"""
<section class="vault" id="vault" hidden aria-label="내 검거함" data-week="{esc(week)}" data-next-week="{esc(nri['next_week'])}" data-next-week-ko="{esc(nri['next_week_ko'])}">
  <div class="vault-head">
    <h2 class="vault-title">내 검거함</h2>
    <p class="vault-meta mono" id="vault-meta">저장 <span id="vault-count">0</span>건 · 다음 측정 주 {esc(nri['next_week_at'])} · {esc(nri['dday'])}</p>
  </div>
  <p class="vault-recheck mono" id="vault-recheck" hidden></p>
  <p class="vault-baseline" id="vault-baseline" hidden></p>
  <p class="vault-copy">추적 {_f0.get('weekly_categories')}개 카테고리 TOP10의 {pct_round(_f0.get('weekly_movement_rate'))}가 1주 만에 순위가 바뀝니다({_f0.get('weekly_moved')}/{_f0.get('weekly_rows')}) · 1위 교체 {_f0.get('weekly_top1_flips')}/{_f0.get('weekly_categories')} 카테고리. 저장한 추천은 다음 주에 자동 재대조됩니다.</p>
  <p class="vault-empty" id="vault-empty">아직 없음 — 영수증에서 [검거함에 보관]을 누르면 여기에 쌓입니다. (이 기기의 브라우저에만 저장 · 서버 전송 0)</p>
  <ul class="vault-list" id="vault-list"></ul>
  <noscript><p class="vault-empty">내 검거함은 브라우저 저장소(localStorage)를 쓰므로 JavaScript가 필요합니다.</p></noscript>
</section>"""
    f = index.findings or {}
    c_total = int(f.get("cit_rows_total") or 0)
    c_listicle = int(f.get("cit_rows_listicle") or 0)
    c_pub = int(f.get("cit_rows_public") or 0)
    baseline_teaser = f"""
<section class="block baseline-teaser" id="baseline-teaser" aria-labelledby="baseline-h">
  <h2 id="baseline-h" class="block-title">이번 주 감별 기준선 · 핵심 3줄</h2>
  <ul class="ledger">
    <li><span class="ledger-k">① 인용 {c_total:,}건 중 순위·추천글</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{pct_round(f.get('cit_rows_listicle_share'))} ({c_listicle:,}건) · 질문 {f.get('cit_rows_listicle_half_q')}/{f.get('n_questions')}은 절반 이상</span></li>
    <li><span class="ledger-k">② 공공기관 인용</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{pct_round(f.get('cit_rows_public_share'))} ({c_pub}건) · 인용 0건 질문 {f.get('cit_rows_public_zero_q')}/{f.get('n_questions')}</span></li>
    <li><span class="ledger-k">③ 1주 만에 순위 변동</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">TOP10 {pct_round(f.get('weekly_movement_rate'))} · 1위 교체 {f.get('weekly_top1_flips')}/{f.get('weekly_categories')} 카테고리</span></li>
  </ul>
  <p class="baseline-link"><a href="/baseline">감별 기준선 전표 전체 보기 →</a> <span class="src">출처: GenRank.com · 측정 주 {esc(week)} · {f.get('n_questions')}질문 {f.get('n_responses')}응답</span></p>
</section>"""
    _ex_labels = {"running-shoes-beginners-ko": "러닝화 입문", "pets-cat-food-best-wet-food": "고양이 습식"}
    _ex_links = []
    for _m in f.get("cit_rows_examples") or []:
        _slug = _m.get("slug")
        if not _slug:
            continue
        _lbl = _ex_labels.get(_slug) or (_m.get("question") or _slug)[:14]
        _ex_links.append(f'<a class="ticker-q" href="/question/{esc(_slug)}">{esc(_lbl)} {pct_round(_m.get("share"))}</a>')
    ex_txt = " · ".join(_ex_links)
    how_ex = ""
    _ex_rows = f.get("cit_rows_examples") or []
    if _ex_rows:
        _mx = index.citation_mix.get(_ex_rows[0].get("slug")) or {}
        if _mx.get("n"):
            how_ex = (f"이 질문에 AI들이 근거로 단 글 {_mx['n']}건 중 순위·추천글 {_mx['listicle']}건"
                      f"({pct1(_mx['listicle'], _mx['n'])}) · 네이버 계열 {_mx['naver']}건({pct1(_mx['naver'], _mx['n'])})"
                      f" · 공공기관 {_mx['public']}건")
    ticker = f"""
<p class="fact-ticker"><span class="ticker-text">{f.get('n_responses')}개 AI 응답에 달린 근거 출처 <strong class="mono">{c_total:,}건</strong> 중 ‘best·TOP·추천’ 순위글 <mark class="hl">{pct_round(f.get('cit_rows_listicle_share'))}</mark> · 네이버 계열 {pct_round(f.get('cit_rows_naver_share'))} · 공공기관은 {pct_round(f.get('cit_rows_public_share'))}({c_pub}건)뿐 — 예: {ex_txt}</span> <a class="ticker-more" href="/baseline">기준선 전표 →</a></p>"""
    return f"""
<section class="hook">
  <h1 class="hook-title">친구가 카톡으로 보낸 그 추천, <span class="mark">어느 AI가 쓴 문장일까?</span></h1>
  <p class="hook-action">추천 문장 붙여넣기 → AI가 근거로 단 글·맹점 영수증 3초</p>
</section>

<form class="sleuth-form" method="post" action="/sleuth" id="sleuth-form" aria-label="추천 문장 검거">
  <label class="sr-only" for="text">추천 문장</label>
  <textarea id="text" name="text" rows="2" maxlength="600" required
    placeholder="받은 추천 문장을 그대로 붙여넣기"></textarea>
  <div class="form-row">
    <button type="submit" class="btn btn-primary btn-big" id="sleuth-submit">검거하기</button>
    <span class="form-hint mono" id="char-count">0/600 · 서버 저장 안 함</span>
  </div>
  <p class="slow-note" id="slow-note" hidden>응답이 400ms를 넘어 저장본(측정 주 {esc(week)} 공개 시드)을 먼저 보여드립니다…</p>
</form>

<nav class="sample-tabs" aria-label="1초 샘플 체험">
  <span class="sample-tabs-label">1초 샘플 체험</span>
  {tabs}
  <a class="sample-tab sample-chat" href="/chat#sample" title="카톡 대화방 .txt 통째 검거 · 로컬 0B" aria-label="카톡 대화방 .txt 통째 검거 · 로컬 0B">샘플 단톡방 .txt 1초 체험</a>
</nav>

{ticker}

{empty}

{vault_html}

<div class="samples" id="samples">
  {''.join(receipts)}
</div>

{baseline_teaser}

{mode_tabs}

<section class="how" id="how" aria-labelledby="how-h">
  <p class="hook-kicker mono">AI가 근거로 단 글 · 문장 원산지 포렌식</p>
  <h2 id="how-h">검거 영수증은 이렇게 나옵니다</h2>
  <p class="hook-sub how-intro">추천 문장의 원재료(AI들이 근거로 단 실제 웹 문서)를 역추적해 근거 원재료 성분표·원산지 도장·AI 맹점을 감열지 <strong>영수증</strong>으로 찍어드립니다. 출처: GenRank.com · 측정 주 {esc(week)}.</p>
  <ol class="how-list">
    <li><strong>근거 원재료 성분표 — 영수증 첫 폴드</strong> — 매칭된 질문에서 AI들이 근거로 단 글(인용 행)을 세어 <span class="mono">{esc(how_ex)}</span>처럼 찍고, AI 응답에 참고 출처로 달린 공개 문서 제목 예시 2~3개를 함께 보여줍니다. 전체 기준선은 인용 {c_total:,}건 중 순위·추천글 {pct_round(f.get('cit_rows_listicle_share'))} · 네이버 계열 {pct_round(f.get('cit_rows_naver_share'))} · 공공기관 {pct_round(f.get('cit_rows_public_share'))}({c_pub}건, 인용 0건 질문 {f.get('cit_rows_public_zero_q')}/{f.get('n_questions')})이고, 질문별 수치와 같은 인용 행 분모를 씁니다. 분류는 제목에 best·top·추천·순위·비교가 든 글 / domain에 naver.com / citation type public — 기계적 규칙만 씁니다.</li>
    <li><strong>원산지 포렌식 — 도장·판정 1줄</strong> — 붙여넣은 문장의 브랜드가 GenRank.com AI 추천 순위와 겹치는 정도(이 문장 A%)를 그 질문의 실측 기준선(6표면 TOP3 Jaccard 평균 B%)과 비교해 <strong>배수</strong>로 보여주고, 3단 표면 지문(하드 → 복합 양식 → 단일 표면 독점 브랜드)으로 원산지를 확정/유력/참고 등급으로 찍습니다. 지문 일치는 원산지 추정 신호이며 복붙 여부를 판정하지 않습니다.</li>
    <li><strong>AI 맹점 경보 1줄 · 감정 근거 3행</strong> — 매칭된 질문의 6표면 답변 중 단점·주의·아쉬·한계·부족을 언급한 표면 수를 실측 카운트로만 표시합니다. 근거 기준선(인용 {c_total:,}건 중 순위·추천글 {pct_round(f.get('cit_rows_listicle_share'))} · 공공기관 {pct_round(f.get('cit_rows_public_share'))})과 유통기한(적출 브랜드 순위 변동)은 접힌 감정 근거 3행에 적습니다.</li>
    <li><strong>「AI 맹점 채우기」 2턴 루프 · 기기 기능</strong> — ① 이 질문의 AI 답변이 빠뜨린 조건을 되묻기 3줄로 만들어 <strong>복사</strong>하거나 <span class="mono">navigator.share</span>로 카톡 <strong>공유 시트</strong>에 바로 보냅니다(미지원 브라우저는 클립보드 복사로 자동 폴백) → ② 친구 답장을 붙여넣으면 단점·예산·취향·용도 있음/없음을 사실만 나란히 판독 → ③ 열면 이 기기 검거함에 자동 보관·일요일 재검거(<span class="mono">.ics</span>). 홈 화면에 추가(PWA <span class="mono">manifest.webmanifest</span>·<span class="mono">share_target</span>)하면 공유 시트로 받은 추천 문장을 바로 검거합니다.</li>
    <li><strong>검거함 개인 기준선 · 경보 배지 · 참고 지수</strong> — 검거함이 쌓이면 <strong>내 기준선</strong>(누적 N건 · AI 지문 확정/유력 K건(%) · 최다 브랜드 n번 · 답장 보강 R건, 3건 미만이면 “기준선까지 N건 남음”)이 자랍니다(localStorage · 서버 전송 0). 경보 배지는 독주(상위 3곳 점수의 1위 점유율 ≥55%) · 초박빙(1·2위 차 &lt;1%) · 문어발(2개 이상 분야 TOP3) · 질문 하나 독식(최상위 질문 4주 언급률 ≥90%) 중 실제 수치가 있을 때만 붙습니다. /chat의 카톡 단톡방 .txt 통째 검거는 브라우저에서만 처리(서버 전송 0B)합니다.</li>
  </ol>
  <p class="hint">상태 재현: <a href="/?state=empty">빈 결과 (?state=empty)</a> · <a href="/?state=slow">느린 응답 (?state=slow)</a> · <a href="/?state=error">오류 폴백 (?state=error)</a> · <a href="/status">데이터 출처·상태</a></p>
  <p class="hint">측정 주 {esc(week)} · 출처: GenRank.com 공개 API v2 · 페이지별 데이터 원문 링크는 모든 수치 곁에 인라인으로 붙습니다.</p>
</section>"""


# -------------------------------------------------------------------- chat
def chat_page_body(week: str, site_url: str = "", findings: dict | None = None) -> str:
    """S3: 카톡 단톡방 .txt 통째 로컬 검거 페이지 (파싱·매칭·렌더 모두 브라우저, 서버 전송 0B)."""
    f = findings or {}
    c_total = int(f.get("cit_rows_total") or 0)
    mat_line = ""
    if c_total:
        mat_line = (f'<p class="origin-mix-line chat-material-line"><strong>AI 추천의 원재료</strong> — '
                    f'이 방의 추천을 가른 AI 근거 출처 <span class="mono">{c_total:,}건</span> 중 순위·추천글 '
                    f'<span class="mono">{pct_round(f.get("cit_rows_listicle_share"))}</span> · 네이버 계열 '
                    f'{pct_round(f.get("cit_rows_naver_share"))} · 공공기관 {pct_round(f.get("cit_rows_public_share"))}'
                    f'({int(f.get("cit_rows_public") or 0)}건)</p>')
    return """
<article class="chat-page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">로컬 처리</span> · 카톡 대화방 내보내기(.txt) · 측정 주 """ + esc(week) + """ · 출처: GenRank.com</p>
    <h1>카톡 단톡방 통째 검거</h1>
    <p class="lead">카톡 대화방 <strong>내보내기(.txt)</strong> 파일을 고르면 <strong>브라우저 안에서만</strong> 읽어, 화자별 <strong>순위 그대로 나열</strong> · <strong>질문→답장 2분 내 장문</strong> · <strong>링크 패턴</strong> · <strong>최다 언급 브랜드</strong>를 감열지 영수증으로 찍어드립니다. 파일 내용은 서버로 보내지 않습니다(전송 0B).</p>
    """ + mat_line + """
  </header>
  <nav class="mode-tabs" aria-label="검거 방식 선택">
    <a class="mode-tab" href="/">문장 1개</a>
    <a class="mode-tab" href="/chat" aria-current="page" title="카톡 대화방 .txt 통째 검거 · 로컬 0B" aria-label="카톡 대화방 .txt 통째 검거 · 로컬 0B">카톡 .txt · 로컬 0B</a>
  </nav>
  <section class="sleuth-form chat-form" id="sample" aria-label="카톡 대화방 .txt 고르기">
    <label class="form-label" for="chat-file"><strong>카톡 대화방 .txt</strong> 파일 고르기</label>
    <input id="chat-file" class="chat-file" type="file" accept=".txt,text/plain,text/csv">
    <div class="form-row">
      <button type="button" class="btn btn-primary btn-big" id="chat-sample-btn">샘플 단톡방 .txt 1초 체험</button>
      <button type="button" class="btn" id="chat-pick-btn">다른 .txt 고르기</button>
      <span class="form-hint">PC · Mac · Android · iPhone 내보내기 3형식(+CSV) 지원 · 시각은 분 단위 · 화자는 A/B/C 익명 · <strong>[로컬 처리 완료 · 서버 전송 0B]</strong></span>
    </div>
    <p class="chat-status mono" id="chat-status" role="status" aria-live="polite">대기 — .txt 파일을 고르거나 샘플 단톡방을 눌러보세요. (예시 파일은 가상 대화입니다)</p>
  </section>
  <div id="chat-result" aria-live="polite"></div>
  <section class="how" aria-labelledby="chat-how">
    <h2 id="chat-how">단톡방 검거 영수증에 찍히는 것</h2>
    <ol class="how-list">
      <li><strong>① 순위 그대로 나열 (화자별)</strong> — 한 메시지에 같은 카테고리 브랜드 2곳 이상이 GenRank.com AI 추천 순위 순서 그대로 나온 건수. 가장 대표적인 1건의 원문과 “공유기 1~2위 순서 일치 (44.96점 / 44.84점)” 근거를 형광펜으로 표시합니다.</li>
      <li><strong>② 질문 → 답장 2분 이내 장문</strong> — 다른 화자의 질문(물음표 또는 추천·골라·뭐가·어때·좋은)에 2분 안에 80자 이상 · 같은 카테고리 2곳 이상을 순서대로 답한 경우. 시각은 분 단위로만 적습니다(같은 분 / 1분 뒤 / 2분 뒤).</li>
      <li><strong>③ 링크 교차</strong> — AI 답변이 인용한 도메인(GenRank.com 측정)과 제휴·추적 패턴(utm_ · coupa.ng · link.coupang.com · ?ref=)이 붙은 링크를 나눠 셉니다. 패턴이 붙은 링크이며, 단정하지 않습니다.</li>
      <li><strong>④ 이 방에서 가장 많이 언급된 브랜드 TOP3</strong> — 언급 횟수와 GenRank.com 카테고리 순위·점수, 원문 링크.</li>
      <li><strong>바로 할 일</strong> — 되묻기 질문 3줄 복사 · 이 결과 검거함에 보관 · 다시 붙여넣기.</li>
    </ol>
    <p class="hint">겹침 신호 소견이며 AI 복붙 여부를 판정하지 않습니다. 화자 이름은 표시하지 않습니다. 같은 기능의 문장 1개 검거는 <a href="/">첫 화면</a>에서.</p>
    <noscript><p class="hint">이 페이지의 대화방 파싱·브랜드 대조는 모두 브라우저에서 실행되므로 JavaScript가 필요합니다.</p></noscript>
  </section>
</article>"""


# ------------------------------------------------------------------ sample
def sample_page_body(sample: dict, res: dict, week: str, site_url: str = "") -> str:
    url = f"{(site_url or '').rstrip('/')}/sample/{sample['n']}"
    rec = receipt_html(res, week=week, receipt_url=url, uid=f"sample-{sample['n']}", is_sample=True,
                       sample=sample, show_open_link=True)
    return f"""
<article class="sample-page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">샘플 {sample['n']}</span> · {esc(sample['label'])} · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    <h1>{esc(sample['title'])}</h1>
    <p class="lead">샘플 문장으로 만든 검거 영수증입니다. 내 문장으로 해보려면 <a href="/">검거소 첫 화면</a>에서 붙여넣어 보세요.</p>
  </header>
  {rec}
  <nav class="pager" aria-label="다른 샘플">
    <a href="/sample/1">1. 지인 카톡</a><a href="/sample/2">2. 협찬 의심 블로그</a><a href="/sample/3">3. 대행사 사내 툴 제안서</a>
    <a href="/">← 내 문장 검거하기</a>
  </nav>
</article>"""


def receipt_page_body(res: dict, week: str, state: str = "", site_url: str = "",
                       parent_res: dict | None = None, parent_token: str | None = None) -> str:
    rid = res.get("id") or ""
    url = f"{(site_url or '').rstrip('/')}/r/{rid}"
    reply_check = None
    if parent_res is not None and parent_token:
        reply_check = sleuth_mod.reply_condition_check(res.get("text") or "", parent_res.get("conditions") or {})
        o = res.get("origin") or {}
        reply_check["origin_available"] = bool(o.get("available"))
        reply_check["origin_label"] = f"{o.get('stamp_label') or ''} {o.get('stamp_surface') or ''}".strip()
        reply_check["origin_evidence"] = (o.get("evidence") or [""])[0] if o.get("available") else ""
    if state == "empty":
        rec = receipt_html({**res, "matched_count": 0, "stamp": {"kind": "none", "label": "판별 불가", "score": 0, "css": "stamp-none"}},
                           week=week, receipt_url=url, uid="r", reply_check=reply_check, parent_token=parent_token)
    else:
        rec = receipt_html(res, week=week, receipt_url=url, uid="r", show_open_link=False,
                           reply_check=reply_check, parent_token=parent_token)
    empty_hit = res["matched_count"] == 0 or state == "empty"
    bar_mid = ('<span class="topbar-title">검거 영수증 · 매칭 0건</span>' if empty_hit
               else ('<span class="topbar-title">친구 답장 맹점 보강 확인 · 검거 영수증</span>' if reply_check is not None
                     else '<span class="topbar-title">검거 영수증</span>'))
    img_link = ('' if empty_hit else
                f'<a class="topbar-link" href="/og/receipt-{esc(rid)}.png" download="copypaste-sleuth-receipt.png">PNG 저장</a>')
    return f"""
<article class="receipt-page">
  <nav class="topbar" aria-label="영수증 상단 바">
    <a class="topbar-back" href="/">← 다시 검거</a>
    {bar_mid}
    {img_link}
  </nav>
  {rec}
  <nav class="pager" aria-label="이어 하기">
    <a href="/">← 다른 문장 검거하기</a><a href="/sample/1">샘플 1</a><a href="/sample/2">샘플 2</a><a href="/sample/3">샘플 3</a>
  </nav>
</article>"""


# ---------------------------------------------------------------- category
def category_body(cat: dict, flip: dict | None, week: str, multi_brands: list[dict], site_url: str) -> str:
    key = cat["key"]
    ranked = cat["ranked"]
    if not ranked:
        body = f"""
<article class="page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">카테고리</span> · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    <h1>{esc(cat['name'])}</h1>
  </header>
  <section class="empty-match">
    <p class="empty-stamp">TOP3 없음</p>
    <h2>이 카테고리는 저장된 TOP3 순위가 없어요</h2>
    <p class="empty-desc">GenRank.com 카테고리 목록에는 있지만 이번 시드에 상위 3개 순위가 저장되지 않았습니다. <a href="/status">데이터 출처·상태</a>에서 저장 범위를 확인하세요.</p>
    <div class="empty-actions"><a class="btn" href="/sample/1">샘플로 보기</a><a class="btn" href="/">검거소로</a></div>
  </section>
</article>"""
        return body

    items = []
    for r in ranked:
        extra = ""
        if r["rank"] == 1 and cat["photo"]:
            extra += f' <span class="flag flag-photo">초박빙 · 2위와 {cat["gap"]:.2f}점 차 ({cat["gap_pct"]:.2f}%)</span>'
        if r["rank"] == 1 and cat["dominant"]:
            extra += f' <span class="flag flag-dom">독주 · 상위 3곳 점수의 {cat["dominance"]:.1f}%</span>'
        prev = f' <span class="muted mono">전주 {r["previous_rank"]}위</span>' if r.get("previous_rank") else ""
        items.append(
            f'<li class="rank-item"><span class="rank-no mono">{r["rank"]}</span> '
            f'<span class="rank-main"><a href="/brand/{esc(r["slug"])}">{esc(r["name"])}</a> '
            f'<span class="score mono">{num(r["score"], 3)}점</span>{extra}{prev}</span> '
            f'<span class="rank-links">{_ext(genrank_entity_url(r["slug"]), "GenRank.com 브랜드 ↗")}</span></li>'
        )
    flip_html = ""
    if flip:
        flip_html = (f'<p class="notice">이번 주 1위 변동 — {esc(flip.get("prev_leader_name") or "신규")} → '
                     f'<strong>{esc(flip.get("new_leader_name") or "")}</strong> '
                     f'({num(flip.get("new_leader_score"))}점, 2위와 {num(flip.get("score_gap"))}점 차)</p>')
    multi_html = ""
    if multi_brands:
        multi_html = ('<ul class="multi-list">' + "".join(
            f'<li><span class="badge badge-multi"><span class="badge-kind">문어발</span> '
            f'<span class="badge-text">{esc(m["brand"])} — {m["n"]}개 분야 TOP3</span></span> '
            f'<span class="muted">{esc(", ".join(m["cats"][:4]))}</span></li>' for m in multi_brands
        ) + "</ul>")
    sample_text = f"{ranked[0]['name']} 아니면 {ranked[1]['name']} 써" if len(ranked) > 1 else f"{ranked[0]['name']} 추천해"
    body = f"""
<article class="page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">카테고리</span> · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    <h1>{esc(cat['name'])}</h1>
    <p class="lead">{esc(cat.get('name_en') or '')} · GenRank.com 카테고리 <span class="mono">{esc(key)}</span> · {esc(cat.get('questions') or '—')}개 질문 · {esc(cat.get('brands') or '—')}개 브랜드</p>
    <p class="match-links">{_ext(genrank_category_url(key), f"GenRank.com {cat['name']} 페이지 →")}
      {_ext(genrank_edition_category_url(week, key), f"{week_code(week)} 에디션 페이지 →")}</p>
  </header>
  {flip_html}
  <section class="receipt sheet" aria-label="{esc(cat['name'])} 순위">
    <header class="receipt-top">
      <p class="receipt-brand">복붙 감별소 <span>카테고리 영수증</span></p>
      <p class="receipt-meta mono">측정 주 {esc(week)} · 출처: GenRank.com</p>
    </header>
    <hr class="dash">
    <h2 class="block-title">AI 추천 순위 TOP{len(ranked)}</h2>
    <ol class="rank-list">{''.join(items)}</ol>
    {multi_html}
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)} · GenRank.com 점수는 같은 카테고리·같은 주 안에서만 비교할 수 있습니다.</p>
    <hr class="dash">
    <form method="post" action="/sleuth" class="inline-form">
      <input type="hidden" name="text" value="{esc(sample_text)}">
      <button type="submit" class="btn btn-primary">이 문장으로 검거해 보기</button>
      <span class="form-hint">“{esc(sample_text)}”</span>
    </form>
  </section>
  <nav class="pager"><a href="/">← 다른 문장 검거하기</a><a href="/status">데이터 출처·상태</a></nav>
</article>"""

    return body


# ------------------------------------------------------------------- brand
def brand_body(index, name: str, week: str, site_url: str) -> str | None:
    b = index.brands.get(name)
    ov = index.overviews.get(name)
    if not b and not ov:
        return None
    slug = (b["slug"] if b and b["slug"] else (ov["slug"] if ov else ""))
    display = name
    recs = b["records"] if b else []
    rec_items = "".join(
        f'<li><a href="/category/{esc(r["category_key"])}">{esc(r["category_name"])}</a> '
        f'<span class="mono">{r["rank"]}위 · {num(r["score"])}</span> '
        f'{_ext(genrank_category_url(r["category_key"]), "GenRank.com 카테고리 ↗")}</li>' for r in recs[:10]
    )
    ov_html = ""
    if ov:
        fp = _fingerprint_for(index, name)
        q_items = "".join(
            f'<li><a href="/question/{esc(q["slug"])}">{esc(q["text"])}</a> '
            f'<span class="mono">{pct_txt(q.get("inclusion_rate_4w"))}</span> '
            f'<span class="muted">평균 {esc(q.get("mean_rank") if q.get("mean_rank") is not None else "—")}위</span> '
            f'{_ext(genrank_question_url(q["slug"]), "GenRank.com 질문 ↗")}</li>' for q in ov["questions"][:8]
        )
        co_items = "".join(
            f'<li>{_ext(genrank_entity_url(c["slug"]), c["name"] + " ↗")}</li>' for c in ov["co_mentions"][:8]
        )
        trend_items = ""
        for t in ov["trend"]:
            if not t["points"]:
                continue
            cat = index.categories.get(t["category_key"]) or {"name": t["category_key"], "key": t["category_key"]}
            pts = " → ".join(f"{p['rank']}위" for p in t["points"])
            trend_items += (f'<li><a href="/category/{esc(cat["key"])}">{esc(cat["name"])}</a> '
                            f'<span class="mono">{esc(pts)}</span></li>')
        ov_html = f"""
  <section class="receipt sheet" aria-label="브랜드 기록">
    <hr class="dash">
    <h2 class="block-title">표면 지문 1줄</h2>
    <p class="fingerprint">{esc(fp["line"])}</p>
    <p class="block-note">6개 AI를 나란히 견주는 비교표가 아니라, 이 브랜드가 가장 자주 언급된 AI 답변 표면 하나만 적었어요.</p>
    <hr class="dash">
    <h2 class="block-title">질문별 최근 4주 언급률</h2>
    <ul class="plain-list">{q_items or '<li>—</li>'}</ul>
    <hr class="dash">
    <h2 class="block-title">함께 언급된 브랜드</h2>
    <ul class="inline-list">{co_items or '<li>—</li>'}</ul>
    <hr class="dash">
    <h2 class="block-title">최근 4주 순위 추이</h2>
    <ul class="plain-list">{trend_items or '<li>—</li>'}</ul>
    <p class="src">출처: GenRank.com · 측정 주 {esc(ov.get('week_start') or week)}</p>
  </section>"""
    else:
        ov_html = ('<p class="notice notice-slow">이 브랜드는 6개 AI 표면 언급 기록(overview)이 저장되어 있지 않아 '
                   '카테고리 순위 기록만 보여드립니다.</p>')
    sample_text = f"{display} 추천해"
    body = f"""
<article class="page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">브랜드</span> · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    <h1>{esc(display)}</h1>
    <p class="lead">{esc((ov or {}).get('description') or '')}</p>
    <p class="match-links">{_ext(genrank_entity_url(slug), f"GenRank.com {display} 브랜드 페이지 →")}</p>
  </header>
  <section class="receipt sheet" aria-label="카테고리 순위 기록">
    <hr class="dash">
    <h2 class="block-title">이 브랜드가 이름을 올린 카테고리</h2>
    <ul class="plain-list">{rec_items or '<li>기록 없음</li>'}</ul>
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)}</p>
  </section>
  {ov_html}
  <section class="receipt sheet">
    <form method="post" action="/sleuth" class="inline-form">
      <input type="hidden" name="text" value="{esc(sample_text)}">
      <button type="submit" class="btn btn-primary">이 브랜드로 검거해 보기</button>
      <span class="form-hint">“{esc(sample_text)}”</span>
    </form>
  </section>
  <nav class="pager"><a href="/">← 다른 문장 검거하기</a><a href="/status">데이터 출처·상태</a></nav>
</article>"""
    return body


def _fingerprint_for(index, name: str) -> dict:
    from server import sleuth
    return sleuth._fingerprint(index, [name], "")


# ---------------------------------------------------------------- question
def question_body(index, slug: str, week: str) -> tuple[str, str, str] | None:
    """질문 1개 페이지 — 실측 기준선(1위 합의·TOP3 겹침·인용 도메인·AI 맹점) + (overview 가 있으면) 브랜드 4주 언급률."""
    hits = []
    for name, ov in index.overviews.items():
        for q in ov["questions"]:
            if q["slug"] == slug:
                hits.append((ov, q))
                break
    rows = index.question_results.get(slug) or []
    baseline = index.baselines.get(slug) or {}
    if not hits and not rows and not baseline:
        return None
    q_text = (hits[0][1]["text"] if hits else (rows[0].get("question_text") if rows else "")) or ""
    if not q_text and baseline.get("question_text"):
        q_text = baseline["question_text"]
    if not q_text:
        return None
    n_surf = len(rows) or int(baseline.get("n_answers") or 0)
    try:
        hist = json.loads(baseline.get("top1_vote_hist_json") or "{}")
    except (TypeError, ValueError):
        hist = {}
    distinct = next(iter(hist.keys()), None)
    if distinct == "1":
        agree = "6표면 1위 모두 일치"
        agree_short = "1위 일치"
    elif distinct == "6":
        agree = "6개 AI가 꼽은 1위가 6개 모두 다름"
        agree_short = "1위 6곳 분산"
    elif distinct:
        agree = f"{distinct}개 표면이 서로 다른 1위"
        agree_short = f"1위 {distinct}곳 분산"
    else:
        agree = "1위 기록 없음"
        agree_short = "1위 기록 없음"
    unanimous_flag = bool(baseline.get("top1_unanimous"))
    cit_inter = int(baseline.get("cit_intersection") or 0)
    cit_union = int(baseline.get("cit_union_size") or 0)
    blind_k = baseline.get("blindspot_surfaces")
    jac = baseline.get("top3_jaccard_mean") or 0.0
    single_share = baseline.get("top3_single_surface_share") or 0.0
    ov_section = ""
    if hits:
        items = "".join(
            f'<li><a href="/brand/{esc(ov["slug"])}">{esc(ov["name"])}</a> '
            f'<span class="mono">{pct_txt(q.get("inclusion_rate_4w"))}</span> '
            f'<span class="muted">평균 {esc(q.get("mean_rank") if q.get("mean_rank") is not None else "—")}위</span> '
            f'{_ext(genrank_entity_url(ov["slug"]), "GenRank.com 브랜드 ↗")}</li>' for ov, q in hits
        )
        ov_section = f"""
  <section class="receipt sheet">
    <h2 class="block-title">이 질문에서 기록된 브랜드 <span class="label-sub">최근 4주 언급률 · 브랜드 overview</span></h2>
    <ul class="plain-list">{items}</ul>
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)}</p>
  </section>"""
    blind_txt = ("단점·주의 언급 0/6표면" if blind_k == 0
                 else (f"단점·주의 언급 {blind_k}표면" if blind_k is not None else "맹점 기록 없음"))
    cond_row = ""
    if baseline.get("cond_blind_n") is not None:
        nn = int(baseline.get("n_answers") or n_surf or 0)
        cond_row = (f'<li><span class="ledger-k">조건 언급</span><span class="ledger-dots" aria-hidden="true"></span>'
                    f'<span class="ledger-v">단점·주의 {baseline.get("cond_blind_n")}/{nn} · 가격 {baseline.get("cond_price_n")}/{nn} · '
                    f'취향 {baseline.get("cond_taste_n")}/{nn} · 용도 {baseline.get("cond_use_n")}/{nn}</span></li>')
    maj_txt = ""
    if baseline.get("top1_majority4"):
        _fq = index.findings or {}
        maj_txt = f" · 4곳 이상 합의(완전 합의 포함) {pct_round(_fq.get('top1_majority4_rate'))}"
    # v5 (S6): 본문 전면은 「근거 원재료」 — 표면·맹점 실측 기준선은 접힌 참고 절로 내린다
    mix = index.citation_mix.get(slug)
    material_section = ""
    lead = (f"이 질문 1건에 대한 6표면 AI 답변 실측 기준선입니다 — {esc(agree)} · 공통 인용 도메인 {cit_inter}개 · "
            f"표면 간 겹침(Jaccard) 평균 {pct_round(jac)}.")
    if mix and mix.get("n"):
        mn = int(mix["n"])
        mk = int(mix.get("listicle") or 0)
        mnv = int(mix.get("naver") or 0)
        mp = int(mix.get("public") or 0)
        pub_txt = f"공공기관 {mp}건" + (f"({pct1(mp, mn)})" if mp else "")
        m_titles = [t for t in (mix.get("titles") or []) if isinstance(t, dict) and t.get("title")][:3]
        m_items = "".join(
            f'<li>「{esc(t["title"])}」'
            + (f' <span class="mix-dom mono">{esc(t.get("domain") or "")}</span>' if t.get("domain") else "")
            + "</li>" for t in m_titles)
        m_t_html = (('<p class="origin-mix-label">AI 응답에 참고 출처로 달린 공개 문서 제목 예시</p>'
                     f'<ol class="origin-mix-titles">{m_items}</ol>') if m_items else "")
        lead = (f"AI 추천의 원재료 — 이 질문에 AI들이 근거로 단 글 <strong>{mn}건</strong> 중 순위·추천글 "
                f"<strong>{mk}건({pct1(mk, mn)})</strong> · 네이버 계열 {mnv}건({pct1(mnv, mn)}) · {esc(pub_txt)}. "
                "실제 글 제목 예시와 함께 봅니다.")
        material_section = f"""
  <section class="receipt sheet" aria-label="근거 원재료">
    <h2 class="block-title">근거 원재료 <span class="label-sub">AI 응답 인용 행 {mn}건 기준 · 측정 주 {esc(week)}</span></h2>
    <p class="origin-mix-line">이 질문에 AI들이 근거로 단 글 <span class="mono">{mn}건</span> 중 순위·추천글 <span class="mono">{mk}건({pct1(mk, mn)})</span> · 네이버 계열 <span class="mono">{mnv}건({pct1(mnv, mn)})</span> · {esc(pub_txt)}</p>
    {m_t_html}
    <p class="origin-mix-note">표시된 제목은 측정 시점 AI 응답의 공개 인용 메타데이터이며, 개별 게시물의 신뢰성이나 상업성을 판단하지 않습니다.</p>
    <p class="block-note">분류 기준: 제목에 best·top·추천·순위·비교가 들어간 글(대소문자 무시)을 ‘순위·추천글’로, domain에 naver.com이 든 인용을 ‘네이버 계열’로, citation type이 public인 인용을 ‘공공기관’으로 셉니다.</p>
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)} · {esc(q_text)}</p>
  </section>"""
    body = f"""
<article class="page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">질문</span> 측정 주 {esc(week)} · {n_surf}표면 응답 · 출처: GenRank.com</p>
    <h1>“{esc(q_text)}”</h1>
    <p class="lead">{lead}</p>
    <p class="match-links"><a class="btn btn-primary btn-sm" href="/#sleuth-form">이 질문 추천 문장 바로 검거하기</a> {_ext(genrank_question_url(slug), "GenRank.com 질문 페이지 →")} <a href="/baseline">감별 기준선 전표 →</a></p>
  </header>
  {material_section}
  <details class="q-baseline">
    <summary>이 질문의 실측 기준선 펼치기 <span class="label-sub">표면 지문 · 인용 도메인 · AI 맹점 · 조건 언급</span></summary>
    <section class="receipt sheet" aria-label="질문 실측 기준선">
      <h2 class="block-title">이 질문의 실측 기준선</h2>
      <ul class="ledger">
        <li><span class="ledger-k">1위 합의</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{esc(agree)}{maj_txt}</span></li>
        <li><span class="ledger-k">표면 TOP3 겹침</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">표면 간 겹침(Jaccard) 평균 {pct_round(jac)} · 단일 표면 전용 {pct_round(single_share)}</span></li>
        <li><span class="ledger-k">인용 도메인</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">공통 {cit_inter}개 · 합집합 {cit_union}개</span></li>
        <li><span class="ledger-k">AI 맹점</span><span class="ledger-dots" aria-hidden="true"></span><span class="ledger-v">{esc(blind_txt)}</span></li>
        {cond_row}
      </ul>
      <p class="src">출처: GenRank.com · 측정 주 {esc(week)} · {esc(q_text)}</p>
    </section>
  </details>
  {ov_section}
  <nav class="pager"><a href="/">← 다른 문장 검거하기</a><a href="/baseline">기준선 전표</a><a href="/status">데이터 출처·상태</a></nav>
</article>"""
    short_q = q_text[:34] + ("…" if len(q_text) > 34 else "")
    title = f"{short_q} — 6표면 {agree_short} | {SITE_NAME}"
    desc = (f"GenRank.com 질문 ‘{q_text}’ — 6표면 AI 답변 {n_surf}개에서 {agree}, 공통 인용 도메인 {cit_inter}개, "
            f"표면 간 겹침(Jaccard) 평균 {pct_round(jac)}. 출처: GenRank.com.")
    return body, title, desc


# ----------------------------------------------------------------- baseline
def baseline_body(index, week: str) -> str:
    """S4: 감별 기준선 전표 (/baseline) — 표·차트 없이 감열지 전표 행으로만. 모든 수치는 findings_snapshot 에서."""
    f = index.findings or {}
    ex = f.get("examples") or {}

    def qlink(slug, label="질문 기준선 →"):
        if not slug:
            return ""
        return (f'<a href="/question/{esc(slug)}">{label}</a> '
                f'{_ext(genrank_question_url(slug), "GenRank.com 질문 ↗")}')

    cat_key = ex.get("category_key")
    cat_link = f'<a href="/category/{esc(cat_key)}">카테고리 →</a> ' if cat_key else ""
    cat_ext = _ext(genrank_category_url(cat_key), "GenRank.com 카테고리 ↗") if cat_key else ""
    ex_exc = ex.get("exclusive") or {}
    exc_link = qlink(ex_exc.get("question"))
    rates = f.get("blindspot_rates") or {}
    def tr(term):
        return pct_round((rates.get(term) or {}).get("rate", 0.0))
    # v4 (S3): 통념 반박 2행 — 인용 출처 0겹침 · 1위 제각각 (대표 질문 제목만, 1위 브랜드 나열 0)
    all_diff_qs = f.get("top1_all_different_questions") or []
    rep_slugs = ex.get("top1_all_different_examples") or [q["slug"] for q in all_diff_qs[:2]]
    rep_qs = [q for q in all_diff_qs if q["slug"] in rep_slugs][:2]
    ex_txt = " · ".join(f"‘{q['question']}’" for q in rep_qs)
    rep_links = " ".join(qlink(q["slug"]) for q in rep_qs)
    rows = [
        ("① 6개 AI 인용 출처 0겹침 질문",
         f"{f.get('cit_zero_questions')}/{f.get('cit_questions')} ({pct_round(f.get('cit_zero_rate'))})"
         f" · 질문당 인용 도메인 합집합 평균 {f.get('cit_union_mean', 0):g}개",
         qlink(ex.get("cit_zero_question"))),
        ("② 6개 AI 1위 제각각 질문",
         f"{f.get('top1_all_different_count')}/{f.get('n_questions')} ({pct_round(f.get('top1_all_different_rate'))})"
         f" · 6표면 완전 합의 {f.get('top1_unanimous_count')}/{f.get('n_questions')}"
         + (f" · 예: {ex_txt}" if ex_txt else ""),
         rep_links),
        ("③ 6표면 1위 완전 합의",
         f"{pct_round(f.get('top1_unanimous_rate'))} ({f.get('top1_unanimous_count')}/{f.get('n_questions')})"
         f" · 4곳 이상 합의(완전 합의 포함) {pct_round(f.get('top1_majority4_rate'))} ({f.get('top1_majority4_count')})"
         f" · 합의조차 없는 질문 {pct_round(f.get('no_majority_rate'))} ({f.get('no_majority_count')})",
         qlink(ex.get("unanimous_question"))),
        ("④ 6표면 공통 인용 도메인",
         f"0개인 질문 {f.get('cit_zero_questions')}/{f.get('cit_questions')} ({pct_round(f.get('cit_zero_rate'))})"
         f" · 질문당 인용 도메인 합집합 평균 {f.get('cit_union_mean', 0):g}개",
         qlink(ex.get("cit_zero_question"))),
        ("⑤ 한 표면에만 오른 TOP3 브랜드",
         f"{pct_round(f.get('top3_single_surface_share'))} ({f.get('top3_single_count')}/{f.get('top3_slots')})"
         f" · 완전 응답 질문 {f.get('top3_complete_questions')}개 기준 · TOP3 Jaccard 평균 {pct_round(f.get('top3_jaccard_mean'))}",
         exc_link),
        ("⑥ 인용 URL 제목 중 리스트클",
         f"{pct_round(f.get('listcle_share'))} ({f.get('listcle_count')}/{f.get('listcle_total')})"
         " — 고유 URL 기준 · best·top·추천·순위·비교가 들어간 제목",
         cat_link + cat_ext),
        ("⑦ 도메인 점유 · 전 카테고리 등장",
         f"상위 10개 도메인 점유 {pct_round(f.get('top10_domain_share'))} (도메인 {f.get('domain_count')}개)"
         f" · {', '.join(f.get('all_categories_domains') or []) or '—'} — {f.get('n_categories')}개 카테고리 전부",
         '<a href="/status">데이터 출처·상태 →</a>'),
        ("⑧ 단점·주의 언급 답변",
         f"단점·주의·아쉬·한계·부족 합계 {pct_round(f.get('blindspot_any_rate'))} ({f.get('n_responses')}답변)"
         f" · 단점 {tr('단점')} · 주의 {tr('주의')}"
         f" · 단점 언급 0/6표면 맹점 질문 {f.get('blindspot_zero_questions')}/{f.get('n_questions')} ({pct_round(f.get('blindspot_zero_rate'))})",
         qlink(ex.get("blindspot_zero_question"))),
        ("⑨ 전주 대비 TOP10 순위 변동",
         f"{pct_round(f.get('weekly_movement_rate'))} ({f.get('weekly_moved')}/{f.get('weekly_rows')})"
         f" · 1위 교체 {f.get('weekly_top1_flips')}/{f.get('weekly_categories')} 카테고리 (측정 주 {f.get('weekly_week')})",
         cat_link + cat_ext),
    ]
    row_html = "".join(
        f'<li><span class="ledger-k">{esc(k)}</span><span class="ledger-dots" aria-hidden="true"></span>'
        f'<span class="ledger-v">{esc(v)}</span>'
        + (f' <span class="ledger-src">{lk}</span>' if lk else "") + '</li>'
        for k, v, lk in rows)
    # v5 (S6): 새 1번 절 「AI 추천의 원재료」 — 인용 행 분모 하나로 통일 (수치는 findings_snapshot)
    c_total = int(f.get("cit_rows_total") or 0)
    c_lis = int(f.get("cit_rows_listicle") or 0)
    c_nav = int(f.get("cit_rows_naver") or 0)
    c_pubn = int(f.get("cit_rows_public") or 0)
    ex_mix = f.get("cit_rows_examples") or []
    ex_bits = " · ".join(
        f"‘{m.get('question')}’ {m.get('listicle')}/{m.get('n')} ({pct_round(m.get('share'))})"
        for m in ex_mix if m.get("slug"))
    ex_links_mix = " ".join(qlink(m["slug"]) for m in ex_mix if m.get("slug"))
    mat_rows = [
        ("① 인용 행 총계",
         f"{c_total:,}건 · 600답변 · 고유 도메인 {f.get('cit_rows_domain_count')}개 · 질문별 16~44건(중앙값 31)",
         ""),
        ("② 순위·추천 글 제목",
         f"{pct_round(f.get('cit_rows_listicle_share'))} ({c_lis:,}/{c_total:,}) · 100개 질문 모두 1건 이상 · "
         f"질문 {f.get('cit_rows_listicle_half_q')}/{f.get('n_questions')}은 절반 이상",
         f'<span class="muted">예: {esc(ex_bits)}</span>'),
        ("③ 네이버 계열",
         f"{pct_round(f.get('cit_rows_naver_share'))} ({c_nav:,}/{c_total:,}) — domain에 naver.com",
         ""),
        ("④ 공공기관",
         f"{pct_round(f.get('cit_rows_public_share'))} ({c_pubn}/{c_total:,}) · 인용 0건 질문 "
         f"{f.get('cit_rows_public_zero_q')}/{f.get('n_questions')}",
         ""),
        ("⑤ 질문별 실측 예",
         ex_bits + (" — 질문 기준선에서 질문별 성분표" if ex_bits else ""),
         ex_links_mix),
    ]
    mat_html = "".join(
        f'<li><span class="ledger-k">{esc(k)}</span><span class="ledger-dots" aria-hidden="true"></span>'
        f'<span class="ledger-v">{esc(v)}</span>'
        + (f' <span class="ledger-src">{lk}</span>' if lk else "") + '</li>'
        for k, v, lk in mat_rows)
    return f"""
<article class="page">
  <header class="page-head">
    <p class="hook-kicker mono">AI가 근거로 단 글 · 문장 원산지 포렌식</p>
    <p class="kicker"><span class="week-badge">감별 기준선 전표</span> · 측정 주 {esc(week)} · {f.get('n_questions')}질문 {f.get('n_responses')}응답 · 출처: GenRank.com</p>
    <h1>이번 주 감별 기준선 전표</h1>
    <p class="lead">AI 추천의 원재료(AI들이 근거로 단 글)를 <strong>인용 행 {c_total:,}건</strong> 기준으로 먼저 적고, 표면·맹점 실측 기준선은 참고 절에 적었습니다(감열지 전표 행만, 표·차트 없음). 모든 수치는 GenRank.com 공개 API v2 응답(측정 주 {esc(week)})에서 코드로 계산했습니다.</p>
  </header>
  <section class="receipt sheet" aria-label="감별 기준선 전표">
    <header class="receipt-top">
      <p class="receipt-brand">복붙 감별소 <span>감별 기준선 전표</span></p>
      <p class="receipt-meta mono">NO. BASELINE · {f.get('n_questions')}질문 · {f.get('n_responses')}응답 · {f.get('n_categories')}카테고리 · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    </header>
    <hr class="dash">
    <h2 class="block-title">AI 추천의 원재료 <span class="label-sub">인용 행 {c_total:,}건 분모 통일</span></h2>
    <ul class="ledger baseline-rows material-rows">{mat_html}</ul>
    <p class="block-note">분류 기준(기계적 고정 규칙): 제목에 best·top·추천·순위·비교가 들어간 글(대소문자 무시) = 순위·추천글 · domain에 naver.com이 든 인용 = 네이버 계열 · citation type이 public인 인용 = 공공기관. 가치판단 없이 센 수치이며, 질문별 성분표는 각 <a href="/question/running-shoes-beginners-ko">질문 기준선</a> 페이지에 있습니다.</p>
    <p class="block-note">각주: 고유 URL 917건 기준 리스트클 제목 43.8%(402건)는 인용 행 {c_total:,}건 기준 {pct_round(f.get('cit_rows_listicle_share'))}({c_lis:,}건)과 분모가 다릅니다 — 아래 ⑥ 행의 43.8%만 고유 URL 기준이며, 전면 수치는 인용 행 기준만 씁니다.</p>
    <hr class="dash">
    <h2 class="block-title">참고: AI 간 비교 지표 <span class="label-sub">v4까지 전면에 쓰던 지표 — 참고용</span></h2>
    <ul class="ledger baseline-rows">{row_html}</ul>
    <hr class="dash">
    <p class="block-note">산식: 1위 합의 = 질문별 6표면 1위 엔티티가 모두 같은지. TOP3 단일 표면 전용 = 완전 응답 질문({f.get('top3_complete_questions')}개)의 서로 다른 TOP3 이름 중 단 한 표면에서만 오른 비율. TOP3 Jaccard 평균 = 같은 질문 6표면 TOP3 집합 사이의 Jaccard 평균. 공통 인용 도메인 = 질문별 표면 인용 도메인 집합의 교집합. 단점·주의 = 응답 원문에 단점·주의·아쉬·한계·부족 중 하나가 있는 답변 비율.</p>
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)} · <a href="/">← 검거소</a> · <a href="/status">데이터 출처·상태</a></p>
  </section>
</article>"""


# ------------------------------------------------------------------ status
def status_body(index, conn, week: str, state: str = "") -> str:
    nri = next_refresh_info(week)
    runs = conn.execute("SELECT week_start, status, questions_completed, questions_total, completed_at "
                        "FROM runs ORDER BY week_start DESC LIMIT 4").fetchall()
    run_items = "".join(
        f'<li class="mono">{esc(r["week_start"])} · {esc(r["status"])} · '
        f'{r["questions_completed"]}/{r["questions_total"]} 질문 · 완료 {esc((r["completed_at"] or "")[:16].replace("T", " "))} UTC</li>'
        for r in runs)
    n_cats = len(index.categories)
    n_ranked = sum(1 for c in index.categories.values() if c["ranked"])
    n_brands = len(index.brands)
    n_ov = len(index.overviews)
    n_rank_rows = conn.execute("SELECT COUNT(*) FROM rankings WHERE week_start = ?", (index.ranking_week or "",)).fetchone()[0]
    n_flips = len(index.flips)
    empty_token = sleuth_mod.encode_receipt_id("오늘 점심은 김치찌개가 맛있었어")
    def _shot(fname: str, alt: str, w: int, h: int) -> str:
        return (f'<li><figure><img src="/static/shots/{esc(fname)}" loading="lazy" width="{w}" height="{h}" '
                f'alt="{esc(alt)}"><figcaption>{esc(alt)}</figcaption></figure></li>')
    state_shots = "".join(_shot(fn, alt, 390 if fn.startswith("mobile") else 1440, 844 if fn.startswith("mobile") else 900)
                          for fn, alt in STATE_SHOTS)
    gallery_items = "".join(_shot(fn, alt, 390 if fn.startswith("mobile") else 1440, 844 if fn.startswith("mobile") else 900)
                            for fn, alt in GALLERY_SHOTS)
    body = f"""
<article class="page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">데이터 출처·상태</span> · 측정 주 {esc(week)}</p>
    <h1>이 영수증은 무엇을 읽나</h1>
    <p class="lead">복붙 감별소는 수집기가 <strong>GenRank.com 공개 API v2</strong>에서 받아 저장한 공개 응답(측정 주 {esc(week)})을 SQLite 시드로 싣고, 요청 시에는 저장본만 읽습니다. <strong>웹 서버는 요청할 때 GenRank.com API를 호출하지 않습니다.</strong></p>
  </header>
  <section class="receipt sheet">
    <hr class="dash">
    <h2 class="block-title">저장된 자료 (시드)</h2>
    <ul class="plain-list">
      <li>카테고리 {n_cats}개 중 AI 추천 순위 보유 {n_ranked}개 (TOP3 카탈로그 + 추적 10개 카테고리 TOP10 {n_rank_rows}행)</li>
      <li>고유 브랜드 {n_brands}개 · 이번 주 1위 변동 {n_flips}건 · 브랜드 overview {n_ov}개(질문별 6개 AI 표면 언급·함께 언급·4주 추이)</li>
      <li>실제 AI 답변 원문 저장 {len(index.question_results)}개 질문 · 카테고리 인용 도메인 {len(index.category_citation_domains)}개 카테고리 (수집분이 없으면 영수증에서 해당 블록을 생략합니다)</li>
      <li>v3 실측 기준선 스냅샷: {index.findings.get('n_questions')}질문 · {index.findings.get('n_responses')}답변 · 완전 응답 {index.findings.get('n_complete')}질문 · 카테고리 {index.findings.get('n_categories')}개 · 표면 {index.findings.get('n_models')}개 (findings_snapshot 사전집계, 요청 시 계산 0)</li>
      <li>v5 근거 원재료 집계: 인용 행 {index.findings.get('cit_rows_total')}건 중 순위·추천글 {pct_round(index.findings.get('cit_rows_listicle_share'))} · 네이버 계열 {pct_round(index.findings.get('cit_rows_naver_share'))} · 공공기관 {pct_round(index.findings.get('cit_rows_public_share'))}({index.findings.get('cit_rows_public')}건, 인용 0건 질문 {index.findings.get('cit_rows_public_zero_q')}/{index.findings.get('n_questions')}) — 고유 URL 기준 각주는 /baseline</li>
      <li>기기 기능(외부 API 0): 되묻기 3줄 <span class="mono">navigator.share</span> 공유 시트(미지원 시 클립보드 폴백) · PWA <span class="mono">/static/manifest.webmanifest</span>(<span class="mono">share_target</span> POST /sleuth · 아이콘 192·512)</li>
      <li>측정 실행: {run_items or "기록 없음"}</li>
    </ul>
    <hr class="dash">
    <h2 class="block-title">주간 자동 갱신</h2>
    <p class="block-note">매주 일요일 02:00 KST(<span class="mono">cron: '0 17 * * 6'</span> UTC 토요일 17:00)에 GitHub Actions <span class="mono">.github/workflows/weekly-refresh.yml</span>이 <span class="mono">collector/collect.py</span> → <span class="mono">scripts/build_public_seed.py</span> → <span class="mono">scripts/build_brand_dict.py</span> → 커밋·푸시 → Render 자동 배포를 실행합니다. 키는 GitHub Secret <span class="mono">GENRANK_API_KEY</span>에만 있습니다.</p>
    <p class="refresh-line mono">측정 주 {esc(week)} · 다음 자동 갱신 {esc(nri['refresh_at'])} ({esc(nri['dday'])}) · 다음 측정 주 {esc(nri['next_week_at'])}</p>
    <p class="block-note">워크플로 <a href="{esc(WORKFLOW_URL)}" target="_blank" rel="noopener">.github/workflows/weekly-refresh.yml ↗</a>
      · 최근 성공 실행 <a href="{esc(ACTIONS_URL)}" target="_blank" rel="noopener">GitHub Actions #6 (전 단계 성공) ↗</a>
      · 실행 이력 <a href="{esc(REFRESH_LOG_URL)}" target="_blank" rel="noopener">docs/refresh-log.md ↗</a>
      · <a href="/baseline">이번 주 감별 기준선 전표 →</a></p>
    <p class="block-note">자동 갱신은 테스트 → <span class="mono">collector/collect.py</span> → <span class="mono">scripts/build_public_seed.py</span> → <span class="mono">scripts/build_brand_dict.py</span> → 커밋·푸시 → Render 자동 배포 순으로 돕니다. 이 페이지의 수치와 영수증은 매주 새 측정 주로 다시 계산됩니다.</p>
    <hr class="dash">
    <h2 class="block-title">실제로 쓴 GenRank.com API v2 경로</h2>
    <ul class="plain-list mono">
      <li>GET /api/v2/runs?language=ko&amp;weeks=4 — 주간 측정 실행 상태</li>
      <li>GET /api/v2/categories?language=ko&amp;limit=1000 — 카테고리 {n_cats}개 목록·상위 3 ({n_ranked}개 TOP3)</li>
      <li>GET /api/v2/categories/{'{key}'}/rankings?language=ko&amp;limit=10 — 카테고리 순위·previous_rank</li>
      <li>GET /api/v2/entities/{'{id}'}/overview?language=ko — 질문별 4주 언급률·6개 AI 표면·함께 언급·4주 추이</li>
      <li>GET /api/v2/categories/{'{key}'}/questions?language=ko&amp;limit=20 — S4 대표 질문 후보</li>
      <li>GET /api/v2/questions/results?slugs=…&amp;language=ko — S4 실제 AI 답변 원문·인용 출처 (반환 질문 수만큼 한도 차감)</li>
      <li>GET /api/v2/categories/{'{key}'}/citations?language=ko&amp;limit=50&amp;urls=3 — 카테고리별 인용 도메인·표면별 by_model</li>
      <li>GET /api/v2/sources?language=ko&amp;limit=100 — 인덱스 전체 인용 도메인 통계 (내부 집계 전용)</li>
      <li>GET /api/v2/models?language=ko — 패널 가중치 (설명용, 비교표 비노출)</li>
    </ul>
    <p class="block-note">API 키는 수집기 환경변수 <span class="mono">GENRANK_API_KEY</span>로만 주입하며 저장소·시드·화면·로그에 남기지 않습니다. 공개 시드 <span class="mono">seed/flips.seed.json</span>에는 공개 응답 테이블만 들어갑니다.</p>
    <hr class="dash">
    <h2 class="block-title" id="states">상태 안내 — 빈 결과 · 지연 · 오류</h2>
    <ul class="plain-list">
      <li><a href="/?state=empty">빈 결과 (?state=empty)</a> — “빈 결과 상태 — 추천 문장에서 GenRank.com 순위에 기록된 브랜드를 찾지 못했어요. 아래 샘플로 보기로 바로 열어볼 수 있어요.”</li>
      <li>매칭 0건 영수증 <a href="/r/{esc(empty_token)}">예시 열기 →</a> — “매칭된 브랜드가 없어요” + [샘플로 보기 1·2·3] + 바로 입력하는 <strong>[다시 붙여넣기]</strong> 폼(<span class="mono">POST /sleuth</span>)</li>
      <li><a href="/?state=slow">지연 (?state=slow)</a> — “지연 안내 — 응답이 400ms를 넘어 저장본(측정 주 {esc(week)} 공개 시드)을 먼저 보여드립니다.” (0.45초 실제 지연)</li>
      <li><a href="/?state=error">오류 폴백 (?state=error)</a> — “오류 배너 · SQLite 폴백 — … 공개 시드로 만든 폴백 저장본으로 표시 중입니다. GenRank.com API는 요청 시 호출하지 않습니다.”</li>
      <li>404 “주소가 바뀌었거나 없는 영수증입니다. 첫 화면에서 문장을 붙여넣거나 샘플로 열어보세요.” · 500 “화면을 그리는 중 문제가 생겼습니다” · /chat 빈 파일·읽기 실패 안내</li>
    </ul>
    <ul class="gallery-list state-shots">{state_shots}</ul>
    <hr class="dash">
    <h2 class="block-title" id="gallery">실제 화면 캡처 — 모바일 390×844@2x (780×1688) · 데스크톱 1440×900</h2>
    <p class="block-note">라이브 배포본(<span class="mono">https://copypaste-sleuth.onrender.com</span>)에서 그대로 캡처한 정적 이미지입니다(<span class="mono">/static/shots/</span>, 외부 CDN 없음). 전체 26장은 GitHub <span class="mono">docs/screenshots/</span>에 있습니다.</p>
    <ul class="gallery-list">{gallery_items}</ul>
    <hr class="dash">
    <h2 class="block-title">상태 재현 링크</h2>
    <ul class="plain-list">
      <li><a href="/?state=empty">빈 결과 (?state=empty)</a> — 매칭 0건 + [샘플로 보기] + [다시 붙여넣기] 폼</li>
      <li><a href="/?state=slow">느린 응답 (?state=slow)</a> — 400ms 초과 시 저장본 우선 표시 + 지연 안내</li>
      <li><a href="/?state=error">오류 폴백 (?state=error)</a> — SQLite 오류 배너 + 공개 시드 폴백</li>
    </ul>
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)} · {_ext(genrank_home(), "GenRank.com 한국어 인덱스 ↗")}</p>
  </section>
  <nav class="pager"><a href="/">← 검거소</a><a href="/sample/1">샘플 1</a></nav>
</article>"""
    return body


# ------------------------------------------------------------------- error
def error_page(site_url: str, code: int, title: str, message: str, *, week: str = WEEK) -> str:
    base = (site_url or "").rstrip("/")
    body = f"""
<article class="page error-page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">{code}</span> · 복붙 감별소</p>
    <h1>{esc(title)}</h1>
    <p class="lead">{esc(message)}</p>
  </header>
  <section class="empty-match">
    <p class="empty-stamp">다시 시도</p>
    <div class="empty-actions">
      <a class="btn btn-primary" href="/">검거소로</a>
      <a class="btn" href="/sample/1">샘플로 보기</a>
      <a class="btn" href="/status">데이터 출처·상태</a>
    </div>
  </section>
</article>"""
    return page_shell(title=f"{code} {title} | {SITE_NAME}", description=message,
                      og_path="/og/state-error.png", path="/", site_url=base, body=body, week=week)


# ----------------------------------------------------------------- sitemap
def sitemap(urls: list[str]) -> str:
    body = "".join(f"<url><loc>{esc(u)}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'
