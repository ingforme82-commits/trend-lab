"""12/7 운영자 '유럽 지수도': 유럽 지수 채널 그룹·장중 시간·포인트 표기."""
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import chan  # noqa: E402

BER = ZoneInfo("Europe/Berlin")


class EuIndex(unittest.TestCase):
    def test_hours(self):
        self.assertTrue(chan._open_now("eu", datetime(2026, 12, 7, 10, 0, tzinfo=BER), "^GDAXI"))
        self.assertFalse(chan._open_now("eu", datetime(2026, 12, 7, 17, 30, tzinfo=BER), "^GDAXI"))
        self.assertFalse(chan._open_now("eu", datetime(2026, 12, 5, 12, 0, tzinfo=BER), "^GDAXI"))   # 토요일

    def test_config(self):
        c = json.loads((ROOT / "data" / "channels.json").read_text(encoding="utf-8"))
        eu = [x[0] for g in c["groups"] if g["cc"] == "eu" for x in g["items"]]
        self.assertEqual(eu, ["^GDAXI", "^FCHI", "^STOXX50E"])
        self.assertTrue(set(eu) <= chan.POINT_CODES)
        for code in eu + ["^GSPC", "TAIEX"]:
            self.assertIn(code, c["anchors_by_code"])
        self.assertNotIn("NQ=F", c["anchors_by_code"])          # 매매 기준 지수는 공통 기준 유지

    def test_screen_points(self):
        js = (ROOT / "news.js").read_text(encoding="utf-8")
        self.assertIn('eu: marketFlag("유럽연합"', js)   # 12/19: 국기 이모지 → SVG 국기로 바뀐 것 반영
        self.assertIn('CH_POINTS.has(regular.code)', js)
        self.assertIn('"cn", "eu", "vix"', js)


if __name__ == "__main__":
    unittest.main()


class EurexFut(unittest.TestCase):
    """12/7: 유렉스 지수 선물(한투 해외선물 현재가) — 근월물 자동, 유럽 카드에 표시용 fut_ref."""

    def test_front_month_rolls_week_before_expiry(self):
        from datetime import date
        import kis
        self.assertEqual(kis.eurex_front("GX", date(2026, 12, 11)), "GXZ26")   # 만기 12/18(셋째 금요일) 7일 전까지
        self.assertEqual(kis.eurex_front("GX", date(2026, 12, 12)), "GXH27")
        self.assertEqual(kis.eurex_front("VG", date(2027, 3, 13)), "VGM27")

    def test_quote_tr_is_read_only(self):
        import kis
        self.assertIn("HHDFC55010000", kis.QUOTE_TR)
        with self.assertRaises(PermissionError):
            kis.get("/x", "OTFM3001U", {})                                     # 해외선물 주문 TR 은 막힘

    def test_attach(self):
        import tempfile
        now = datetime(2026, 12, 7, 16, 58, tzinfo=ZoneInfo("Asia/Seoul"))
        groups = [{"items": [{"code": "^GDAXI", "px": 25917.05, "state": "상단 근접"}, {"code": "^FCHI", "px": 8347.4},
                             {"code": "^STOXX50E", "px": 6201.54}]}]
        at = int(now.timestamp() * 1000) - 60_000
        fake = {"GX": {"code": "GXZ26", "px": 25859.0, "prev": 25869.0, "chg": -0.04, "at": at},
                "VG": {"code": "VGZ26", "px": 6192.0, "prev": 6190.0, "chg": 0.03, "at": at - 3600_000}}
        with tempfile.TemporaryDirectory() as d:
            chan.attach_eu_fut(groups, now, fetch=lambda pre: fake[pre], path=Path(d) / "eu.json")
        dax, cac, sx = groups[0]["items"]
        self.assertEqual((dax["fut_ref"]["code"], dax["fut_ref"]["live"], dax["fut_ref"]["base"]), ("GXZ26", True, 25869.0))
        self.assertEqual((dax["px"], dax["state"]), (25917.05, "상단 근접"))          # 판정 값은 그대로
        self.assertNotIn("fut_ref", cac)                                              # CAC40 은 한투에 없음
        self.assertFalse(sx["fut_ref"]["live"])                                       # 1시간 지난 체결은 '마지막'
