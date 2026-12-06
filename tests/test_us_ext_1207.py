"""12/7 CTO: 주말에 NH 가 준 금요일 애프터 마지막 체결을 '지금 애프터'로 보이지 않게."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import extended  # noqa: E402
import us_session  # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 7, 8, 41, tzinfo=KST).timestamp()          # 일 18:41 ET — 미국 휴장
FRI_AFTER = {"marketperiod_cls": "2", "trdprc": "6.9301", "normal_trdprc": "7.63",
             "trade_date": "20261204", "quote_time": "195912"}       # 금 19:59:12 ET 애프터 마지막 체결


class UsExtTest(unittest.TestCase):
    def test_nh_time_keeps_old_trade_time(self):
        t = us_session.nh_time(FRI_AFTER, NOW)
        self.assertEqual(datetime.fromtimestamp(t, us_session.NY).strftime("%m-%d %H:%M"), "12-04 19:59")

    def test_weekend_nh_after_is_not_live(self):
        with patch("extended._nh_token", return_value="x"), patch("extended.time.sleep"), \
             patch("nh_quotes.request", return_value={"rsp_cd": "00000", "Output_0": FRI_AFTER}):
            q = extended.nh_quote("KORU", NOW, 0)
        self.assertFalse(q["live"])
        self.assertTrue(q["stale"])
        self.assertEqual(q["trade_date"], "2026-12-04")
        self.assertAlmostEqual(q["chg"], -9.17)

    def test_live_during_after_session(self):
        now = datetime(2026, 12, 4, 19, 0, tzinfo=us_session.NY).timestamp()
        o = dict(FRI_AFTER, quote_time="185930")
        with patch("extended._nh_token", return_value="x"), patch("extended.time.sleep"), \
             patch("nh_quotes.request", return_value={"rsp_cd": "00000", "Output_0": o}):
            q = extended.nh_quote("KORU", now, 0)
        self.assertTrue(q["live"])


if __name__ == "__main__":
    unittest.main()
