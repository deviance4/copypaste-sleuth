"""복붙 감별소 — SSR HTML 렌더링 (표준 라이브러리만, 클라이언트 데이터 요청 없음).

감열지 영수증 톤: 종이(#FBF8F1) · 검정 잉크 · 빨간 도장 · 형광펜 <mark> · 점선 구분선.
표·대시보드·막대그래프·6개 AI 비교표 없이, 원문(형광펜) + 도장 + 영수증 한 장으로만 보여줍니다.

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
    nav = [("/", "검거소", "home"), ("/chat", "단톡방 검거", "chat"), ("/sample/1", "샘플 영수증", "sample"),
           ("/status", "데이터 출처", "status")]
    nav_html = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if key == active else ""}>{label}</a>'
        for href, label, key in nav
    )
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
    <p class="colophon-links"><a href="/status">데이터 출처·상태</a> · <a href="/chat">카톡 단톡방 .txt 검거</a> · <a href="/sample/1">샘플 1</a> · <a href="/sample/2">샘플 2</a> · <a href="/sample/3">샘플 3</a> · <a href="/?state=empty">빈 결과 상태</a> · <a href="/?state=error">오류 폴백 상태</a></p>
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
  <p class="empty-desc">붙여넣은 문장에서 GenRank.com AI 추천 순위(카테고리 561개 TOP3 · 추적 10곳 TOP10)에 기록된 <strong>브랜드 이름이나 모델명</strong>을 찾지 못했어요. 브랜드 이름이 들어간 추천 문장으로 다시 시도해 보세요.</p>
  <div class="empty-actions">
    <span class="empty-actions-label">샘플로 보기</span>
    <a class="btn" href="/sample/1">1. 지인 카톡</a>
    <a class="btn" href="/sample/2">2. 협찬 의심 블로그</a>
    <a class="btn" href="/sample/3">3. 대행사 사내 툴 제안서</a>
  </div>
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
    """S4: 실제 AI 답변 원문 1문장 발췌 + 인용 도메인 + 질문 원문 링크 — 표면 1개만, 없으면 블록 생략."""
    ex = res.get("ai_excerpt")
    if not ex:
        return ""
    doms = ex.get("domains") or []
    dom_html = (f'<p class="ai-domains">이 답변이 인용한 출처: '
                + " · ".join(f'<span class="mono">{esc(d)}</span>' for d in doms) + "</p>") if doms else ""
    q_url = genrank_question_url(ex["slug"])
    return f"""
  <hr class="dash">
  <section class="block ai-excerpt" aria-label="실제 AI 답변 원문 · 인용 출처">
    <h3 class="block-title">실제 AI 답변 원문 · 인용 출처 <span class="label-sub">측정 주 {esc(ex.get('week') or week)}</span></h3>
    <p class="ai-src-line">가장 닮은 실제 답변: <strong>{esc(ex["model_name"])}</strong> — 「{esc(ex["question_text"])}」</p>
    <blockquote class="ai-quote">“{esc(ex["excerpt"])}”</blockquote>
    {dom_html}
    <p class="match-links"><a href="{esc(q_url)}" target="_blank" rel="noopener">GenRank 질문 원문 →</a> <span class="src">출처: GenRank.com · 측정 주 {esc(ex.get('week') or week)}</span></p>
  </section>"""


def _actions_html(res: dict, *, week: str, receipt_url: str, receipt_id: str, uid: str,
                  show_open: bool = True) -> str:
    qs = res["follow_ups"]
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
    payload = sleuth_mod.vault_payload({**res, "id": receipt_id})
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
      <li>복붙했다/안 했다를 단정하지 않는 <strong>겹침 신호</strong>예요. 도장 칸: 85 이상 의심 · 50 이상 일부 겹침 · 그 아래 자연 추천.</li>
      <li>순열 복붙 지수는 붙여넣은 문장의 브랜드가 GenRank.com AI 추천 순위와 <strong>같은 순서로</strong> 얼마나 겹치는지 계산한 추정 지표예요(공식 GenRank 점수 아님).</li>
      <li>표면 지문은 6개 AI를 나란히 비교하는 표가 아니라, 이 브랜드가 가장 자주 언급된 AI 답변 표면 <strong>하나만</strong> 적은 거예요.</li>
      <li>경보 배지는 독주(상위 3곳 점수의 1위 점유율 ≥55%) · 초박빙(1·2위 차 &lt;1%) · 문어발(2개 이상 분야 TOP3) · 질문 하나 독식(최상위 질문 4주 언급률 ≥90%) 중 실제 수치가 있을 때만 붙습니다.</li>
      <li>GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것으로 제품 품질·판매 순위가 아닙니다. 출처: GenRank.com · 측정 주 {esc(week)}.</li>
    </ul>
  </details>"""


