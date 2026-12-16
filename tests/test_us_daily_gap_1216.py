"""12/16 CTO: 미국 일봉 마지막 거래일 봉 빠짐(12/16 14:04~22:07 KST 12/14 값 표시)·애프터 체결이 종가로 들어감(10:13~13:29 SOXL 31.10)."""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def test_fill_missing_last_regular_day(tmp_path, monkeypatch):
    monkeypatch.setattr(chan, "DAILY", tmp_path / "d.json")
    chan.YH_REG.clear()
    rows = [["12/11", 28.85, 34.76, 28.54, 34.36], ["12/14", 33.85, 36.41, 30.63, 30.71]]
    got = [["12/14", 33.85, 36.41, 30.63, 30.71], ["12/15", 31.57, 33.13, 29.14, 30.14]]
    out = chan.us_fill_missing("SOXL", rows, datetime(2026, 12, 16, 14, 4, tzinfo=KST), fetch=lambda c: got)
    assert out[-1][0] == "12/15" and out[-1][4] == 30.14
    assert chan._load(tmp_path / "d.json")["SOXL"]["day"] == ""            # 다음 실행에 일봉 다시 받기


def test_no_fill_when_complete_or_session_not_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(chan, "DAILY", tmp_path / "d.json")
    rows = [["12/14", 1, 1, 1, 1], ["12/15", 1, 1, 1, 2]]
    boom = lambda c: (_ for _ in ()).throw(AssertionError("fetch"))  # noqa: E731
    assert chan.us_fill_missing("X", rows, datetime(2026, 12, 16, 14, 4, tzinfo=KST), fetch=boom) == rows
    # 12/16 23:50 KST(뉴욕 09:50, 정규장 중) — 오늘 12/16 봉은 아직 '끝난 봉'이 아니므로 12/15 까지만 요구
    assert chan.us_fill_missing("X", rows, datetime(2026, 12, 16, 23, 50, tzinfo=KST), fetch=boom) == rows


def test_reg_close_fix_uses_official_close():
    chan.YH_REG["SOXL"] = (30.14, int(datetime(2026, 12, 15, 16, 0, tzinfo=ZoneInfo("America/New_York")).timestamp()))
    out = chan.reg_close_fix("SOXL", [["12/15", 31.57, 33.13, 29.14, 31.10]])
    assert out[-1][4] == 30.14
    assert chan.reg_close_fix("SOXL", [["12/16", 32.4, 34.3, 31.9, 34.06]])[-1][4] == 34.06   # 다른 날짜 봉은 그대로
    chan.YH_REG.clear()
