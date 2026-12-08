import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from chan import candle, channel, levels, nxt_view, nxt_window, sector_view, state, _is_current_session_bar  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402

A = {"hi1": ["10/26", "10/31"], "hi2": ["11/09", "11/13"], "lo1": ["10/19", "10/24"], "lo2": ["11/03", "11/12"]}


def rows():
    # 10/20~11/16 하락 채널: 고점 10/28 200 → 11/11 170, 저점 10/22 150 → 11/05 120
    days = ["10/20", "10/21", "10/22", "10/23", "10/27", "10/28", "10/29", "10/30", "11/02", "11/03", "11/04", "11/05",
            "11/06", "11/09", "11/10", "11/11", "11/12", "11/13", "11/16"]
    hi = {"10/28": 200, "11/11": 170}; lo = {"10/22": 150, "11/05": 120}
    out = []
    for d in days:
        h = hi.get(d, 160); l = lo.get(d, 140)
        out.append([d, 150, h, l, 150])
    return out


class T(unittest.TestCase):
    def test_mu_completed_close_replaces_korean_midnight_cache(self):
        import json
        import tempfile
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        import chan
        now = datetime(2026,12,8,23,52,tzinfo=ZoneInfo("Asia/Seoul"))
        old = [["12/04",719.50,743.43,705.61,727.08],["12/07",682.12,682.12,653.88,664.01]]
        final = [old[0],["12/07",682.13,682.13,653.88,678.12],["12/08",682.49,688.56,673.37,676.74]]
        with tempfile.TemporaryDirectory() as td:
            daily, live = Path(td)/"daily.json", Path(td)/"live.json"
            daily.write_text(json.dumps({"MU":{"day":"2026-12-08","rows":old,"odd":[]}}))
            with patch.object(chan,"DAILY",daily),patch.object(chan,"LIVE",live),patch.object(chan,"_yahoo",return_value=final),patch.object(chan,"us_completed_check",return_value={"status":"verified","day":"2026-12-07","sources":{"Yahoo":678.12,"NH":678.12}}):
                data, opened = chan.bars("us","MU",now)
            self.assertTrue(opened)
            self.assertEqual(data[-2][4],678.12)
            self.assertAlmostEqual((data[-1][4]/data[-2][4]-1)*100,-0.2035,places=3)
            cache = json.loads(daily.read_text())["MU"]
            self.assertEqual(cache["day"],"2026-12-07")
            self.assertEqual(cache["rows"][-1][4],678.12)
            self.assertEqual(cache["schema"],"us-completed-close-v1")

    def test_us_completed_regular_date_not_korean_midnight(self):
        from zoneinfo import ZoneInfo
        from us_session import last_completed_regular_date, regular_rows
        kst=ZoneInfo("Asia/Seoul")
        self.assertEqual(last_completed_regular_date(datetime(2026,12,8,0,0,tzinfo=kst)).isoformat(),"2026-12-04")
        self.assertEqual(last_completed_regular_date(datetime(2026,12,8,6,1,tzinfo=kst)).isoformat(),"2026-12-07")
        self.assertEqual(last_completed_regular_date(datetime(2026,12,8,23,52,tzinfo=kst)).isoformat(),"2026-12-07")
        self.assertEqual(regular_rows([["12/07"],["12/08"]],datetime(2026,12,8,17,0,tzinfo=kst)),[["12/07"]])

    def test_mu_crosscheck_same_day_no_guess(self):
        from chan import us_completed_check
        now = datetime(2026,12,8,14,52,tzinfo=timezone.utc)
        nh=lambda:[{"bsop_date":"20261207","close_prc":"678.12"},{"bsop_date":"20261208","close_prc":"676.74"}]
        kis=lambda:[{"xymd":"20261207","clos":"678.12"}]
        self.assertEqual(us_completed_check("MU","2026-12-07",["12/07",0,0,0,664.01],now,nh=nh,kis_fetch=kis)["status"],"conflict")
        self.assertEqual(us_completed_check("MU","2026-12-07",["12/07",0,0,0,678.12],now,nh=nh,kis_fetch=kis)["status"],"verified")
        self.assertEqual(us_completed_check("MU","2026-12-07",["12/07",0,0,0,678.12],now,nh=lambda:[],kis_fetch=lambda:[])["status"],"single_source")

    def test_koru_rolling_window_fixed_historical_channel(self):
        import json
        cfg = json.loads((Path(__file__).resolve().parents[1] / "data" / "channels.json").read_text(encoding="utf-8"))
        rows = [["10/05",22.75,23.17,22.44,22.78],["10/06",22.34,22.4,21.01,21.01],["10/07",19.6,20.4,19.03,20.05],["10/08",18.75,18.82,16.96,17.65],["10/09",18.15,18.22,17.65,17.85],["10/12",16.56,16.57,15.61,15.74],["10/13",13.78,14.76,13.75,14.72],["10/14",13.45,13.89,12.88,12.93],["10/15",10.59,12.07,10.45,12.01],["10/16",11.69,11.72,10.53,10.64],["10/19",12.48,12.51,11.88,11.92],["10/20",10.9,11.84,10.78,11.34],["10/21",12.3,12.37,11.28,11.94],["10/22",10.83,11.16,10,10.19],["10/23",10.43,10.85,10.29,10.58],["10/26",10.55,11.2,10.35,10.89],["10/27",11.52,12.03,11.29,11.86],["10/28",13.21,13.89,13.06,13.78],["10/29",12.65,12.94,12.21,12.73],["10/30",10.84,11.13,10.11,10.63],["11/02",11.75,11.86,10.32,10.37],["11/03",11.12,11.34,10.83,11.01],["11/04",10.85,11.55,10.23,10.43],["11/05",8.92,9.07,6.46,6.53],["11/06",7.15,7.3,6.74,6.91],["11/09",6.95,7.9,6.82,7.69],["11/10",7.29,7.74,6.95,7.21],["11/11",8.3,8.94,8.16,8.54],["11/12",7.65,8.29,7.63,8.12],["11/13",7.75,7.88,7.12,7.68],["11/16",7,7.15,6.61,6.67],["11/17",6.59,6.59,5.92,6.48],["11/18",6.8,6.88,6.41,6.67],["11/19",7.2,7.39,6.33,6.35],["11/20",5.98,6.09,4.59,4.76],["11/23",6.53,6.53,6.02,6.13],["11/24",5.79,5.86,5.21,5.47],["11/25",4.64,5.3,4.4,5.27],["11/27",5.86,6.12,5.65,6.01],["11/30",7,7.41,6.93,7.22],["12/01",7.6,7.91,7.37,7.89],["12/02",7.67,8.12,7.63,7.76],["12/03",8.33,8.96,8.25,8.84],["12/04",7.5,7.81,7.34,7.63],["12/07",6.98,7.15,6.69,7]]
        ch = channel(rows, cfg["anchors_by_code"]["KORU"], cfg["contact_rules"], last_closed=True)
        self.assertIsNotNone(ch)
        self.assertTrue(ch["channel_valid"])
        self.assertAlmostEqual(ch["up_now"], 4.5483333333, places=3)
        self.assertAlmostEqual(ch["lo_now"], 2.89, places=3)
        self.assertGreater(rows[-1][4], ch["up_now"])
        self.assertLess(rows[-1][4], ch["ma5"])

    def test_us_leverage_seven_unique(self):
        import json
        cfg = json.loads((Path(__file__).resolve().parents[1] / "data" / "channels.json").read_text(encoding="utf-8"))
        groups = [g for g in cfg["groups"] if g["cc"] == "us"]
        group = next(g for g in groups if g["sector"] == "미국 핵심 레버리지 7종")
        expected = {"ANTO", "KORU", "SOXL", "NVDL", "TSMX", "SPCH", "LLYX"}
        self.assertEqual({code for code, _ in group["items"]}, expected)
        self.assertEqual(len(group["items"]), 7)
        all_codes = [code for g in groups for code, _ in g["items"]]
        self.assertTrue(all(all_codes.count(code) == 1 for code in expected))
        self.assertEqual(set(cfg["leveraged_monitor"]["new_codes"]), {"ANTO", "SPCH", "LLYX"})

    def test_channel_lines(self):
        ch = channel(rows(), A)
        self.assertEqual([rows()[i][0] for i in ch["hi"]], ["10/28", "11/11"])
        self.assertAlmostEqual(ch["su"], -3.0)                    # 30 내림 / 10봉
        self.assertAlmostEqual(ch["up_now"], 170 - 3 * 3)

    def test_state_needs_ma5(self):                               # 운영자 11/17: 채널 돌파는 5일선도 같이
        ch = {"up_now": 100, "lo_now": 80, "ma5": 110, "gap_next": -1}
        self.assertEqual(state(ch, 105, False), "채널 위·5일선 아래")
        ch["ma5"] = 100
        self.assertEqual(state(ch, 105, False), "돌파 확인")
        self.assertEqual(state(ch, 105, True), "돌파 시도(장중)")
        self.assertEqual(state(ch, 100.5, False), "돌파 관찰·상단 근접")     # +1% 안은 돌파 아님(11/19: 5일선 위·상단 3% 안 = 돌파 관찰)
        self.assertEqual(state(ch, 79, False), "하단 이탈")

    def test_breakout_needs_prior_high(self):                    # 운영자 11/19: 채널 상단 +1%와 수평 저항(전고점)을 같이
        ch = {"up_now": 100, "lo_now": 80, "ma5": 100, "gap_next": -1, "res_h": 110}
        self.assertEqual(state(ch, 105, False), "채널 돌파·전고점 아래")
        self.assertEqual(state(ch, 111, False), "돌파 확인")
        self.assertEqual(state({**ch, "gap_next": -6}, 94, False), "채널 안")   # 채널선만 가깝고 전고점 +17% → 근접 아님

    def test_levels_swing_high(self):
        r = [["d%d" % i, 10, h, h - 5, h - 2] for i, h in enumerate([20, 21, 22, 30, 22, 21, 20, 19, 25, 18, 17, 16, 15, 14])]
        lv = levels(r, 15)
        self.assertEqual((lv["res_h"], lv["res_day"]), (25, "d8"))     # 현재가 바로 위 스윙 고점(좌우 3봉)

    def test_sector_needs_weakest(self):                         # 운영자 11/19: 대장만 갈 수 없다
        a = {"name": "대장", "code": "A", "px": 120, "up_now": 100, "res_h": 110, "state": "돌파 확인"}
        b = {"name": "약체", "code": "B", "px": 90, "up_now": 100, "res_h": 105, "state": "채널 안"}
        v = sector_view([a, b])
        self.assertEqual((v["state"], v["broke"], v["laggard"]), ("섹터 돌파 아님", 1, "약체"))
        self.assertEqual(sector_view([a, {**b, "px": 111, "state": "돌파 확인"}])["state"], "섹터 돌파 확인")

    def test_market_session_bar_requires_current_local_date(self):
        kst = timezone(timedelta(hours=9))
        now = datetime(2026, 11, 26, 9, 15, tzinfo=kst)
        prior = [["11/25", 100, 101, 99, 100]]
        current = [["11/26", 100, 101, 99, 100]]
        self.assertFalse(_is_current_session_bar("jp", prior, prior, now))
        self.assertTrue(_is_current_session_bar("jp", current, current, now))
        lunch = datetime(2026, 11, 26, 12, 0, tzinfo=kst)
        self.assertFalse(_is_current_session_bar("jp", current, current, lunch))

    def test_nxt_window(self):
        kst = timezone(timedelta(hours=9))
        at = lambda h, m=0, d=18: nxt_window(datetime(2026, 11, d, h, m, tzinfo=kst))
        self.assertTrue(at(8)); self.assertTrue(at(8, 49)); self.assertFalse(at(8, 50)); self.assertFalse(at(9)); self.assertFalse(at(15, 29))
        self.assertTrue(at(15, 30)); self.assertTrue(at(21)); self.assertFalse(at(7, 59)); self.assertFalse(at(16, 0, 21))

    def test_nxt_view_after_and_pre(self):
        r = rows()
        ch = channel(r, A)
        after = nxt_view(r, ch, 175.0, "11/16")                  # 오늘 봉(11/16) 있음 → 오늘 칸 선, 종가 자리에 넥장가
        self.assertEqual(after["session"], "애프터")
        self.assertAlmostEqual(after["up"], round(ch["up_now"], 2))
        self.assertAlmostEqual(after["ma5"], round((150 * 4 + 175) / 5, 2))
        self.assertEqual(after["state"], "돌파 시도(넥장)")      # 상단 161 +1% 위 · 5일선 155 위
        pre = nxt_view(r, ch, 150.0, "11/17")                    # 오늘 봉 전 → 다음 칸 선
        self.assertEqual(pre["session"], "프리")
        self.assertAlmostEqual(pre["up"], round(ch["up_next"], 2))
        self.assertAlmostEqual(pre["ma5"], 150.0)

    def test_candles(self):
        self.assertEqual(candle(100, 112, 99, 111, 100)["kind"], "bigup")
        self.assertEqual(candle(100, 101, 90, 100.5, 100)["kind"], "hammer")
        self.assertEqual(candle(100, 110, 99.5, 100.8, 100)["kind"], "shoot")
        self.assertEqual(candle(100, 103, 97, 100.2, 100)["kind"], "doji")
        self.assertEqual(candle(100, 100, 100, 100, 100)["kind"], "flat")


