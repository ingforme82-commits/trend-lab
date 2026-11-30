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
        self.assertEqual(stage(r, self.ch(80, 82, res=95), 83)["stage"], 1)  # 20일선 아래·적삼병 아님
        r2 = rows_from([100.0] * 20 + [101, 102, 103])
        s2 = stage(r2, self.ch(95, 100, res=120), 103)
        self.assertEqual(s2["stage"], 2)
        self.assertIn("20일선 위", s2["stage_why"])
        self.assertEqual(stage(r2, self.ch(95, 100, res=None), 103)["stage"], 3)

    def test_invalid_channel_is_zero(self):
        r = rows_from([100.0] * 30)
        c = self.ch(90, 95)
        c["channel_valid"] = False
        self.assertEqual(stage(r, c, 100)["stage"], 0)


if __name__ == "__main__":
    unittest.main()
