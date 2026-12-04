"""dev-20261201-1300 미국 세션·거래일 경계 테스트(12/7 11:00 KST 전후·금→월·휴장일·서머타임·조기 마감)."""
import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import us_session as U  # noqa: E402

KST = ZoneInfo("Asia/Seoul")
NY = ZoneInfo("America/New_York")


def k(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=KST)


def n(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=NY)


class Launch(unittest.TestCase):
    def test_before_and_after_1207_1100_kst(self):
        # 12/7(월) 10:59 KST = 12/6(일) 20:59 ET → 아직 없음 / 11:00 = 21:00 ET 시작
        self.assertEqual(U.market_session(k(2026, 12, 7, 10, 59)), "CLOSED")
        self.assertEqual(U.market_session(k(2026, 12, 7, 11, 0)), "OVERNIGHT")
        self.assertEqual(U.trade_date(k(2026, 12, 7, 11, 0)), date(2026, 12, 7))
        self.assertEqual(U.overnight_venues(k(2026, 12, 7, 11, 0)), ["XNAS"])
        self.assertEqual(U.overnight_venues(k(2026, 12, 7, 10, 59)), [])

    def test_kst_afternoon_is_next_trade_date(self):
        # 12/8(화) 14:00 KST = 12/8 00:00 ET → 화요일 거래일 오버나이트 / 13:59 = 12/7 23:59 ET → 화요일 거래일
        self.assertEqual(U.trade_date(k(2026, 12, 8, 13, 59)), date(2026, 12, 8))
        self.assertEqual(U.trade_date(k(2026, 12, 8, 14, 0)), date(2026, 12, 8))
        self.assertEqual(U.market_session(k(2026, 12, 8, 13, 59)), "OVERNIGHT")
        # 17:55 KST = 03:55 ET → 전환(점검), 18:00 = 04:00 프리마켓
        self.assertEqual(U.market_session(k(2026, 12, 8, 17, 54)), "OVERNIGHT")
        self.assertEqual(U.market_session(k(2026, 12, 8, 17, 55)), "MAINTENANCE")
        self.assertEqual(U.market_session(k(2026, 12, 8, 18, 0)), "PRE")
        self.assertEqual(U.market_session(k(2026, 12, 8, 23, 30)), "REGULAR")
        self.assertEqual(U.market_session(k(2026, 12, 9, 6, 0)), "AFTER")
        # 10:00~11:00 KST = 20:00~21:00 ET 휴지, 거래일은 다음 날
        self.assertEqual(U.market_session(k(2026, 12, 9, 10, 30)), "MAINTENANCE")
        self.assertEqual(U.trade_date(k(2026, 12, 9, 10, 30)), date(2026, 12, 9))
        self.assertEqual(U.trade_date(k(2026, 12, 9, 9, 59)), date(2026, 12, 8))   # 19:59 ET 애프터 = 그날

    def test_kst_midnight_does_not_reset(self):
        # 한국 0시를 넘어도(정규장 중) 미국 거래일은 그대로
        self.assertEqual(U.trade_date(k(2026, 12, 9, 0, 30)), date(2026, 12, 8))


class Weekend(unittest.TestCase):
    def test_friday_to_monday(self):
        self.assertEqual(U.market_session(n(2026, 12, 11, 19, 59)), "AFTER")
        self.assertEqual(U.market_session(n(2026, 12, 11, 20, 30)), "CLOSED")    # 금요일 밤 휴지 아님(다음 세션 없음)
        self.assertEqual(U.market_session(n(2026, 12, 11, 22, 0)), "CLOSED")
        self.assertEqual(U.trade_date(n(2026, 12, 11, 22, 0)), date(2026, 12, 14))
        self.assertEqual(U.market_session(n(2026, 12, 12, 12, 0)), "CLOSED")
        self.assertEqual(U.market_session(n(2026, 12, 13, 20, 30)), "CLOSED")    # 일요일 21:00 전
        self.assertEqual(U.market_session(n(2026, 12, 13, 21, 0)), "OVERNIGHT")
        self.assertEqual(U.trade_date(n(2026, 12, 13, 21, 0)), date(2026, 12, 14))
        self.assertEqual(U.last_regular_date(n(2026, 12, 13, 21, 0)), date(2026, 12, 11))


