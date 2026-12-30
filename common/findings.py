"""복붙 감별소 v3 — 실측 기준선·표면 지문·AI 맹점 집계 (표준 라이브러리만).

Every number shown on the v3 screens (receipt verdict, `/baseline` 전표, home 3 lines and
the README evidence) is computed here from the public GenRank.com API v2 responses stored
in SQLite (`question_results`, `category_citations`, `rankings`, …).  Nothing is hard-coded.

The collector calls `store(conn, week)` after every weekly collection and the SSR server
loads the stored aggregates (`findings_snapshot`, `empirical_baselines`, …); when a store
has only the raw responses (e.g. an older seed) the server calls `snapshot(conn, week)` which
computes the same values in memory.
"""
from __future__ import annotations

import html as html_lib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone

BLIND_TERMS = ("단점", "주의", "아쉬", "한계", "부족")
BLIND_ANY = "단점·주의·아쉬·한계·부족"
EXTRA_TERMS = ("가격", "취향", "용도")
LISTICLE_WORDS = ("best", "top", "추천", "순위", "비교")
# v5: citation-row based material mix (denominator = every citation row in question_results, 3,109 rows)
CITATION_TITLE_MAX = 45
V5_CITATION_KEYS = (
    "cit_rows_total", "cit_rows_listicle", "cit_rows_listicle_share",
    "cit_rows_naver", "cit_rows_naver_share", "cit_rows_public", "cit_rows_public_share",
    "cit_rows_public_zero_q", "cit_rows_public_zero_rate", "cit_rows_listicle_half_q",
    "cit_rows_domain_count", "cit_rows_public_questions", "cit_rows_examples",
)
V5_EXAMPLE_SLUGS = ("running-shoes-beginners-ko", "pets-cat-food-best-wet-food")
NAVER_TYPES = ("naver.com", "naver.me")


def _norm_domain(domain: str = "", url: str = "") -> str:
    d = (domain or "").strip().lower()
    if not d and url:
        m = re.match(r"https?://([^/]+)", url or "")
        d = m.group(1).lower() if m else ""
    if d.startswith("www."):
        d = d[4:]
    return d


def is_listicle_title(title: str) -> bool:
    low = (title or "").lower()
    return any(w in low for w in LISTICLE_WORDS)


def is_naver_domain(domain: str, url: str = "") -> bool:
    d = _norm_domain(domain, url)
    return any(d == t or d.endswith("." + t) for t in NAVER_TYPES)


def normalize_title(title: str, domain: str = "", url: str = "") -> str:
    """v5 citation title normalization: unescape → control chars → whitespace → handle strip → 45-char clip.

    Empty titles, URL-only titles and domain-only titles are dropped (return "").  Author/nickname
    handles (@name) are removed; citation metadata carries no author field.  Output is escaped by the
    renderer (render.esc) — this function never emits HTML.
    """
    t = html_lib.unescape(title or "")
    t = re.sub(r"[\x00-\x1f\x7f\u200b-\u200d\ufeff]", " ", t)
    t = re.sub(r"@[A-Za-z0-9_.]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return ""
    dom = _norm_domain(domain, url)
    low = t.lower().strip(" /.-")
    if low.startswith("http://") or low.startswith("https://"):
        return ""
    if dom and low in (dom, dom.split("/")[0], "www." + dom):
        return ""
    if len(t) > CITATION_TITLE_MAX:
        t = t[: CITATION_TITLE_MAX - 1].rstrip() + "…"
    return t


def citation_mix_for(citations: list, *, max_titles: int = 3) -> dict:
    """Per-question material mix counted on citation rows (v5 「근거 원재료」).

    n        = citation rows (all citations of the question's 6 surfaces)
    listicle = rows whose raw title contains best·top·추천·순위·비교 (case-insensitive)
    naver    = rows whose domain is naver.com / naver.me (incl. subdomains)
    public   = rows whose citation type == "public"
    titles   = up to max_titles normalized public-document titles, listicle-type titles first,
               de-duplicated by URL and by normalized title, each with its bare domain
    """
    n = listicle = naver = public = 0
    seen_url: set[str] = set()
    seen_title: set[str] = set()
    cand_list: list[dict] = []
    cand_other: list[dict] = []
    for c in citations or []:
        if not isinstance(c, dict):
            continue
        n += 1
        raw_title = c.get("title") or ""
        url = (c.get("url") or "").strip()
        dom = _norm_domain(c.get("domain") or "", url)
        kind = (c.get("type") or "").strip().lower()
        l_flag = is_listicle_title(raw_title)
        if l_flag:
            listicle += 1
        if is_naver_domain(c.get("domain") or "", url):
            naver += 1
        if kind == "public":
            public += 1
        norm = normalize_title(raw_title, domain=c.get("domain") or "", url=url)
        if not norm:
            continue
        key = url or norm
        if key in seen_url or norm in seen_title:
            continue
        seen_url.add(key)
        seen_title.add(norm)
        row = {"title": norm, "domain": dom, "listicle": l_flag}
        (cand_list if l_flag else cand_other).append(row)
    titles = (cand_list + cand_other)[:max_titles] if max_titles else []
    return {"n": n, "listicle": listicle, "naver": naver, "public": public, "titles": titles}

MODEL_NAMES = {
    "anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
    "google/gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite",
    "openai/gpt-6-luna": "GPT-6 Luna",
    "serpapi/google-ai-overview": "Google AI Overviews",
    "serpapi/naver-ai-mode": "Naver AI Tab",
    "serpapi/naver-ai-overview": "Naver AI Briefing",
}
MODEL_ORDER = tuple(MODEL_NAMES.keys())

NAVER_DISCLAIMER = "AI 답변으로 정확하지 않은 정보가 포함될 수 있어요"
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
TABLE_RE = re.compile(r"\|\s*:?-{2,}")
NAVER_LINK_RE = re.compile(r"naver\.com")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "")


