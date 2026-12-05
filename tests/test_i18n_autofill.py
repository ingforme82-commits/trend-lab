"""12/5 운영자: 번역표 자동 채우기 — 자리표시({0}·{w}) 보호와 사람 번역 보존."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "i18n"))
import autofill  # noqa: E402


class T(unittest.TestCase):
    def test_placeholders_survive_round_trip(self):
        p, toks = autofill.protect("{0}월 {1}일({w}) 예정")
        self.assertNotIn("{", p)
        self.assertEqual(autofill.restore("{w}, [0]/[ 1 ] upcoming".replace("{w}", "[2]"), toks), "{w}, {0}/{1} upcoming")

    def test_never_overwrites_human_translation(self):
        calls = []
        autofill.gtx = lambda text, tl: (calls.append(tl), text.replace("추세", "Trend"))[1]
        got = autofill.translate_all(["추세 {0}"], "en")
        self.assertEqual(got, {"추세 {0}": "Trend {0}"})
        bad = autofill.translate_all.__globals__["PH"].findall("Trend")      # 자리표시가 빠진 번역은 넣지 않는다
        self.assertEqual(bad, [])
        autofill.gtx = lambda text, tl: "Trend"
        self.assertEqual(autofill.translate_all(["추세 {0}"], "en"), {})


    def test_only_complete_entries_reach_the_table(self):
        ui = {"기존": {L: "x" for L in autofill.LANGS}}
        pend = {"추세 {0}": {L: f"T{{0}}{L}" for L in autofill.LANGS}, "반쪽": {"en": "half"}}
        pend["추세 {0}"]["ar"] = "اتجاه"                     # 자리표가 빠진 언어가 있으면 보류
        self.assertEqual(autofill.promote(ui, pend), 0)
        pend["추세 {0}"]["ar"] = "اتجاه {0}"
        self.assertEqual(autofill.promote(ui, pend), 1)
        self.assertEqual(ui["추세 {0}"]["_mt"], 1)
        self.assertIn("반쪽", pend)                          # 9개 언어가 다 모이기 전에는 대기


if __name__ == "__main__":
    unittest.main()
