import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from ext_board import events, items_of  # noqa: E402

T = 1793617875000
S = T / 1000


def row(chg, live=True, sym="KORU"):
    return {"sym": sym, "name": "한국 3배", "sess": "pre", "px": 11.86, "base": 10.63, "chg": chg, "at": T, "live": live, "stale": not live}


class ExtBoardTest(unittest.TestCase):
    def test_steps_once(self):
        st = {}
        self.assertEqual(events([row(11.57)], st, S), [])                  # 첫 번째는 대기(한 번 튄 체결 거름)
        self.assertEqual(len(events([row(11.6)], st, S + 60)), 2)          # 다음 갱신에도 넘어 있으면 5%·10% 확정
        self.assertEqual(events([row(12.0)], st, S + 120), [])             # 같은 날·세션은 다시 안 냄
        its = items_of(st)
        self.assertEqual(len(its), 1)
        self.assertIn("10% 넘게 상승", its[0]["text"])

    def test_bad_tick_not_confirmed(self):
        st = {}
        events([row(-15.2, sym="MSFT")], st, S)                            # 11/12 MSFT -15% 잘못된 체결
        self.assertEqual(events([row(-0.2, sym="MSFT")], st, S + 60), [])  # 다음 갱신에 제자리 → 속보 없음
        self.assertEqual(items_of(st), [])

    def test_small_or_stale_ignored(self):
        st = {}
        self.assertEqual(events([row(3.0), row(-8.0, live=False, sym="X")], st, S), [])

    def test_drop_text_and_expiry(self):
        st = {}
        events([row(-6.0)], st, S)
        events([row(-6.1)], st, S + 60)
        self.assertIn("5% 넘게 하락", items_of(st)[0]["text"])
        events([], st, S + 37 * 3600)
        self.assertEqual({k: v for k, v in st.items() if k != "_pending"}, {})

    def test_overnight_keyed_by_us_trade_date(self):
        # 12/1 dev-20261201-1300: 오버나이트 12/7 23:50 ET(한국 12/8 13:50) → 거래일 2026-12-08 키, 문구에 오버나이트·체결 시장
        from datetime import datetime
        from zoneinfo import ZoneInfo
        at = datetime(2026, 12, 7, 23, 50, tzinfo=ZoneInfo("America/New_York")).timestamp()
        r = {**row(6.0), "sess": "overnight", "at": int(at * 1000), "venue_name": "나스닥"}
        st = {}
        events([r], st, at)
        self.assertEqual(events([r], st, at + 60), ["KORU-overnight-2026-12-08-5"])
        self.assertIn("오버나이트", items_of(st)[0]["text"])
        self.assertIn("나스닥", items_of(st)[0]["text"])


if __name__ == "__main__":
    unittest.main()
