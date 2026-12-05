"""12/5 운영자: 김치터미널은 비중 있는 것·겹친 것만, 분석 글은 변곡점에 따로 남김."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import live_news  # noqa: E402
import moves  # noqa: E402


class Kimchi(unittest.TestCase):
    def test_keep_rules(self):
        k = live_news.keep_kimchi
        self.assertTrue(k({"src": "블룸버그", "imp": 5}))
        self.assertFalse(k({"src": "김치터미널", "imp": 20}))
        self.assertTrue(k({"src": "김치터미널", "imp": 35}))
        self.assertTrue(k({"src": "김치터미널", "imp": 10, "nsrc": 2}))
        self.assertTrue(k({"src": "김치터미널", "imp": 10, "pivot": True}))


class MoveAnalysis(unittest.TestCase):
    def test_analysis_attached_after_move(self):
        start = 1_800_000_000_000
        a = next(x for x in moves.ASSETS if x[0] == "K200")
        tag = next(iter(a[6]))
        rows = [(start - 60_000 * i, 800.0) for i in range(60, 0, -1)]
        mv = {"asset": "K200", "name": a[1], "start": start, "end": start + 600_000, "move": -2.0, "unit": "%",
              "from": 800, "to": 784, "ratio": 2}
        items = [
            {"ts": start + 90 * 60_000, "text": "코스피 급락 배경 분석 반도체 외국인", "src": "카이에 드 마켓", "kind": "시황 분석", "tags": [tag, "한국"]},
            {"ts": start + 300 * 60_000, "text": "너무 늦은 분석 글 코스피", "src": "나쁜양파", "kind": "시황 분석", "tags": [tag, "한국"]},
            {"ts": start - 3 * 60_000, "text": "외국인 선물 대량 매도 코스피 속보", "src": "연합뉴스", "kind": "뉴스", "tags": [tag, "한국"]},
        ]
        with mock.patch.object(moves, "fetch", return_value=rows), \
                mock.patch.object(moves, "detect", side_effect=lambda a_, r: [dict(mv)] if a_[0] == "K200" else []), \
                mock.patch.object(moves, "cumulative_moves", return_value=[]), mock.patch.object(moves, "level_cross", return_value=[]), \
                mock.patch.object(moves, "asset_news_relevant", return_value=True), \
                mock.patch.object(moves, "SERIES_ONLY", []):
            out, _ = moves.analyze(items)
        m = next(x for x in out if x["asset"] == "K200")
        self.assertEqual([x["src"] for x in m["analysis"]], ["카이에 드 마켓"])      # 4시간 넘은 글은 안 붙음
        self.assertEqual(m["analysis"][0]["lag"], 90)
        self.assertTrue(items[0].get("pivot"))
        self.assertNotIn(items[0]["ts"], m["news"])                                    # 원인 뉴스 칸과는 따로


if __name__ == "__main__":
    unittest.main()
