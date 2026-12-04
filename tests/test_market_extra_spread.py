import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from market_extra import _treasury_rows  # noqa: E402


class TreasuryRows(unittest.TestCase):
    """12/5: FRED 가 막힌 서버에서 재무부 공식 CSV 로 10년−2년 금리차를 채운다."""

    def test_rows(self):
        text = "Date,1 Mo,2 Yr,10 Yr\n12/03/2026,4.30,4.86,5.08\n12/02/2026,4.31,4.87,5.08\n11/28/2026,4.3,N/A,5.0\n"
        self.assertEqual(_treasury_rows(text), [["2026-12-02", 21.0], ["2026-12-03", 22.0]])


if __name__ == "__main__":
    unittest.main()
