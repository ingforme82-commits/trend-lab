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
        self.assertIn('eu: "🇪🇺"', js)
        self.assertIn('CH_POINTS.has(regular.code)', js)
        self.assertIn('"cn", "eu", "vix"', js)


if __name__ == "__main__":
    unittest.main()