def receipt_html(res: dict, *, week: str, receipt_url: str, uid: str, is_sample: bool = False,
                 sample: dict | None = None, show_open_link: bool = True) -> str:
    """검거 영수증 한 장. res 는 sleuth.analyze() 결과."""
    rid = res.get("id") or ""
    short = rid[:8] if rid else "sample"
    stamp = res["stamp"]
    if res["matched_count"] == 0:
        return f"""
<article class="receipt receipt-empty" id="{esc(uid)}" aria-label="검거 영수증 — 매칭 0건">
  <header class="receipt-top">
    <p class="receipt-brand">복붙 감별소 <span>검거 영수증</span></p>
    <p class="receipt-meta mono">NO. {esc(short)} · 측정 주 {esc(week)} · 출처: GenRank.com</p>
  </header>
  <hr class="dash">
  <section class="receipt-quote">
    <p class="receipt-label">붙여넣은 문장</p>
    <p class="quote-text">{esc_nl(res["text"])}</p>
  </section>
  {empty_match_block(uid + "-empty")}
</article>"""

    fp = res["fingerprint"]
    fp_q = ""
    if fp.get("question_line"):
        fp_q = f'<p class="fingerprint-q">{esc(fp["question_line"])}'
        if fp.get("question_slug"):
            fp_q += (f' <a href="/question/{esc(fp["question_slug"])}">질문 기록 →</a> '
                     f'{_ext(genrank_question_url(fp["question_slug"]), "GenRank.com 질문 ↗")}')
        fp_q += "</p>"
    sample_note = ""
    if is_sample and sample:
        sample_note = (f'<p class="sample-note">샘플 {sample["n"]} · {esc(sample["label"])} — '
                       f'<a href="/sample/{sample["n"]}">이 샘플만 따로 열기 →</a></p>')
    best_cat = res["categories"][0] if res["categories"] else None
    echo_summary = f'<span class="mono">순열 복붙 지수 {res["echo"]}/100</span>'
    if best_cat:
        echo_summary += (f' · {esc(best_cat["name"])} TOP{len(best_cat["ranked"])} '
                         f'<span class="nowrap">같은 순서 <strong class="mono">{best_cat["lis"]}/{best_cat["n"]}</strong> 일치</span>')
    return f"""
<article class="receipt" id="{esc(uid)}" aria-label="검거 영수증 — {esc(stamp['label'])} {stamp['score']}%">
  <div class="receipt-tear" aria-hidden="true"></div>
  <header class="receipt-top">
    <p class="receipt-brand">복붙 감별소 <span>검거 영수증</span></p>
    <p class="receipt-meta mono">NO. {esc(short)} · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    {sample_note}
  </header>
  <hr class="dash">
  <section class="receipt-quote" aria-label="붙여넣은 문장">
    <p class="receipt-label">붙여넣은 문장 <span class="label-sub">형광펜 = GenRank.com 순위에 기록된 브랜드</span></p>
    <p class="quote-text">{highlight(res["text"], res["matches"])}</p>
    <p class="quote-count mono">적출 브랜드 {res["matched_count"]}곳 · 형광펜 {len(res["matches"])}곳</p>
  </section>
  <div class="stamp-row">
    <div class="stamp {esc(stamp['css'])}" role="img" aria-label="판정 도장: {esc(stamp['label'])} {stamp['score']}%">
      <span class="stamp-label">{esc(stamp['label'])}</span>
      <span class="stamp-score">{stamp['score']}<small>%</small></span>
    </div>
    <p class="stamp-summary">{echo_summary}</p>
  </div>
  <hr class="dash">
  <section class="block" aria-label="순위 대조 근거">
    <h3 class="block-title">순위 대조 근거</h3>
    {_evidence_lines(res, week)}
  </section>
  <hr class="dash">
  <section class="block" aria-label="표면 지문 1줄">
    <h3 class="block-title">표면 지문 1줄</h3>
    <p class="fingerprint">{esc(fp["line"])}</p>
    {fp_q}
  </section>
  <hr class="dash">
  <section class="block" aria-label="경보 배지">
    <h3 class="block-title">경보 배지</h3>
    {_badges_html(res, week)}
  </section>
  <hr class="dash">
  <section class="block" aria-label="적출 브랜드">
    <h3 class="block-title">적출 브랜드 {res["matched_count"]}곳</h3>
    {_brand_lines(res, week)}
  </section>
  {_ai_excerpt_html(res, week)}
  <hr class="dash">
  {_actions_html(res, week=week, receipt_url=receipt_url, receipt_id=rid, uid=uid, show_open=show_open_link)}
  {_fineprint_html(week)}
  <footer class="receipt-foot">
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
    vault_html = f"""
