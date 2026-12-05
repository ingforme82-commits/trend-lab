"""텔레그램 보강(tg_enrich) — 링크 제목·첨부 글자를 고정 캐시에 받아 두고, 사이트 만들기(TRL_NET_OFF)는 저장분만 읽는다."""
import importlib
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))


def make_db(path: Path, rows):
    con = sqlite3.connect(path)
    con.execute("create table messages(channel_username text, posted_at text, text text, collected_at text, media_type text, media_path text)")
    con.executemany("insert into messages values(?,?,?,?,?,?)", rows)
    con.commit(); con.close()


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["TRL_CACHE_DIR"] = str(self.tmp / "cache")
        (self.tmp / "cache").mkdir()
        os.environ.pop("TRL_NET_OFF", None)
        import linktitle, media_text  # noqa: E401
        self.lt = importlib.reload(linktitle)
        self.mt = importlib.reload(media_text)
        import tg_enrich
        self.en = importlib.reload(tg_enrich)

    def tearDown(self):
        os.environ.pop("TRL_CACHE_DIR", None); os.environ.pop("TRL_NET_OFF", None)
        importlib.reload(self.lt); importlib.reload(self.mt)

    def test_cache_in_fixed_folder(self):
        self.assertEqual(self.lt.CACHE.parent, self.tmp / "cache")
        self.assertEqual(self.mt.CACHE_DB.parent, self.tmp / "cache")

    def test_net_off_reads_cache_only_and_records_nothing(self):
        self.lt.CACHE.write_text('{"https://a.kr/1": ["제목입니다", "연합뉴스"]}', encoding="utf-8")
        os.environ["TRL_NET_OFF"] = "1"
        with mock.patch("urllib.request.urlopen") as u:
            self.assertEqual(self.lt.title_for("https://a.kr/1"), ("제목입니다", "연합뉴스"))
            self.assertIsNone(self.lt.title_for("https://b.kr/2"))
            u.assert_not_called()
        self.assertNotIn("b.kr", self.lt.CACHE.read_text(encoding="utf-8"))

    def test_enrich_fetches_link_titles_and_media(self):
        now = datetime.now(timezone.utc)
        iso = (now - timedelta(hours=2)).isoformat()
        photo = self.tmp / "p.jpg"; photo.write_bytes(b"x")
        db = self.tmp / "tgr.sqlite3"
        make_db(db, [("realtime_stock_news", iso, "https://news.example.kr/a1", iso, "none", None),
                     ("HANAStrategy", iso, "", iso, "photo", str(photo)),
                     ("KimchiTerminal", iso, "", iso, "photo", str(photo))])
        with mock.patch.object(self.lt, "title_for", side_effect=lambda u: (self.lt._state.__setitem__("left", self.lt._state["left"] - 1), ("기사 제목", "연합뉴스"))[1]) as tf, \
                mock.patch.object(self.mt, "process", return_value={"done_ocr": 1}) as pr:
            res = self.en.run(db)
        tf.assert_called_once_with("https://news.example.kr/a1")
        self.assertEqual(res["links_ok"], 1)
        self.assertEqual(pr.call_args[0][0], [("ocr", str(photo))])   # 김치터미널 사진은 대상 아님


if __name__ == "__main__":
    unittest.main()