class IpoAndJpStaleTest(unittest.TestCase):
    """11/28: ANT 전일 종가·상장일 기준값, 일본 일봉 전 거래일 누락 시 stale."""
    KST = timezone(timedelta(hours=9))

    def test_jp_missing_previous_trading_day_is_stale(self):
        from chan import jp_daily_stale
        sat = datetime(2026, 11, 28, 2, 0, tzinfo=self.KST)          # 토 새벽: 기대 = 11/27(금)
        self.assertTrue(jp_daily_stale("11/26", sat))
        self.assertFalse(jp_daily_stale("11/27", sat))
        mon_am = datetime(2026, 11, 30, 8, 0, tzinfo=self.KST)       # 월 장 전: 기대 = 11/27
        self.assertFalse(jp_daily_stale("11/27", mon_am))
        jan = datetime(2027, 1, 4, 16, 0, tzinfo=self.KST)            # 연말 넘김
        self.assertTrue(jp_daily_stale("12/30", jan))

    def test_ipo_prev_close_uses_previous_close_not_chart_window(self):
        from chan import ipo_prev_close
        from zoneinfo import ZoneInfo
        ny = ZoneInfo("America/New_York")
        meta = {"chartPreviousClose": 97.17, "previousClose": 82.79}
        self.assertEqual(ipo_prev_close(meta, [], ny, 83), 82.79)
        t1 = int(datetime(2026, 11, 25, 15, 55, tzinfo=ny).timestamp()) * 1000
        t2 = int(datetime(2026, 11, 27, 10, 0, tzinfo=ny).timestamp()) * 1000
        reg = [[t1, 82, 83, 82, 82.79, "reg"], [t2, 85, 92, 84, 91.5, "reg"]]
        self.assertEqual(ipo_prev_close({"chartPreviousClose": 97.17}, reg, ny, 83), 82.79)

    def test_ipo_base_from_listing_day_and_cached(self):
        import tempfile
        from chan import ipo_base
        daily = [["2026-11-19", 111.5, 115.1, 92.72, 97.17], ["2026-11-25", 77.93, 85.92, 73.85, 82.79]]
        calls = []
        def fake(code):
            calls.append(code); return daily
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ipo.json"
            e = ipo_base("ANT", "2026-11-19", "2026-11-27", daily=fake, path=p)
            self.assertEqual((e["open1"], e["open1_day"], e["hi"], e["lo"]), (111.5, "2026-11-19", 115.1, 73.85))
            ipo_base("ANT", "2026-11-19", "2026-11-27", daily=fake, path=p)
            self.assertEqual(len(calls), 1)                          # 같은 날은 저장값 재사용
            later = lambda code: [["2026-12-01", 90, 99, 88, 95]]     # 창이 밀려도 첫 시가·고점 유지
            e = ipo_base("ANT", "2026-11-19", "2026-12-01", daily=later, path=p)
            self.assertEqual((e["open1"], e["hi"], e["lo"]), (111.5, 115.1, 73.85))