<section class="vault" id="vault" hidden aria-label="내 검거함" data-week="{esc(week)}" data-next-week="{esc(nri['next_week'])}" data-next-week-ko="{esc(nri['next_week_ko'])}">
  <div class="vault-head">
    <h2 class="vault-title">내 검거함</h2>
    <p class="vault-meta mono" id="vault-meta">저장 <span id="vault-count">0</span>건 · 다음 측정 주 {esc(nri['next_week_at'])} · {esc(nri['dday'])}</p>
  </div>
  <p class="vault-empty" id="vault-empty">아직 없음 — 영수증에서 [검거함에 보관]을 누르면 여기에 쌓입니다. (이 기기의 브라우저에만 저장 · 서버 전송 0)</p>
  <ul class="vault-list" id="vault-list"></ul>
  <noscript><p class="vault-empty">내 검거함은 브라우저 저장소(localStorage)를 쓰므로 JavaScript가 필요합니다.</p></noscript>
</section>"""
    return f"""
<section class="hook">
  <p class="hook-kicker mono">AI 추천 복붙 감별 · 문장 포렌식 영수증</p>
  <h1 class="hook-title">친구가 카톡으로 보낸 그 추천, <span class="mark">AI 복붙임?</span></h1>
  <p class="hook-sub">추천 문장이나 카톡 대화를 넣으면 GenRank.com AI 추천 순위와 대조해 감열지 <strong>검거 영수증</strong>을 찍어드립니다.</p>
</section>

{mode_tabs}

<form class="sleuth-form" method="post" action="/sleuth" id="sleuth-form" aria-label="추천 문장 검거">
  <label class="sr-only" for="text">추천 문장</label>
  <textarea id="text" name="text" rows="2" maxlength="600" required
    placeholder="예) 요즘 공유기는 ipTIME BE3600plus가 좋대. 커피는 스타벅스가 낫고."></textarea>
  <div class="form-row">
    <button type="submit" class="btn btn-primary btn-big" id="sleuth-submit">검거하기</button>
    <span class="form-hint mono" id="char-count">0/600 · 서버 저장 안 함</span>
  </div>
  <p class="slow-note" id="slow-note" hidden>응답이 400ms를 넘어 저장본(측정 주 {esc(week)} 공개 시드)을 먼저 보여드립니다…</p>
</form>

<nav class="sample-tabs" aria-label="1초 샘플 체험">
  <span class="sample-tabs-label">1초 샘플 체험</span>
  {tabs}
  <a class="sample-tab sample-chat" href="/chat#sample">샘플 단톡방 .txt 1초 체험</a>
</nav>

{empty}

{vault_html}

<div class="samples" id="samples">
  {''.join(receipts)}
</div>

