"""📐 주봉(tools/chan_weekly.py) — 주 묶기·연말연초·휴장 주·갱신 순서."""
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan_weekly as w  # noqa: E402

KST = w.KST


class Merge(unittest.TestCase):
    def test_week_ohlc(self):
        rows = w.merge_weeks([(date(2026, 12, 9), 10, 12, 9, 11), (date(2026, 12, 7), 8, 9, 7, 9), (date(2026, 12, 11), 11, 15, 10, 14)])
        self.assertEqual(rows, [["2026-12-07", 8, 15, 7, 14]])

    def test_year_boundary_keeps_order(self):
        rows = w.merge_weeks([(date(2027, 1, 4), 5, 6, 4, 5), (date(2026, 12, 30), 3, 4, 2, 3), (date(2027, 1, 2), 9, 9, 9, 9)])
        # 12/30(수)와 1/2(토)는 같은 주(12/28 월) — 연도가 바뀌어도 한 봉
        self.assertEqual([r[0] for r in rows], ["2026-12-28", "2027-01-04"])
        self.assertEqual(rows[0], ["2026-12-28", 3, 9, 2, 9])

    def test_short_holiday_week_is_one_bar(self):
        rows = w.merge_weeks([(date(2026, 9, 23), 10, 11, 9, 10)])     # 추석 연휴로 하루만 거래한 주
        self.assertEqual(rows, [["2026-09-21", 10, 11, 9, 10]])

    def test_bad_values_dropped(self):
        self.assertEqual(w.merge_weeks([(date(2026, 12, 7), 0, 1, 1, 1)]), [])

    def test_keeps_last_weeks(self):
        days = [(date(2025, 1, 6) + (date(2025, 1, 13) - date(2025, 1, 6)) * i, 1, 2, 1, 1.5) for i in range(100)]
        self.assertEqual(len(w.merge_weeks(days)), w.WEEKS_KEEP)


class Parse(unittest.TestCase):
    def test_yahoo_adjusts_and_merges_extra_today_bar(self):
        j = {"chart": {"result": [{"meta": {"gmtoffset": -18000}, "timestamp": [1765170000, 1765341000],   # 12/8 00:00, 12/9 23:30 ET
                                   "indicators": {"quote": [{"open": [10, 11], "high": [12, 13], "low": [9, 10], "close": [11, 12]}],
                                                  "adjclose": [{"adjclose": [11, 12]}]}}]}}
        self.assertEqual(w.parse_yahoo(j), [["2025-12-08", 10, 13, 9, 12]])

    def test_yahoo_dst_week_not_shifted(self):
        # 서머타임 기간 주봉: 2026-10-05(월) 0시 EDT = 04:00 UTC, 응답 gmtoffset 은 지금(EST −5h) — 한 주 앞으로 밀리면 안 됨
        t = int(datetime(2026, 10, 5, 4, tzinfo=w.timezone.utc).timestamp())
        j = {"chart": {"result": [{"meta": {"gmtoffset": -18000}, "timestamp": [t],
                                   "indicators": {"quote": [{"open": [10], "high": [12], "low": [9], "close": [11]}]}}]}}
        self.assertEqual(w.parse_yahoo(j)[0][0], "2026-10-05")

    def test_kr_not_dividend_adjusted(self):
        j = {"chart": {"result": [{"meta": {"gmtoffset": 32400}, "timestamp": [1797000000],
                                   "indicators": {"quote": [{"open": [100], "high": [110], "low": [90], "close": [100]}], "adjclose": [{"adjclose": [98]}]}}]}}
        self.assertEqual(w.parse_yahoo(j, adjust=False)[0][1:], [100, 110, 90, 100])

    def test_kis(self):
        d = {"output2": [{"stck_bsop_date": "20261211", "stck_oprc": "100", "stck_hgpr": "120", "stck_lwpr": "90", "stck_clpr": "110"},
                         {"stck_bsop_date": "20261204", "stck_oprc": "95", "stck_hgpr": "101", "stck_lwpr": "94", "stck_clpr": "100"}]}
        self.assertEqual(w.parse_kis(d), [["2026-11-30", 95, 101, 94, 100], ["2026-12-07", 100, 120, 90, 110]])


class Dates(unittest.TestCase):
    def test_md_date_new_year(self):
        now = datetime(2027, 1, 3, 10, tzinfo=KST)
        self.assertEqual(w.md_date("12/31", now), date(2026, 12, 31))
        self.assertEqual(w.md_date("01/02", now), date(2027, 1, 2))


def chan(day="12/11", codes=("005930", "NVDA")):
    return {"groups": [{"cc": "kr", "items": [{"code": codes[0], "day": day}]}, {"cc": "us", "items": [{"code": c, "day": day} for c in codes[1:]]}]}


class Build(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "wk.json"
        self.calls = []

    def fetcher(self, cc, code, now):
        self.calls.append(code)
        return [["2026-12-07", 1, 2, 1, 2]]

    def test_first_run_then_cached(self):
        now = datetime(2026, 12, 13, 12, tzinfo=KST)
        out = w.build(chan(), now, self.fetcher, self.path)
        self.assertEqual(sorted(out["items"]), ["005930", "NVDA"])
        w.build(chan(), now.replace(hour=13), self.fetcher, self.path)
        self.assertEqual(len(self.calls), 2)                        # 3시간 안이면 다시 받지 않음
        w.build(chan(), now.replace(hour=16), self.fetcher, self.path)
        self.assertEqual(len(self.calls), 4)

    def test_new_week_refetches(self):
        now = datetime(2026, 12, 13, 12, tzinfo=KST)
        w.build(chan(), now, self.fetcher, self.path)
        w.build(chan(day="12/14"), datetime(2026, 12, 14, 9, 30, tzinfo=KST), self.fetcher, self.path)
        self.assertEqual(len(self.calls), 4)

    def test_limit_per_run_and_failures_wait(self):
        now = datetime(2026, 12, 13, 12, tzinfo=KST)
        w.build(chan(codes=("005930", "A", "B", "C")), now, lambda *a: [], self.path, max_fetch=2)
        out = w.build(chan(codes=("005930", "A", "B", "C")), now, self.fetcher, self.path, max_fetch=2)
        self.assertEqual(self.calls, ["B", "C"])                     # 실패한 두 종목은 3시간 뒤, 처음 보는 두 종목부터
        self.assertEqual(w.payload(out)["items"].keys(), {"B", "C"})

    def test_drops_removed_codes(self):
        now = datetime(2026, 12, 13, 12, tzinfo=KST)
        w.build(chan(), now, self.fetcher, self.path)
        out = w.build(chan(codes=("005930",)), now, self.fetcher, self.path)
        self.assertEqual(list(out["items"]), ["005930"])


if __name__ == "__main__":
    unittest.main()
