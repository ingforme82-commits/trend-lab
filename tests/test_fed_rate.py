"""12/7 운영자 '연준 기준금리도 속보 지수에': 뉴욕 연준 EFFR → 목표 범위·마지막 변경·다음 FOMC."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import official  # noqa: E402


def r(d, lo, hi, eff):
    return {"effectiveDate": d, "type": "EFFR", "percentRate": eff, "targetRateFrom": lo, "targetRateTo": hi}


class FedRate(unittest.TestCase):
    J = {"refRates": [r("2026-12-03", 3.75, 4.00, 3.89), r("2026-09-16", 3.50, 3.75, 3.64), r("2026-09-17", 3.75, 4.00, 3.88)]}

    def test_parse(self):
        f = official.parse_fed(self.J, "2026-12-07")
        self.assertEqual((f["lo"], f["hi"], f["effr"], f["date"]), (3.75, 4.0, 3.89, "2026-12-03"))
        self.assertEqual((f["changed"], f["bp"], f["prev_hi"]), ("2026-09-17", 25, 3.75))
        self.assertEqual(f["next_fomc"], "2026-12-10 04:00")          # 미 동부 12/9 14:00 = 한국 12/10 04:00

    def test_next_fomc_rolls_and_dst(self):
        self.assertEqual(official.parse_fed(self.J, "2026-12-10")["next_fomc"], "2027-01-28 04:00")
        self.assertEqual(official.parse_fed(self.J, "2027-02-01")["next_fomc"], "2027-03-18 03:00")   # 서머타임 시작 뒤
        self.assertNotIn("next_fomc", official.parse_fed(self.J, "2027-04-01"))

    def test_empty(self):
        self.assertIsNone(official.parse_fed({"refRates": []}))


if __name__ == "__main__":
    unittest.main()


class RealYield(unittest.TestCase):
    """12/7 'FRED 스프레드도': FRED CSV 가 막혀 10년 실질금리는 재무부 TIPS 실질수익률 공식 종가로."""

    def test_parse(self):
        t = 'Date,"5 YR","7 YR","10 YR","20 YR","30 YR"\n12/03/2026,2.77,2.85,2.95,3.17,3.30\n12/02/2026,2.72,2.81,2.91,3.14,3.28\n'
        r = official.parse_treasury_real(t)
        self.assertEqual((r["date"], r["r10"], r["bp"], r["r5"], r["r30"]), ("2026-12-03", 2.95, 4, 2.77, 3.3))

    def test_short(self):
        self.assertIsNone(official.parse_treasury_real('Date,"10 YR"\n12/03/2026,2.95\n'))