# ------------------------------------------------------- deterministic fingerprint rules
def _has_table(text: str) -> bool:
    return bool(TABLE_RE.search(text or ""))


def _has_hangul_polite(text: str) -> bool:
    return (text or "").count("습니다") + (text or "").count("합니다") >= 2


def _sig_count(text: str, signals: list) -> int:
    return sum(1 for s in signals if s(text))


def _rule_naver_disclaimer(text: str) -> bool:
    return NAVER_DISCLAIMER in _norm_ws(text)


def _rule_utm_openai(text: str) -> bool:
    return "utm_source=openai" in (text or "").lower()


def _rule_naver_link(text: str) -> bool:
    return bool(NAVER_LINK_RE.search(text or ""))


def _rule_aio_phrase(text: str) -> bool:
    return "아래 정보를" in (text or "")


def _rule_briefing(text: str) -> bool:
    return _sig_count(text, [
        _has_table,
        lambda t: "주요 특징" in t,
        lambda t: "고려 사항" in t,
        _has_hangul_polite,
    ]) >= 2


def _rule_gemini(text: str) -> bool:
    return _sig_count(text, [
        lambda t: "정리해 드립니다" in t,
        lambda t: "추천해 드립니다" in t,
        lambda t: "압도적" in t,
        lambda t: bool(EMOJI_RE.search(t or "")),
    ]) >= 2


def _rule_claude(text: str) -> bool:
    return _sig_count(text, [
        lambda t: "알려주시면 좁혀서" in t,
        lambda t: "소개됩니다" in t,
        lambda t: "권합니다" in t,
        lambda t: "2026년 기준" in t,
    ]) >= 2


def _rule_gpt_luna(text: str) -> bool:
    return _sig_count(text, [
        lambda t: "하나만" in t,
        lambda t: "고르라면" in t,
        lambda t: ("결론" in t or "요약" in t),
    ]) >= 2


def _rule_aio_style(text: str) -> bool:
    return _sig_count(text, [
        lambda t: "아래 정보를" in t,
        lambda t: "알려주세요" in t,
        _has_table,
    ]) >= 2 and "**" not in (text or "")


# (tier, pattern_id, model_id, matcher, human label)
FINGERPRINT_RULES = (
    ("hard", "naver_disclaimer", "serpapi/naver-ai-mode", _rule_naver_disclaimer,
     "고정 면책문 “AI 답변으로 정확하지 않은 정보가 포함될 수 있어요”"),
    ("hard", "utm_source=openai", "openai/gpt-6-luna", _rule_utm_openai,
     "링크 추적 파라미터 utm_source=openai"),
    ("hard", "naver_link", "serpapi/naver-ai-mode", _rule_naver_link,
     "naver.com 링크"),
    ("hard", "google_aio_phrase", "serpapi/google-ai-overview", _rule_aio_phrase,
     "“아래 정보를 …” 문형"),
    ("complex", "briefing_style", "serpapi/naver-ai-overview", _rule_briefing,
     "마크다운 표 + ‘주요 특징/고려 사항’ + 합니다체 중 2가지 이상"),
    ("complex", "gemini_style", "google/gemini-3.5-flash-lite", _rule_gemini,
     "‘정리해 드립니다/추천해 드립니다/압도적’ + 이모지 중 2가지 이상"),
    ("complex", "claude_style", "anthropic/claude-haiku-5.5", _rule_claude,
     "‘알려주시면 좁혀서/소개됩니다/권합니다/2026년 기준’ 중 2가지 이상"),
    ("complex", "gpt_luna_style", "openai/gpt-6-luna", _rule_gpt_luna,
     "‘하나만/고르라면/결론·요약’ 중 2가지 이상"),
    ("complex", "google_aio_style", "serpapi/google-ai-overview", _rule_aio_style,
     "‘아래 정보를/알려주세요’ + 표, 굵은 글씨 없음"),
)
RULE_BY_PATTERN = {r[1]: r for r in FINGERPRINT_RULES}


def match_fingerprints(text: str) -> list[dict]:
    """Deterministic 1단(hard)·2단(complex) fingerprint hits for a pasted sentence."""
    out = []
    for tier, pattern, model_id, matcher, label in FINGERPRINT_RULES:
        try:
            hit = bool(matcher(text or ""))
        except Exception:
            hit = False
        if hit:
            out.append({"tier": tier, "pattern": pattern, "model_id": model_id, "label": label})
    return out