class Holiday(unittest.TestCase):
    def test_christmas_friday_and_early_close(self):
        # 12/24(목) 조기 마감 13:00, 애프터 17:00 까지, 12/25(금) 휴장 → 목요일 밤 오버나이트 없음
        self.assertEqual(U.market_session(n(2026, 12, 24, 12, 59)), "REGULAR")
        self.assertEqual(U.market_session(n(2026, 12, 24, 13, 0)), "AFTER")
        self.assertEqual(U.market_session(n(2026, 12, 24, 17, 0)), "CLOSED")
        self.assertEqual(U.market_session(n(2026, 12, 24, 21, 30)), "CLOSED")
        self.assertEqual(U.market_session(n(2026, 12, 25, 2, 0)), "CLOSED")
        self.assertEqual(U.trade_date(n(2026, 12, 24, 21, 30)), date(2026, 12, 28))
        self.assertEqual(U.market_session(n(2026, 12, 27, 21, 0)), "OVERNIGHT")

    def test_monday_holiday_starts_monday_night(self):
        # 2027-01-18(월) MLK 휴장: 일요일 밤 없음, 월 21:00 시작 → 화요일 거래일(나스닥 FAQ 예시)
        self.assertEqual(U.market_session(n(2027, 1, 17, 22, 0)), "CLOSED")
        self.assertEqual(U.market_session(n(2027, 1, 18, 2, 0)), "CLOSED")
        self.assertEqual(U.market_session(n(2027, 1, 18, 21, 0)), "OVERNIGHT")
        self.assertEqual(U.trade_date(n(2027, 1, 18, 21, 0)), date(2027, 1, 19))
        self.assertEqual(U.trade_date(n(2027, 1, 18, 10, 0)), date(2027, 1, 19))

    def test_thanksgiving(self):
        # 2027-11-25(목) 휴장: 수 21:00 없음 · 목 21:00 금요일(조기 마감) 세션
        self.assertEqual(U.market_session(n(2027, 11, 24, 21, 30)), "CLOSED")
        self.assertEqual(U.market_session(n(2027, 11, 25, 21, 30)), "OVERNIGHT")
        self.assertEqual(U.trade_date(n(2027, 11, 25, 21, 30)), date(2027, 11, 26))
        self.assertEqual(U.regular_close_minute("2027-11-26"), 780)


class Dst(unittest.TestCase):
    def test_dst_switch_2027(self):
        # 2027-03-14 서머타임 시작: 오버나이트 시작이 KST 11:00 → 10:00 으로 당겨짐
        self.assertEqual(U.market_session(k(2027, 3, 12, 10, 30)), "MAINTENANCE")   # 3/11(목) 20:30 EST
        self.assertEqual(U.market_session(k(2027, 3, 15, 10, 0)), "OVERNIGHT")      # 3/14(일) 21:00 EDT
        self.assertEqual(U.trade_date(k(2027, 3, 15, 10, 0)), date(2027, 3, 15))
        self.assertEqual(U.market_session(k(2027, 3, 15, 22, 30)), "REGULAR")       # 09:30 EDT = 22:30 KST
        # 2027-11-07 서머타임 끝: 다시 KST 11:00
        self.assertEqual(U.market_session(k(2027, 11, 8, 10, 30)), "CLOSED")        # 11/7(일) 20:30 EST
        self.assertEqual(U.market_session(k(2027, 11, 8, 11, 0)), "OVERNIGHT")