<section class="how" id="how" aria-labelledby="how-h">
  <h2 id="how-h">검거 영수증은 이렇게 나옵니다</h2>
  <ol class="how-list">
    <li><strong>브랜드 적출 &amp; 형광펜</strong> — 붙여넣은 문장에서 GenRank.com AI 추천 순위(카테고리 561개 TOP3 + 추적 10개 카테고리 TOP10)에 기록된 브랜드 이름을 찾습니다. 아이피타임↔ipTIME, 페가수스 41↔나이키 페가수스 41, 피그마↔Figma 같은 한/영 표기는 별칭으로 이어 줍니다.</li>
    <li><strong>순열 복붙 지수 (0~100)</strong> — 같은 카테고리 브랜드가 GenRank.com 순위와 <strong>같은 순서로</strong> 몇 곳이나 나왔는지로 계산합니다. 1위 30 · 2위 24 · 3위 20점, 같은 순서 +24, 3곳 이상 나열 +8, 1·2위 초박빙(점수 차 &lt;1%) +10, 함께 언급 상위 쌍 +6. <strong>이 서비스의 추정 지표이며 공식 GenRank.com 점수가 아닙니다.</strong></li>
    <li><strong>표면 지문 1줄 · 경보 배지</strong> — 6개 AI 표면 언급 기록(overview)이 있는 브랜드는 가장 자주 언급된 표면 하나만 적습니다. 경보 배지는 독주(상위 3곳 점수의 1위 점유율 ≥55%) · 초박빙(1·2위 차 &lt;1%) · 문어발(2개 이상 분야 TOP3) · 질문 하나 독식(최상위 질문 4주 언급률 ≥90%) 중 실제 수치가 있을 때만 붙습니다.</li>
    <li><strong>바로 할 일</strong> — ① 되묻기 질문 3줄 복사(카톡 답장용) ② 검거 영수증 링크·이미지(1200×630) 공유 ③ 동시 언급·대안 브랜드 열기 ④ 검거함에 보관(localStorage, 무로그인) · 매주 일요일 재검거 알림(.ics) ⑤ 후속 답장 대조 메모(GenRank 동시언급 1위 기록).</li>
    <li><strong>카톡 단톡방 .txt 통째 검거 (/chat)</strong> — 대화방 내보내기 파일을 브라우저 안에서만 읽어(서버 전송 0B) 화자별 '순위 그대로 나열' · 질문→답장 2분 내 장문 · 링크 패턴 · 최다 언급 브랜드 TOP3를 영수증으로 찍습니다.</li>
  </ol>
  <p class="hint">상태 재현: <a href="/?state=empty">빈 결과 (?state=empty)</a> · <a href="/?state=slow">느린 응답 (?state=slow)</a> · <a href="/?state=error">오류 폴백 (?state=error)</a> · <a href="/status">데이터 출처·상태</a></p>
  <p class="hint">측정 주 {esc(week)} · 출처: GenRank.com 공개 API v2 · 페이지별 데이터 원문 링크는 모든 수치 곁에 인라인으로 붙습니다.</p>
</section>"""


# -------------------------------------------------------------------- chat
def chat_page_body(week: str, site_url: str = "") -> str:
    """S3: 카톡 단톡방 .txt 통째 로컬 검거 페이지 (파싱·매칭·렌더 모두 브라우저, 서버 전송 0B)."""
    return """
<article class="chat-page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">로컬 처리</span> · 카톡 대화방 내보내기(.txt) · 측정 주 """ + esc(week) + """ · 출처: GenRank.com</p>
    <h1>카톡 단톡방 통째 검거</h1>
    <p class="lead">카톡 대화방 <strong>내보내기(.txt)</strong> 파일을 고르면 <strong>브라우저 안에서만</strong> 읽어, 화자별 <strong>순위 그대로 나열</strong> · <strong>질문→답장 2분 내 장문</strong> · <strong>링크 패턴</strong> · <strong>최다 언급 브랜드</strong>를 감열지 영수증으로 찍어드립니다. 파일 내용은 서버로 보내지 않습니다(전송 0B).</p>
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


