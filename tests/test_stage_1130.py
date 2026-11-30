import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from chan import stage  # noqa: E402


def rows_from(closes, opens=None):
    opens = opens or [c * 0.99 for c in closes]
    return [[f"{i:02d}", o, max(o, c) * 1.005, min(o, c) * 0.995, c] for i, (o, c) in enumerate(zip(opens, closes))]


class StageTests(unittest.TestCase):
    """11/30 운영자: 3단계 분할 매수 신호 — 사이트·자동매매 같은 기준."""

    def ch(self, up, ma5, res=None):
        return {"up_now": up, "ma5": ma5, "su": 0.0, "res_h": res, "channel_valid": True, "channel_width_valid": True}

    def test_zero_when_below_channel_or_ma5(self):
        r = rows_from([100.0] * 30)
        self.assertEqual(stage(r, self.ch(100, 99), 100.5)["stage"], 0)    # +1% 미달
        self.assertEqual(stage(r, self.ch(90, 105), 100)["stage"], 0)      # 5일선 아래

    def test_stage1_2_3(self):
        closes = [110 - i for i in range(27)] + [84, 83]                    # 하락 후 끝 2봉
        r = rows_from(closes)
        self.assertEqual(stage(r, self.ch(80, 82, res=95), 83)["stage"], 1)  # 20일선 아래·적삼병 아님·직전 고점 아래
        # 직전 고점 110(5번째 봉) 아래에서 20일선 위 = 2단계
        base = [100.0 - i * 0.5 for i in range(5)] + [100, 103, 110, 103, 100] + [99 - 0.1 * i for i in range(15)] + [98.5, 99.5, 101]
        r2 = rows_from(base)
        s2 = stage(r2, self.ch(95, 99, res=110), 101)
        self.assertEqual(s2["stage"], 2)
        self.assertIn("20일선 위", s2["stage_why"])
        # 직전 고점 돌파 = 3단계, 위에 더 높은 고점(res)이 남으면 '다음 저항'
        s3 = stage(r2, self.ch(95, 99, res=120), 111)
        self.assertEqual(s3["stage"], 3)
        self.assertEqual(s3["stage_next"], 120)

    def test_invalid_channel_is_zero(self):
        r = rows_from([100.0] * 30)
        c = self.ch(90, 95)
        c["channel_valid"] = False
        self.assertEqual(stage(r, c, 100)["stage"], 0)


if __name__ == "__main__":
    unittest.main()


class IpoStageTests(unittest.TestCase):
    """11/30 운영자: 앤트로픽(상장 초기)도 같은 3단계 원칙 — 공모가·5일선·직전 고점."""

    def test_ant_like(self):
        from chan import ipo_stage
        rows = [["11/19", 111.5, 115.1, 92.72, 97.17], ["11/20", 89.86, 92.56, 83.05, 88.91], ["11/23", 93.65, 94.24, 84.61, 87.64],
                ["11/24", 83.4, 83.49, 75.61, 81.91], ["11/25", 77.93, 85.92, 73.85, 82.79], ["11/27", 84.99, 93.39, 84.51, 91.88]]
        self.assertEqual(ipo_stage(rows, 83, 91.88)["stage"], 2)              # 5일선 86.6·공모가 위 + 상장 후 평균 88.4 위
        self.assertEqual(ipo_stage(rows, 83, 82.0)["stage"], 0)               # 공모가 아래
        s3 = ipo_stage(rows, 83, 95.0)                                        # 직전 고점 11/23 94.24 돌파
        self.assertEqual(s3["stage"], 3)
        self.assertEqual(s3["stage_next"], 115.1)


class IpoGraduateTests(unittest.TestCase):
    """11/30 22시 운영자 "추세는 잡히면 표시": 상장 뒤 일봉 20개부터 채널 카드로 자동 전환."""

    def test_switch_at_min_rows(self):
        from chan import CHAN_MIN_ROWS, ipo_graduated
        self.assertEqual(CHAN_MIN_ROWS, 20)
        self.assertFalse(ipo_graduated(None))
        self.assertFalse(ipo_graduated({"daily_n": 6}))
        self.assertFalse(ipo_graduated({"daily_n": 19}))
        self.assertTrue(ipo_graduated({"daily_n": 20}))
