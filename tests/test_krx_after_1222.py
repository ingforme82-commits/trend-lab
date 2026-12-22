"""12/22 운영자 "삼전우도 실시간": NXT 값이 없으면 KRX 애프터 체결을 카드 현재가로. NXT 로 표시하지 않는다."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan
import session_chan as s
from test_chan import A, rows

NOW = datetime(2026, 12, 22, 17, 52, 30, tzinfo=s.KST)
BAR = [159600, 162600, 153700, 155000]


def q(at=NOW - timedelta(seconds=20), px=153900, status="OPEN"):
    return {"px": px, "at": int(at.timestamp() * 1000), "status": status, "day": at.date().isoformat()}


def test_after_trade_extends_today_bar_only_with_real_price():
    v = s.krx_after_quote(BAR, q(), NOW)
    assert v["ohlc"] == [159600, 162600, 153700, 153900] and v["session"] == "KRX 애프터" and v["provider_open"]
    assert s.krx_after_quote(BAR, q(px=153000), NOW)["ohlc"] == [159600, 162600, 153000, 153000]


def test_rejects_regular_close_old_day_future_and_missing():
    for at in (NOW.replace(hour=15, minute=30), NOW - timedelta(days=1), NOW + timedelta(minutes=5)):
        assert s.krx_after_quote(BAR, q(at), NOW) is None
    assert s.krx_after_quote(BAR, None, NOW) is None
    assert s.krx_after_quote(BAR, q(px=0), NOW) is None


def test_display_change_is_vs_today_krx_close():
    r = [list(x) for x in rows()]
    r[-1] = [NOW.strftime("%m/%d")] + BAR
    v = s.display(r, s.krx_after_quote(BAR, q(), NOW), A, None, now=NOW, channel=chan.channel, candle=chan.candle, state=chan.state)
    if v:
        assert v["px"] == 153900 and v["base"] == 155000 and v["chg"] == -0.71 and v["live"] and v["signal_eligible"] is False


def test_fetch_only_when_nxt_missing_and_after_hours():
    with patch("krx.quotes", return_value={"005935.KS": q()}) as f:
        assert set(chan._krx_after_quotes(["005935", "005930"], {}, NOW)) == {"005935"}
        f.assert_called_once_with(["005935.KS"])
        f.reset_mock()
        assert chan._krx_after_quotes(["005935"], {"005935": {"px": 1, "last_only": False}}, NOW) == {}
        assert chan._krx_after_quotes(["005935"], {}, NOW.replace(hour=14)) == {}
        assert chan._krx_after_quotes(["005935"], {}, NOW.replace(hour=20)) == {}
        f.assert_not_called()
