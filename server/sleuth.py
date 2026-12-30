"""복붙 감별소 — 문장 포렌식 엔진 (Python 표준 라이브러리만, 추가 API 호출 0).

카톡·블로그·제안서에서 받은 추천 문장을 붙여넣으면, 시드(SQLite)에 저장된
GenRank.com API v2 응답(635개 카테고리 TOP3 · 추적 10개 카테고리 TOP10 ·
6개 브랜드 overview의 질문별 6개 AI 표면 언급 기록)과 대조해

  1) 원문에서 GenRank에 기록된 브랜드 이름을 찾아 형광펜 위치를 만들고
  2) 순열 복붙 지수(Echo Match, 0~100) — 어느 카테고리의 순위 목록과
     같은 순서로 몇 곳이 겹치는지, 1·2위 초박빙인지, 함께 언급 상위 쌍인지 —
     를 계산하고
  3) 표면 지문 1줄 — 6개 AI 표면 중 이 브랜드가 가장 자주 언급된 표면 하나만 —
     을 고르고
  4) 경보 배지(독주 · 초박빙 · 문어발 · 질문 하나 독식)를 실제 보유 데이터에서
     뽑고
  5) 되묻기 질문 3줄과 동시 언급·대안 브랜드 목록을 만듭니다.

모든 수치는 시드에서 계산하며 하드코딩한 가짜 수치는 없습니다.
"""
from __future__ import annotations

import base64
import json
import re
import sqlite3
import zlib
from collections import Counter
from datetime import date, timedelta
from typing import Any

from common import findings as findings_mod

# ------------------------------------------------------------------ constants
MAX_TEXT_LEN = 600

# GenRank.com 의 6개 AI 답변 표면 (overview 응답의 models[].model_id)
SURFACES: list[tuple[str, str]] = [
    ("anthropic/claude-haiku-5.5", "Claude Haiku 5.5"),
    ("google/gemini-3.5-flash-lite", "Gemini 3.5 Flash Lite"),
    ("openai/gpt-6-luna", "GPT-6 Luna"),
    ("serpapi/google-ai-overview", "Google AI Overview"),
    ("serpapi/naver-ai-mode", "네이버 AI 모드"),
    ("serpapi/naver-ai-overview", "네이버 AI 개요"),
]
SURFACE_NAMES = dict(SURFACES)

# 판정 도장 구간 — 점수가 아니라 "겹침 신호"다.
STAMP_SUSPECT = 85   # AI 복붙 의심
STAMP_PARTIAL = 50   # 일부 겹침

# 순위별 기본점 (순열 복붙 지수)
RANK_POINTS = {1: 30, 2: 24, 3: 20}
RANK_POINTS_TOP10 = 12
ECHO_CAP = 96

# 한/영 표기 변환 — 브랜드 이름 변형을 만들 때만 쓴다 (본문은 건드리지 않는다).
TOKEN_PAIRS: list[tuple[str, str]] = [
    ("아이피타임", "iptime"), ("티피링크", "tplink"), ("데코", "deco"),
    ("나이키", "nike"), ("아식스", "asics"), ("아디다스", "adidas"), ("뉴발란스", "newbalance"),
    ("오디오테크니카", "audiotechnica"), ("로지텍", "logitech"), ("로얄캐닌", "royalcanin"),
    ("스타벅스", "starbucks"), ("스포티파이", "spotify"), ("유튜브뮤직", "youtubemusic"),
    ("애플뮤직", "applemusic"), ("넷플릭스", "netflix"), ("유니클로", "uniqlo"), ("이케아", "ikea"),
    ("세스코", "cesco"), ("숨고", "soomgo"), ("테슬라", "tesla"), ("볼보", "volvo"),
    ("현대", "hyundai"), ("기아", "kia"), ("캔바", "canva"), ("피그마", "figma"),
    ("노션", "notion"), ("슬랙", "slack"), ("아사나", "asana"), ("트렐로", "trello"),
    ("클릭업", "clickup"), ("제미나이", "gemini"), ("클로드", "claude"),
    ("챗지피티", "chatgpt"), ("챗gpt", "chatgpt"), ("브이에스코드", "vscode"),
    ("제이블", "jbl"), ("인스타그램", "instagram"), ("유튜브", "youtube"), ("틱톡", "tiktok"),
    ("에어팟", "airpods"), ("갤럭시", "galaxy"), ("아이폰", "iphone"), ("퀄컴", "qualcomm"),
    ("인텔", "intel"), ("엔비디아", "nvidia"), ("마이크로소프트", "microsoft"),
]
MANUFACTURERS = [
    "나이키", "nike", "아식스", "asics", "아디다스", "adidas", "뉴발란스", "newbalance",
    "로지텍", "logitech", "오디오테크니카", "audiotechnica", "로얄캐닌", "royalcanin",
    "삼성", "samsung", "lg", "현대", "hyundai", "기아", "kia", "볼보", "volvo", "테슬라", "tesla",
    "애플", "apple", "구글", "google", "tp-link", "tplink", "iptime", "아이피타임", "jbl", "제이블",
]
# 짧은(2글자) 이름 중 일상 단어·지명과 겹쳐 오탐이 나기 쉬운 것들은 자동 매칭에서 뺀다.
SHORT_STOP = {
    "제주", "부산", "명동", "신림", "전주", "도쿄", "일본", "태국", "영어", "한우", "버튼",
    "미소", "예수", "유교", "붓다", "거미", "구피", "랙돌", "푸들", "샴", "맥", "퀸", "헤이",
    "후후", "코코", "벌새", "황희", "필리", "오딩", "세덴", "빈츠",
}
QUESTION_STOP = {"좋은", "추천", "해줘", "가장", "어떤", "있는", "위한", "요즘", "제일", "뭐가", "있어",
                 "입문자에게", "입문용", "the", "for", "and", "with", "best"}

_SQUEEZE_RE = re.compile(r"[^0-9a-z가-힣]+")


# --------------------------------------------------------------- text helpers
def squeeze(s: str) -> str:
    return _SQUEEZE_RE.sub("", (s or "").lower())


