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
