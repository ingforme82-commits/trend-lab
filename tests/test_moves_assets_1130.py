import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import moves  # noqa: E402


class NewIndexAssetsTests(unittest.TestCase):
    """11/30 운영자: VIX·비트코인·코스닥150 은 카드 시계열만이 아니라 변곡점 감지 대상."""

    def test_assets_are_detected_not_series_only(self):
        codes = {a[0] for a in moves.ASSETS}
        self.assertTrue({"VIX", "BTC", "KQ150"} <= codes)
        self.assertFalse({"VIX", "BTC", "KQ150"} & {a[0] for a in moves.SERIES_ONLY})

    def test_session_labels(self):
        self.assertEqual(moves.session_of("BTC", 0), "24시간")
        self.assertEqual(moves.session_of("KQ150", 0), "정규장")

    def test_kq150_naver_uses_etf_proxy(self):
        seen = []
        def fake(req, timeout=0):
            seen.append(req.full_url)
            raise OSError
        with mock.patch("urllib.request.urlopen", fake):
            self.assertEqual(moves.naver_index_minutes("KQ150"), [])
        self.assertIn("/item/229200/minute", seen[0])


if __name__ == "__main__":
    unittest.main()