def _squeeze_with_map(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    pos: list[int] = []
    for i, ch in enumerate(text):
        c = ch.lower()
        if c.isalnum():
            chars.append(c)
            pos.append(i)
    return "".join(chars), pos


def _is_ascii_word_char(c: str) -> bool:
    return bool(c) and c.isascii() and c.isalnum()


def _boundary_ok(text: str, start: int, end: int) -> bool:
    if start > 0 and _is_ascii_word_char(text[start - 1]) and _is_ascii_word_char(text[start]):
        return False
    if end < len(text) and _is_ascii_word_char(text[end]) and _is_ascii_word_char(text[end - 1]):
        return False
    return True


def _gen_variants(name: str) -> set[str]:
    """브랜드 이름 하나에서 매칭용 표기 변형을 만든다 (한/영 교차, 괄호, 제조사 접두 제거)."""
    bases: set[str] = {squeeze(name)}
    for p in re.findall(r"[\(（]([^)）]+)[\)）]", name):
        bases.add(squeeze(p))
    stripped_name = re.sub(r"[\(（][^)）]*[\)）]", " ", name).strip()
    if stripped_name:
        bases.add(squeeze(stripped_name))
    out: set[str] = set()
    for b in bases:
        if not b:
            continue
        cur = {b}
        for ko, en in TOKEN_PAIRS:
            if len(cur) > 12:
                break
            nxt = set(cur)
            for s in cur:
                if ko in s:
                    nxt.add(s.replace(ko, en))
                if en in s:
                    nxt.add(s.replace(en, ko))
            cur = nxt
        out |= cur
    for s in list(out):
        for m in MANUFACTURERS:
            if s.startswith(m) and len(s) - len(m) >= 2:
                out.add(s[len(m):])
    filtered: set[str] = set()
    for v in out:
        if not v or v in SHORT_STOP:
            continue
        if v.isascii():
            # 영문 약칭(KT·T1 등)은 원래 이름 그대로일 때만 2글자 허용, 나머지는 3글자 이상
            if len(v) >= 3 or (v == squeeze(name) and len(v) >= 2):
                filtered.add(v)
        elif len(v) >= 2:
            filtered.add(v)
    return filtered


# --------------------------------------------------------------- receipt id
def encode_receipt_id(text: str) -> str:
    """영수증 고유 주소용 ID. 문장을 압축한 무상태 ID라 서버에 원문을 저장하지 않는다."""
    raw = (text or "").encode("utf-8")[:MAX_TEXT_LEN * 3]
    comp = zlib.compress(raw, 9)
    return base64.urlsafe_b64encode(comp).decode("ascii").rstrip("=")


def decode_receipt_id(token: str) -> str | None:
    if not token or len(token) > 2000 or not re.fullmatch(r"[A-Za-z0-9_\-]+", token):
        return None
    pad = "=" * (-len(token) % 4)
    try:
        data = zlib.decompress(base64.urlsafe_b64decode(token + pad))
        text = data.decode("utf-8")
    except Exception:
        return None
    if not text.strip() or len(text) > MAX_TEXT_LEN + 20:
        return None
    return text


# --------------------------------------------------------------------- index
class Index:
    """시드 SQLite에서 한 번에 읽어 만드는 브랜드·카테고리·표면 언급 색인."""

    def __init__(self, conn: sqlite3.Connection):
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT WEEK_START FROM RUNS WHERE STATUS='completed' ORDER BY WEEK_START DESC LIMIT 1").fetchone()
        self.week = row["week_start"] if row else "2026-12-27"
        self.categories: dict[str, dict[str, Any]] = {}
        for r in conn.execute("SELECT key, name_ko, name_en, level, questions, brands, leaders_json FROM categories").fetchall():
            try:
                leaders = json.loads(r["leaders_json"] or "[]")
            except ValueError:
                leaders = []
            self.categories[r["key"]] = {
                "key": r["key"], "name": r["name_ko"] or r["key"], "name_en": r["name_en"] or "",
                "level": r["level"], "questions": r["questions"], "brands": r["brands"],
                "ranked": None, "_leaders": leaders,
            }
        # 추적 10개 카테고리는 TOP10 순위 스냅샷이 있다
        wrow = conn.execute("SELECT MAX(week_start) AS w FROM rankings").fetchone()
        rweek = wrow["w"] if wrow else None
        self.ranking_week = rweek
        if rweek:
            grouped: dict[str, list[dict]] = {}
            for r in conn.execute(
                "SELECT category_key, rank, entity_id, entity_name, entity_slug, score, previous_rank "
                "FROM rankings WHERE week_start = ? ORDER BY category_key, rank", (rweek,),
            ).fetchall():
                grouped.setdefault(r["category_key"], []).append({
                    "rank": r["rank"], "name": r["entity_name"] or "", "slug": r["entity_slug"] or "",
                    "id": r["entity_id"] or "", "score": float(r["score"] or 0.0),
                    "previous_rank": r["previous_rank"],
                })
            for k, items in grouped.items():
                cat = self.categories.setdefault(k, {"key": k, "name": k, "name_en": "", "level": None,
                                                     "questions": None, "brands": None,
                                                     "ranked": None, "_leaders": []})
                cat["ranked"] = items
        for k, cat in self.categories.items():
            if not cat["ranked"]:
                cat["ranked"] = [{
                    "rank": i + 1, "name": l.get("name") or "", "slug": l.get("slug") or "",
                    "id": l.get("id") or "", "score": float(l.get("score") or 0.0), "previous_rank": None,
                } for i, l in enumerate(cat["_leaders"])]
            ranked = cat["ranked"]
            cat["top3"] = ranked[:3]
            top1 = ranked[0] if ranked else None
            top2 = ranked[1] if len(ranked) > 1 else None
            cat["gap"] = round(top1["score"] - top2["score"], 2) if (top1 and top2) else None
            cat["gap_pct"] = (round(cat["gap"] / top1["score"] * 100, 2)
                              if (cat["gap"] is not None and top1 and top1["score"] > 0) else None)
            s3 = sum(x["score"] for x in cat["top3"])
            cat["dominance"] = (round(top1["score"] / s3 * 100, 1)
                                if (top1 and len(cat["top3"]) >= 2 and s3 > 0) else None)
            cat["photo"] = bool(cat["gap_pct"] is not None and cat["gap_pct"] < 1.0)
            cat["dominant"] = bool(cat["dominance"] is not None and cat["dominance"] >= 55.0)
        # 이번 주 1위 변동(flips) — 참고 표시용
        self.flips: dict[str, dict] = {}
        for r in conn.execute("SELECT * FROM flips WHERE week_start = ?", (self.week,)).fetchall():
            self.flips[r["category_key"]] = dict(r)
        # 브랜드 색인 (이름 기준으로 여러 카테고리 기록을 합침)
        self.brands: dict[str, dict[str, Any]] = {}
        for k, cat in self.categories.items():
            for entry in cat["ranked"]:
                name = entry["name"]
                if not name:
                    continue
                b = self.brands.setdefault(name, {"name": name, "slug": entry["slug"], "records": []})
                if not b["slug"] and entry["slug"]:
                    b["slug"] = entry["slug"]
                b["records"].append({
                    "category_key": k, "category_name": cat["name"], "rank": entry["rank"],
                    "score": entry["score"], "slug": entry["slug"] or b["slug"], "id": entry["id"],
                    "previous_rank": entry.get("previous_rank"),
                })
        for b in self.brands.values():
            b["records"].sort(key=lambda r: (r["rank"], -r["score"], r["category_key"]))
            b["top_rank"] = b["records"][0]["rank"]
        # 6개 브랜드 overview (질문별 4주 언급률 + 6개 AI 표면 언급 + 함께 언급 + 4주 추이)
        self.overviews: dict[str, dict[str, Any]] = {}
        self.overview_sources: dict[str, list[dict]] = {}
        for r in conn.execute("SELECT entity_id, slug, name, week_start, payload FROM entity_overviews").fetchall():
            try:
                payload = json.loads(r["payload"])
            except ValueError:
                continue
            questions = []
            for q in payload.get("questions") or []:
                questions.append({
                    "slug": q.get("slug"), "text": q.get("text") or "",
                    "inclusion_rate_4w": q.get("inclusion_rate_4w"), "mean_rank": q.get("mean_rank"),
                    "models": q.get("models") or [],
                })
            questions.sort(key=lambda q: (-(q.get("inclusion_rate_4w") or 0), q.get("mean_rank") or 99))
            co = [{"name": c.get("name") or "", "slug": c.get("slug") or "", "answers": c.get("answers")}
                  for c in (payload.get("co_mentions") or []) if c.get("name")]
            trend = []
            for t in payload.get("trend") or []:
                ck = (t.get("category") or {}).get("key")
                trend.append({"category_key": ck, "points": [
                    {"week_start": p.get("week_start"), "rank": p.get("rank")}
                    for p in (t.get("points") or [])]})
            ent = payload.get("entity") or {}
            self.overview_sources[r["name"]] = payload.get("sources") or []
            self.overviews[r["name"]] = {
                "entity_id": r["entity_id"], "slug": r["slug"] or "", "name": r["name"],
                "week_start": r["week_start"], "description": ent.get("description"),
                "questions": questions, "top_question": questions[0] if questions else None,
                "co_mentions": co, "trend": trend,
                "categories": payload.get("categories") or [],
                "score_summary": ent.get("score_summary") or {},
            }
        # v3: 실측 기준선·표면 지문·맹점 집계 (사전집계 테이블에서 읽고, 없으면 원문에서 즉석 계산)
        self.findings: dict[str, Any] = findings_mod.load_snapshot(conn, self.week)
        self.baselines: dict[str, dict[str, Any]] = findings_mod.load_baselines(conn, self.week)
        self.exclusive_by_question: dict[str, list[dict[str, Any]]] = {}
        try:
            for r in conn.execute("SELECT question_slug, entity_name, surfaces_seen, only_surface, rank_pos "
                                  "FROM exclusive_brands WHERE week_start = ?", (self.week,)).fetchall():
                self.exclusive_by_question.setdefault(r["question_slug"], []).append({
                    "entity_name": r["entity_name"], "surfaces_seen": r["surfaces_seen"],
                    "only_surface": r["only_surface"], "rank_pos": r["rank_pos"]})
        except sqlite3.OperationalError:
            pass
        # S4: 질문별 실제 AI 답변 원문 + 인용 출처 (question_results) — 최신 측정 주만 (이전 주 혼합 금지)
        self.question_results: dict[str, list[dict[str, Any]]] = {}
        try:
            qrows = conn.execute(
                "SELECT slug, question_text, week_start, model_id, model_name, response_text, "
                "entities_json, citations_json FROM question_results WHERE week_start = ? "
                "ORDER BY slug, model_id", (self.week,)).fetchall()
        except sqlite3.OperationalError:
            qrows = []
        for r in qrows:
            try:
                ents = json.loads(r["entities_json"] or "[]")
            except ValueError:
                ents = []
            try:
                cites = json.loads(r["citations_json"] or "[]")
            except ValueError:
                cites = []
            self.question_results.setdefault(r["slug"], []).append({
                "slug": r["slug"], "question_text": r["question_text"] or "", "week_start": r["week_start"],
                "model_id": r["model_id"] or "", "model_name": r["model_name"] or r["model_id"] or "",
                "response_text": r["response_text"] or "",
                "entities": [e.get("name") for e in ents if isinstance(e, dict) and e.get("name")],
                "citations": [c for c in cites if isinstance(c, dict)],
            })
        # v5 (S1): 질문별 「근거 원재료」 성분표 — question_results.citations 를 인용 행 단위로 집계
        self.citation_mix: dict[str, dict[str, Any]] = {}
        for _slug, _rows in self.question_results.items():
            _cites: list[dict[str, Any]] = []
            for _r in _rows:
                _cites.extend(_r.get("citations") or [])
            self.citation_mix[_slug] = findings_mod.citation_mix_for(_cites, max_titles=3)
        self.category_citation_domains: dict[str, list[str]] = {}
        try:
            for r in conn.execute("SELECT category_key, domain FROM category_citations "
                                  "ORDER BY category_key, responses DESC, domain").fetchall():
                self.category_citation_domains.setdefault(r["category_key"], []).append(r["domain"])
        except sqlite3.OperationalError:
            pass
        # 매칭용 변형 목록 (긴 변형부터)
        self.variant_list: list[tuple[str, str]] = []
        for name in self.brands:
            for v in _gen_variants(name):
                self.variant_list.append((v, name))
        for name in self.overviews:
            if name not in self.brands:
                for v in _gen_variants(name):
                    self.variant_list.append((v, name))
        self.variant_list.sort(key=lambda x: (-len(x[0]), x[0]))

    # ------------------------------------------------------------- matching
    def match(self, text: str) -> list[dict[str, Any]]:
        """본문에서 GenRank에 기록된 브랜드 이름을 찾아 원문 위치와 함께 돌려준다."""
        sq, pos = _squeeze_with_map(text)
        if not sq:
            return []
        cands: list[tuple[int, int, str, str, int, int]] = []
        for variant, name in self.variant_list:
            start = 0
            while True:
                i = sq.find(variant, start)
                if i < 0:
                    break
                j = i + len(variant)
                ostart, oend = pos[i], pos[j - 1] + 1
                if _boundary_ok(text, ostart, oend):
                    while oend < len(text) and text[oend] in ")]）":
                        oend += 1
                    cands.append((i, j, name, variant, ostart, oend))
                start = i + 1
        cands.sort(key=lambda c: (c[0], -(c[1] - c[0])))
        chosen: list[dict[str, Any]] = []
        last_end = -1
        used_spans: set[tuple[int, int]] = set()
        for i, j, name, variant, ostart, oend in cands:
            if i < last_end or (ostart, oend) in used_spans:
                continue
            used_spans.add((ostart, oend))
            chosen.append({
                "brand": name, "start": ostart, "end": oend,
                "surface": text[ostart:oend], "variant": variant,
            })
            last_end = j
        return chosen


# ------------------------------------------------------------------- scoring
def _lis_len(seq: list[int]) -> int:
    """가장 긴 증가 부분수열 길이 (텍스트 등장 순서와 GenRank 순위 순서의 일치도)."""
    tails: list[int] = []
    for x in seq:
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if tails[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        if lo == len(tails):
            tails.append(x)
        else:
            tails[lo] = x
    return len(tails)


def _co_mentioned(index: Index, a: str, b: str) -> bool:
    ov = index.overviews.get(a) or index.overviews.get(b)
    if not ov:
        return False
    names = {c["name"] for c in ov["co_mentions"]}
    return (b in names if a in index.overviews else a in names)


def _echo_category(index: Index, cat: dict[str, Any], pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """한 카테고리 안에서의 순열 복붙 지수와 근거 구성."""
    ranks = [p["rank"] for p in pairs]
    n = len(ranks)
    base = sum(RANK_POINTS.get(r, RANK_POINTS_TOP10 if r <= 10 else 0) for r in ranks)
    lis = _lis_len(ranks) if n else 0
    order_ratio = (lis / n) if n else 0.0
    order_bonus = round(24 * order_ratio) if n >= 2 else 0
    multi_bonus = 8 if n >= 3 else 0
    photo_bonus = 10 if (n >= 2 and ranks[0] == 1 and ranks[1] == 2 and cat["photo"]) else 0
    co_pairs = []
    if n >= 2:
        for a, b in zip(pairs, pairs[1:]):
            if _co_mentioned(index, a["brand"], b["brand"]):
                co_pairs.append((a["brand"], b["brand"]))
    co_bonus = 6 if co_pairs else 0
    raw = base + order_bonus + multi_bonus + photo_bonus + co_bonus
    parts = []
    parts.append(f"순위 점수 {base}")
    if n >= 2:
        parts.append(f"같은 순서 {lis}/{n} (+{order_bonus})")
    if multi_bonus:
        parts.append(f"3곳 이상 나열 (+{multi_bonus})")
    if photo_bonus:
        parts.append(f"1·2위 초박빙 {cat['gap']:.2f}점 차 (+{photo_bonus})")
    if co_bonus:
        parts.append(f"동시 언급 상위 쌍 (+{co_bonus})")
    return {
        "key": cat["key"], "name": cat["name"],
        "score": min(raw, ECHO_CAP), "raw": raw, "n": n,
        "pairs": [{"brand": p["brand"], "rank": p["rank"], "score": p["score"], "slug": p["slug"],
                   "brand_slug": p["slug"], "total": len(cat["ranked"])} for p in pairs],
        "lis": lis, "order_ratio": round(order_ratio, 3),
        "base": base, "order_bonus": order_bonus, "multi_bonus": multi_bonus,
        "photo_bonus": photo_bonus, "co_bonus": co_bonus, "co_pairs": co_pairs,
        "parts": parts,
        "gap": cat["gap"], "gap_pct": cat["gap_pct"], "dominance": cat["dominance"],
        "photo": cat["photo"], "dominant": cat["dominant"],
        "ranked": cat["ranked"], "top3": cat["top3"], "week": index.week,
    }


_DIGIT_BATCHIM = {"0": True, "1": True, "2": False, "3": True, "4": False, "5": False,
                  "6": True, "7": True, "8": True, "9": False}


def has_batchim(word: str) -> bool:
    """마지막 글자에 받침이 있는지 (조사 를/을, 가/이, 는/은 선택용)."""
    if not word:
        return False
    ch = word[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return _DIGIT_BATCHIM.get(ch, False)
    if ch.isascii() and ch.isalpha():
        # 영문으로 끝나는 이름은 한국어 발음 기준 받침이 있는 글자(엘·엠·엔)만 받침으로 본다
        # (Notion→엔 ✓, ipTIME BE3600plus→스 ✗, Spotify→이 ✗)
        return ch.lower() in "lmn"
    return False


def josa(word: str, vowel_form: str, consonant_form: str) -> str:
    return consonant_form if has_batchim(word) else vowel_form


def _stamp(echo: int, matched: int) -> dict[str, Any]:
    if matched == 0:
        return {"kind": "none", "label": "판별 불가", "score": 0, "css": "stamp-none"}
    if echo >= STAMP_SUSPECT:
        return {"kind": "suspect", "label": "AI 복붙 의심", "score": echo, "css": "stamp-suspect"}
    if echo >= STAMP_PARTIAL:
        return {"kind": "partial", "label": "일부 겹침", "score": echo, "css": "stamp-partial"}
    return {"kind": "natural", "label": "자연 추천", "score": echo, "css": "stamp-natural"}


def _question_keywords(text: str) -> set[str]:
    words = set(re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}", (text or "").lower()))
    return {w for w in words if w not in QUESTION_STOP}


# ------------------------------------------------ v3: provenance forensics helpers
def _best_question(index: "Index", res: dict[str, Any]) -> dict[str, Any] | None:
    """가장 잘 맞는 GenRank 질문 1개 (질문 키워드 겹침×2 + 응답 엔티티에 적출 브랜드 등장)."""
    rows_by_slug = index.question_results
    if not rows_by_slug:
        return None
    matched = [b for b in (res.get("brand_names") or []) if b]
    low = (res.get("text") or "").lower()
    mset = set(matched)
    best: tuple | None = None
    for slug, rows in rows_by_slug.items():
        if not rows:
            continue
        q_text = rows[0].get("question_text") or ""
        overlap = [k for k in sorted(_question_keywords(q_text)) if k in low]
        ent_hits = sorted({e for r in rows for e in r["entities"] if e in mset})
        if not overlap and not ent_hits:
            continue
        q_score = len(overlap) * 2 + len(ent_hits)
        key = (-q_score, slug)
        if best is None or key < best[0]:
            best = (key, {"slug": slug, "text": q_text, "score": q_score,
                          "overlap": overlap, "entity_hits": ent_hits})
    if best is None:
        return None
    out = best[1]
    out["baseline"] = index.baselines.get(out["slug"])
    return out


def baseline_verdict(index: "Index", res: dict[str, Any]) -> dict[str, Any]:
    """실측 기준선 대비 겹침 배수 판정 — A(문장↔카테고리 TOP3 Jaccard) ÷ B(질문별 6표면 TOP3 Jaccard 평균)."""
    cats = res.get("categories") or []
    if not cats:
        return {"available": False}
    best = cats[0]
    matched = [p["brand"] for p in best["pairs"][:3]]
    top3 = [r["name"] for r in best["top3"]]
    inter = set(matched) & set(top3)
    union = set(matched) | set(top3)
    a = (len(inter) / len(union)) if union else 0.0
    qmatch = _best_question(index, res)
    row = (qmatch["baseline"] if qmatch else None) or index.baselines.get("__all__") or {}
    b = float(row.get("top3_jaccard_mean") or 0.0)
    if b <= 0:
        b = float((index.findings or {}).get("top3_jaccard_mean") or 0.0)
    mult = (a / b) if b > 0 else None
    f = index.findings or {}
    q_stats = {
        "top1_unanimous": bool(row.get("top1_unanimous")),
        "top1_vote_hist": row.get("top1_vote_hist_json") or "{}",
        "cit_zero": bool(row.get("cit_zero")),
        "cit_intersection": row.get("cit_intersection") or 0,
        "cit_union_size": row.get("cit_union_size") or 0,
        "blindspot_surfaces": row.get("blindspot_surfaces"),
        "blindspot_zero": bool(row.get("blindspot_zero")),
        "cond_blind_n": row.get("cond_blind_n"),
        "cond_price_n": row.get("cond_price_n"),
        "cond_taste_n": row.get("cond_taste_n"),
        "cond_use_n": row.get("cond_use_n"),
        "n_answers": row.get("n_answers") or 0,
    }
    return {"available": True, "category_key": best["key"], "category_name": best["name"],
            "matched": matched, "top3": top3, "a": round(a, 4), "b": round(b, 4),
            "inter_n": len(inter), "union_n": len(union),
            "mult": round(mult, 2) if mult is not None else None, "baseline": row,
            "question": qmatch, "question_matched": bool(qmatch),
            "question_slug": qmatch["slug"] if qmatch else None,
            "question_text": qmatch["text"] if qmatch else None,
            "question_score": qmatch["score"] if qmatch else 0,
            "q_stats": q_stats,
            "top1_unanimous_rate": f.get("top1_unanimous_rate", 0.0),
            "top1_all_different_count": f.get("top1_all_different_count"),
            "top1_all_different_rate": f.get("top1_all_different_rate", 0.0),
            "no_majority_rate": f.get("no_majority_rate", 0.0),
            "cit_zero_questions": f.get("cit_zero_questions"),
            "cit_questions": f.get("cit_questions"),
            "cit_union_mean": f.get("cit_union_mean", 0.0),
            "top3_jaccard_mean": f.get("top3_jaccard_mean", 0.0)}


def surface_fingerprint(index: "Index", text: str, res: dict[str, Any]) -> dict[str, Any]:
    """3단 표면 지문(하드 → 복합 양식 → 단일 표면 독점 브랜드) + 실측 출현율 · 신뢰도(확정/유력/참고)."""
    f = index.findings or {}
    model_names = f.get("model_names") or {}
    fps = f.get("fingerprints") or {}
    matches = findings_mod.match_fingerprints(text)
    for m in matches:
        rec = (fps.get(m["model_id"]) or {}).get(m["pattern"]) or {}
        m["hits"] = rec.get("hits", 0)
        m["n"] = rec.get("n_answers", 0)
        m["rate"] = rec.get("rate", 0.0)
    hard = [m for m in matches if m["tier"] == "hard"]
    complex_ = [m for m in matches if m["tier"] == "complex"]
    tier = confidence = None
    chosen: list[dict[str, Any]] = []
    if hard:
        hard.sort(key=lambda m: (-m["rate"], m["pattern"]))
        chosen, tier, confidence = hard, "hard", "확정"
    elif complex_:
        complex_.sort(key=lambda m: (-m["rate"], m["pattern"]))
        chosen, tier, confidence = complex_, "complex", "유력"
    if chosen:
        top = chosen[0]
        mid = top["model_id"]
        same_model = [m for m in chosen if m["model_id"] == mid]
        surface_name = model_names.get(mid) or findings_mod.MODEL_NAMES.get(mid, mid)
        evidence = []
        for m in same_model[:2]:
            evidence.append(f"{m['label']} — {surface_name} {m['hits']}/{m['n']}답변({round(m['rate'] * 100)}%)에서 확인")
        return {"available": True, "tier": tier, "confidence": confidence, "model_id": mid,
                "surface_name": surface_name, "patterns": [m["pattern"] for m in same_model],
                "hits": top["hits"], "n": top["n"], "rate": top["rate"],
                "stamp_label": f"원산지 {confidence}", "stamp_surface": surface_name,
                "evidence": evidence, "line": f"{surface_name} — {evidence[0]}"}
    # 3단: 매칭 질문의 TOP3에 단 한 표면에서만 오른 브랜드
    qmatch = _best_question(index, res)
    matched_brands = set(b for b in (res.get("brand_names") or []) if b)
    if qmatch:
        exc = index.exclusive_by_question.get(qmatch["slug"]) or []
        hit = [e for e in exc if e.get("only_surface") and e["entity_name"] in matched_brands]
        if hit:
            cnt = Counter(e["only_surface"] for e in hit)
            mid = cnt.most_common(1)[0][0]
            surface_name = model_names.get(mid) or findings_mod.MODEL_NAMES.get(mid, mid)
            brands = [e["entity_name"] for e in hit if e["only_surface"] == mid][:2]
            share = f.get("top3_single_surface_share", 0.0)
            ev = (f"‘{' · '.join(brands)}’ — 이 질문 TOP3에 {surface_name} 한 곳에만 오른 이름"
                  f" (전체 TOP3 이름의 {round(share * 100, 1):g}%가 단일 표면 전용)")
            return {"available": True, "tier": "exclusive", "confidence": "참고", "model_id": mid,
                    "surface_name": surface_name, "patterns": ["exclusive_brand"],
                    "hits": len(brands), "n": None, "rate": None,
                    "stamp_label": "원산지 참고", "stamp_surface": surface_name,
                    "evidence": [ev], "line": ev}
    line = ("지문 미검출 — 실측 기준선 대조만 "
            f"(6표면 1위 완전 합의 {round(f.get('top1_unanimous_rate', 0) * 100, 1):g}% · "
            f"TOP3 이름 {round(f.get('top3_single_surface_share', 0) * 100, 1):g}%는 한 표면에만)")
    return {"available": False, "tier": "none", "confidence": "", "model_id": None,
            "surface_name": None, "patterns": [], "hits": 0, "n": None, "rate": None,
            "stamp_label": "지문 미검출", "stamp_surface": "", "evidence": [line], "line": line}


def blindspot_line(index: "Index", res: dict[str, Any]) -> dict[str, Any]:
    """AI 맹점 경보 — 매칭 질문의 6표면 중 단점·주의·아쉬·한계·부족 언급 표면 수(없는 단점을 지어내지 않음)."""
    f = index.findings or {}
    any_rate = float(f.get("blindspot_any_rate") or 0.0)
    n_ans = f.get("n_responses") or 0
    qmatch = _best_question(index, res)
    row = qmatch.get("baseline") if qmatch else None
    if row is not None:
        k = int(row.get("blindspot_surfaces") or 0)
        slug, q_text = qmatch["slug"], qmatch["text"]
        if k == 0:
            line = ("AI 맹점 경보: 이 질문 6개 AI 답변 중 단점·주의·아쉬·한계·부족 언급 0건"
                    f"(전체 {n_ans}답변 평균 {round(any_rate * 100, 1):g}%) — "
                    "내 예산·용도는 묻지 않은 추천입니다.")
            return {"kind": "zero", "question_slug": slug, "question_text": q_text, "k": 0, "line": line}
        miss = max(0, 6 - k)
        line = (f"AI 맹점: 6개 AI 중 {miss}곳이 단점·주의·아쉬·한계·부족을 한 마디도 안 꺼냄"
                f"(전체 {n_ans}답변 평균 {round(any_rate * 100, 1):g}%).")
        return {"kind": "some", "question_slug": slug, "question_text": q_text, "k": k, "line": line}
    line = (f"AI 답변 {n_ans}개 중 단점·주의·아쉬·한계·부족 언급은 {round(any_rate * 100, 1):g}% — "
            f"맹점 질문 {f.get('blindspot_zero_questions')}/{f.get('n_questions')}건.")
    return {"kind": "global", "question_slug": None, "question_text": None, "k": None, "line": line}


_COMMUNITY_DOMAINS = ("reddit.com", "clien.net", "a-ha.io", "dcinside.com", "quora.com")


# ------------------------------------------- v4: 「AI 맹점 채우기」 2-turn loop helpers
COND_ORDER = ("blind", "price", "taste", "use")
COND_COL = {"blind": "cond_blind_n", "price": "cond_price_n", "taste": "cond_taste_n", "use": "cond_use_n"}
COND_LABEL = {"blind": "단점·주의", "price": "가격·예산", "taste": "취향", "use": "용도"}
COND_BASIS_LABEL = {"blind": "단점", "price": "가격", "taste": "취향", "use": "용도"}
# Reply text scan — same terms as the AI answer counts (fact scan only, never a verdict)
REPLY_TERMS = {"blind": tuple(findings_mod.BLIND_TERMS), "price": ("가격", "예산", "비용"),
               "taste": ("취향",), "use": ("용도",)}
ASK_TEMPLATES = {
    "blind": "이거 단점은 없어? 실제로 써본 사람 후기엔 어때?",
    "price": "가격대랑 유지비는 얼마야?",
    "taste": "내 취향(예: 디자인·향·크기)에도 맞을까?",
    "use": "내 용도(예: 출퇴근·집에서 쓰기)에도 맞을까?",
}
ASK_FALLBACKS = ("그 추천은 직접 검색해서 찾으신 건가요, AI한테 물어본 건가요?",
                 "직접 써보신 기간은 얼마나 되나요?",
                 "지금 쓰는 제품 중 바꾸고 싶은 점이 있나요?")


def _cond_counts_from_rows(rows: list[dict[str, Any]] | None) -> tuple[dict[str, int], int]:
    texts = [(r.get("response_text") or "") for r in (rows or [])]
    return ({
        "blind": sum(1 for t in texts if any(w in t for w in findings_mod.BLIND_TERMS)),
        "price": sum(1 for t in texts if "가격" in t),
        "taste": sum(1 for t in texts if "취향" in t),
        "use": sum(1 for t in texts if "용도" in t),
    }, len(texts))


def question_conditions(index: "Index", slug: str | None) -> dict[str, Any]:
    """Measured condition-word counts (단점·가격·취향·용도, n/6 surfaces) for the matched question — 0 API calls."""
    if not slug or slug == "__all__":
        return {"available": False}
    row = index.baselines.get(slug)
    rows = index.question_results.get(slug) or []
    if not row and not rows:
        return {"available": False}
    counts: dict[str, int | None] = {}
    n = int((row or {}).get("n_answers") or len(rows) or 0)
    for k in COND_ORDER:
        v = (row or {}).get(COND_COL[k])
        counts[k] = int(v) if isinstance(v, (int, float)) else None
    if any(counts[k] is None for k in COND_ORDER) and rows:
        fb, n_rows = _cond_counts_from_rows(rows)
        for k in COND_ORDER:
            if counts[k] is None:
                counts[k] = fb[k]
        n = n or n_rows
    question = (row or {}).get("question_text") or (rows[0].get("question_text") if rows else "") or ""
    return {"available": bool(n) and any(counts[k] is not None for k in COND_ORDER),
            "slug": slug, "question": question, "n_answers": n, "counts": counts,
            "missing": missing_conditions(counts, n)}


def missing_conditions(counts: dict[str, Any], n: int) -> list[str]:
    """Conditions the question's AI answers barely covered (at most 1 of n surfaces) — in fixed order."""
    if not counts or not n:
        return []
    out = []
    for k in COND_ORDER:
        v = counts.get(k)
        if v is not None and int(v) <= 1:
            out.append(k)
    return out


def blind_ask(index: "Index", res: dict[str, Any]) -> dict[str, Any]:
    """3-line follow-up built from what this question's 6 AI answers left out (falls back to standard follow-ups)."""
    cond = res.get("conditions") or {}
    follow = list(res.get("follow_ups") or [])
    if not cond.get("available"):
        return {"available": False, "lines": follow[:3], "basis": "", "missing": []}
    counts = cond.get("counts") or {}
    n = int(cond.get("n_answers") or 0)
    missing = list(cond.get("missing") or [])
    cnt_txt = " · ".join(f"{COND_BASIS_LABEL[k]} {counts[k]}/{n}" for k in COND_ORDER if counts.get(k) is not None)
    if not missing:
        basis = (f"이 질문 {n}개 AI 답변이 단점·가격·취향·용도를 모두 언급 ({cnt_txt}) — "
                 "표준 되묻기 3줄을 씁니다.")
        return {"available": True, "lines": follow[:3], "basis": basis, "missing": []}
    lines: list[str] = [ASK_TEMPLATES[k] for k in missing[:3]]
    for q in follow:
        if len(lines) >= 3:
            break
        if q not in lines:
            lines.append(q)
    for q in ASK_FALLBACKS:
        if len(lines) >= 3:
            break
        if q not in lines:
            lines.append(q)
    miss_txt = "·".join(COND_BASIS_LABEL[k] for k in missing[:3])
    basis = (f"이 질문 {n}개 AI 중 {cnt_txt} — 친구에게 {miss_txt}"
             f"{josa(COND_BASIS_LABEL[missing[-1]], '를', '을')} 되물어 빈칸을 채우세요.")
    return {"available": True, "lines": lines[:3], "basis": basis, "missing": missing}


def reply_condition_check(reply_text: str, conditions: dict[str, Any] | None) -> dict[str, Any]:
    """Fact-only scan of a friend's reply against the question's measured condition counts.

    Reports only whether 단점·주의 / 가격·예산 / 취향 / 용도 words appear in the reply and how many of the
    question's AI answers mentioned them. Never decides whether the reply was copied.
    """
    text = reply_text or ""
    reply = {k: any(w in text for w in REPLY_TERMS[k]) for k in COND_ORDER}
    cond = conditions or {}
    counts = cond.get("counts") or {}
    ai = {k: (int(counts[k]) if isinstance(counts.get(k), (int, float)) else None) for k in COND_ORDER}
    return {
        "available": bool(cond.get("available")),
        "question": cond.get("question") or "",
        "n_answers": int(cond.get("n_answers") or 0),
        "reply": reply, "ai": ai,
        "filled": [k for k in COND_ORDER if reply[k]],
        "missing": [k for k in COND_ORDER if not reply[k]],
    }


def citation_character(domain: str, title: str = "", brands: list[dict[str, Any]] | None = None) -> str:
    """인용 출처 성격 태그 1개 — 자사 플랫폼 · 순환 인용 · 커뮤니티 · 공식 · 리스트클 · 기타 출처."""
    d = (domain or "").strip().lower()
    if d.startswith("www."):
        d = d[4:]
    if not d:
        return "기타 출처"
    if d == "genrank.com" or d.endswith(".genrank.com"):
        return "순환 인용"
    if (d.endswith("naver.com") or d.endswith("naver.me") or d.endswith("google.com")
            or d.endswith("google.co.kr") or d == "youtube.com" or d.endswith(".youtube.com")):
        return "자사 플랫폼"
    if any(d == c or d.endswith("." + c) for c in _COMMUNITY_DOMAINS):
        return "커뮤니티"
    tl = (title or "").lower()
    if any(w in tl for w in findings_mod.LISTICLE_WORDS):
        return "리스트클"
    for b in brands or []:
        slug = (b.get("slug") or "").lower()
        tok = slug.split("-")[0] if slug else ""
        if len(tok) >= 3 and tok.isascii() and tok in d:
            return "공식"
    return "기타 출처"


def _fingerprint(index: Index, brand_names: list[str], text: str) -> dict[str, Any]:
    """6개 AI 표면 중 언급률이 가장 높은 표면 '한 줄'만 고른다 (비교표 아님)."""
    have = [b for b in brand_names if b in index.overviews]
    if not have:
        return {"available": False,
                "line": "표면 지문 확인 불가 — 6개 AI 표면 언급 기록(overview)이 있는 브랜드가 아니에요. 순위 겹침만으로 판정했어요.",
                "question_line": "", "surface": None, "brands": []}
    per_brand: dict[str, dict[str, list[int]]] = {}
    for b in have:
        agg = {sid: [0, 0] for sid, _ in SURFACES}
        for q in index.overviews[b]["questions"]:
            for m in q.get("models") or []:
                sid = m.get("model_id")
                if sid in agg:
                    agg[sid][0] += int(m.get("mentions") or 0)
                    agg[sid][1] += int(m.get("trials") or 0)
        per_brand[b] = agg
    rows = []
    for idx, (sid, name) in enumerate(SURFACES):
        men = sum(per_brand[b][sid][0] for b in have)
        tri = sum(per_brand[b][sid][1] for b in have)
        ratio = (men / tri) if tri else 0.0
        rows.append({"id": sid, "name": name, "mentions": men, "trials": tri, "ratio": ratio, "order": idx})
    best_ratio = max(r["ratio"] for r in rows)
    tied = [r for r in rows if abs(r["ratio"] - best_ratio) < 1e-9 and r["trials"] > 0]
    tied.sort(key=lambda r: r["order"])
    best = tied[0] if tied else rows[0]
    brand_bits = []
    for b in have[:2]:
        men, tri = per_brand[b][best["id"]]
        brand_bits.append(f"{b} {men}/{tri}")
    more = f" 외 {len(have) - 2}곳" if len(have) > 2 else ""
    ratio_txt = f"{round(best['ratio'] * 100)}%"
    if len(have) == 1:
        line = (f"가장 닮은 말투: {best['name']} — {have[0]}{josa(have[0], '가', '이')} "
                f"{best['trials']}번 언급 기회 중 {best['mentions']}번({ratio_txt}) 나온 표면")
    else:
        line = (f"가장 닮은 말투: {best['name']} — {(' · '.join(brand_bits))}{more} "
                f"합산 {best['mentions']}/{best['trials']}회 언급({ratio_txt})")
    if len(tied) > 1:
        line += f" · {len(tied)}개 표면 공동 1위"
    # 질문 문구 일치 (overview 최상위 질문 키워드가 본문에 실제로 등장할 때만)
    q_line = ""
    q_slug = q_text = q_brand = None
    for b in have:
        q = index.overviews[b]["top_question"]
        if not q:
            continue
        kws = _question_keywords(q["text"])
        hit = sorted(w for w in kws if w in text.lower())
        if hit and (q.get("inclusion_rate_4w") or 0) >= 0.3:
            q_line = (f"질문 일치: ‘{q['text']}’ — {b} 4주 언급률 "
                      f"{round((q.get('inclusion_rate_4w') or 0) * 100, 1):g}% (본문 키워드: {', '.join(hit[:2])})")
            q_slug, q_text, q_brand = q.get("slug"), q["text"], b
            break
    return {"available": True, "line": line, "question_line": q_line,
            "question_slug": q_slug, "question_text": q_text, "question_brand": q_brand,
            "surface": best["name"], "ratio": round(best["ratio"], 3),
            "mentions": best["mentions"], "trials": best["trials"],
            "tied": [t["name"] for t in tied] if len(tied) > 1 else [],
            "brands": have}


def _alerts(index: Index, brand_names: list[str], matched_set: set[str]) -> list[dict[str, Any]]:
    """경보 배지 — 실제 보유 데이터에서만 만든다."""
    badges: list[dict[str, Any]] = []
    seen: set[tuple] = set()

    def add(kind: str, label: str, text: str, *, cat_key: str | None = None, brand: str | None = None,
            detail: str = "") -> None:
        key = (kind, cat_key or brand or text)
        if key in seen or len(badges) >= 6:
            return
        seen.add(key)
        badges.append({"kind": kind, "label": label, "text": text, "cat_key": cat_key,
                       "brand": brand, "detail": detail})

    for brand in brand_names:
        b = index.brands.get(brand)
        if b:
            recs = b["records"]
            if len(recs) >= 2:
                firsts = sum(1 for r in recs if r["rank"] == 1)
                txt = f"{brand} — {len(recs)}개 분야 TOP3"
                if firsts:
                    txt += f" · {firsts}개 분야 1위"
                add("multi", "문어발", txt, brand=brand,
                    detail=" · ".join(f"{r['category_name']}({r['rank']}위)" for r in recs[:4]))
            for r in recs:
                cat = index.categories[r["category_key"]]
                if cat["photo"] and r["rank"] <= 2:
                    add("photo", "초박빙",
                        f"{cat['name']} 1·2위 {cat['gap']:.2f}점 차 ({cat['gap_pct']:.2f}%)",
                        cat_key=cat["key"],
                        detail=f"1위 {cat['ranked'][0]['name']} {cat['ranked'][0]['score']:.3f} · "
                               f"2위 {cat['ranked'][1]['name']} {cat['ranked'][1]['score']:.3f}")
                if r["rank"] == 1 and cat["dominant"]:
                    add("dominant", "독주",
                        f"{brand} {cat['dominance']:.1f}% — {cat['name']} 상위 3곳 점수의 1위 점유율",
                        cat_key=cat["key"], brand=brand,
                        detail=f"1위 {cat['ranked'][0]['score']:.2f} vs 2위 {cat['ranked'][1]['score']:.2f}")
            ov = index.overviews.get(brand)
            if ov and ov["top_question"] and (ov["top_question"].get("inclusion_rate_4w") or 0) >= 0.9:
                q = ov["top_question"]
                add("single", "질문 하나 독식",
                    f"{brand} — ‘{q['text']}’ AI 답변 {round(q['inclusion_rate_4w'] * 100, 1):g}%가 언급",
                    brand=brand, detail=f"최근 4주 · 평균 {q.get('mean_rank')}위")
    return badges


def _follow_ups(result: dict[str, Any], index: Index) -> list[str]:
    out: list[str] = []

    def add(q: str) -> None:
        q = q.strip()
        if q and q not in out:
            out.append(q)

    cats = result["categories"]
    best = cats[0] if cats else None
    if best and best["photo_bonus"]:
        add(f"‘{best['name']}’ AI 추천 1·2위 차이가 {best['gap']:.2f}점({best['gap_pct']:.2f}%)뿐이던데, 둘 다 써보고 고르신 건가요?")
    for b in result["brands"]:
        ov = b["overview"]
        if ov and ov["top_question"] and (ov["top_question"].get("inclusion_rate_4w") or 0) >= 0.5:
            q = ov["top_question"]
            pct_txt = f"{round(q['inclusion_rate_4w'] * 100, 1):g}%"
            add(f"‘{q['text']}’ 질문의 AI 답변 {pct_txt}가 {b['name']}{josa(b['name'], '를', '을')} 언급했는데, "
                f"직접 써보고 추천하시는 건가요?")
            break
    mentioned = {b["name"] for b in result["brands"]}
    for b in result["brands"]:
        ov = b["overview"]
        if not ov:
            continue
        alt = next((c for c in ov["co_mentions"] if c["name"] not in mentioned), None)
        if alt:
            add(f"함께 언급 1위인 {alt['name']}와 비교해 보셨나요?")
            break
    for badge in result["alerts"]:
        if badge["kind"] == "dominant" and badge.get("brand"):
            dom = next((c["dominance"] for c in cats if c["key"] == badge["cat_key"]), None)
            if dom:
                add(f"{badge['brand']}{josa(badge['brand'], '가', '이')} {badge['label']} 수준"
                    f"(상위 3곳의 {dom:.1f}%)인데, 다른 곳도 비교해 보셨어요?")
                break
    for badge in result["alerts"]:
        if badge["kind"] == "multi" and badge.get("brand"):
            b = index.brands[badge["brand"]]
            add(f"{badge['brand']}{josa(badge['brand'], '는', '은')} {len(b['records'])}개 분야에서 TOP3인데, "
                f"어느 분야에서 직접 써보셨나요?")
            break
    if best and best["pairs"]:
        mentioned_cat = {p["brand"] for p in best["pairs"]}
        alt = next((r for r in best["ranked"] if r["name"] not in mentioned_cat), None)
        if alt:
            first_brand = best["pairs"][0]["brand"]
            add(f"‘{best['name']}’ {alt['rank']}위 {alt['name']} 대신 {first_brand}{josa(first_brand, '를', '을')} "
                f"고른 기준이 뭐예요?")
    if result["brands"]:
        nb = result['brands'][0]['name']
        add(f"{nb}{josa(nb, '를', '을')} 추천하시는 이유를 실제 사용 기간·용도·아쉬운 점 한 가지로 말씀해 주세요.")
    add("그 추천은 직접 검색해서 찾으신 건가요, AI한테 물어본 건가요?")
    add("직접 써보신 기간은 얼마나 되나요?")
    add("지금 쓰는 제품 중 바꾸고 싶은 점이 있나요?")
    return out[:3]


def _alternatives(index: Index, brand_names: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    mentioned = set(brand_names)
    for brand in brand_names:
        ov = index.overviews.get(brand)
        co = []
        if ov:
            for c in ov["co_mentions"][:5]:
                if c["name"] in mentioned:
                    continue
                co.append({"name": c["name"], "slug": c["slug"], "note": "함께 언급"})
        cat_alts: list[dict[str, Any]] = []
        b = index.brands.get(brand)
        if b and b["records"]:
            rec = b["records"][0]
            cat = index.categories[rec["category_key"]]
            for r in cat["ranked"]:
                if r["name"] in mentioned or len(cat_alts) >= 4:
                    continue
                cat_alts.append({"name": r["name"], "slug": r["slug"], "rank": r["rank"],
                                 "score": r["score"], "cat_key": cat["key"], "cat_name": cat["name"],
                                 "note": f"{cat['name']} {r['rank']}위"})
        if co or cat_alts:
            out.append({"brand": brand, "co": co, "cat_alts": cat_alts})
    return out


# ------------------------------------------------------------------ analyze
def analyze(index: Index, text: str) -> dict[str, Any]:
    text = (text or "").strip()
    matches = index.match(text)

    # 텍스트 등장 순서대로 브랜드 중복 제거
    brand_names: list[str] = []
    first_match: dict[str, dict[str, Any]] = {}
    for m in matches:
        if m["brand"] not in first_match:
            first_match[m["brand"]] = m
            brand_names.append(m["brand"])

    # 카테고리별로 (브랜드, 순위) 묶기
    per_cat: dict[str, list[dict[str, Any]]] = {}
    brand_records: dict[str, list[dict[str, Any]]] = {}
    for brand in brand_names:
        b = index.brands.get(brand)
        if b:
            brand_records[brand] = b["records"]
            for rec in b["records"]:
                per_cat.setdefault(rec["category_key"], []).append({
                    "brand": brand, "rank": rec["rank"], "score": rec["score"],
                    "slug": rec["slug"], "category_key": rec["category_key"], "category_name": rec["category_name"],
                })
        elif brand in index.overviews:
            # overview에만 있는 브랜드(색인이 다른 경우) — 카테고리 기록 없음
            brand_records[brand] = []

    cat_scores: list[dict[str, Any]] = []
    for key, pairs in per_cat.items():
        cat = index.categories.get(key)
        if not cat:
            continue
        # 같은 브랜드가 같은 카테고리에 한 번만 (텍스트 순서 유지)
        seen_b: set[str] = set()
        ordered = []
        for p in pairs:
            if p["brand"] in seen_b:
                continue
            seen_b.add(p["brand"])
            ordered.append(p)
        detail = _echo_category(index, cat, ordered)
        cat_scores.append(detail)
    cat_scores.sort(key=lambda c: (-c["score"], -c["n"], c["key"]))

    if cat_scores:
        echo = cat_scores[0]["score"]
        if len(cat_scores) > 1:
            echo += round(0.10 * cat_scores[1]["score"] + 0.05 * (cat_scores[2]["score"] if len(cat_scores) > 2 else 0))
        echo = min(ECHO_CAP, echo)
    else:
        echo = 0
    stamp = _stamp(echo, len(brand_names))

    brands_out = []
    for brand in brand_names:
        recs = brand_records.get(brand) or []
        m = first_match[brand]
        ov = index.overviews.get(brand)
        primary = recs[0] if recs else None
        brands_out.append({
            "name": brand, "surface": m["surface"], "start": m["start"], "end": m["end"],
            "slug": (primary["slug"] if primary else (ov["slug"] if ov else "")),
            "top_rank": primary["rank"] if primary else None,
            "primary": primary,
            "records": recs,
            "movement": movement(index, brand, primary, index.week) if primary else None,
            "overview": ({"slug": ov["slug"], "top_question": ov["top_question"],
                          "co_mentions": ov["co_mentions"], "week_start": ov["week_start"]}
                         if ov else None),
        })

    result: dict[str, Any] = {
        "text": text,
        "id": encode_receipt_id(text) if text else "",
        "week": index.week,
        "matches": matches,
        "brands": brands_out,
        "brand_names": brand_names,
        "categories": cat_scores,
        "echo": echo,
        "stamp": stamp,
        "alerts": _alerts(index, brand_names, set(brand_names)) if brand_names else [],
        "fingerprint": _fingerprint(index, brand_names, text),
        "alternatives": _alternatives(index, brand_names) if brand_names else [],
        "matched_count": len(brand_names),
    }
    result["follow_ups"] = _follow_ups(result, index)
    result["verdict"] = baseline_verdict(index, result)
    result["ai_excerpt"] = pick_ai_excerpt(index, result, index.week,
                                           prefer_slug=(result["verdict"] or {}).get("question_slug"))
    result["origin"] = surface_fingerprint(index, text, result)
    result["blindspot"] = blindspot_line(index, result)
    # v5 (S2): 「근거 원재료」 성분표 — 매칭 질문이 있고 인용 행이 있을 때만(전체 집계로 메우지 않음)
    _v = result["verdict"] or {}
    _mix_slug = _v.get("question_slug") if _v.get("question_matched") else None
    _mix = index.citation_mix.get(_mix_slug) if _mix_slug else None
    if _mix and _mix.get("n"):
        result["origin_mix"] = {**_mix, "slug": _mix_slug, "question_text": _v.get("question_text") or ""}
    else:
        result["origin_mix"] = None
    # v4: matched question's measured condition counts → 「AI 맹점 채우기」 되묻기 3줄
    v_slug = (result["verdict"] or {}).get("question_slug") if (result["verdict"] or {}).get("question_matched") else None
    result["conditions"] = question_conditions(index, v_slug)
    result["blind_ask"] = blind_ask(index, result)
    f = index.findings or {}
    result["corpus"] = {
        "n_questions": len(index.question_results),
        "n_responses": sum(len(v) for v in index.question_results.values()),
        "top1_unanimous_rate": f.get("top1_unanimous_rate", 0.0),
        "top1_all_different_count": f.get("top1_all_different_count"),
        "top1_all_different_rate": f.get("top1_all_different_rate", 0.0),
        "top3_single_surface_share": f.get("top3_single_surface_share", 0.0),
        "cit_zero_questions": f.get("cit_zero_questions"),
        "cit_questions": f.get("cit_questions"),
        "cit_union_mean": f.get("cit_union_mean", 0.0),
        "listcle_share": f.get("listcle_share", 0.0),
        "weekly_movement_rate": f.get("weekly_movement_rate", 0.0),
        "weekly_top1_flips": f.get("weekly_top1_flips"),
        "weekly_categories": f.get("weekly_categories"),
        "blindspot_any_rate": f.get("blindspot_any_rate", 0.0),
        "blindspot_zero_questions": f.get("blindspot_zero_questions"),
        "blindspot_zero_rate": f.get("blindspot_zero_rate", 0.0),
        # v5: citation-row material mix (one denominator across every front page)
        "cit_rows_total": f.get("cit_rows_total", 0),
        "cit_rows_listicle": f.get("cit_rows_listicle", 0),
        "cit_rows_listicle_share": f.get("cit_rows_listicle_share", 0.0),
        "cit_rows_naver": f.get("cit_rows_naver", 0),
        "cit_rows_naver_share": f.get("cit_rows_naver_share", 0.0),
        "cit_rows_public": f.get("cit_rows_public", 0),
        "cit_rows_public_share": f.get("cit_rows_public_share", 0.0),
        "cit_rows_public_zero_q": f.get("cit_rows_public_zero_q", 0),
        "cit_rows_listicle_half_q": f.get("cit_rows_listicle_half_q", 0),
    }
    memo = None
    for b in brand_names:
        memo = co_mention_memo(index, b, index.week)
        if memo:
            break
    result["co_memo"] = memo
    return result


def vault_payload(res: dict[str, Any], *, reply_checked: bool = False) -> dict[str, Any]:
    """Data saved to localStorage '내 검거함' by [검거함에 보관] (text only, never sent to the server).

    v5 (S4): also carries what the personal baseline needs — origin stamp tier/confidence (확정/유력/참고)
    and whether this receipt came from the friend-reply blindspot check (답장 보강 확인).
    """
    items = []
    for b in res.get("brands") or []:
        p = b.get("primary")
        if not p or p.get("rank") is None:
            continue
        items.append({"name": b["name"], "cat_key": p["category_key"], "cat_name": p["category_name"],
                      "rank": p["rank"], "score": round(float(p["score"]), 2)})
    text = " ".join((res.get("text") or "").split())
    snapshot = [{"brand": it["name"], "rank": it["rank"], "cat": it["cat_key"], "score": it["score"]}
                for it in items[:6]]
    origin = res.get("origin") or {}
    return {"token": res.get("id") or "", "preview": text[:40], "saved_week": res.get("week") or "",
            "items": items[:6], "brand_snapshot": snapshot, "url": f"/r/{res.get('id') or ''}",
            "origin_tier": origin.get("tier") or "none",
            "origin_confidence": origin.get("confidence") or "",
            "reply_checked": bool(reply_checked)}


# ------------------------------------------------- S2/S4 read helpers
EXCERPT_MAX = 120
EXCERPT_HINTS = ("추천", "가성비", "쿠션", "무게", "지원", "배터리", "가격", "원", "g", "mm")


def _prev_week(week: str) -> str:
    try:
        return (date.fromisoformat(week) - timedelta(days=7)).isoformat()
    except ValueError:
        return ""


def movement(index: Index, brand: str, record: dict[str, Any], week: str) -> dict[str, Any] | None:
    """추천 유통기한 배지 — previous_rank · flips · 4주 trend, 실제 데이터가 있을 때만.

    Badge kinds (all fact statements, no verdict):
      flip  : 이번 주 1위 교체 — 지난 측정 주 {prev} → {brand}
      shift : 추천 유통기한 — 지난 측정 주(YYYY-MM-DD) {prev}위 → 이번 주 {rank}위 ▲n/▼n
      trend : 최근 4주 8→5→3→1
    """
    if not record:
        return None
    out: dict[str, Any] = {}
    cat_key = record.get("category_key")
    flip = index.flips.get(cat_key) if cat_key else None
    if flip and flip.get("new_leader_name") == brand:
        out["flip"] = f"이번 주 1위 교체 — 지난 측정 주 {flip.get('prev_leader_name') or '신규'} → {brand}"
    else:
        prev = record.get("previous_rank")
        rank = record.get("rank")
        if prev is not None and rank is not None and prev != rank:
            delta = int(prev) - int(rank)
            arrow = f"▲{delta}" if delta > 0 else f"▼{-delta}"
            out["shift"] = (f"추천 유통기한 — 지난 측정 주({_prev_week(week)}) {prev}위 → "
                            f"이번 주 {rank}위 {arrow}")
    ov = index.overviews.get(brand)
    if ov and cat_key:
        for t in ov["trend"]:
            if t.get("category_key") == cat_key:
                ranks = [p["rank"] for p in (t.get("points") or []) if p.get("rank") is not None]
                if len(ranks) >= 2:
                    out["trend"] = "최근 4주 " + "→".join(str(r) for r in ranks)
                break
    return out or None


def co_mention_memo(index: Index, brand: str, week: str) -> dict[str, Any] | None:
    """후속 답장 대조 메모(동시언급 확인) — overview co_mentions 1위, 관찰 사실만."""
    ov = index.overviews.get(brand)
    if not ov or not ov.get("co_mentions"):
        return None
    top = ov["co_mentions"][0]
    if not top.get("name"):
        return None
    n = top.get("answers")
    return {"brand": brand, "co": top["name"], "co_slug": top.get("slug") or "",
            "answers": n, "week": ov.get("week_start") or week}


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text or "")
    clean = []
    for p in parts:
        s = re.sub(r"^[\s\-*•·>#]+|[\s]+$", "", p or "")
        s = s.replace("**", "").strip()
        if s:
            clean.append(s)
    return clean


def _clip_sentence(s: str, limit: int = EXCERPT_MAX) -> str:
    s = " ".join((s or "").split())
    if len(s) <= limit:
        return s
    return s[:limit - 1].rstrip() + "…"


def _has_hint(s: str) -> bool:
    return bool(re.search(r"\d", s)) or any(h in s for h in EXCERPT_HINTS)


def _citation_domains(citations: list[dict[str, Any]], limit: int = 2) -> list[str]:
    return [x["domain"] for x in _citation_details(citations, limit=limit)]


def _citation_details(citations: list[dict[str, Any]], limit: int = 2,
                      brands: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for c in citations or []:
        d = (c.get("domain") or "").strip().lower()
        if not d and c.get("url"):
            m = re.match(r"https?://([^/]+)", str(c.get("url")))
            d = m.group(1).lower() if m else ""
        if d.startswith("www."):
            d = d[4:]
        if not d or d in seen:
            continue
        seen.add(d)
        out.append({"domain": d, "character": citation_character(d, c.get("title") or "", brands)})
        if len(out) >= limit:
            break
    return out


def pick_ai_excerpt(index: Index, res: dict[str, Any], week: str,
                    prefer_slug: str | None = None) -> dict[str, Any] | None:
    """S4: 실제 AI 답변 원문 1문장 발췌 + 인용 도메인 — 표면 1개만, 없으면 None(블록 생략).

    Deterministic selection (no hard-coding):
      1. question candidates = question_results that (a) share keywords with the pasted text or
         (b) name a matched brand in their answer entities.
      2. surface = the ONE response whose response_text mentions the matched brands most often
         (tie → the order of SURFACES).
      3. sentence = first sentence that names a matched brand and has a number/spec hint
         (fallback: first sentence naming a brand), clipped to 120 chars.
    """
    if not index.question_results:
        return None
    matched = [b for b in (res.get("brand_names") or []) if b]
    if not matched:
        return None
    text = res.get("text") or ""
    low = text.lower()
    mset = set(matched)
    order = {sid: i for i, (sid, _) in enumerate(SURFACES)}
    best: tuple | None = None
    best_pref: tuple | None = None
    for slug, rows in index.question_results.items():
        if not rows:
            continue
        q_text = rows[0].get("question_text") or ""
        overlap = [k for k in sorted(_question_keywords(q_text)) if k in low]
        ent_hits = sorted({e for r in rows for e in r["entities"] if e in mset})
        if not overlap and not ent_hits:
            continue
        q_score = len(overlap) * 2 + len(ent_hits)
        for r in rows:
            hits = index.match(r["response_text"])
            mentions = sum(1 for m in hits if m["brand"] in mset)
            if mentions == 0:
                continue
            sents = _split_sentences(r["response_text"])
            chosen = None
            for s in sents:
                if any(b in s for b in matched) and _has_hint(s):
                    chosen = s
                    break
            if chosen is None:
                for s in sents:
                    if any(b in s for b in matched):
                        chosen = s
                        break
            if chosen is None:
                continue
            key = (-q_score, -mentions, order.get(r["model_id"], 99), slug)
            details = _citation_details(r["citations"], brands=res.get("brands"))
            rec = (key, {
                "slug": slug, "question_text": q_text, "model_name": r["model_name"],
                "model_id": r["model_id"], "excerpt": _clip_sentence(chosen),
                "domains": [d["domain"] for d in details], "domain_tags": details,
                "mentions": mentions,
                "week": r.get("week_start") or week, "overlap": overlap[:3],
                "entity_hits": ent_hits[:3],
            })
            if best is None or key < best[0]:
                best = rec
            if prefer_slug and slug == prefer_slug and (best_pref is None or key < best_pref[0]):
                best_pref = rec
    chosen_best = best_pref or best
    return chosen_best[1] if chosen_best else None


# ------------------------------------------------------------------- samples
SAMPLES: list[dict[str, str]] = [
    {
        "n": 1, "slug": "kakao",
        "label": "지인 카톡",
        "title": "지인 카톡 — 공유기·러닝화 추천",
        "text": ("공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아.\n"
                 "AI 답변으로 정확하지 않은 정보가 포함될 수 있어요."),
    },
    {
        "n": 2, "slug": "blog",
        "label": "협찬 의심 블로그",
        "title": "협찬 의심 블로그 — 러닝화 추천 문단",
        "text": ("요즘 러닝화는 나이키 페가수스 41이 가성비 좋아요. 쿠션 좋은 아식스 노바블라스트5보다 가볍고, "
                 "입문자는 나이키 하이브리드 RN도 괜찮아요."),
    },
    {
        "n": 3, "slug": "proposal",
        "label": "대행사 사내 툴 제안서",
        "title": "대행사 사내 툴 제안서 — 협업툴 3종",
        "text": "사내 협업툴은 Notion, 일정 관리는 Asana로 잡으면 되고, 디자인은 피그마(Figma)로 정리하면 됩니다.",
    },
]
SAMPLE_BY_N = {s["n"]: s for s in SAMPLES}