# ---------------------------------------------------------------- response loading
def load_questions(conn: sqlite3.Connection, week: str) -> dict[str, dict]:
    """slug → {text, category_key, surfaces: {model_id: {name, text, entities, citations}}}"""
    rows = conn.execute(
        "SELECT slug, question_text, category_key, model_id, model_name, response_text, "
        "entities_json, citations_json FROM question_results WHERE week_start = ? "
        "ORDER BY slug, model_id", (week,)).fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        slug = r["slug"]
        q = out.setdefault(slug, {"slug": slug, "text": r["question_text"] or "",
                                  "category_key": r["category_key"] or "", "surfaces": {}})
        if not q["category_key"] and r["category_key"]:
            q["category_key"] = r["category_key"]
        try:
            ents_raw = json.loads(r["entities_json"] or "[]")
        except ValueError:
            ents_raw = []
        ents = []
        for e in ents_raw:
            if isinstance(e, dict) and e.get("name"):
                ents.append({"name": e["name"], "slug": e.get("slug") or "",
                             "rank": e.get("rank") if isinstance(e.get("rank"), (int, float)) else None})
        ents.sort(key=lambda e: (e["rank"] if e["rank"] is not None else 999, e["name"]))
        names: list[str] = []
        for e in ents:
            if e["name"] not in names:
                names.append(e["name"])
        try:
            cites = json.loads(r["citations_json"] or "[]")
        except ValueError:
            cites = []
        cites = [c for c in cites if isinstance(c, dict)]
        mid = r["model_id"] or ""
        q["surfaces"][mid] = {
            "model_id": mid, "model_name": r["model_name"] or mid,
            "text": r["response_text"] or "", "entities": names,
            "ranks": {e["name"]: e["rank"] for e in ents if e.get("rank") is not None},
            "citations": cites,
        }
    return out


def _jaccard(a: list[str], b: list[str]) -> float:
    A, B = set(a), set(b)
    if not A or not B:
        return 0.0
    return len(A & B) / len(A | B)


def _top_entity_names(surface: dict, k: int) -> list[str]:
    return surface["entities"][:k]


