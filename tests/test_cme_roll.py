"""12/14 운영자 '추세흐름 선물 상승률 맞나?' — NH 월물(ESH27)과 야후 근월물(ESZ26)이 다를 때 등락률은 같은 월물 기준."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nhfut  # noqa: E402
import session_chan as s  # noqa: E402


class Roll(unittest.TestCase):
    def test_spread_only_when_contracts_differ(self):
        self.assertEqual(nhfut.roll_spread({"ref": 7132.5}, 7068.75), 63.75)
        self.assertIsNone(nhfut.roll_spread({"ref": 7070.0}, 7068.75))
        self.assertIsNone(nhfut.roll_spread({"ref": None}, 7068.75))

    def test_apply_converts_chart_bar_and_keeps_nh(self):
        quote = {"day": "2026-12-14", "ohlc": [7096.75, 7110.0, 7073.75, 7080.0],
                 "history": [{"day": "2026-12-11", "ohlc": [7039.0, 7128.75, 6990.5, 7068.75]}, {"day": "2026-12-14", "ohlc": [7096.75, 7110.0, 7073.75, 7080.0]}]}
        live = lambda code, ref=None: {"px": 7142.5, "ref": 7132.5, "at": 1, "code": "ESH27", "src": "NH투자증권 CME 실시간"}
        s.apply_cme_live({"ES=F": quote}, [], live=live)
        self.assertAlmostEqual(quote["ohlc"][3], 7142.5 - 63.75)          # 차트 봉은 근월물 수준
        self.assertEqual(quote["nh"], {"px": 7142.5, "ref": 7132.5, "code": "ESH27"})
        self.assertIn("근월물 환산", quote["source"])


if __name__ == "__main__":
    unittest.main()
