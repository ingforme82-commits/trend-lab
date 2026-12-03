"""운영 피드에서 발견한 분류 누락·사회기사 유입 회귀 검사(외부 연결 없음)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from live_news import clean_line, tags_of
from moves import asset_news_relevant
from newsgroup import group, market_item


class RelevanceTest(unittest.TestCase):
    def test_semiconductor_entities(self):
        for title in ["엔비디아 수출 규제 완화", "젠슨황, CEO 복귀 논의", "Jensen Huang Discusses Comeback as Nvidia Chief With Allies, FT Says", "NVDA earnings", "AMD results", "Broadcom AI contracts"]:
            with self.subTest(title=title):
                self.assertIn("반도체", tags_of(title))

    def test_semiconductor_survives_two_tag_limit(self):
        self.assertIn("반도체", tags_of("WTI 급등·연준 금리, 엔비디아 실적 주목"))
        self.assertLessEqual(len(tags_of("WTI 급등·연준 금리, 엔비디아 실적 주목")), 2)

    def test_nonmarket_exam_news_removed_from_all_channels(self):
        headlines = ["세무사 시험장 AI 부정행위 처벌", "세무사 수석 합격 취소 수순", "AI 없는 수습세무사 평가", "국가자격시험 AI 안경 또 적발", "Korea’s Top Scorer in Tax Accountant Exam Admits to AI Cheating"]
        for title in headlines:
            for kind in ["뉴스", "시황 분석", "증권사 시황", "텔레그램"]:
                with self.subTest(title=title, kind=kind):
                    self.assertEqual(group([dict(ts=1, src="A", kind=kind, text=title, tags=["AI·빅테크"])]), [])

    def test_crime_headline_does_not_leak_through_oil_tag(self):
        title = "‘61만원 빼앗고 여성 살해’ 혐의 30대 남성… “유가족에 죄송”"
        self.assertNotIn("중동·유가", tags_of(title))
        self.assertEqual(group([dict(ts=1, kind="뉴스", src="조선비즈",
                                     text=title, tags=["중동·유가"])]), [])

    def test_asset_link_requires_specific_context(self):
        fx = {"text": "[속보] 원·달러 환율, 4.9원 내린 1321.3원"}
        self.assertFalse(asset_news_relevant("BTC", fx))
        self.assertFalse(asset_news_relevant("GOLD", fx))
        self.assertTrue(asset_news_relevant("GOLD", {"text": "국제 금값 급등"}))
        self.assertTrue(asset_news_relevant("BTC", {"text": "비트코인 ETF 자금 유출"}))

    def test_telegram_attribution_and_long_line(self):
        body = "실리콘 데이터 CEO는 " + "엔비디아 GPU 임대 가격을 설명했으며 " * 6 + "아시아 가격은 북미보다 10~15% 저렴하다 - 블룸버그"
        title, summary, source = clean_line(body, with_sub=True)
        self.assertEqual(source, "블룸버그")
        self.assertIn("10~15%", summary)
        self.assertIn("반도체", tags_of(title))

    def test_real_smart_glasses_market_story_kept(self):
        for title in ["메타 AI 안경 매출 증가", "삼성전자 AI 안경 부품 공급 계약", "세무사 시험 AI 안경 논란, 메타 주가 영향 분석"]:
            self.assertIsNotNone(market_item(dict(text=title, tags=["AI·빅테크"])))

    def test_cached_telegram_tags_repaired_without_mutation(self):
        item = dict(ts=1, src="A", kind="시황 분석", text="젠슨황, CEO 복귀 논의", tags=["시황"])
        self.assertIn("반도체", group([item])[0]["tags"])
        self.assertEqual(item["tags"], ["시황"])

    def test_translated_original_and_merged_tags(self):
        a = dict(ts=1, src="A", text="황 CEO 복귀 논의", orig="Nvidia chief discusses comeback", tags=["AI·빅테크", "연준·금리"])
        b = dict(a, ts=2, src="B")
        result = group([a, b])[0]
        self.assertIn("반도체", result["tags"])
        self.assertEqual(result["verify"], "unconfirmed")
        self.assertFalse(result["hot"])

    def test_unrelated_ai_and_amd_substrings_not_semiconductors(self):
        for title in ["OpenAI 서비스 출시", "Meta AI 안경 매출 증가", "Amsterdam bond market"]:
            self.assertNotIn("반도체", tags_of(title))


if __name__ == "__main__":
    unittest.main()
