"""12/30 운영자 "8시 시작하면 바로 업데이트 · 프리장부터 실시간": 넥장 빠른 조회(nx_live)와 8시·9시 전환."""
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import nx_live as nl  # noqa: E402
import rt_kis  # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 30, 8, 0, 5, tzinfo=KST)
ms = lambda t: int(t.timestamp() * 1000)  # noqa: E731
CC = lambda *r: {"output": [{"stck_cntg_hour": t, "stck_prpr": p} for t, p in r]}  # noqa: E731


class NxLive(unittest.TestCase):
    def test_ccnl_rejects_yesterday_and_out_of_session(self):
        self.assertIsNone(nl.parse_ccnl(CC(("195958", "181100"), ("195950", "181000")), NOW, "프리"))   # 전날 애프터
        self.assertIsNone(nl.parse_ccnl(CC(("080006", "177000")), NOW, "프리"))                          # 미래
        v = nl.parse_ccnl(CC(("080001", "177300"), ("080003", "177400")), NOW, "프리")
        self.assertEqual((v["px"], v["at"]), (177400.0, ms(NOW.replace(second=3))))
        self.assertIsNone(nl.parse_ccnl(CC(("084959", "177300")), NOW.replace(hour=16), "애프터"))        # 아침 프리 체결

    def test_ohlc(self):
        j = {"output": {"stck_oprc": "177400", "stck_hgpr": "177700", "stck_lwpr": "176500"}}
        self.assertEqual(nl.parse_ohlc(j, 177900.0), [177400.0, 177900.0, 176500.0])
        self.assertIsNone(nl.parse_ohlc({"output": {"stck_oprc": "0", "stck_hgpr": "0", "stck_lwpr": "0"}}, 1.0))

    def test_public_stamp_is_response_time(self):
        """공개 시세 시각이 요청 시각보다 조금 뒤여도 버리지 않는다(/nx 가 늘 비던 버그)."""
        import daily_q as dq
        row = {"itemCode": "005930", "closePriceRaw": "177200", "compareToPreviousClosePriceRaw": "3900", "compareToPreviousPrice": {"code": "5"},
               "localTradedAt": "2026-12-30T08:00:05.700+09:00", "marketStatus": "OPEN"}
        self.assertEqual(nl.parse_public([row], NOW, "프리")["005930"], {"px": 177200.0, "at": ms(NOW), "open": True})
        self.assertEqual(nl.parse_public([{**row, "localTradedAt": "2026-12-29T19:59:59+09:00"}], NOW, "프리"), {})
        body = __import__("json").dumps({"datas": [row]}).encode()
        with patch.object(dq.urllib.request, "urlopen", return_value=type("R", (), {"read": lambda s: body})()), patch.object(dq, "_krx_ref", return_value=(180400.0, "2026-12-29")):
            self.assertEqual(dq.nx_fetch(["005930"], NOW)["005930"]["chg"], -1.77)

    def _p(self, pub, kis):
        return nl.Poller(kis=kis, pub=pub, ref=lambda c, n, s: (180400.0, "2026-12-29"))

    def test_holiday_never_uses_undated_ticks(self):
        calls = []
        p = self._p(lambda *a: {}, lambda *a: calls.append(a) or CC(("080001", "1")))
        self.assertEqual(p.step(NOW)["q"], {})
        self.assertEqual(calls, [])

    def test_merge_newest_ref_and_ohlc(self):
        def kis(tr, path, code):
            if tr == "FHKST01010100":
                return {"output": {"stck_oprc": "177400", "stck_hgpr": "177700", "stck_lwpr": "176500"}}
            return CC(("080004", "177200"))
        p = self._p(lambda *a: {"005930": {"px": 177000.0, "at": ms(NOW), "open": True}}, kis)
        with patch.object(nl.time, "sleep"):
            d = p.step(NOW)
        q = d["q"]["005930"]
        self.assertEqual((q["px"], q["chg"], q["ohlc"], d["session"]), (177200.0, -1.77, [177400.0, 177700.0, 176500.0, 177200.0], "프리"))
        self.assertIn("005935", d["q"])                      # 공개 시세에 없는 삼성전자우도 나온다
        self.assertIsNone(p.step(NOW.replace(hour=9)))

    def test_limit_slows_and_error_rests_but_public_stays(self):
        pub = lambda *a: {"005930": {"px": 177000.0, "at": ms(NOW), "open": True}}  # noqa: E731
        def lim(*a): raise nl.Limit
        p = self._p(pub, lim)
        self.assertIn("005930", p.step(NOW)["q"]); self.assertGreater(p.gap, nl.CYCLE)
        def bad(*a): raise OSError
        p = self._p(pub, bad)
        self.assertIn("005930", p.step(NOW)["q"]); self.assertGreater(p.kis_rest, time.time())

    def test_read_only_fresh(self):
        with tempfile.TemporaryDirectory() as t, patch.object(nl, "OUT", Path(t) / "rt_nx.json"):
            nl.save({"at": 1000000, "q": {}})
            self.assertIsNotNone(nl.read(1010000)); self.assertIsNone(nl.read(1040000))

    def test_switch_30s_before_open(self):
        at = lambda h, m, s: rt_kis.subs_now(datetime(2026, 12, 30, h, m, s, tzinfo=KST).timestamp())[0][2]  # noqa: E731
        self.assertEqual([at(7, 59, 29), at(7, 59, 30), at(8, 59, 29), at(8, 59, 30), at(15, 29, 59)],
                         ["SOXL", "SMSN", "SMSN", "KOSPI", "KOSPI"])
        self.assertAlmostEqual(rt_kis.wait_s(datetime(2026, 12, 30, 7, 59, 25, tzinfo=KST).timestamp()), 5.2, places=1)
        self.assertEqual(rt_kis.wait_s(datetime(2026, 12, 30, 7, 59, 40, tzinfo=KST).timestamp()), 20.0)


if __name__ == "__main__":
    unittest.main()