class Rows(unittest.TestCase):
    def test_regular_rows_drop_overnight_bar(self):
        rows = [["12/04", 1, 1, 1, 100], ["12/07", 1, 1, 1, 101], ["12/08", 1, 1, 1, 103]]
        # 12/8 02:00 ET(오버나이트 중) → 12/8 봉은 정규장 전이라 빠진다
        self.assertEqual([r[0] for r in U.regular_rows(rows, n(2026, 12, 8, 2, 0))], ["12/04", "12/07"])
        # 정규장 시작 뒤엔 유지
        self.assertEqual([r[0] for r in U.regular_rows(rows, n(2026, 12, 8, 9, 31))], ["12/04", "12/07", "12/08"])

    def test_regular_rows_formats_and_year(self):
        rows = [{"date": "20261231"}, {"date": "20270104"}]
        self.assertEqual(len(U.regular_rows(rows, n(2027, 1, 4, 1, 0), key=lambda r: r["date"])), 1)
        self.assertEqual([r[0] for r in U.regular_rows([["12/31", 0], ["01/04", 0]], n(2027, 1, 4, 10, 0))], ["12/31", "01/04"])


class Models(unittest.TestCase):
    def test_nh_overnight_quote(self):
        now = n(2026, 12, 7, 22, 15).timestamp()
        o = {"marketperiod_cls": "3", "trdprc": "103", "normal_trdprc": "100", "trade_date": "20261208", "quote_time": "221500",
             "acvol": 1500, "normal_acvol": 1000}
        q = U.from_nh(o, now)
        self.assertEqual(q["market_session"], "OVERNIGHT")
        self.assertEqual(q["venue"], "BROKER_DAY")
        self.assertEqual(q["trade_date"], "2026-12-08")
        self.assertEqual((q["latest_price"], q["regular_close"], q["session_volume"]), (103.0, 100.0, 500.0))
        self.assertEqual(q["source_timestamp"], int(now * 1000))   # 다음 날짜 표기를 하루 빼서 맞춤

    def test_yahoo_bar_in_overnight_is_not_after(self):
        t = n(2026, 12, 8, 1, 0).timestamp()
        q = U.from_yahoo_bar(t, 103.0, 100.0, "post")
        self.assertEqual((q["market_session"], q["venue"], q["trade_date"]), ("OVERNIGHT", "XNAS", "2026-12-08"))
        q = U.from_yahoo_bar(n(2026, 12, 7, 17, 0).timestamp(), 101.0, 100.0, "post")
        self.assertEqual(q["market_session"], "AFTER")

    def test_before_launch_no_overnight(self):
        self.assertEqual(U.market_session(n(2026, 12, 2, 1, 0)), "CLOSED")
        self.assertEqual(U.market_session(n(2026, 12, 2, 20, 30)), "CLOSED")


class ChanBars(unittest.TestCase):
    def test_chan_bars_drop_overnight_daily_bar(self):
        """야후 일봉이 오버나이트 체결로 '12/08' 봉을 미리 만들어도 chan.bars 는 12/07 정규장 종가까지만."""
        import tempfile
        from unittest.mock import patch
        import chan
        daily = [["12/01", 1, 1, 1, 100], ["12/02", 1, 1, 1, 101], ["12/03", 1, 1, 1, 102], ["12/04", 1, 1, 1, 103],
                 ["12/07", 1, 1, 1, 104], ["12/08", 104, 106, 103, 105]]
        now = k(2026, 12, 8, 14, 0)          # 12/8 00:00 ET 오버나이트
        with tempfile.TemporaryDirectory() as d:
            with patch.object(chan, "DAILY", Path(d) / "daily.json"), patch.object(chan, "LIVE", Path(d) / "live.json"),                  patch.object(chan, "_yahoo", side_effect=lambda code, rng, iv, odd=None: daily if rng == "6mo" else daily[-1:]),                  patch.dict(sys.modules, {"nhfut": None}):
                rows, live = chan.bars("us", "NVDA", now)
        self.assertEqual(rows[-1][0], "12/07")
        self.assertEqual(rows[-1][4], 104)
        self.assertFalse(live)


