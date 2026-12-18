"""12/18 CTO: 대만 2배 ETF 12/17 봉 누락(등락률 이틀치) — TWSE 공식 일별로 빠진 평일만 채움."""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan  # noqa: E402


def test_fill_missing_weekday(tmp_path, monkeypatch):
    monkeypatch.setattr(chan, "TWSE_DAILY", tmp_path / "t.json")
    rows = [["12/14", 1, 1, 1, 62.1], ["12/15", 1, 1, 1, 59.05], ["12/16", 1, 1, 1, 61.0], ["12/18", 1, 1, 1, 68.55]]
    calls = []

    def fake(code, month):
        calls.append((code, month))
        return {"2026-12-17": [62.0, 63.5, 61.5, 63.2]}

    now = datetime(2026, 12, 18, 11, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    out = chan.twse_fill_gaps("00663L.TW", rows, now, fetch=fake)
    assert [r[0] for r in out] == ["12/14", "12/15", "12/16", "12/17", "12/18"]
    assert out[3][4] == 63.2 and calls == [("00663L.TW", "202612")]
    chan.twse_fill_gaps("00663L.TW", rows, now, fetch=fake)
    assert len(calls) == 1                                   # 30분 캐시


def test_no_gap_no_call_and_holiday_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(chan, "TWSE_DAILY", tmp_path / "t.json")
    now = datetime(2026, 12, 18, 11, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    rows = [["12/16", 1, 1, 1, 1], ["12/17", 1, 1, 1, 1], ["12/18", 1, 1, 1, 1]]
    assert chan.twse_fill_gaps("2330.TW", rows, now, fetch=lambda c, m: 1 / 0) == rows
    gap = [["12/15", 1, 1, 1, 1], ["12/17", 1, 1, 1, 1]]
    assert chan.twse_fill_gaps("2330.TW", gap, now, fetch=lambda c, m: {}) == gap   # 휴장일이면 그대로
    assert chan.twse_fill_gaps("6488.TWO", gap, now, fetch=lambda c, m: 1 / 0) == gap
