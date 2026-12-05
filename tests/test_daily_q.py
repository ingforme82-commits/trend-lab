"""⭐ 내 종목 일봉 조회(daily_q) — 코드 검사·저장·한도·조회 순서(네트워크 없이)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import daily_q as Q  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        Q._cache.clear(); Q._ip.clear(); Q._all.clear()

    def test_valid(self):
        for ok in ("005930", "0123A0", "TSLA", "brk-b", "BRK.B", "V"):
            self.assertTrue(Q.valid(ok), ok)
        for bad in ("", "../etc", "TSLA;", "12345", "TOOLONGX", "삼성전자", "A B"):
            self.assertIsNone(Q.valid(bad), bad)

    def test_bad_code_never_fetches(self):
        f = mock.Mock()
        self.assertEqual(Q.get("../x", "1.1.1.1", f)["rows"], [])
        f.assert_not_called()

    def test_cache_10min_and_fail_1min(self):
        rows = [["2026-12-03", 1, 1, 1, 10], ["2026-12-04", 1, 1, 1, 11]]
        f = mock.Mock(return_value={"code": "TSLA", "rows": rows})
        Q.get("TSLA", "ip", f, now=1000); Q.get("tsla", "ip", f, now=1500)
        self.assertEqual(f.call_count, 1)
        Q.get("TSLA", "ip", f, now=1000 + Q.TTL + 1)
        self.assertEqual(f.call_count, 2)
        g = mock.Mock(return_value={"code": "NVDA", "rows": []})
        Q.get("NVDA", "ip", g, now=0); Q.get("NVDA", "ip", g, now=30); Q.get("NVDA", "ip", g, now=61)
        self.assertEqual(g.call_count, 2)

    def test_per_ip_limit(self):
        f = mock.Mock(side_effect=lambda c: {"code": c, "rows": []})
        codes = [f"{i:06d}" for i in range(Q.IP_MAX + 5)]
        res = [Q.get(c, "same", f, now=10.0 + i * 0.5) for i, c in enumerate(codes)]
        self.assertEqual(sum(1 for r in res if r.get("err") == "busy"), 5)
        self.assertNotEqual(Q.get("999999", "other", f, now=50)["rows"] is None, True)

    def test_kr_order_and_fallback(self):
        calls = []
        def boom(*a):
            calls.append("naver"); raise OSError
        def yh(sym):
            calls.append(sym)
            if sym.endswith(".KS"):
                return []
            return [["2026-12-03", 1, 1, 1, 5], ["2026-12-04", 1, 1, 1, 6]]
        with mock.patch.object(Q, "_naver", boom), mock.patch.object(Q, "_yahoo", yh), mock.patch.object(Q, "_kis", mock.Mock()) as k:
            out = Q.fetch("247540")
        self.assertEqual(calls, ["naver", "247540.KS", "247540.KQ"])
        self.assertEqual((out["src"], out["d"], out["cc"]), ("yahoo", "2026-12-04", "kr"))
        k.assert_not_called()

    def test_us_uses_dash(self):
        with mock.patch.object(Q, "_yahoo", return_value=[["2026-12-04", 1, 1, 1, 2]] * 3) as y:
            out = Q.fetch("BRK.B")
        y.assert_called_once_with("BRK-B")
        self.assertEqual(out["cc"], "us")


if __name__ == "__main__":
    unittest.main()
