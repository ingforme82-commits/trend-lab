"""12/29 운영자 "난야·왈신 차트 안 보임": 기준점이 45봉보다 오래돼도 asia-quotes 의 trend 가 빠지지 않는다."""
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import asia_quotes as aq  # noqa: E402
import chan  # noqa: E402


class _Now(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 29, 15, 0, tzinfo=tz)


def _bars(n=62):
    days, d = [], date(2026, 12, 29)
    while len(days) < n:
        if d.weekday() < 5 and d != date(2026, 12, 25):
            days.append(d)
        d -= timedelta(days=1)
    out = []
    for i, d in enumerate(reversed(days)):
        m = 500 - 4 * i + (18 if i % 9 < 4 else -18)
        out.append([d.strftime("%m/%d"), m - 2, m + 8, m - 8, m + 2])
    return out


def test_old_anchor_keeps_trend(monkeypatch):
    monkeypatch.setattr(aq, "datetime", _Now)
    conf = json.loads(chan.CONF.read_text(encoding="utf-8"))
    for sym in ("2408.TW", "2492.TW", "2330.TW"):
        row = {"sym": sym, "name": sym, "at": 1}
        aq.trend(row, _bars(), conf, False, "t")
        assert "trend" in row, sym
        assert row["trend"]["rows"][-1][0] == "12/29"
    assert len(row["trend"]["rows"]) >= chan.NBARS
