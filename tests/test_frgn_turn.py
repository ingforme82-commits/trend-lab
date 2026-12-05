import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import frgn_turn  # noqa: E402
from frgn_turn import judge  # noqa: E402

KST = timezone(timedelta(hours=9))


class T(unittest.TestCase):
    def test_same_hour_no_judge(self):                    # 새 집계(시각 변화)가 없으면 판정하지 않는다
        st = {}
        judge(st, "kospi", "09:01:30", 100, "09:02")
        self.assertIsNone(judge(st, "kospi", "09:01:30", -50, "09:03"))
        self.assertEqual(st["kospi"]["val"], 100)

    def test_turn_sell_once_then_again(self):             # 전환마다 1번, 같은 상태 반복 알림 없음, 재전환 시 다시
        st = {}
        self.assertIsNone(judge(st, "kospi", "09:01:30", 100, "a"))
        ev = judge(st, "kospi", "09:03:00", -1, "b")
        self.assertEqual((ev["kind"], ev["n"]), ("turn_sell", 1))
        self.assertIsNone(judge(st, "kospi", "09:04:30", -500, "c"))
        self.assertEqual(judge(st, "kospi", "09:06:00", 20, "d")["kind"], "turn_buy")
        ev = judge(st, "kospi", "09:07:30", -3, "e")
        self.assertEqual((ev["kind"], ev["n"]), ("turn_sell", 2))

    def test_first_negative_is_turn(self):                # 장 시작 뒤 첫 값이 순매도면 전환(0 → 순매도)
        st = {}
        self.assertEqual(judge(st, "fut", "09:00:30", -10, "a")["kind"], "turn_sell")

    def test_zero_keeps_side(self):
        st = {}
        judge(st, "kospi", "09:01:30", 5, "a")
        self.assertIsNone(judge(st, "kospi", "09:03:00", 0, "b"))
        self.assertEqual(st["kospi"]["side"], "buy")

    def test_update_alerts_only_turn_sell(self):
        sent, vals = [], iter([("10:00:00", 50.0), ("10:00:00", 10.0), ("10:01:30", -5.0), ("10:00:30", 7.0)])
        with mock.patch.object(frgn_turn, "STATE", Path(self._tmp()) / "ft.json"):
            now = datetime(2026, 12, 1, 10, 0, tzinfo=KST)
            frgn_turn.update(6000.0, now, fetch=lambda code: next(vals), alert=lambda *a: sent.append(a))
            out = frgn_turn.update(-1.0, now.replace(minute=2), fetch=lambda code: next(vals), alert=lambda *a: sent.append(a))
        self.assertEqual(len(sent), 1)
        self.assertIn("코스피 현물 순매도 전환", sent[0][2]); self.assertIn("네이버 -1억", sent[0][2])
        self.assertEqual(out["kospi"]["side"], "sell"); self.assertEqual(out["fut"]["side"], "buy")

    def test_futures_contracts_come_from_matching_quantity_response(self):
        api = mock.Mock()
        api.request.side_effect = [
            {"rsp_cd": "00000", "Output_0": [{"bsop_hour": "11:29:00", "frgn_val": "304559", "orgn_val": "-140006"}]},
            {"rsp_cd": "00000", "Output_0": [
                {"bsop_hour": "11:29:30", "frgn_val": "999", "orgn_val": "-999"},
                {"bsop_hour": "11:29:00", "frgn_val": "1,234", "orgn_val": "-650"},
            ]},
        ]
        result = frgn_turn._fetch("3", object(), api)
        self.assertEqual(result, ("11:29:00", 3045.59, -1400.06, 1234, -650, None))   # 12/5: 끝에 개인(응답에 없으면 None)
        self.assertEqual([call.args[1]["Input_0"]["opt_cls_code"] for call in api.request.call_args_list], ["1", "2"])

    def test_stale_quantity_response_does_not_fill_new_amount_slot(self):
        api = mock.Mock()
        api.request.side_effect = [
            {"rsp_cd": "00000", "Output_0": [{"bsop_hour": "11:29:30", "frgn_val": "100", "orgn_val": "-100"}]},
            {"rsp_cd": "00000", "Output_0": [{"bsop_hour": "11:29:00", "frgn_val": "1", "orgn_val": "-1"}]},
        ]
        self.assertEqual(frgn_turn._fetch("3", object(), api), ("11:29:30", 1.0, -1.0, None, None, None))

    def test_closed_market_no_call(self):
        with mock.patch.object(frgn_turn, "STATE", Path(self._tmp()) / "ft.json"):
            out = frgn_turn.update(None, datetime(2026, 12, 1, 16, 0, tzinfo=KST), fetch=lambda c: 1 / 0, alert=lambda *a: None)
        self.assertEqual(out["errs"], [])

    def _tmp(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        return d


if __name__ == "__main__":
    unittest.main()


class CombineNxt(unittest.TestCase):
    def test_krx_plus_nxt_matches_broker_app_1204(self):
        # 12/5 운영자: 증권사 앱(통합) 외국인 -1,436,278 · 기관 340,356(백만 원) = NH KRX + NH NXT
        d = {"kospi": {"day": "2026-12-04", "val": -10103.33, "org": 5657.36, "ind": -5068.64},
             "kospi_nxt": {"day": "2026-12-04", "val": -4259.44, "org": -2253.80, "ind": 6979.34}}
        frgn_turn.combine_daily(d)
        self.assertEqual(d["kospi_all"], {"day": "2026-12-04", "val": -14362.77, "org": 3403.56, "ind": 1910.70})   # 앱 개인 191,071백만
        d["kospi_nxt"]["day"] = "2026-12-03"                    # 날짜가 다르면 합치지 않는다
        frgn_turn.combine_daily(d)
        self.assertNotIn("kospi_all", d)

    def test_nxt_daily_waits_until_2007(self):
        from datetime import datetime
        rows = [{"bsop_hour": "26/12/04", "frgn_val": "-425944", "orgn_val": "-225380"}]
        before = datetime(2026, 12, 4, 19, 50, tzinfo=frgn_turn.KST)
        after = datetime(2026, 12, 4, 20, 10, tzinfo=frgn_turn.KST)
        self.assertIsNone(frgn_turn._daily_flow(rows, before, final_hm=(20, 7)))
        got = frgn_turn._daily_flow([{**rows[0], "prsn_val": "697934"}], after, final_hm=(20, 7))
        self.assertEqual((got["val"], got["ind"]), (-4259.44, 6979.34))
