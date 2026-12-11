import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from chan import adjust_div


class AdjustDivTest(unittest.TestCase):
    """12/11: TSMX 12/10 배당락($7.515) — 전일 종가를 조정해야 등락률이 -11.2%(기초 TSM -5.0%의 약 2배)."""
    def test_tsmx_ex_dividend_change(self):
        prev = adjust_div(44.76, 45.66, 43.08, 45.44, 37.925)
        self.assertAlmostEqual(prev[3], 37.925)
        self.assertAlmostEqual(prev[1], 45.66 * 37.925 / 45.44)
        self.assertAlmostEqual((33.66 / prev[3] - 1) * 100, -11.25, places=2)

    def test_no_adjclose_unchanged(self):
        self.assertEqual(adjust_div(1, 2, 0.5, 1.5, None), (1, 2, 0.5, 1.5))
        self.assertEqual(adjust_div(1, 2, 0.5, 1.5, 1.5), (1, 2, 0.5, 1.5))


if __name__ == "__main__":
    unittest.main()
