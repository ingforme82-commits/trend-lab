"""12/7 넥장 프리·애프터 현재가(/nx): 장 시간·오늘 체결만, 등락은 KRX 종가 대비."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import daily_q as dq  # noqa: E402

KST = timezone(timedelta(hours=9))
MON_PRE = datetime(2026, 12, 7, 8, 7, tzinfo=KST)
BARS = [["2026-12-03", 1, 1, 1, 1337000.0], ["2026-12-04", 1, 1, 1, 1268000.0]]


def naver_row(code, px, stamp, prev):
    return {"itemCode": code, "closePriceRaw": str(px), "compareToPreviousClosePriceRaw": str(abs(px - prev)),
            "compareToPreviousPrice": {"code": "2" if px > prev else "5"}, "localTradedAt": stamp, "marketStatus": "OPEN"}


class NxTest(unittest.TestCase):
    def setUp(self):
        dq._nx.clear(); dq._ref.clear(); dq._ip.clear(); dq._all.clear()

    def test_session(self):
        self.assertEqual(dq.nx_session(MON_PRE), "프리")
        self.assertIsNone(dq.nx_session(MON_PRE.replace(hour=9, minute=10)))
        self.assertEqual(dq.nx_session(MON_PRE.replace(hour=16)), "애프터")
        self.assertIsNone(dq.nx_session(MON_PRE.replace(day=6)))     # 일요일

    def test_fetch_vs_krx_close(self):
        rows = [naver_row("000660", 1280000, "2026-12-07T08:07:30+09:00", 1253000),
                naver_row("005930", 190000, "2026-12-04T19:59:00+09:00", 189000)]     # 지난 거래일 체결은 버린다
        body = ('{"datas": %s}' % __import__("json").dumps(rows)).encode()
        resp = type("R", (), {"read": lambda self: body})()
        with patch.object(dq.urllib.request, "urlopen", return_value=resp), patch.object(dq, "_naver", return_value=BARS):
            out = dq.nx_fetch(["000660", "005930"], MON_PRE.replace(second=30))
        self.assertEqual(list(out), ["000660"])
        q = out["000660"]
        self.assertEqual((q["px"], q["ref"], q["ref_day"], q["session"]), (1280000.0, 1268000.0, "2026-12-04", "프리"))
        self.assertAlmostEqual(q["chg"], 0.95)

    def test_samsung_pref_nx_fallback_rejects_stale_fake_and_wrong_session(self):
        now = MON_PRE.replace(hour=19, minute=25)
        def row(day, clock, px, vol):
            return {"stck_bsop_date": day, "stck_cntg_hour": clock, "stck_prpr": str(px), "cntg_vol": str(vol)}
        rows = [row("20261204", "192400", 999999, 10),
                row("20261207", "192600", 999999, 10),
                row("20261207", "192500", 999999, 0),
                row("20261207", "153000", 999999, 10),
                row("20261207", "192400", 155000, 12)]
        calls = []
        def get(path, tr, args):
            calls.append((path, tr, args))
            return {"rt_cd":"0", "output2":rows}
        result = dq.nx_minute_fallback("005935", now, get)
        self.assertEqual((result["px"], result["session"], result["time_kind"], result["last_only"]), (155000, "애프터", "1분봉", False))
        self.assertEqual(calls[0][2]["FID_COND_MRKT_DIV_CODE"], "NX")
        self.assertEqual(calls[0][2]["FID_INPUT_DATE_1"], "20261207")
        self.assertIsNone(dq.nx_minute_fallback("005930", now, get))
        closed = dq.nx_minute_fallback("005935", now.replace(hour=20, minute=5), get)
        self.assertTrue(closed["last_only"])

    def test_samsung_pref_fallback_uses_krx_close_not_integrated(self):
        now = MON_PRE.replace(hour=19, minute=25)
        empty = type("R", (), {"read": lambda self: b'{"datas": []}'})()
        fallback = {"px": 155000, "at": int(now.timestamp() * 1000), "session": "애프터", "time_kind": "1분봉"}
        with patch.object(dq.urllib.request, "urlopen", return_value=empty), \
             patch.object(dq, "nx_verified_fallback", return_value=fallback), \
             patch.object(dq, "nx_krx_close", return_value=(152500, "2026-12-07")):
            out = dq.nx_fetch(["005935"], now)
        self.assertEqual(out["005935"]["ref"], 152500)
        self.assertEqual(out["005935"]["chg"], 1.64)

    def test_chan_fallback_is_nxt_not_krx(self):
        import chan
        now = MON_PRE.replace(hour=19, minute=25)
        empty = type("R", (), {"read": lambda self: b'{"datas": []}'})()
        quote = {"px": 155000, "at": int(now.timestamp() * 1000),
                 "day": "2026-12-07", "status": "OPEN", "venue": "NXT",
                 "session": "애프터", "time_kind": "1분봉"}
        with patch.object(chan, "_load", return_value={}), patch.object(chan, "_save"), \
             patch.object(chan.urllib.request, "urlopen", return_value=empty), \
             patch.object(dq, "nx_verified_fallback", return_value=quote), \
             patch("krx.quotes") as krx:
            got = chan._nxt_quotes(["005935"], now)
        self.assertEqual(got["005935"]["px"], 155000)
        self.assertFalse(got["005935"]["last_only"])
        self.assertEqual(got["005935"]["venue"], "NXT")
        krx.assert_not_called()

    def test_ws_pref_quote_requires_today_real_clock_and_nxt(self):
        now = MON_PRE.replace(hour=19, minute=25)
        q = {"px":154100,"t":"192459","mk":"NXT","at":int(now.timestamp()*1000)}
        data = {"src":"KIS-WS","q":{"SMSNP":q}}
        out = dq.nx_ws_fallback("005935",now,data)
        self.assertEqual(out["px"],154100)
        self.assertEqual(out["at"],int(now.timestamp()*1000)-1000)
        q["mk"]="KRX+NXT"
        self.assertIsNone(dq.nx_ws_fallback("005935",now,data))
        q["mk"]="NXT"; q["at"]-=86400000
        self.assertIsNone(dq.nx_ws_fallback("005935",now,data))
        q["at"]=int(now.timestamp()*1000); q["t"]="192600"
        self.assertIsNone(dq.nx_ws_fallback("005935",now,data))

    def test_over_quote_ignores_regular_stale_and_future(self):
        now = MON_PRE.replace(hour=19, minute=25)
        over = {"tradingSessionType":"AFTER_MARKET","overPrice":"154,100",
                "localTradedAt":"2026-12-07T19:24:50+09:00","overMarketStatus":"OPEN"}
        data = {"datas":[{"itemCode":"005935","closePrice":"152500","overMarketPriceInfo":over}]}
        self.assertEqual(dq.nx_over_fallback("005935",now,data)["px"],154100)
        over["localTradedAt"]="2026-12-06T19:24:50+09:00"
        self.assertIsNone(dq.nx_over_fallback("005935",now,data))
        over["localTradedAt"]="2026-12-07T19:26:50+09:00"
        self.assertIsNone(dq.nx_over_fallback("005935",now,data))
        over["localTradedAt"]="2026-12-07T19:24:50+09:00"; over["market"]="KRX"
        self.assertIsNone(dq.nx_over_fallback("005935",now,data))

    def test_nx_outside_session_empty(self):
        calls = []
        out = dq.nx("000660", "1.1.1.1", fetcher=lambda c, n: calls.append(c) or {}, now=MON_PRE.replace(hour=10))
        self.assertEqual(out, {"session": None, "q": {}})
        self.assertEqual(calls, [])

    def test_nx_cache_and_filter(self):
        calls = []
        f = lambda c, n: calls.append(list(c)) or {"000660": {"px": 1.0, "at": 1, "session": "프리"}}  # noqa: E731
        out = dq.nx("000660,BAD!,000660,005930", "1.1.1.1", fetcher=f, now=MON_PRE)
        self.assertEqual(calls, [["000660", "005930"]])
        self.assertEqual(list(out["q"]), ["000660"])
        dq.nx("000660", "1.1.1.1", fetcher=f, now=MON_PRE)
        self.assertEqual(len(calls), 1)                                   # 50초 저장


if __name__ == "__main__":
    unittest.main()
