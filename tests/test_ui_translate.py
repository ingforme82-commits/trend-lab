import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ui_translate as ut  # noqa: E402


class UiTranslate(unittest.TestCase):
    """12/5 화면 문구 번역 중계: 캐시 공유·자리표 보존·429 쉼·IP 한도."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        ut._path = Path(self.dir.name) / "ui.json"
        ut._cache, ut._calls, ut._ip = None, [], {}
        ut._last, ut._pause_until = 0.0, 0.0
        ut.GAP = 0.0
        self.calls = []

    def tearDown(self):
        self.dir.cleanup()

    def fake(self, sl, tl, text):
        self.calls.append((sl, tl, text))
        return "\n".join(f"[{tl}]" + line for line in text.split("\n"))

    def test_translate_then_cached(self):
        out = ut.translate("zh-hans", ["변곡점 {0}회", "정규장 종가", "AAPL"], call=self.fake)
        self.assertEqual(out[:2], ["[zh-CN]변곡점 {0}회", "[zh-CN]정규장 종가"])
        self.assertEqual(len(self.calls), 2)          # ko 묶음 1번 + 영어(AAPL) 1번
        ut._cache = None                              # 다시 읽어도 파일에 남아 있다
        self.assertEqual(ut.translate("zh-hans", ["정규장 종가"], call=self.fake), ["[zh-CN]정규장 종가"])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(ut.table("zh-hans")["정규장 종가"], "[zh-CN]정규장 종가")

    def test_placeholder_lost_is_dropped(self):
        out = ut.translate("ja", ["변곡점 {0}회"], call=lambda sl, tl, t: "変曲点")
        self.assertEqual(out, [None])

    def test_rate_limit_pauses(self):
        def limited(sl, tl, t):
            raise urllib.error.HTTPError("u", 429, "x", {}, None)
        self.assertEqual(ut.translate("fr", ["종가"], call=limited), [None])
        self.assertEqual(ut.translate("fr", ["종가"], call=self.fake), [None])   # 10분 쉼
        self.assertEqual(self.calls, [])

    def test_bad_lang_and_ip_budget(self):
        self.assertEqual(ut.translate("xx", ["종가"], call=self.fake), [])
        ut.IP_NEW = 2
        try:
            out = ut.translate("de", ["가", "나", "다"], ip="1.1.1.1", call=self.fake)
        finally:
            ut.IP_NEW = 400
        self.assertEqual(sum(o is not None for o in out), 2)


if __name__ == "__main__":
    unittest.main()


class UiTranslateShape(UiTranslate):
    def test_shape_mismatch_splits(self):
        def merging(sl, tl, text):
            lines = text.split("\n")
            return " ".join(lines) if len(lines) > 1 else "[x]" + text
        out = ut.translate("vi", ["가", "나", "다"], call=merging)
        self.assertEqual(out, ["[x]가", "[x]나", "[x]다"])
        self.assertGreaterEqual(ut.STATS["shape"], 1)
