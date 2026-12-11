import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from chan import daily_cache_day

KST = ZoneInfo("Asia/Seoul")


class DailyCacheDayTest(unittest.TestCase):
    """12/11: 한국 00시(동부 10시)에 받은 진행 중 전날 봉이 '전일 기준가'로 굳지 않게 — 시장 날짜로 캐시 갱신."""
    def test_cme_future_rolls_after_settlement(self):
        a = daily_cache_day("us", "ES=F", datetime(2026, 12, 11, 0, 30, tzinfo=KST))   # 12/10 10:30 ET, 12/10 세션 진행 중
        b = daily_cache_day("us", "ES=F", datetime(2026, 12, 11, 8, 5, tzinfo=KST))    # 12/10 18:05 ET, 12/11 세션 시작
        self.assertNotEqual(a, b)
        self.assertEqual(b, daily_cache_day("us", "ES=F", datetime(2026, 12, 11, 21, 50, tzinfo=KST)))

    def test_us_stock_uses_new_york_date(self):
        a = daily_cache_day("us", "MU", datetime(2026, 12, 11, 0, 30, tzinfo=KST))     # 12/10 ET 장중
        b = daily_cache_day("us", "MU", datetime(2026, 12, 11, 23, 40, tzinfo=KST))    # 12/11 ET
        self.assertEqual(a, "2026-12-10")
        self.assertEqual(b, "2026-12-11")

    def test_kr_unchanged(self):
        self.assertEqual(daily_cache_day("kr", "005930", datetime(2026, 12, 11, 0, 30, tzinfo=KST)), "2026-12-11")


if __name__ == "__main__":
    unittest.main()
