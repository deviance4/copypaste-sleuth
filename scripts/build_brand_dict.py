#!/usr/bin/env python3
"""Build server/static/brand_dict.json — the client-side matching dictionary for /chat.

  python3 scripts/build_brand_dict.py [--seed seed/flips.seed.json] [--out server/static/brand_dict.json]

The /chat page reads a KakaoTalk export (.txt) with the browser FileReader only and
matches brands locally against this file. It is built from the public seed:

  week             측정 주 (YYYY-MM-DD)
  variants         sleuth._gen_variants() 표기 변형 → 브랜드 이름 (1,468 브랜드 · 1,797 변형)
  brands           브랜드 이름 → {name·slug·cat·cat_name·rank·score·prev·flip·trend}
  cats             카테고리 key → {name, leaders[], scores[]} (635개 TOP3 + 추적 10개 TOP10)
  citation_domains AI 답변 인용 도메인 (overview sources + category_citations)

The payload is scanned with build_public_seed.scan_leaks() before it is written.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402
from scripts.build_public_seed import scan_leaks  # noqa: E402
from server import sleuth  # noqa: E402


def _trend_for(index: "sleuth.Index", name: str, cat_key: str) -> list[int] | None:
    ov = index.overviews.get(name)
    if not ov:
        return None
    for t in ov["trend"]:
        if t.get("category_key") == cat_key:
            pts = [p.get("rank") for p in t.get("points") or [] if p.get("rank") is not None]
            if pts:
                return pts
    return None


def _meta(index: "sleuth.Index", name: str, *, cat_key: str | None = None) -> dict | None:
    b = index.brands.get(name)
    ov = index.overviews.get(name)
    rec = None
    if b and b["records"]:
        rec = next((r for r in b["records"] if r["category_key"] == cat_key), None) if cat_key else None
        rec = rec or b["records"][0]
    if rec is None and ov is None:
        return None
    cat_key_ = rec["category_key"] if rec else None
    cat_name = rec["category_name"] if rec else ""
    prev = rec.get("previous_rank") if rec else None
    rank = rec["rank"] if rec else None
    score = round(rec["score"], 4) if rec else None
    flip = bool(cat_key_ and cat_key_ in index.flips
                and index.flips[cat_key_].get("new_leader_name") == name)
    trend = _trend_for(index, name, cat_key_) if cat_key_ else None
    slug = rec["slug"] if rec and rec.get("slug") else (ov["slug"] if ov else "")
    return {
        "name": name, "slug": slug, "cat": cat_key_, "cat_name": cat_name,
        "rank": rank, "score": score, "prev": prev, "flip": flip, "trend": trend,
    }


def build_dict(seed_path: pathlib.Path | None = None) -> dict:
    conn = dbm.memory_from_seed(seed_path)
    try:
        index = sleuth.Index(conn)
        variants: dict[str, str] = {}
        for variant, name in index.variant_list:
            if variant not in variants:
                variants[variant] = name
        brands: dict[str, dict] = {}
        for name in list(index.brands) + [n for n in index.overviews if n not in index.brands]:
            m = _meta(index, name)
            if m:
                brands[name] = m
        cats: dict[str, dict] = {}
        for key, cat in index.categories.items():
            if not cat["ranked"]:
                continue
            cats[key] = {
                "name": cat["name"],
                "leaders": [r["name"] for r in cat["ranked"]],
                "scores": [round(r["score"], 4) for r in cat["ranked"]],
            }
        domains: list[str] = []
        for ov in index.overviews.values():
            for c in (index.overview_sources.get(ov["name"]) or []):
                d = c.get("domain") if isinstance(c, dict) else str(c)
                if d and d not in domains:
                    domains.append(d)
        for key in cats:
            for d in index.category_citation_domains.get(key, []):
                if d not in domains:
                    domains.append(d)
        f = index.findings or {}
        material = {
            "total": int(f.get("cit_rows_total") or 0),
            "listicle": int(f.get("cit_rows_listicle") or 0),
            "listicle_share": f.get("cit_rows_listicle_share", 0.0),
            "naver": int(f.get("cit_rows_naver") or 0),
            "naver_share": f.get("cit_rows_naver_share", 0.0),
            "public": int(f.get("cit_rows_public") or 0),
            "public_share": f.get("cit_rows_public_share", 0.0),
            "public_zero_q": int(f.get("cit_rows_public_zero_q") or 0),
        }
        return {"week": index.week, "variants": variants, "brands": brands, "cats": cats,
                "citation_domains": domains, "material": material}
    finally:
        conn.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build server/static/brand_dict.json from the public seed")
    ap.add_argument("--seed", default=str(ROOT / "seed" / "flips.seed.json"))
    ap.add_argument("--out", default=str(ROOT / "server" / "static" / "brand_dict.json"))
    args = ap.parse_args(argv)
    data = build_dict(pathlib.Path(args.seed))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    hits = scan_leaks(payload)
    if hits:
        print(f"[brand_dict] refused: {len(hits)} sensitive-looking match(es)", file=sys.stderr)
        for h in hits:
            print("  - " + h, file=sys.stderr)
        return 1
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(payload + "\n", encoding="utf-8")
    print(f"[brand_dict] wrote {out} ({len(payload.encode('utf-8')):,} bytes) — week={data['week']} "
          f"brands={len(data['brands'])} variants={len(data['variants'])} cats={len(data['cats'])} "
          f"citation_domains={len(data['citation_domains'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
