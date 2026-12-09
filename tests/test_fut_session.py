"""12/7 운영자 "S&P500·나스닥 실시간 추세": CME 선물 세션 날짜·거래 시간, 미국 지수 채널 등록."""
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import chan  # noqa: E402

NY = ZoneInfo("America/New_York")


def ny(*a):
    return datetime(*a, tzinfo=NY)


class FutSession(unittest.TestCase):
    def test_session_day_rolls_at_1800_et(self):
        self.assertEqual(chan.fut_session_day(ny(2026, 12, 6, 23, 45)), "12/07")   # 일요일 밤 = 월요일 세션
        self.assertEqual(chan.fut_session_day(ny(2026, 12, 7, 17, 59)), "12/07")
        self.assertEqual(chan.fut_session_day(ny(2026, 12, 7, 18, 0)), "12/08")

    def test_cme_hours(self):
        self.assertTrue(chan.cme_open(ny(2026, 12, 6, 18, 0)))      # 일 18:00 개장
        self.assertFalse(chan.cme_open(ny(2026, 12, 6, 17, 59)))
        self.assertFalse(chan.cme_open(ny(2026, 12, 5, 12, 0)))     # 토요일
        self.assertFalse(chan.cme_open(ny(2026, 12, 7, 17, 30)))    # 매일 17~18시 휴지
        self.assertFalse(chan.cme_open(ny(2026, 12, 4, 17, 0)))     # 금 17:00 마감
        self.assertTrue(chan.cme_open(ny(2026, 12, 8, 3, 0)))

    def test_open_now_futures_vs_index(self):
        t = ny(2026, 12, 6, 23, 45)
        self.assertTrue(chan._open_now("us", t, "NQ=F"))
        self.assertFalse(chan._open_now("us", t, "^GSPC"))         # 지수는 정규장만

    def test_current_bar_uses_session_day(self):
        t = ny(2026, 12, 6, 23, 45)
        bar = [["12/07", 1, 2, 0.5, 1.5]]
        self.assertTrue(chan._is_current_session_bar("us", bar, [["12/04", 1, 1, 1, 1]] + bar, t, "ES=F"))


class UsIndexConfig(unittest.TestCase):
    def test_indices_registered_as_points(self):
        c = json.loads((ROOT / "data" / "channels.json").read_text(encoding="utf-8"))
        codes = [x[0] for g in c["groups"] if g["cc"] == "us" for x in g["items"]]
        self.assertIn("^GSPC", codes)
        self.assertIn("^IXIC", codes)
        self.assertTrue({"^GSPC", "^IXIC"} <= chan.POINT_CODES)


class IndexFutRef(unittest.TestCase):
    """12/7: 지수 카드에 대응 선물 현재가(표시용) — 판정 값(px·state)은 그대로."""

    def test_attach(self):
        groups = [{"items": [{"code": "^GSPC", "px": 7297.07, "state": "상단 근접"}, {"code": "^IXIC", "px": 24186.78}]},
                  {"items": [{"code": "ES=F", "px": 7274.75, "chg": -0.41, "day": "12/07", "live": True},
                             {"code": "NQ=F", "px": 26718.75, "chg": -0.81, "day": "12/07", "live": False}]}]
        now = ny(2026, 12, 7, 1, 30)
        source = int((now - timedelta(minutes=1)).timestamp() * 1000)
        source_view = {"day":"12/07", "px":7274.75, "base":7304.70, "chg":-0.41, "scope":"CME 선물",
                       "source_at":source, "time_kind":"증권사 조회 시각", "live":True}
        groups[1]["items"][0]["display"] = source_view
        chan.attach_fut_ref(groups, now)
        sp, nq = groups[0]["items"]
        self.assertEqual((sp["fut_ref"]["code"], sp["fut_ref"]["chg"], sp["fut_ref"]["live"]), ("ES=F", -0.41, True))
        self.assertEqual((sp["px"], sp["state"]), (7297.07, "상단 근접"))
        self.assertAlmostEqual(sp["fut_ref"]["base"], 7304.70, places=1)
        self.assertEqual(sp["fut_ref"]["at"], source)
        self.assertEqual(sp["fut_ref"]["time_kind"], "증권사 조회 시각")
        self.assertIsNone(nq["fut_ref"]["at"])
        chan.attach_fut_ref(groups, now + timedelta(minutes=4))
        self.assertFalse(sp["fut_ref"]["live"])
        self.assertEqual(sp["fut_ref"]["at"], source)  # 재생성해도 원천 시간이 앞으로 가지 않음
        source_view["day"] = "12/08"
        chan.attach_fut_ref(groups, now)
        self.assertFalse(sp["fut_ref"]["live"])
        self.assertIsNone(sp["fut_ref"]["at"])


if __name__ == "__main__":
    unittest.main()
