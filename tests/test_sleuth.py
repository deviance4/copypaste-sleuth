"""복붙 감별소 포렌식 엔진 테스트 — 시드(seed/flips.seed.json)만 사용, 네트워크 호출 없음.

  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import db as dbm  # noqa: E402
from server import sleuth  # noqa: E402


class SleuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = dbm.memory_from_seed(ROOT / "seed" / "flips.seed.json")
        cls.index = sleuth.Index(cls.conn)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    # ------------------------------------------------------------- samples
    def test_sample1_kakao_high_suspicion_from_seed_ranks(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[1]["text"])
        self.assertEqual([m["brand"] for m in r["matches"]],
                         ["ipTIME BE3600plus", "TP-Link Deco BE63", "나이키 페가수스 41"])
        self.assertEqual(r["echo"], 91)
        self.assertEqual(r["stamp"]["label"], "AI 복붙 의심")
        best = r["categories"][0]
        self.assertEqual(best["key"], "products-electronics-networking")
        self.assertEqual(best["score"], 88)
        self.assertEqual([(p["brand"], p["rank"]) for p in best["pairs"]],
                         [("ipTIME BE3600plus", 1), ("TP-Link Deco BE63", 2)])
        # 1·2위 초박빙 0.13점 차(0.29%) + 같은 순서 보너스가 실제 시드 값에서 계산됐는지
        self.assertEqual(best["gap"], 0.13)
        self.assertEqual(best["photo_bonus"], 10)
        self.assertEqual(best["order_bonus"], 24)
        self.assertEqual(r["categories"][1]["key"], "products-sports-running")
        self.assertEqual(r["categories"][1]["score"], 30)

    def test_sample2_blog_three_running_shoes_in_order(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[2]["text"])
        self.assertEqual(r["echo"], 96)
        self.assertEqual(r["stamp"]["label"], "AI 복붙 의심")
        best = r["categories"][0]
        self.assertEqual(best["key"], "products-sports-running")
        self.assertEqual(best["n"], 3)
        self.assertEqual(best["order_bonus"], 24)
        self.assertEqual(best["multi_bonus"], 8)
        self.assertEqual(best["co_bonus"], 6)   # 페가수스 41 overview 함께 언급에 아식스 노바블라스트5

    def test_sample3_proposal_partial_match_with_no_overview(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[3]["text"])
        self.assertEqual(r["echo"], 82)
        self.assertEqual(r["stamp"]["label"], "일부 겹침")
        self.assertEqual([m["brand"] for m in r["matches"]], ["Notion", "Asana", "피그마 (Figma)"])
        self.assertFalse(r["fingerprint"]["available"])
        self.assertIn("확인 불가", r["fingerprint"]["line"])
        kinds = {b["kind"] for b in r["alerts"]}
        self.assertIn("multi", kinds)

    # ------------------------------------------------------------- matching
    def test_aliases_korean_english_and_spacing(self):
        cases = {
            "아이피타임 BE3600plus 공유기 좋아": "ipTIME BE3600plus",
            "페가수스41이 가성비 좋아": "나이키 페가수스 41",
            "노션(Notion) 쓰면 돼": "Notion",
            "피그마(Figma)로 디자인": "피그마 (Figma)",
            "데코 BE63이 좋다": "TP-Link Deco BE63",
            "맥북 대신 LG 그램": "LG 그램",
        }
        for text, expected in cases.items():
            r = sleuth.analyze(self.index, text)
            self.assertIn(expected, r["brand_names"], f"{text} -> {r['brand_names']}")
        # 조사가 붙어도 공백이 없어도 같은 브랜드로 잡는다
        self.assertEqual(sleuth.analyze(self.index, "페가수스 41이 가성비 좋아")["brand_names"], ["나이키 페가수스 41"])

    def test_ascii_boundaries_do_not_false_match(self):
        for text in ["shoplifting is bad", "KTX 타는 날", "오늘 점심은 김치찌개가 맛있었어"]:
            r = sleuth.analyze(self.index, text)
            self.assertEqual(r["matched_count"], 0, f"{text} -> {r['brand_names']}")

    def test_short_generic_words_are_not_matched(self):
        r = sleuth.analyze(self.index, "제주도 여행 가고 싶다 일본 여행도")
        self.assertEqual(r["matched_count"], 0)

    # -------------------------------------------------------------- scoring
    def test_order_matters(self):
        same = sleuth.analyze(self.index, "ipTIME BE3600plus 아니면 Deco BE63")
        rev = sleuth.analyze(self.index, "Deco BE63 아니면 ipTIME BE3600plus")
        self.assertGreater(same["echo"], rev["echo"])
        self.assertEqual(same["echo"], 88)
        self.assertEqual(rev["echo"], 66)
        self.assertEqual(rev["stamp"]["label"], "일부 겹침")

    def test_single_brand_is_natural(self):
        r = sleuth.analyze(self.index, "스타벅스가 제일 무난해")
        self.assertEqual(r["echo"], 30)
        self.assertEqual(r["stamp"]["label"], "자연 추천")

    def test_photo_finish_coffee_pair_is_suspicious(self):
        r = sleuth.analyze(self.index, "스타벅스 아니면 모모스커피 써")
        self.assertEqual(r["categories"][0]["key"], "products-food-coffee")
        self.assertEqual(r["categories"][0]["gap_pct"], 0.05)
        self.assertGreaterEqual(r["echo"], 85)

    def test_no_match_returns_empty_result(self):
        r = sleuth.analyze(self.index, "오늘 점심은 김치찌개가 맛있었어")
        self.assertEqual(r["matched_count"], 0)
        self.assertEqual(r["echo"], 0)
        self.assertEqual(r["stamp"]["kind"], "none")
        self.assertEqual(r["categories"], [])
        self.assertEqual(r["alerts"], [])
        self.assertEqual(len(r["follow_ups"]), 3)
        self.assertEqual(r["id"], sleuth.encode_receipt_id("오늘 점심은 김치찌개가 맛있었어"))

    # --------------------------------------------------------------- alerts
    def test_alerts_come_from_real_data_only(self):
        r = sleuth.analyze(self.index, "공유기는 ipTIME BE3600plus 아니면 Deco BE63 써")
        photo = [b for b in r["alerts"] if b["kind"] == "photo"]
        self.assertEqual(len(photo), 1)
        self.assertIn("0.13점 차", photo[0]["text"])
        self.assertIn("0.29%", photo[0]["text"])

        dom = sleuth.analyze(self.index, "세스코 부르면 좋아")
        dom_badge = [b for b in dom["alerts"] if b["kind"] == "dominant"]
        self.assertTrue(dom_badge)
        self.assertIn("65.3%", dom_badge[0]["text"])

        multi = sleuth.analyze(self.index, "숨고에서 청소 맡겨")
        multi_badge = [b for b in multi["alerts"] if b["kind"] == "multi"]
        self.assertTrue(multi_badge)
        recs = self.index.brands["숨고"]["records"]
        firsts = sum(1 for r in recs if r["rank"] == 1)
        expected_multi = f"숨고 — {len(recs)}개 분야 TOP3" + (f" · {firsts}개 분야 1위" if firsts else "")
        self.assertEqual(multi_badge[0]["text"], expected_multi)
        self.assertGreaterEqual(len(recs), 10)

        single = sleuth.analyze(self.index, "Lift 버티컬 마우스 좋아")
        single_badge = [b for b in single["alerts"] if b["kind"] == "single"]
        self.assertTrue(single_badge)
        self.assertIn("100%", single_badge[0]["text"])

    def test_sample2_has_no_fake_alert(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[2]["text"])
        kinds = {b["kind"] for b in r["alerts"]}
        # 러닝화 1·2위 차는 1.08점(1.13%)으로 초박빙 기준(1%) 밖, 독주·문어발·질문 독식도 없음
        self.assertNotIn("photo", kinds)
        self.assertNotIn("dominant", kinds)

    # ---------------------------------------------------------- fingerprint
    def test_fingerprint_picks_single_top_surface(self):
        r1 = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[1]["text"])
        self.assertEqual(r1["fingerprint"]["surface"], "Google AI Overview")
        self.assertIn("Google AI Overview", r1["fingerprint"]["line"])
        self.assertIn("18/36", r1["fingerprint"]["line"])
        self.assertIn("가성비 좋은 와이파이 공유기는?", r1["fingerprint"]["question_line"])

        r2 = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[2]["text"])
        self.assertEqual(r2["fingerprint"]["surface"], "Claude Haiku 5.5")
        self.assertIn("20번 언급 기회 중 10번", r2["fingerprint"]["line"])

        r3 = sleuth.analyze(self.index, "AT-LP60X 턴테이블 샀어")
        self.assertTrue(r3["fingerprint"]["available"])
        self.assertEqual(len(r3["fingerprint"]["tied"]), 4)   # 4개 표면 4/4 공동 1위
        self.assertIn("공동 1위", r3["fingerprint"]["line"])

    # ---------------------------------------------------------- follow-ups
    def test_follow_up_questions_three_and_data_driven(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[1]["text"])
        qs = r["follow_ups"]
        self.assertEqual(len(qs), 3)
        self.assertEqual(len(set(qs)), 3)
        self.assertIn("0.13점", qs[0])
        self.assertIn("ipTIME BE3600plus", qs[1])
        self.assertIn("ipTIME AX3000PLUS", qs[2])

    def test_follow_up_josa(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[3]["text"])
        joined = " ".join(r["follow_ups"])
        self.assertIn("Notion은", joined)
        self.assertIn("Notion을", joined)
        self.assertNotIn("Notion를", joined)

    # --------------------------------------------------------- alternatives
    def test_alternatives_include_co_mentions_and_category_alts(self):
        r = sleuth.analyze(self.index, sleuth.SAMPLE_BY_N[1]["text"])
        first = r["alternatives"][0]
        self.assertEqual(first["brand"], "ipTIME BE3600plus")
        self.assertEqual(first["co"][0]["name"], "ipTIME AX3000PLUS")
        self.assertEqual(first["co"][0]["slug"], "iptime-ax3000plus")
        self.assertIn("Deco X50", [c["name"] for c in first["cat_alts"]])

    # ---------------------------------------------------------- receipt id
    def test_receipt_id_roundtrip_and_validation(self):
        for text in [sleuth.SAMPLE_BY_N[1]["text"], "짧은 문장", "줄바꿈\n포함 😀 테스트" * 3]:
            token = sleuth.encode_receipt_id(text)
            self.assertTrue(token.replace("-", "").replace("_", "").isalnum())
            self.assertEqual(sleuth.decode_receipt_id(token), text)
        self.assertIsNone(sleuth.decode_receipt_id(""))
        self.assertIsNone(sleuth.decode_receipt_id("not-valid!!"))
        self.assertIsNone(sleuth.decode_receipt_id("a" * 3000))

    # -------------------------------------------------------------- index
    def test_index_counts_match_seed(self):
        self.assertEqual(self.index.week, "2026-12-27")
        # counts are read from the weekly seed DB so a data refresh does not freeze them
        cats_in_db = self.conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        self.assertEqual(len(self.index.categories), cats_in_db)
        ranked = [c for c in self.index.categories.values() if c["ranked"]]
        ranked_in_db = self.conn.execute(
            "SELECT COUNT(*) FROM categories WHERE leaders_json IS NOT NULL AND leaders_json NOT IN ('', '[]')")
        self.assertEqual(len(ranked), ranked_in_db.fetchone()[0])
        self.assertEqual(len(self.index.overviews), 6)
        # 추적 10개 카테고리는 TOP10 스냅샷 사용
        router = self.index.categories["products-electronics-networking"]
        self.assertEqual(len(router["ranked"]), 10)
        self.assertEqual(router["ranked"][0]["name"], "ipTIME BE3600plus")
        self.assertAlmostEqual(router["gap"], 0.13, places=2)


if __name__ == "__main__":
    unittest.main()
