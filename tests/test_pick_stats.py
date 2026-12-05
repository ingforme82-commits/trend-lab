"""담기 익명 집계(pick_stats) — 저장 항목·검사·한도·순위(임시 DB)."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pick_stats as P  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        P._ip.clear()
        self.db = Path(tempfile.mkdtemp()) / "p.sqlite3"

    def test_only_day_code_count_stored(self):
        self.assertTrue(P.add({"code": "tsla"}, "1.2.3.4", self.db, now=1_765_000_000))
        cols = [r[1] for r in sqlite3.connect(self.db).execute("PRAGMA table_info(picks)")]
        self.assertEqual(cols, ["day", "code", "n"])
        self.assertNotIn("1.2.3.4", self.db.read_bytes().decode("latin-1"))

    def test_rejects_bad_payload(self):
        for bad in ({"code": "../x"}, {"code": "TSLA", "who": "me"}, ["TSLA"], {"code": ""}):
            self.assertFalse(P.add(bad, "ip", self.db, now=1_765_000_000), bad)

    def test_limit_and_top(self):
        now = 1_765_000_000
        for i in range(P.IP_MAX + 3):
            P.add({"code": "TSLA" if i % 2 else "005930"}, "same", self.db, now=now + i)
        P.add({"code": "NVDA"}, "other", self.db, now=now)
        rows = dict(P.top(1, 10, self.db, now=now + 100))
        self.assertEqual(sum(rows.values()), P.IP_MAX + 1)
        self.assertEqual(P.top(1, 1, self.db, now=now + 100)[0][0], "005930")


if __name__ == "__main__":
    unittest.main()
