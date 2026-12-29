"""12/7 CTO: 대만 가권 — 이번 달 TWSE 조회 실패 시 지난달 말 등락(11/30 +4.61%)을 '오늘 등락'으로 쓰지 않는다."""
import io
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import market_extra as M  # noqa: E402

TPE = ZoneInfo("Asia/Taipei")


def tpe(*a):
    return datetime(*a, tzinfo=TPE)


class ExpectedDay(unittest.TestCase):
    def test_expected_day(self):
        self.assertEqual(M.taiex_expected_day(tpe(2026, 12, 3, 19, 7)).isoformat(), "2026-12-03")   # 목 마감 뒤
        self.assertEqual(M.taiex_expected_day(tpe(2026, 12, 7, 10, 0)).isoformat(), "2026-12-04")   # 월 장중 → 직전 금
        self.assertEqual(M.taiex_expected_day(tpe(2026, 12, 6, 12, 0)).isoformat(), "2026-12-04")   # 일요일


class DailyFetch(unittest.TestCase):
    NOV = {"data": [["2026/11/27", "39,000", "39,400", "38,900", "39,308.08"],
                    ["2026/11/30", "39,400", "41,200", "39,300", "41,119.55"]]}

    def test_current_month_failure_returns_empty(self):
        calls = []

        def fake(req, timeout=8):
            calls.append(req.full_url)
            if "date=20261201" in req.full_url:
                raise OSError("timeout")
            return io.BytesIO(json.dumps(self.NOV).encode())

        with patch.object(M.urllib.request, "urlopen", side_effect=fake), patch.object(M.time, "sleep"):
            self.assertEqual(M.taiex_daily(tpe(2026, 12, 3, 19, 7), months=4, minimum=2), [])
        self.assertEqual(sum("date=20261201" in u for u in calls), 2)        # 이번 달은 한 번 더 시도
        self.assertFalse(any("date=20261101" in u for u in calls))          # 지난달만으로 채우지 않음

    def test_old_last_bar_marked_stale(self):
        daily = [(tpe(2026, 11, 27, 13, 30), [1, 1, 1, 39308.08]), (tpe(2026, 11, 30, 13, 30), [1, 1, 1, 41119.55])]
        with patch.object(M, "datetime", wraps=datetime) as d:
            d.now.return_value = tpe(2026, 12, 3, 19, 7)
            row = M._taiex(daily)
        self.assertTrue(row["stale"])
        self.assertEqual(row["day"], "2026-11-30")


class BriefSkipsStale(unittest.TestCase):
    def test_world_best_ignores_stale(self):
        import brief
        out = {"world": [{"name": "대만 가권지수(TAIEX)", "chg": 4.61, "stale": True}, {"name": "DAX", "chg": 0.4}, {"name": "니케이225", "chg": -2.7}]}
        w = brief.make(out)["world"]
        self.assertEqual(w["best"]["name"], "DAX")
        self.assertEqual((w["up"], w["down"]), (1, 1))


if __name__ == "__main__":
    unittest.main()


class TaiexAnchors(unittest.TestCase):
    """12/7 CTO: 가권 채널은 종목별 기준점(anchors_by_code TAIEX)으로 그린다(공통 기준점이면 폭 과대)."""

    def test_trend_uses_code_anchors(self):
        import asia_quotes
        cfg = {"anchors": {"hi1": ["01/01", "01/01"]}, "anchors_by_code": {"TAIEX": {"hi1": ["10/06", "10/06"]}}}
        seen = []
        with patch.object(asia_quotes, "channel", side_effect=lambda bars, anc, *a, **k: seen.append(anc)), \
                patch.object(asia_quotes, "best_anchors", return_value=None):   # 12/29: 대체 기준점 단계는 test_asia_trend_1229 에서
            asia_quotes.trend({"sym": "TAIEX", "name": "가권", "at": 0}, [["10/%02d" % i, 1, 1, 1, 1] for i in range(1, 31)], cfg, False, "t")
            asia_quotes.trend({"sym": "^N225", "name": "니케이", "at": 0}, [["10/%02d" % i, 1, 1, 1, 1] for i in range(1, 31)], cfg, False, "t")
        self.assertEqual(seen, [{"hi1": ["10/06", "10/06"]}, {"hi1": ["01/01", "01/01"]}])

    def test_config_has_taiex(self):
        c = json.loads((Path(__file__).resolve().parents[1] / "data" / "channels.json").read_text(encoding="utf-8"))
        self.assertIn("TAIEX", c["anchors_by_code"])