# --------------------------------------------------------------------- compute
def compute(conn: sqlite3.Connection, week: str) -> dict:
    """Compute every v3 aggregate for `week` from the public API responses. Pure read."""
    conn.row_factory = sqlite3.Row
    questions = load_questions(conn, week)
    slugs = sorted(questions)
    model_ids = sorted({mid for q in questions.values() for mid in q["surfaces"]})
    # canonical order for the 6 known surfaces, unknown ids after
    ordered_models = [m for m in MODEL_ORDER if m in model_ids] + [m for m in model_ids if m not in MODEL_ORDER]

    baselines: list[dict] = []
    exclusive: list[dict] = []
    all_slots3 = all_single3 = all_common3 = 0
    all_slots5 = all_single5 = 0
    complete_count = 0
    top1_unanimous = top1_majority4 = no_majority = 0
    vote_hist_all: Counter = Counter()
    jac_means: list[float] = []
    cit_questions = cit_zero = 0
    cit_unions: list[int] = []
    blind_zero_questions = 0
    q_blind_rates: list[float] = []
    # v5: citation-row material mix across every question (denominator = all citation rows)
    cr_total = cr_listicle = cr_naver = cr_public = 0
    cr_pub_zero_q = cr_half_q = 0
    cr_domains: set[str] = set()
    cr_public_slugs: list[str] = []
    cr_per_question: list[dict] = []

    for slug in slugs:
        q = questions[slug]
        surf_html = q["surfaces"]
        n_resp = len(surf_html)
        q_cites: list[dict] = []
        for _mid in ordered_models:
            _s = surf_html.get(_mid)
            if _s:
                q_cites.extend(_s["citations"])
        _mix = citation_mix_for(q_cites, max_titles=0)
        cr_total += _mix["n"]
        cr_listicle += _mix["listicle"]
        cr_naver += _mix["naver"]
        cr_public += _mix["public"]
        if _mix["n"] and _mix["public"] == 0:
            cr_pub_zero_q += 1
        if _mix["n"] and _mix["listicle"] * 2 >= _mix["n"]:
            cr_half_q += 1
        if _mix["public"] > 0:
            cr_public_slugs.append(slug)
        for _c in q_cites:
            _d = _norm_domain(_c.get("domain") or "", _c.get("url") or "")
            if _d:
                cr_domains.add(_d)
        cr_per_question.append({"slug": slug, "question": q["text"], "n": _mix["n"],
                                "listicle": _mix["listicle"], "naver": _mix["naver"], "public": _mix["public"]})
        # ---- TOP1 consensus
        tops = []
        for mid in ordered_models:
            s = surf_html.get(mid)
            if not s:
                continue
            t1 = _top_entity_names(s, 1)
            if t1:
                tops.append(t1[0])
        if tops:
            cnt = Counter(tops)
            distinct = len(cnt)
            max_votes = cnt.most_common(1)[0][1]
            unanimous = 1 if distinct == 1 else 0
            majority4 = 1 if (not unanimous and max_votes >= 4) else 0
            no_maj = 1 if max_votes < 4 else 0
            vote_hist = {str(distinct): 1}
        else:
            unanimous = majority4 = 0
            no_maj = 1
            vote_hist = {}
        top1_unanimous += unanimous
        top1_majority4 += majority4
        no_majority += no_maj
        for k, v in vote_hist.items():
            vote_hist_all[int(k)] += v

        # ---- complete question = every model that answered has a non-empty entity list
        complete = bool(ordered_models) and all(surf_html.get(mid) and surf_html[mid]["entities"]
                                                for mid in ordered_models)
        # ---- TOP3 / TOP5 consensus across surfaces
        def slot_stats(k: int):
            ec: Counter = Counter()
            seen_rank: dict[str, int] = {}
            for mid in ordered_models:
                s = surf_html.get(mid)
                if not s:
                    continue
                names = _top_entity_names(s, k)
                for i, nm in enumerate(names):
                    ec[nm] += 1
                    seen_rank.setdefault(nm, i + 1)
            total = len(ec)          # distinct entity names across the question's top-k lists
            return ec, total, seen_rank

        ec3, total3, rank3 = slot_stats(3)
        single3 = sum(v for v in ec3.values() if v == 1)
        common3 = sum(v for v in ec3.values() if v == len(ordered_models))
        single_share3 = (single3 / total3) if total3 else 0.0
        common_share3 = (common3 / total3) if total3 else 0.0
        ec5, total5, _ = slot_stats(5)
        single5 = sum(v for v in ec5.values() if v == 1)
        single_share5 = (single5 / total5) if total5 else 0.0

        # exclusive brands (single-surface top3 names)
        for nm, seen in ec3.items():
            only = None
            if seen == 1:
                for mid in ordered_models:
                    s = surf_html.get(mid)
                    if s and nm in _top_entity_names(s, 3):
                        only = mid
                        break
            exclusive.append({"question_slug": slug, "week_start": week, "entity_name": nm,
                              "surfaces_seen": seen, "only_surface": only, "rank_pos": rank3.get(nm)})

        # ---- pairwise TOP3 Jaccard (surfaces with non-empty top3)
        jacs = []
        for i, a_id in enumerate(ordered_models):
            a = surf_html.get(a_id)
            if not a or not a["entities"]:
                continue
            for b_id in ordered_models[i + 1:]:
                b = surf_html.get(b_id)
                if not b or not b["entities"]:
                    continue
                jacs.append(_jaccard(a["entities"][:3], b["entities"][:3]))
        jac_mean = (sum(jacs) / len(jacs)) if jacs else 0.0

        # ---- citation domain intersection across surfaces
        dsets = []
        for mid in ordered_models:
            s = surf_html.get(mid)
            if not s:
                continue
            ds = {(c.get("domain") or "").strip().lower() for c in s["citations"] if c.get("domain")}
            ds = {d[4:] if d.startswith("www.") else d for d in ds if d}
            if ds:
                dsets.append(ds)
        if dsets:
            inter = set.intersection(*dsets)
            union = set.union(*dsets)
            cit_intersection = len(inter)
            cit_zero_flag = 1 if len(inter) == 0 else 0
            cit_questions += 1
            cit_zero += cit_zero_flag
            if len(dsets) >= 2:
                cit_unions.append(len(union))
        else:
            cit_intersection = 0
            cit_zero_flag = 0
            union = set()

        # ---- blindspots per question (surfaces mentioning any disadvantage term)
        bl_surfaces = 0
        cond_price = cond_taste = cond_use = 0
        for mid in ordered_models:
            s = surf_html.get(mid)
            if not s:
                continue
            txt = s["text"] or ""
            if any(t in txt for t in BLIND_TERMS):
                bl_surfaces += 1
            # v4: condition-word counts used by the 「AI 맹점 채우기」 reply loop (same term rule as blindspot_rates)
            if EXTRA_TERMS[0] in txt:
                cond_price += 1
            if EXTRA_TERMS[1] in txt:
                cond_taste += 1
            if EXTRA_TERMS[2] in txt:
                cond_use += 1
        blind_zero_flag = 1 if bl_surfaces == 0 else 0
        blind_zero_questions += blind_zero_flag
        bl_rate = (bl_surfaces / n_resp) if n_resp else 0.0
        q_blind_rates.append(bl_rate)

        if complete:
            complete_count += 1
            all_slots3 += total3
            all_single3 += single3
            all_common3 += common3
            all_slots5 += total5
            all_single5 += single5
            jac_means.append(jac_mean)

        baselines.append({
            "question_slug": slug, "week_start": week, "question_text": q["text"],
            "category_key": q["category_key"], "n_answers": n_resp, "n_surfaces": len(ordered_models),
            "top1_unanimous": unanimous, "top1_majority4": majority4, "no_majority": no_maj,
            "top1_vote_hist_json": json.dumps({str(k): v for k, v in sorted(vote_hist.items())}),
            "top3_jaccard_mean": round(jac_mean, 4),
            "top3_single_surface_share": round(single_share3, 4),
            "top3_common_share": round(common_share3, 4),
            "top3_slots": total3,
            "top5_single_surface_share": round(single_share5, 4),
            "cit_intersection": cit_intersection, "cit_zero": cit_zero_flag,
            "cit_union_size": len(union),
            "blindspot_rate": round(bl_rate, 4), "blindspot_surfaces": bl_surfaces,
            "blindspot_zero": blind_zero_flag,
            "cond_blind_n": bl_surfaces, "cond_price_n": cond_price,
            "cond_taste_n": cond_taste, "cond_use_n": cond_use,
        })

    n_q = len(slugs)
    n_resp_all = sum(len(q["surfaces"]) for q in questions.values())
    all_jac = (sum(jac_means) / len(jac_means)) if jac_means else 0.0
    all_texts = [s["text"] or "" for q in questions.values() for s in q["surfaces"].values()]
    all_cond = {
        "cond_blind_n": sum(1 for t in all_texts if any(w in t for w in BLIND_TERMS)),
        "cond_price_n": sum(1 for t in all_texts if EXTRA_TERMS[0] in t),
        "cond_taste_n": sum(1 for t in all_texts if EXTRA_TERMS[1] in t),
        "cond_use_n": sum(1 for t in all_texts if EXTRA_TERMS[2] in t),
    }
    all_row = {
        "question_slug": "__all__", "week_start": week, "question_text": "전체 질문 실측 기준선",
        "category_key": None, "n_answers": n_resp_all, "n_surfaces": len(ordered_models),
        "top1_unanimous": top1_unanimous, "top1_majority4": top1_majority4, "no_majority": no_majority,
        "top1_vote_hist_json": json.dumps({str(k): v for k, v in sorted(vote_hist_all.items())}),
        "top3_jaccard_mean": round(all_jac, 4),
        "top3_single_surface_share": round((all_single3 / all_slots3) if all_slots3 else 0.0, 4),
        "top3_common_share": round((all_common3 / all_slots3) if all_slots3 else 0.0, 4),
        "top3_slots": all_slots3,
        "top5_single_surface_share": round((all_single5 / all_slots5) if all_slots5 else 0.0, 4),
        "cit_intersection": 0, "cit_zero": cit_zero, "cit_union_size": len(cit_unions),
        "blindspot_rate": round(sum(1 for q in questions.values() for s in q["surfaces"].values()
                                    if any(t in (s["text"] or "") for t in BLIND_TERMS)) / n_resp_all, 4)
        if n_resp_all else 0.0,
        "blindspot_surfaces": sum(b["blindspot_surfaces"] for b in baselines),
        "blindspot_zero": blind_zero_questions,
        **all_cond,
    }

    # ---- blindspot per-term answer rates
    blindspot_rates: list[dict] = []
    n_texts = len(all_texts)
    for term in list(BLIND_TERMS) + [BLIND_ANY] + list(EXTRA_TERMS):
        if term == BLIND_ANY:
            hits = sum(1 for t in all_texts if any(w in t for w in BLIND_TERMS))
        else:
            hits = sum(1 for t in all_texts if term in t)
        blindspot_rates.append({"term": term, "answers": hits, "n_answers": n_texts})

    # ---- surface fingerprints (measured hit counts per model)
    by_model_texts: dict[str, list[str]] = defaultdict(list)
    for q in questions.values():
        for mid, s in q["surfaces"].items():
            by_model_texts[mid].append(s["text"] or "")
    fp_rows: list[dict] = []
    fp_snapshot: dict[str, dict[str, dict]] = {}
    for mid in ordered_models:
        texts = by_model_texts.get(mid, [])
        n_ans = len(texts)
        for tier, pattern, rule_model, matcher, _label in FINGERPRINT_RULES:
            if rule_model != mid:
                continue
            hits = sum(1 for t in texts if matcher(t))
            fp_rows.append({"model_id": mid, "week_start": week, "kind": tier, "pattern": pattern,
                            "hits": hits, "n_answers": n_ans})
            fp_snapshot.setdefault(mid, {})[pattern] = {
                "hits": hits, "n_answers": n_ans,
                "rate": round(hits / n_ans, 4) if n_ans else 0.0, "tier": tier,
                "label": _label,
            }

    # ---- category citations → domain stats + domain bias
    cc_rows = conn.execute("SELECT category_key, domain, type, responses, questions, by_model_json "
                           "FROM category_citations WHERE week_start = ?", (week,)).fetchall()
    dom_res: Counter = Counter()
    dom_q: Counter = Counter()
    dom_cats: dict[str, set] = defaultdict(set)
    dom_types: dict[str, Counter] = defaultdict(Counter)
    dom_model_res: dict[tuple[str, str], int] = Counter()
    cats_set = set()
    for r in cc_rows:
        d = (r["domain"] or "").strip().lower()
        if not d:
            continue
        d = d[4:] if d.startswith("www.") else d
        cats_set.add(r["category_key"])
        resp = int(r["responses"] or 0)
        dom_res[d] += resp
        dom_q[d] += int(r["questions"] or 0)
        dom_cats[d].add(r["category_key"])
        dom_types[d][r["type"] or "other"] += resp
        try:
            bm = json.loads(r["by_model_json"] or "[]")
        except (TypeError, ValueError):
            bm = []
        for m in bm if isinstance(bm, list) else []:
            mid = m.get("model_id")
            if mid:
                dom_model_res[(mid, d)] += int(m.get("responses") or 0)
    n_cats = len(cats_set)
    dom_total = sum(dom_res.values()) or 0
    ranked_doms = dom_res.most_common()
    top5 = sum(v for _, v in ranked_doms[:5])
    top10 = sum(v for _, v in ranked_doms[:10])
    top20 = sum(v for _, v in ranked_doms[:20])
    domain_stats_rows = []
    for d, resp in ranked_doms:
        domain_stats_rows.append({
            "week_start": week, "domain": d, "type": dom_types[d].most_common(1)[0][0] if dom_types[d] else None,
            "responses": resp, "questions": dom_q[d], "categories_count": len(dom_cats[d]),
            "share": round(resp / dom_total, 4) if dom_total else 0.0,
            "in_all_categories": 1 if (n_cats and len(dom_cats[d]) == n_cats) else 0,
        })
    # per-surface citation answers (denominator) from category_citation_surfaces
    surf_ans: Counter = Counter()
    try:
        for r in conn.execute("SELECT model_id, answers FROM category_citation_surfaces WHERE week_start = ?",
                              (week,)).fetchall():
            surf_ans[r["model_id"]] += int(r["answers"] or 0)
    except sqlite3.OperationalError:
        pass
    domain_bias_rows = []
    for (mid, d), resp in dom_model_res.items():
        ans = surf_ans.get(mid, 0)
        domain_bias_rows.append({"model_id": mid, "week_start": week, "domain": d, "responses": resp,
                                 "answers": ans, "share": round(resp / ans, 4) if ans else 0.0})

    # ---- listicle share in cited URL titles (category_citations urls)
    titles_total = 0
    listcle = 0
    for r in conn.execute("SELECT urls_json FROM category_citations WHERE week_start = ?", (week,)).fetchall():
        try:
            urls = json.loads(r["urls_json"] or "[]")
        except ValueError:
            urls = []
        for u in urls if isinstance(urls, list) else []:
            if not isinstance(u, dict):
                continue
            titles_total += 1
            title = (u.get("title") or "").lower()
            if any(w in title for w in LISTICLE_WORDS):
                listcle += 1

    # ---- week-over-week TOP10 movement (rankings)
    rweek_row = conn.execute("SELECT MAX(week_start) AS w FROM rankings").fetchone()
    rweek = rweek_row["w"] if rweek_row else week
    rk = conn.execute("SELECT category_key, rank, previous_rank FROM rankings WHERE week_start = ?",
                      (rweek,)).fetchall()
    moved = sum(1 for r in rk if r["previous_rank"] is not None and r["previous_rank"] != r["rank"])
    rk_cats = {r["category_key"] for r in rk}
    top1_flips = sum(1 for r in rk if r["rank"] == 1 and r["previous_rank"] not in (None, 1))

    # ---- representative examples for evidence links on /baseline
    unanimous_q = next((b["question_slug"] for b in baselines if b["top1_unanimous"]), None)
    split_q = next((b["question_slug"] for b in baselines if b["no_majority"]), None)
    cit_zero_q = next((b["question_slug"] for b in baselines if b["cit_zero"]), None)
    blind_zero_q = next((b["question_slug"] for b in baselines if b["blindspot_zero"]), None)
    exclusive_example = next(({"question": e["question_slug"], "brand": e["entity_name"],
                               "surface": e["only_surface"]} for e in exclusive if e["only_surface"]), None)
    tracked_cat = conn.execute("SELECT key FROM tracked_categories ORDER BY key LIMIT 1").fetchone()
    top_cat = tracked_cat["key"] if tracked_cat else (sorted(cats_set)[0] if cats_set else None)

    # ---- blindspot combined rate
    blind_any_row = next((b for b in blindspot_rates if b["term"] == BLIND_ANY), {"answers": 0, "n_answers": 0})
    blind_any_rate = round(blind_any_row["answers"] / blind_any_row["n_answers"], 4) if blind_any_row["n_answers"] else 0.0

    # ---- v4: questions where the 6 surfaces' TOP1 picks are all different (internal list: slug + question only)
    all_diff_qs = [{"slug": b["question_slug"], "question": b["question_text"]}
                   for b in baselines
                   if "6" in json.loads(b.get("top1_vote_hist_json") or "{}")]
    top1_all_diff = len(all_diff_qs)
    diff_slugs = [q["slug"] for q in all_diff_qs]
    diff_examples: list[str] = [s for s in ("gaming-best-general", "running-shoes-beginners-ko") if s in diff_slugs]
    for s in diff_slugs:
        if len(diff_examples) >= 2:
            break
        if s not in diff_examples:
            diff_examples.append(s)
    diff_examples = diff_examples[:2]

    # v5: two example questions for the home ticker / baseline (fixed slugs when present, else top share)
    _mix_by_slug = {m["slug"]: m for m in cr_per_question}
    cr_example_rows: list[dict] = []
    for _slug in V5_EXAMPLE_SLUGS:
        _m = _mix_by_slug.get(_slug)
        if _m and _m["n"]:
            cr_example_rows.append(_m)
    if len(cr_example_rows) < 2:
        for _m in sorted(cr_per_question, key=lambda x: (-(x["listicle"] / x["n"] if x["n"] else 0), x["slug"])):
            if len(cr_example_rows) >= 2:
                break
            if _m["n"] and _m not in cr_example_rows:
                cr_example_rows.append(_m)
    cr_examples = [{"slug": m["slug"], "question": m["question"], "n": m["n"],
                    "listicle": m["listicle"],
                    "share": round(m["listicle"] / m["n"], 4) if m["n"] else 0.0}
                   for m in cr_example_rows[:2]]

    findings = {
        "week": week,
        "n_questions": n_q,
        "n_responses": n_resp_all,
        "n_models": len(ordered_models),
        "n_complete": complete_count,
        "n_categories": n_cats,
        "top1_unanimous_count": top1_unanimous,
        "top1_unanimous_rate": round(top1_unanimous / n_q, 4) if n_q else 0.0,
        "top1_all_different_count": top1_all_diff,
        "top1_all_different_rate": round(top1_all_diff / n_q, 4) if n_q else 0.0,
        "top1_all_different_questions": all_diff_qs,
        "top1_majority4_count": top1_majority4,
        "top1_majority4_rate": round(top1_majority4 / n_q, 4) if n_q else 0.0,
        "no_majority_count": no_majority,
        "no_majority_rate": round(no_majority / n_q, 4) if n_q else 0.0,
        "top1_vote_hist": {str(k): v for k, v in sorted(vote_hist_all.items())},
        "top3_single_count": all_single3,
        "top3_slots": all_slots3,
        "top3_single_surface_share": round(all_single3 / all_slots3, 4) if all_slots3 else 0.0,
        "top3_common_count": all_common3,
        "top3_common_share": round(all_common3 / all_slots3, 4) if all_slots3 else 0.0,
        "top3_complete_questions": complete_count,
        "top5_single_count": all_single5,
        "top5_slots": all_slots5,
        "top5_single_surface_share": round(all_single5 / all_slots5, 4) if all_slots5 else 0.0,
        "top3_jaccard_mean": round(all_jac, 4),
        "cit_zero_questions": cit_zero,
        "cit_questions": cit_questions,
        "cit_zero_rate": round(cit_zero / cit_questions, 4) if cit_questions else 0.0,
        "cit_union_mean": round(sum(cit_unions) / len(cit_unions), 2) if cit_unions else 0.0,
        "listcle_count": listcle,
        "listcle_total": titles_total,
        "listcle_share": round(listcle / titles_total, 4) if titles_total else 0.0,
        # v5: citation-row material mix (one denominator for every front page number)
        "cit_rows_total": cr_total,
        "cit_rows_listicle": cr_listicle,
        "cit_rows_listicle_share": round(cr_listicle / cr_total, 4) if cr_total else 0.0,
        "cit_rows_naver": cr_naver,
        "cit_rows_naver_share": round(cr_naver / cr_total, 4) if cr_total else 0.0,
        "cit_rows_public": cr_public,
        "cit_rows_public_share": round(cr_public / cr_total, 4) if cr_total else 0.0,
        "cit_rows_public_zero_q": cr_pub_zero_q,
        "cit_rows_public_zero_rate": round(cr_pub_zero_q / n_q, 4) if n_q else 0.0,
        "cit_rows_listicle_half_q": cr_half_q,
        "cit_rows_domain_count": len(cr_domains),
        "cit_rows_public_questions": cr_public_slugs,
        "cit_rows_examples": cr_examples,
        "domain_count": len(ranked_doms),
        "top5_domain_share": round(top5 / dom_total, 4) if dom_total else 0.0,
        "top10_domain_share": round(top10 / dom_total, 4) if dom_total else 0.0,
        "top20_domain_share": round(top20 / dom_total, 4) if dom_total else 0.0,
        "all_categories_domains": [d for d in sorted(dom_cats, key=lambda x: -dom_res[x])
                                   if n_cats and len(dom_cats[d]) == n_cats],
        "blindspot_any_rate": blind_any_rate,
        "blindspot_zero_questions": blind_zero_questions,
        "blindspot_zero_rate": round(blind_zero_questions / n_q, 4) if n_q else 0.0,
        "blindspot_rates": {b["term"]: {"answers": b["answers"], "n_answers": b["n_answers"],
                                        "rate": round(b["answers"] / b["n_answers"], 4) if b["n_answers"] else 0.0}
                            for b in blindspot_rates},
        "weekly_moved": moved,
        "weekly_rows": len(rk),
        "weekly_movement_rate": round(moved / len(rk), 4) if rk else 0.0,
        "weekly_top1_flips": top1_flips,
        "weekly_categories": len(rk_cats),
        "weekly_week": rweek,
        "fingerprints": fp_snapshot,
        "model_names": {mid: (next((q["surfaces"][mid]["model_name"] for q in questions.values()
                                    if mid in q["surfaces"]), None) or MODEL_NAMES.get(mid, mid))
                        for mid in ordered_models},
        "examples": {
            "unanimous_question": unanimous_q, "split_question": split_q,
            "cit_zero_question": cit_zero_q, "blindspot_zero_question": blind_zero_q,
            "exclusive": exclusive_example, "category_key": top_cat,
            "top1_all_different_examples": diff_examples,
        },
    }
    return {
        "week": week,
        "baselines": baselines + [all_row],
        "exclusive": exclusive,
        "fingerprints": fp_rows,
        "blindspots": blindspot_rates,
        "domain_stats": domain_stats_rows,
        "domain_bias": domain_bias_rows,
        "findings": findings,
        "computed_at": _now(),
    }