def receipt_page_body(res: dict, week: str, state: str = "", site_url: str = "") -> str:
    rid = res.get("id") or ""
    url = f"{(site_url or '').rstrip('/')}/r/{rid}"
    if state == "empty":
        rec = receipt_html({**res, "matched_count": 0, "stamp": {"kind": "none", "label": "판별 불가", "score": 0, "css": "stamp-none"}},
                           week=week, receipt_url=url, uid="r")
    else:
        rec = receipt_html(res, week=week, receipt_url=url, uid="r", show_open_link=False)
    empty_hit = res["matched_count"] == 0 or state == "empty"
    bar_mid = ('<span class="topbar-title">검거 영수증 · 매칭 0건</span>' if empty_hit
               else '<span class="topbar-title">검거 영수증</span>')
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
    <p class="block-note">6개 AI 비교표가 아니라, 이 브랜드가 가장 자주 언급된 AI 답변 표면 하나만 적었어요.</p>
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
    hits = []
    for name, ov in index.overviews.items():
        for q in ov["questions"]:
            if q["slug"] == slug:
                hits.append((ov, q))
                break
    if not hits:
        return None
    q0 = hits[0][1]
    items = "".join(
        f'<li><a href="/brand/{esc(ov["slug"])}">{esc(ov["name"])}</a> '
        f'<span class="mono">{pct_txt(q.get("inclusion_rate_4w"))}</span> '
        f'<span class="muted">평균 {esc(q.get("mean_rank") if q.get("mean_rank") is not None else "—")}위</span> '
        f'{_ext(genrank_entity_url(ov["slug"]), "GenRank.com 브랜드 ↗")}</li>' for ov, q in hits
    )
    body = f"""
<article class="page">
  <header class="page-head">
    <p class="kicker"><span class="week-badge">질문</span> · 측정 주 {esc(week)} · 출처: GenRank.com</p>
    <h1>“{esc(q0['text'])}”</h1>
    <p class="lead">이 질문에 대한 최근 4주 AI 답변에서 이름이 오른 브랜드와 언급률입니다.</p>
    <p class="match-links">{_ext(genrank_question_url(slug), "GenRank.com 질문 페이지 →")}</p>
  </header>
  <section class="receipt sheet">
    <hr class="dash">
    <h2 class="block-title">이 질문에서 기록된 브랜드</h2>
    <ul class="plain-list">{items}</ul>
    <p class="src">출처: GenRank.com · 측정 주 {esc(week)}</p>
  </section>
  <nav class="pager"><a href="/">← 다른 문장 검거하기</a><a href="/status">데이터 출처·상태</a></nav>
</article>"""
    title = f"“{q0['text']}” — GenRank.com 질문별 4주 언급률 | {SITE_NAME}"
    desc = f"GenRank.com 질문 ‘{q0['text']}’의 최근 4주 AI 답변 언급률과 평균 순위. 출처: GenRank.com."
    return body, title, desc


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
      <li>측정 실행: {run_items or "기록 없음"}</li>
    </ul>
    <hr class="dash">
    <h2 class="block-title">주간 자동 갱신</h2>
    <p class="block-note">매주 일요일 02:00 KST(<span class="mono">cron: '0 17 * * 6'</span> UTC 토요일 17:00)에 GitHub Actions <span class="mono">.github/workflows/weekly-refresh.yml</span>이 <span class="mono">collector/collect.py</span> → <span class="mono">scripts/build_public_seed.py</span> → <span class="mono">scripts/build_brand_dict.py</span> → 커밋·푸시 → Render 자동 배포를 실행합니다. 키는 GitHub Secret <span class="mono">GENRANK_API_KEY</span>에만 있습니다.</p>
    <p class="refresh-line mono">측정 주 {esc(week)} · 다음 자동 갱신 {esc(nri['refresh_at'])} ({esc(nri['dday'])}) · 다음 측정 주 {esc(nri['next_week_at'])}</p>
    <hr class="dash">
    <h2 class="block-title">실제로 쓴 GenRank.com API v2 경로</h2>
    <ul class="plain-list mono">
      <li>GET /api/v2/runs?language=ko&amp;weeks=4 — 주간 측정 실행 상태</li>
      <li>GET /api/v2/categories?language=ko&amp;limit=1000 — 카테고리 622개 목록·상위 3</li>
      <li>GET /api/v2/categories/{'{key}'}/rankings?language=ko&amp;limit=10 — 카테고리 순위·previous_rank</li>
      <li>GET /api/v2/entities/{'{id}'}/overview?language=ko — 질문별 4주 언급률·6개 AI 표면·함께 언급·4주 추이</li>
      <li>GET /api/v2/categories/{'{key}'}/questions?language=ko&amp;limit=20 — S4 대표 질문 후보</li>
      <li>GET /api/v2/questions/results?slugs=…&amp;language=ko — S4 실제 AI 답변 원문·인용 출처 (반환 질문 수만큼 한도 차감)</li>
      <li>GET /api/v2/categories/{'{key}'}/citations?language=ko&amp;limit=20&amp;urls=3 — 카테고리별 인용 도메인</li>
    </ul>
    <p class="block-note">API 키는 수집기 환경변수 <span class="mono">GENRANK_API_KEY</span>로만 주입하며 저장소·시드·화면·로그에 남기지 않습니다. 공개 시드 <span class="mono">seed/flips.seed.json</span>에는 공개 응답 테이블만 들어갑니다.</p>
    <hr class="dash">
    <h2 class="block-title">상태 재현 링크</h2>
    <ul class="plain-list">
      <li><a href="/?state=empty">빈 결과 (?state=empty)</a> — 매칭 0건 + [샘플로 보기]</li>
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