class ChinaHongKongTest(unittest.TestCase):
    """11/28 1b: 중국·홍콩 반도체 묶음 — 장 시간(종목별)·가격제한폭·금액 표기."""
    def test_open_hours_by_exchange(self):
        from chan import _open_now
        kst = timezone(timedelta(hours=9))
        at = lambda h, m: datetime(2026, 11, 27, h, m, tzinfo=kst)     # 금요일, 현지 = KST - 1시간
        self.assertTrue(_open_now("cn", at(16, 30), "0981.HK"))         # 홍콩 15:30
        self.assertFalse(_open_now("cn", at(16, 30), "688825.SS"))      # 상하이 15:00 마감 뒤
        self.assertTrue(_open_now("cn", at(10, 45), "002371.SZ"))       # 선전 09:45
        self.assertFalse(_open_now("cn", at(12, 45), "688981.SS"))      # 점심 11:45
        self.assertTrue(_open_now("cn", at(12, 45), "1347.HK"))         # 홍콩은 12:00까지
        self.assertFalse(_open_now("cn", datetime(2026, 11, 28, 11, 0, tzinfo=kst), "0981.HK"))   # 토

    def test_price_limit(self):
        from chan import cn_limit_pct, cn_limit_state
        self.assertEqual(cn_limit_pct("688825.SS"), 20.0)
        self.assertEqual(cn_limit_pct("603986.SS"), 10.0)
        self.assertEqual(cn_limit_pct("002371.SZ"), 10.0)
        self.assertIsNone(cn_limit_pct("1347.HK"))
        self.assertEqual(cn_limit_state("688347.SS", 20.0), "상한가")
        self.assertEqual(cn_limit_state("002371.SZ", 10.0), "상한가")
        self.assertIsNone(cn_limit_state("688825.SS", 12.97))
        self.assertIsNone(cn_limit_state("1347.HK", 20.69))             # 홍콩은 제한폭 없음
        self.assertEqual(cn_limit_state("603986.SS", -9.98), "하한가")

    def test_money_format(self):
        from chan import _fmt
        self.assertEqual(_fmt("hk", 53.4), "HK$53.40")
        self.assertEqual(_fmt("cn", 527.38), "527.38위안")


