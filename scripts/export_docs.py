#!/usr/bin/env python3
"""Writes docs/episode-<week>.md (script + facts + GenRank links) from data/flips.db.

  python3 scripts/export_docs.py [--week 2026-12-27]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402
from common.weekcode import genrank_category_url, genrank_edition_category_url, genrank_entity_url, genrank_question_url  # noqa: E402
from server import queries  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", default=None)
    ap.add_argument("--out", default=str(ROOT / "docs"))
    args = ap.parse_args()
    conn = dbm.connect()
    dbm.init_db(conn)
    week = args.week or queries.latest_week(conn)
    ep = queries.get_episode(conn, week)
    flips = queries.get_flips(conn, week)
    stamp = queries.episode_stamp(conn, week)

    lines = [f"# Weekly Flip Radio — {ep['title']}", "",
             f"- 측정 주: **{week}** (GenRank.com 주차 코드 {ep['week_code']}, 측정 완료 {stamp.get('collected_kst', '—')} KST)"]
    audio = ep.get("audio") or {}
    dur = float(ep["duration_sec"])
    measured = bool(audio)
    lines.append(f"- 길이: **{dur:g}초**" + (" (TTS 음성 ffprobe 실측)" if measured else " (대본 기준)")
                 + f" · {ep['char_count']}자 (초당 {ep['chars_per_sec']}자) · {len(ep['lines'])}개 대목")
    lines.append(f"- 출처: [GenRank.com](https://www.genrank.com/ko-kr) 공개 API v2 응답만으로 생성한 대본 (숫자는 모두 DB에 저장된 응답값)")
    if measured:
        lines.append(f"- 음성(TTS): `{audio.get('path', '—')}` · 보이스 `{audio.get('voice', '—')}` · "
                     f"{audio.get('bytes', 0):,}바이트 MP3 · `GET /audio/{week}.mp3` (HTTP Range → `206 Partial Content`)")
        lines.append("- 자막 타임스탬프: 실측 길이에 맞춰 대목별 발음 글자 수(공백 제외) 비례로 계산한 값. 표의 시간은 음성 파일의 재생 위치와 같다")
    lines += ["", "## 대본 (실측 타임스탬프)" if measured else "## 60초 대본", "", "| 시간 | 구분 | 대본 |", "|---|---|---|"]
    kind_ko = {"intro": "오프닝", "flip": "1위 변동", "also": "단신", "subscribe": "구독", "outro": "출처"}
    for l in ep["lines"]:
        lines.append(f"| {l['start_label']}–{l['end_label']} | {kind_ko.get(l['kind'], l['kind'])} | {l['text']} |")
    lines += ["", "## 이번 주 1위 변동 6건과 근거", "",
              "| # | 카테고리 | 밀려난 1위 → 새 1위 | 이전 순위 | 점수 | 2위와 차 | 4주 추이 | 강한 질문 (최근 4주 답변 언급률) |",
              "|---|---|---|---|---|---|---|---|"]
    for i, f in enumerate(flips, 1):
        a = f["anatomy"]
        trend = " → ".join(f"{p['rank']}위" for p in a["trend"]) or "—"
        q = a["top_question"]
        qtxt = f"‘{q['text']}’ {round((q.get('inclusion_rate_4w') or 0) * 100, 1)}%" if q else "—"
        lines.append(f"| {i:02d} | {f['category_name']} | {f.get('prev_leader_name') or '신규'} → {f['new_leader_name']} "
                     f"| {f.get('new_leader_prev_rank')}위 | {f['new_leader_score']:.2f} | {f.get('score_gap')}점 "
                     f"({a.get('gap_pct')}%) | {trend} | {qtxt} |")
    lines += ["", "### 사례별 GenRank.com 원문 링크", ""]
    for f in flips:
        a = f["anatomy"]
        lines.append(f"- **{f['category_name']}** — {f['new_leader_name']}")
        lines.append(f"  - 카테고리: {genrank_category_url(f['category_key'])}")
        lines.append(f"  - 이번 주 에디션: {genrank_edition_category_url(week, f['category_key'])}")
        lines.append(f"  - 새 1위: {genrank_entity_url(f.get('new_leader_slug') or '')}")
        if f.get("prev_leader_slug"):
            lines.append(f"  - 밀려난 1위: {genrank_entity_url(f['prev_leader_slug'])}")
        if a.get("top_question"):
            lines.append(f"  - 질문: {genrank_question_url(a['top_question']['slug'])}")
        if a.get("tags"):
            lines.append(f"  - 자동 분류(Flip Anatomy): {', '.join(a['tags'])}")
    lines += ["", "## 1위 유지 4곳 (이번 주 단신에도 변동 없음)", ""]
    for t in queries.get_tracked(conn, week):
        if not t["flip"]:
            lines.append(f"- {t['name']} — 1위 {t['top']['entity_name']} 유지 (2위 {t['second']['entity_name'] if t['second'] else '—'}와 {t['gap']}점 차)")
    lines += ["", "## 대본 생성 규칙", "",
              "- 도입부 → 1·2위 점수 차가 가장 작은 2곳 상세 → 나머지 4곳 단신 → 구독 안내 → 출처.",
              "- 상세 대목의 근거 문장은 Flip Anatomy 규칙으로 고른다: (1) 4주 연속 3계단 이상 상승이면 추이, "
              "(2) 최고 질문 언급률 90% 이상이면 그 질문, (3) 그 밖에는 2위와의 점수 차.",
              (f"- 타이밍은 대목별 발음 글자 수(공백 제외) 비례. TTS 합성 뒤 실측 길이({dur:g}초)에 맞춰 전체 대목 시간을 다시 비례 배분해 자막이 음성과 맞는다."
               if measured else "- 타이밍은 대목별 글자 수 비례(합계 60초)라서 같은 줄을 TTS로 읽히면 자막과 그대로 맞는다."),
              "- 발음용 편집 매핑(예: TP-Link Deco BE63 → 'TP-Link', Lift → '로지텍 버티컬 마우스 Lift')은 "
              "`collector/episode.py`의 `SPOKEN_CATEGORY`·`SPOKEN_BRAND`에만 있고, 화면 표기는 원래 이름을 쓴다.", ""]
    out = Path(args.out) / f"episode-{week}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("wrote", out, f"({len(lines)} lines)")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
