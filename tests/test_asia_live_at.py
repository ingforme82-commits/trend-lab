"""12/14 운영자 "일본·중국·대만도 현재 시각": 야후 일봉·60분봉의 마지막 체결 시각(regularMarketTime)을 남긴다."""
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan  # noqa: E402


def test_yahoo_records_last_trade_time(monkeypatch):
    body = {"chart": {"result": [{
        "meta": {"gmtoffset": 28800, "regularMarketTime": 1797213000},
        "timestamp": [1797210000],
        "indicators": {"quote": [{"open": [10.0], "high": [11.0], "low": [9.5], "close": [10.5], "volume": [100]}]},
    }]}}
    monkeypatch.setattr(chan.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(body).encode()))
    rows = chan._yahoo("2408.TW", "5d", "1d")
    assert rows[-1][4] == 10.5
    assert chan.YH_AT["2408.TW"] == 1797213000 * 1000


def test_on_bar_collects_trade_date_ohlc(tmp_path):
    """12/14: 오버나이트 진행 봉 — 같은 거래일은 고·저·종을 넓히고, 새 거래일은 1분 기록(ext_hist)으로 시작한다."""
    hist = tmp_path / "hist.json"
    t0 = 1797213600000                                   # 2026-12-14 11:00 KST = 12/13 21:00 ET → 거래일 12/14
    hist.write_text(json.dumps({"SOXL": {"base": 33.73, "pts": [[t0 - 2 * 86400_000, 34.36, "post"], [t0, 34.0, "day"], [t0 + 60000, 33.5, "day"]]}}))
    store = tmp_path / "bars.json"
    on = {"px": 34.2, "at": t0 + 120000, "trade_date": "2026-12-14"}
    out = chan.on_bar("SOXL", on, store, hist)
    assert out["ohlc"] == [34.0, 34.2, 33.5, 34.2]            # 12/11 애프터 점(34.36)은 다른 거래일이라 빠진다
    out = chan.on_bar("SOXL", {**on, "px": 34.5, "at": t0 + 180000}, store, hist)
    assert out["ohlc"] == [34.0, 34.5, 33.5, 34.5]
    assert chan.on_bar("SOXL", {"px": None}, store, hist) == {"px": None}