# ----------------------------------------------------------------------- store
def store(conn: sqlite3.Connection, week: str) -> dict:
    """Rebuild every v3 aggregate table for `week` (called by the collector)."""
    data = compute(conn, week)
    conn.row_factory = sqlite3.Row
    with conn:
        for table in ("empirical_baselines", "exclusive_brands", "surface_fingerprints",
                      "blindspot_rates", "domain_stats", "domain_bias"):
            conn.execute(f"DELETE FROM {table} WHERE week_start = ?", (week,))
        conn.execute("DELETE FROM findings_snapshot WHERE week_start = ?", (week,))
        conn.executemany(
            "INSERT OR REPLACE INTO empirical_baselines (question_slug, week_start, question_text, category_key, "
            "n_answers, n_surfaces, top1_unanimous, top1_majority4, no_majority, top1_vote_hist_json, "
            "top3_jaccard_mean, top3_single_surface_share, top3_common_share, top3_slots, "
            "top5_single_surface_share, cit_intersection, cit_zero, cit_union_size, blindspot_rate, "
            "blindspot_surfaces, blindspot_zero, cond_blind_n, cond_price_n, cond_taste_n, cond_use_n) "
            "VALUES (:question_slug, :week_start, :question_text, "
            ":category_key, :n_answers, :n_surfaces, :top1_unanimous, :top1_majority4, :no_majority, "
            ":top1_vote_hist_json, :top3_jaccard_mean, :top3_single_surface_share, :top3_common_share, "
            ":top3_slots, :top5_single_surface_share, :cit_intersection, :cit_zero, :cit_union_size, "
            ":blindspot_rate, :blindspot_surfaces, :blindspot_zero, "
            ":cond_blind_n, :cond_price_n, :cond_taste_n, :cond_use_n)", data["baselines"])
        conn.executemany(
            "INSERT OR REPLACE INTO exclusive_brands (question_slug, week_start, entity_name, surfaces_seen, "
            "only_surface, rank_pos) VALUES (:question_slug, :week_start, :entity_name, :surfaces_seen, "
            ":only_surface, :rank_pos)", data["exclusive"])
        conn.executemany(
            "INSERT OR REPLACE INTO surface_fingerprints (model_id, week_start, kind, pattern, hits, n_answers) "
            "VALUES (:model_id, :week_start, :kind, :pattern, :hits, :n_answers)", data["fingerprints"])
        conn.executemany(
            "INSERT OR REPLACE INTO blindspot_rates (week_start, term, answers, n_answers) "
            "VALUES (:week_start, :term, :answers, :n_answers)",
            [{**b, "week_start": week} for b in data["blindspots"]])
        conn.executemany(
            "INSERT OR REPLACE INTO domain_stats (week_start, domain, type, responses, questions, "
            "categories_count, share, in_all_categories) VALUES (:week_start, :domain, :type, :responses, "
            ":questions, :categories_count, :share, :in_all_categories)", data["domain_stats"])
        conn.executemany(
            "INSERT OR REPLACE INTO domain_bias (model_id, week_start, domain, responses, answers, share) "
            "VALUES (:model_id, :week_start, :domain, :responses, :answers, :share)", data["domain_bias"])
        now = data["computed_at"]
        conn.executemany(
            "INSERT OR REPLACE INTO findings_snapshot (week_start, key, value_json, computed_at) "
            "VALUES (?, ?, ?, ?)",
            [(week, k, json.dumps(v, ensure_ascii=False), now) for k, v in data["findings"].items()])
    return data


