import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from extended import build_one, session_of  # noqa: E402

PER = {"pre": {"start": 1000, "end": 2000}, "regular": {"start": 2000, "end": 3000}, "post": {"start": 3000, "end": 4000}}


class ExtTest(unittest.TestCase):
    def test_fractional_cent_price_and_change(self):
        meta = {"regularMarketPrice": 10.63, "regularMarketTime": 2999, "currentTradingPeriod": PER}
        r = build_one(meta, [3500], [10.6021], now=3600)
        self.assertEqual((r["px"], r["change"], r["chg"]), (10.6021, -0.0279, -0.26))

    def test_session(self):
        self.assertEqual(session_of(1500, 500, PER), "pre")
        self.assertEqual(session_of(2500, 2500, PER), "reg")
        self.assertEqual(session_of(3500, 2999, PER), "post")
        self.assertEqual(session_of(800, 600, PER), "post")    # 전 거래일 애프터마켓
        self.assertEqual(session_of(600, 600, PER), "reg")

    def test_premarket_live(self):
        meta = {"regularMarketPrice": 100.0, "regularMarketTime": 500, "currentTradingPeriod": PER}
        r = build_one(meta, [1500, 1600], [103.0, None], now=1700)
        self.assertEqual((r["sess"], r["px"], r["base"], r["chg"], r["live"], r["stale"]), ("pre", 103.0, 100.0, 3.0, True, False))

    def test_stale_and_regular(self):
        meta = {"regularMarketPrice": 100.0, "regularMarketTime": 500, "currentTradingPeriod": PER}
        self.assertTrue(build_one(meta, [1000], [99.0], now=1000 + 16 * 60)["stale"])   # 15분 넘게 체결 없음
        self.assertIsNone(build_one(meta, [2500], [101.0], now=2600))                     # 정규장 중이면 시간외 없음
        self.assertIsNone(build_one({"regularMarketTime": 1}, [1500], [1.0], now=1600))   # 기준가 없음

    def test_overnight_bar_not_after(self):
        # 12/1 dev-20261201-1300: 12/8 01:00 ET 체결(야후 pre 04:00 전) → 'post' 가 아니라 overnight, 거래일 12/8, 기준 = 정규장 종가
        from datetime import datetime
        from zoneinfo import ZoneInfo
        ny = ZoneInfo("America/New_York")
        t0 = int(datetime(2026, 12, 7, 21, 0, tzinfo=ny).timestamp())
        t = int(datetime(2026, 12, 8, 1, 0, tzinfo=ny).timestamp())
        reg = int(datetime(2026, 12, 7, 16, 0, tzinfo=ny).timestamp())
        per = {"pre": {"start": t + 3 * 3600, "end": t + 8 * 3600 + 1800}, "regular": {"start": t + 8 * 3600 + 1800, "end": t + 15 * 3600},
               "post": {"start": t + 15 * 3600, "end": t + 19 * 3600}}
        meta = {"regularMarketPrice": 100.0, "regularMarketTime": reg, "currentTradingPeriod": per}
        r = build_one(meta, [reg + 3600, t0 + 60, t], [100.5, 102.0, 103.0], now=t + 30, vols=[999, 5, 7])
        self.assertEqual((r["sess"], r["market_session"], r["trade_date"], r["regular_close"], r["latest_price"]),
                         ("overnight", "OVERNIGHT", "2026-12-08", 100.0, 103.0))
        self.assertEqual((r["chg"], r["live"], r["session_volume"]), (3.0, True, 12))


if __name__ == "__main__":
    unittest.main()


class NhGapRegularSession(unittest.TestCase):
    """12/5: 미국 정규장엔 NH 시세를 부르지 않는다(PC 모의매매와 호출 한도 공유)."""

    def test_regular_session_skips_nh(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from extended import nh_gap
        reg = datetime(2026, 12, 4, 10, 55, tzinfo=ZoneInfo("America/New_York")).timestamp()   # KST 12/5 00:55
        pre = datetime(2026, 12, 4, 8, 0, tzinfo=ZoneInfo("America/New_York")).timestamp()     # 프리장 KST 22:00
        self.assertIsNone(nh_gap(reg))
        self.assertEqual(nh_gap(pre), 0.35)
