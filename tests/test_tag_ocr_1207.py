"""12/7 CTO: 비트코인 기사 분류(가격 단위 '달러'·영문 대문자)와 캡처 UI 글자 제목 거르기."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import media_text as mt  # noqa: E402
from live_news import TAGS, tags_of  # noqa: E402

import re  # noqa: E402

PAT = dict(TAGS)


def has(tag: str, text: str) -> bool:
    return bool(re.search(PAT[tag], text))


class TagTest(unittest.TestCase):
    def test_price_dollar_is_not_rates(self):
        self.assertFalse(has("연준·금리", "비트코인 4만달러선까지 급락…양자컴퓨터發 보안 공포 확산"))
        self.assertFalse(has("연준·금리", "비트코인 5만 달러 선 무너졌다"))
        self.assertFalse(has("연준·금리", "$41,000 달러 아래"))
        self.assertTrue(has("연준·금리", "달러 강세에 원화 약세"))
        self.assertTrue(has("연준·금리", "비트코인 급락에도 달러-원 연저점"))

    def test_coin_english_case(self):
        self.assertTrue(has("코인", "Bitcoin trades below $41,000, cut in half"))
        self.assertTrue(has("코인", "Crypto sector code red"))
        self.assertTrue(has("코인", "BTC falls"))
        self.assertFalse(has("코인", "OpenAI and Anthropic overhaul cryptography systems"))
        self.assertFalse(has("코인", "whether rates go up together"))

    def test_bitcoin_headline_tags(self):
        self.assertIn("코인", tags_of("비트코인 4만달러선까지 급락…양자컴퓨터發 보안 공포 확산"))
        self.assertNotIn("연준·금리", tags_of("비트코인 4만달러선까지 급락…양자컴퓨터發 보안 공포 확산"))
        self.assertIn("코인", tags_of("Bitcoin trades below $41,000, cut in half in one month from AI encryption fears"))


class OcrTitleTest(unittest.TestCase):
    def test_ui_labels_dropped(self):
        self.assertEqual(mt.headline(".) Bitcoin USD\nAs of 241 8:49 UTC, USD. Market open @"), ("", ""))
        self.assertEqual(mt.headline("Market Insider @ X.com\n~ Elon Musk @ BY X.com"), ("", ""))

    def test_real_title_kept_after_ui_line(self):
        t, s = mt.headline("Market Insider @ X.com\n속보: 양자 공격으로부터 보호하기 위해 설계된 비트코인 개선안\n~ Elon Musk @ BY X.com")
        self.assertTrue(t.startswith("속보: 양자 공격"))
        self.assertEqual(s, "")

    def test_korean_and_english_titles(self):
        self.assertEqual(mt.headline("BTC는 안전해요(for now)")[0], "BTC는 안전해요(for now)")
        self.assertEqual(mt.headline("Bitcoin plunges below $42,000 on AI fears")[0], "Bitcoin plunges below $42,000 on AI fears")


if __name__ == "__main__":
    unittest.main()
