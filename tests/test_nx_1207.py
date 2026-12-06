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
            out = dq.nx_fetch(["000660", "005930"], MON_PRE)
        self.assertEqual(list(out), ["000660"])
        q = out["000660"]
        self.assertEqual((q["px"], q["ref"], q["ref_day"], q["session"]), (1280000.0, 1268000.0, "2026-12-04", "프리"))
        self.assertAlmostEqual(q["chg"], 0.95)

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