class StockAnchorsTest(unittest.TestCase):
    """11/28 운영자 '중국·홍콩 추세선 2점씩': 종목별 기준점 — 상승 채널도 두 선이 같은 방향·교차 없음."""
    @staticmethod
    def zigzag(slope):
        import math
        rows, d0 = [], datetime(2026, 9, 1)
        for i in range(45):
            mid = 100 + slope * i + 6 * math.sin(i / 2.2)
            day = (d0 + timedelta(days=i)).strftime("%m/%d")
            rows.append([day, mid, mid + 2, mid - 2, mid + 0.5])
        return rows

    def test_uptrend_channel_both_lines_rise(self):
        from chan import best_anchors, swing_anchors
        rows = self.zigzag(1.0)
        a = best_anchors(rows)
        self.assertIsNotNone(a)
        ch = channel(rows, a)
        self.assertTrue(ch["channel_width_valid"])
        self.assertGreater(ch["su"], 0); self.assertGreater(ch["sl"], 0)
        self.assertLess(abs(ch["su"] - ch["sl"]), 0.5)
        self.assertIsNotNone(swing_anchors(rows))

    def test_downtrend_channel_both_lines_fall(self):
        from chan import best_anchors
        rows = self.zigzag(-1.0)
        ch = channel(rows, best_anchors(rows))
        self.assertTrue(ch["channel_width_valid"])
        self.assertLess(ch["su"], 0); self.assertLess(ch["sl"], 0)


