"""CMO board must follow the same study expiry and tentative-date rules as CTA."""
import datetime as dt
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import cmo_board

ROWS = [
    {"series":"regular","no":8,"date":"2026-12-12","time":"10:00","title":"캔들"},
    {"series":"book","no":3,"date":"2026-12-28","time":"14:00","end":"16:00","title":"현명한 투자자"},
    {"series":"regular","no":9,"date":"2027-01-09","time":"10:00","title":"눌림목 이해"},
    {"series":"book","no":4,"date":"2027-01-25","time":"","title":"전설로 떠나는 월가의 영웅","date_note":"1/25(월) 예정 · 날짜와 시간은 단톡방에서 확정 안내"},
]

def test_board_studies_before_and_after_end():
    with patch.object(Path, "read_text", return_value=json.dumps(ROWS)):
        for h, m, expected in [(15,59,[3,9]),(16,0,[9,4]),(22,30,[9,4])]:
            now=dt.datetime(2026,12,28,h,m,tzinfo=cmo_board.KST)
            rows=cmo_board.studies(now)
            assert [r["no"] for r in rows] == expected
            if h >= 16:
                out=cmo_board.study_rows(rows, now)
                assert "현명한 투자자" not in out and "12/28" not in out
                assert "정기 스터디 9회" in out and "1/9" in out
                assert "독서 토론 4회" in out and "날짜 확정 전" in out and "1/25" in out
