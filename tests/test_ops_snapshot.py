"""방문 현황 스냅숏 — 자료가 없거나 조회가 실패해도 오류 대신 표시로 남기고, 개인 식별값을 담지 않는다."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ops_snapshot as O  # noqa: E402
import visitor_stats  # noqa: E402


class T(unittest.TestCase):
    def test_snapshot_with_data_and_failed_counter(self):
        st = Path(tempfile.mkdtemp())
        now = datetime(2026, 12, 5, 22, 0, tzinfo=timezone(timedelta(hours=9)))
        visitor_stats.heartbeat(st / "visitors.sqlite3", {"browser": "a" * 32, "page": "b" * 32, "session": "c" * 32, "src": "naver", "human": 1}, now.timestamp())
        with mock.patch.object(O.keystore, "state_dir", return_value=st), mock.patch.object(O, "counter", side_effect=OSError):
            d = O.snapshot(now)
        self.assertEqual(d["counter"], {"error": "OSError"})
        self.assertEqual(d["oracle"]["days"][-1]["day"], "2026-12-05")
        self.assertEqual(d["channels"]["days"][-1]["sources"], {"naver": 1})
        self.assertNotIn("a" * 32, json.dumps(d))

    def test_empty_state(self):
        with mock.patch.object(O.keystore, "state_dir", return_value=Path(tempfile.mkdtemp())), mock.patch.object(O, "counter", return_value={}):
            d = O.snapshot()
        self.assertEqual(d["oracle"]["days"], [])
        self.assertEqual(d["picks"], {})


if __name__ == "__main__":
    unittest.main()