if __name__ == "__main__":
    unittest.main()


class AutoAnchorsTest(unittest.TestCase):
    """11/28 운영자: 종목별 기준점 일주일마다 자동 갱신."""
    def test_refresh_after_days_and_reset(self):
        import tempfile
        from unittest import mock
        import chan
        stored = {"hi1": ["10/01", "10/01"], "hi2": ["10/05", "10/20"], "lo1": ["10/02", "10/02"], "lo2": ["10/06", "10/20"]}
        newa = {"hi1": ["10/10", "10/10"], "hi2": ["10/15", "10/20"], "lo1": ["10/11", "10/11"], "lo2": ["10/16", "10/20"]}
        c = {"anchors_by_code": {"X": stored}, "anchors_auto": {"refresh_days": 7, "set": "2026-11-28", "reset": "2026-11-28"}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(chan, "ANCHOR_STATE", chan.Path(d) / "a.json"), \
                mock.patch.object(chan, "best_anchors", return_value=newa) as best:
            self.assertEqual(chan.auto_anchors("X", [], c, "2026-12-03"), stored)      # 5일: 저장값
            best.assert_not_called()
            self.assertEqual(chan.auto_anchors("X", [], c, "2026-12-05"), newa)        # 7일: 다시 고름
            self.assertEqual(chan.auto_anchors("X", [], c, "2026-12-06"), newa)        # 캐시 재사용
            self.assertEqual(best.call_count, 1)
            c["anchors_auto"]["reset"] = "2026-12-07"                                   # 며칠 내 강제 갱신
            chan.auto_anchors("X", [], c, "2026-12-07")
            self.assertEqual(best.call_count, 2)
        self.assertIsNone(chan.auto_anchors("Y", [], c))                                 # 종목별 기준점 없으면 공통


class ChannelResetTest(unittest.TestCase):
    """11/30 티켓 dev-20261130-2300: 상·하단 기울기 부호가 반대(쐐기·확산)면 '채널 재설정 필요', 레버리지 카드 전저점·전고점."""
    def wedge_rows(self):
        from datetime import date, timedelta
        d0, out = date(2026, 10, 1), []
        for i in range(30):                                  # 고점은 내려오고 저점은 올라오는 수렴(쐐기)
            hi, lo = 120 - i * 0.6, 80 + i * 0.6
            mid = (hi + lo) / 2
            h = hi if i % 6 == 0 else mid + 2
            l = lo if i % 6 == 3 else mid - 2
            out.append([(d0 + timedelta(days=i)).strftime("%m/%d"), mid, h, l, mid])
        return out

    def test_slope_sign(self):
        from chan import slope_reset_why
        self.assertIsNone(slope_reset_why(-1, -0.5))
        self.assertIsNone(slope_reset_why(1, 0.5))           # 상승 채널·인버스 거울은 유지
        self.assertIn("쐐기", slope_reset_why(-1, 0.1))
        self.assertIn("확산", slope_reset_why(1, -0.1))

    def test_wedge_channel_reset_state(self):
        from chan import best_anchors
        import chan
        rows = self.wedge_rows()
        d = [r[0] for r in rows]
        a = {"hi1": [d[0], d[0]], "hi2": [d[6], d[27]], "lo1": [d[3], d[3]], "lo2": [d[9], d[27]]}
        ch = channel(rows, a)
        self.assertTrue(ch["channel_reset"]); self.assertFalse(ch["channel_valid"])
        self.assertIn("쐐기", ch["reset_why"])
        self.assertEqual(chan.state(ch, rows[-1][4], False), "채널 재설정 필요")
        self.assertEqual(chan.stage(rows, ch, 200)["stage"], 0)
        b = best_anchors(rows)                               # 쐐기 조합은 고르지 않는다
        if b:
            self.assertFalse(channel(rows, b)["channel_reset"])

    def test_default_rules_keep_current_behavior(self):
        rows = StockAnchorsTest.zigzag(-1.0)
        from chan import best_anchors
        r0 = {"tolerance_pct": 0.75, "min_spacing_bars": 3}
        self.assertEqual(best_anchors(rows, r0), best_anchors(rows, {**r0, "anchor_min_gap_lo": 3}))
        ch = channel(rows, best_anchors(rows, r0), r0)
        self.assertFalse(ch["channel_reset"])

    def test_swing_levels_and_leveraged(self):
        from chan import swing_levels, attach_leveraged
        lows = [14, 13, 12, 13, 14, 15, 14, 10, 11, 12.5, 13, 12.01, 13, 14, 13.8]
        rows = [[f"11/{i + 1:02d}", v + 1, v + 2, v, v + 0.5] for i, v in enumerate(lows)]
        lv = swing_levels(rows)
        self.assertEqual([x[1] for x in lv["lows"]], [12.01, 10])
        base = {"code": "NVDA", "name": "엔비디아", "state": "채널 안", "px": 150, "up_now": 164, "lo_now": 110, "channel_valid": True}
        it = {"code": "NVDL", "rows": rows}
        groups = [{"items": [base]}, {"items": [it, {"code": "SOXL", "rows": rows}]}]
        attach_leveraged(groups, {"_note": "x", "NVDL": "NVDA", "SOXL": None, "KORU": None}, {"SOXL"})
        self.assertTrue(groups[1]["items"][1]["lev"]["inverse"]); self.assertFalse(it["lev"]["inverse"])
        self.assertEqual(it["lev"]["base"]["code"], "NVDA"); self.assertEqual([x[1] for x in it["swing"]["lows"]], [12.01, 10])
        self.assertNotIn("base", groups[1]["items"][1]["lev"])
        self.assertNotIn("lev", base)

    def test_inverse_mirror_1201(self):
        """12/1 운영자 '추천대로'(CIO 미국 숏 정비): SOXS 기초 = NVDA, SKDD = SKHY 장중 + 000660 함께 보기, SOX 지수는 '^SOX' 표시용."""
        import json
        from pathlib import Path
        from chan import attach_leveraged
        c = json.loads((Path(__file__).resolve().parents[1] / "data" / "channels.json").read_text(encoding="utf-8"))
        lev = c["leveraged"]
        self.assertEqual(lev["SOXS"]["code"], "NVDA")
        self.assertEqual(lev["NVDQ"], "NVDA")
        self.assertEqual((lev["SKDD"]["code"], lev["SKDD"]["also"]), ("SKHY", "000660"))
        self.assertEqual(lev["SQQQ"]["code"], "NQ=F")
        codes = {code for g in c["groups"] for code, _ in g["items"]}
        self.assertIn("^SOX", codes)
        self.assertNotIn("SOX", codes)                       # 'SOX' 로 넣으면 long_core SOXL chan ["SOX","SOXL"] 이 켜져 운영자 결정 ①이 뒤집힘
        self.assertTrue(all(g.get("display_only") for g in c["groups"] if any(code == "^SOX" for code, _ in g["items"])))
        skhy = {"code": "SKHY", "name": "SK하이닉스 ADR", "state": "채널 돌파", "px": 128.4, "up_now": 121.5, "lo_now": 108.5}
        hynix = {"code": "000660", "name": "SK하이닉스", "state": "채널 돌파", "px": 1249000, "chg": 1.2, "day": "11/28"}
        skdd = {"code": "SKDD", "rows": [], "channel_reset": True}
        attach_leveraged([{"items": [skhy, hynix]}, {"items": [skdd]}], {"SKDD": lev["SKDD"]}, {"SKDD"})
        self.assertTrue(skdd["lev"]["inverse"])
        self.assertEqual(skdd["lev"]["base"]["code"], "SKHY")
        self.assertEqual(skdd["lev"]["also"]["code"], "000660")
        self.assertEqual(skdd["lev"]["also"]["px"], 1249000)


class OddBarTest(unittest.TestCase):
    """11/30 2차(티켓 dev-20261130-2300): 대만 11/24 상한가 고정봉 같은 비정상 봉은 기준점·접촉 후보에서 뺀다."""

    def test_odd_bars_detect(self):
        from chan import odd_bars
        rows = [[f"11/{i + 1:02d}", 100, 103, 97, 100] for i in range(22)]
        rows.append(["11/24", 120, 120, 120, 120])          # 시=고=저=종, 거래량 작음 → 비정상
        rows.append(["11/25", 75.05, 75.05, 74.45, 75.05])   # 시=고=종, 폭 0.8%, 거래량 0.33배 → 비정상
        rows.append(["11/26", 110, 110, 110, 110])           # 한 값이지만 거래량 평소 수준 → 정상(실제 거래)
        vols = [1000] * 22 + [200, 330, 900]
        self.assertEqual(odd_bars(rows, vols), ["11/24", "11/25"])
        self.assertEqual(odd_bars([["10/23", 5, 5, 5, 5]], [0]), ["10/23"])   # 거래량 0 자리표시 봉

    def test_odd_bar_not_anchor(self):
        rs = rows()
        spike = ["11/12", 150, 230, 230, 230]                # 11/12 에 튀는 한 값 봉 → 상단 둘째 기준점이 되면 안 됨
        rs = [spike if r[0] == "11/12" else r for r in rs]
        a = {**A, "hi2": ["11/09", "11/13"]}
        bad = channel(rs, a)
        good = channel(rs, a, {"exclude_days": ["11/12"]})
        self.assertIn(rs.index(spike), bad["hi"])
        self.assertNotIn(rs.index(spike), good["hi"])
        self.assertAlmostEqual(good["su"], -3.0)             # 10/28 200 → 11/11 170 그대로
        from chan import swing_levels
        lv = swing_levels(rs, exclude_days=["11/12"])
        self.assertNotIn(230, [x[1] for x in lv["highs"]])

    def test_a_rules_width_reset(self):
        r = {"tolerance_pct": 0.75, "min_spacing_bars": 3, "max_width_reset": 0.40}
        ch = channel(rows(), A, r)                          # 폭 (161-114)/150 ≈ 31% → 유지
        self.assertFalse(ch["channel_reset"])
        wide = [[d, o, h, l, 80] for d, o, h, l, _ in rows()]
        ch2 = channel(wide, A, r)
        self.assertTrue(ch2["channel_reset"]); self.assertIn("폭 과대", ch2["reset_why"])
