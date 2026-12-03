import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from tg_market import build


class TelegramMarketTest(unittest.TestCase):
    def test_today_related_posts_prices_and_exact_move(self):
        now = int(datetime(2026, 12, 3, 9, tzinfo=timezone.utc).timestamp() * 1000)
        lead = dict(ts=now-10000, kind="시황 분석", src="카이에 드 마켓",
                    text="GPU 임대 가격은 3주간 안정적 - 블룸버그", imp=80)
        repost = dict(lead, src="다른 채널", osrc="Bloomberg", kind="뉴스")
        related = dict(ts=now-5000, kind="해외 뉴스", src="로이터", text="메타 AI 칩 임대 계약 추진")
        prior = dict(related, ts=now-86400000, src="전날")
        false_match = dict(related, text="원/달러 환율 마감", src="무관")
        move = dict(name="나스닥100", move=0.5, unit="pct", start=now-1000, end=now,
                    items=[dict(related, text="다른 속보")])
        data = dict(items=[repost, related, prior, false_match], moves=[move], sectors=[
            {"rows": [dict(sym="NVDA", name="엔비디아", px=151.72, chg=-3.16, at=now-40000, stale=True)]}
        ])
        card, = build(data, now, [lead])
        self.assertEqual(card["lead"]["osrc"], "블룸버그")
        self.assertEqual([item["src"] for item in card["related"]], ["로이터"])
        self.assertEqual(card["quotes"][0]["at"], now-40000)
        self.assertNotIn("move", card)
        move["items"] = [related]
        self.assertEqual(build(data, now, [lead])[0]["move"]["name"], "나스닥100")


if __name__ == "__main__":
    unittest.main()
