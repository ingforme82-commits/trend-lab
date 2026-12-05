"""전 종목 검색표(build_symbols) — 목록 해석과 '실패하면 지난 값 유지'."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_symbols as B  # noqa: E402


class T(unittest.TestCase):
    def test_kind_html(self):
        html = """<table><tr><th>회사명</th><th>종목코드</th></tr>
        <tr><td>삼성전자</td><td>유가</td><td style="mso-number-format:'@';">005930</td><td>업종</td></tr>
        <tr><td>에코프로비엠</td><td>코스닥</td><td>247540</td></tr></table>"""
        self.assertEqual(B.kind_rows(html, "ks"), [["005930", "삼성전자", "ks", ""], ["247540", "에코프로비엠", "ks", ""]])

    def test_us_filter_and_korean_names(self):
        raw = {"nasdaq": [{"symbol": "TSLA", "name": "Tesla, Inc. Common Stock", "marketCap": "1.0e12"},
                          {"symbol": "TINY", "name": "Tiny Corp Common Stock", "marketCap": "1000"},
                          {"symbol": "ABCDW", "name": "Warrant", "marketCap": "5e9"}],
               "nyse": [{"symbol": "BRK/B", "name": "Berkshire Hathaway Inc. Class B Common Stock", "marketCap": "9e11"}]}
        rows = {r[0]: r for r in B.us_rows(raw)}
        self.assertEqual(rows["TSLA"], ["TSLA", "테슬라", "us", "Tesla"])
        self.assertIn("BRK-B", rows)
        self.assertNotIn("TINY", rows)
        self.assertIn("SOXL", rows)                        # 자주 찾는 ETF 는 목록에 없어도 넣는다

    def test_keep_previous_on_failure(self):
        old = {"s": [["005930", "삼성전자", "ks", ""]] * 1600 + [["TSLA", "테슬라", "us", "Tesla"]]}
        d = B.build(old, None, [["AAPL", "애플", "us", "Apple"]] * 600)
        self.assertEqual(d["n"], {"kr": 1600, "us": 600})
        self.assertIsNone(B.build({}, None, None))


if __name__ == "__main__":
    unittest.main()