def load_snapshot(conn: sqlite3.Connection, week: str) -> dict:
    """Read the stored findings snapshot for `week`; compute in memory when absent."""
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT key, value_json FROM findings_snapshot WHERE week_start = ?",
                            (week,)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    if rows:
        out = {}
        for r in rows:
            try:
                out[r["key"]] = json.loads(r["value_json"])
            except ValueError:
                pass
        if out.get("n_questions"):
            if all(k in out for k in V5_CITATION_KEYS):
                return out
            # stored snapshot predates a key set (e.g. v4 seed) — compute the same week and fill the gaps
            try:
                computed = compute(conn, week)["findings"]
                for k in V5_CITATION_KEYS:
                    out.setdefault(k, computed.get(k))
            except Exception:
                pass
            return out
    try:
        return compute(conn, week)["findings"]
    except Exception:
        return {}


def load_baselines(conn: sqlite3.Connection, week: str) -> dict[str, dict]:
    """slug → empirical_baselines row (includes '__all__'); computed in memory when absent."""
    conn.row_factory = sqlite3.Row
    out: dict[str, dict] = {}
    try:
        for r in conn.execute("SELECT * FROM empirical_baselines WHERE week_start = ?", (week,)).fetchall():
            out[r["question_slug"]] = dict(r)
    except sqlite3.OperationalError:
        pass
    if out:
        return out
    try:
        data = compute(conn, week)
        return {b["question_slug"]: b for b in data["baselines"]}
    except Exception:
        return {}