class ChanOvernight(unittest.TestCase):
    def test_ext_overnight_display_only(self):
        import chan
        now = k(2026, 12, 8, 13, 0)
        row = {"sym": "NVDA", "px": 103.0, "chg": 3.0, "base": 100.0, "live": True, "stale": False, "sess": "overnight",
               "market_session": "OVERNIGHT", "venue": "XNAS", "venue_name": "나스닥", "trade_date": "2026-12-08", "regular_close": 100.0}
        c = {"at": now.timestamp() - 30, "data": {"rows": [row]}}
        on = chan.ext_overnight("NVDA", now, c)
        self.assertEqual((on["px"], on["trade_date"], on["reference_only"]), (103.0, "2026-12-08", True))
        self.assertIsNone(chan.ext_overnight("NVDA", now, {"at": now.timestamp() - 400, "data": {"rows": [row]}}))   # 오래된 캐시
        self.assertIsNone(chan.ext_overnight("NVDA", now, {"at": now.timestamp(), "data": {"rows": [{**row, "market_session": "REGULAR"}]}}))
        pre = chan.ext_overnight("NVDA", now, {"at": now.timestamp(), "data": {"rows": [{**row, "market_session": "PRE", "sess": "pre"}]}})
        self.assertEqual(pre["market_session"], "PRE")                     # 12/4: 프리마켓 NH 체결도 카드에
        self.assertIsNone(chan.ext_overnight("MU", now, c))

    def test_overnight_extra_fills_symbols_outside_board(self):
        # 12/4 운영자: 시세판에 없는 채널 종목(MRVL·SOXS)이 오버나이트에도 애프터 마지막 체결에 멈추던 문제
        import tempfile
        from pathlib import Path
        import chan
        now = k(2026, 12, 8, 13, 0)
        board = {"at": now.timestamp(), "data": {"rows": [{"sym": "NVDA"}]}}
        asked = []

        def fake(sym):
            asked.append(sym)
            return {"px": 150.0, "chg": -5.0, "base": 157.9, "live": True, "stale": False, "sess": "day", "market_session": "OVERNIGHT"}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            extra = chan.overnight_extra(["NVDA", "MRVL", "SOXS", "^SOX", "NQ=F"], now, board, p, fake)
            self.assertEqual(sorted(asked), ["MRVL", "SOXS"])              # 시세판 종목·지수·선물은 다시 받지 않음
            self.assertEqual(chan.ext_overnight("SOXS", now, extra)["px"], 150.0)
            chan.overnight_extra(["MRVL", "SOXS"], now, board, p, fake)
            self.assertEqual(len(asked), 2)                                 # 55초 캐시
            self.assertEqual(chan.overnight_extra(["MRVL"], k(2026, 12, 9, 1, 0), board, p, fake), {})   # 정규장(동부 11:00)에는 호출 안 함


class Sources(unittest.TestCase):
    def test_kb_and_kis_mapping(self):
        now = n(2026, 12, 8, 22, 0).timestamp()           # 12/8 22:00 ET 오버나이트(거래일 12/9)
        q = U.from_kb({"trdprc": 101, "base_prc": 100, "trade_date": "20261208", "quote_time": "220000"}, now)
        self.assertEqual((q["market_session"], q["venue"], q["trade_date"]), ("OVERNIGHT", "EXCHANGE", "2026-12-09"))
        q = U.from_kis("BAQ", now, 101, 100)
        self.assertEqual((q["market_session"], q["venue"]), ("OVERNIGHT", "BROKER_DAY"))
        q = U.from_kis("NAS", n(2026, 12, 8, 10, 0), 101, 100)
        self.assertEqual((q["market_session"], q["venue"]), ("REGULAR", "EXCHANGE"))


if __name__ == "__main__":
    unittest.main()
