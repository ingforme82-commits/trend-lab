import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def test_correction_replaces_close_and_keeps_range(monkeypatch):
    monkeypatch.setattr(chan, "_load", lambda p: {"005930": {"2026-12-18": 178100}, "000660": {"2026-12-18": 1225000}} if p == chan.KR_CORRECTIONS else {})
    now = datetime(2026, 12, 19, 7, 0, tzinfo=KST)
    rows = [["12/17", 180700.0, 181000.0, 176200.0, 179000.0], ["12/18", 179000.0, 180900.0, 175900.0, 177800.0]]
    out = chan.kr_daily_corrections("005930", rows, now)
    assert out[-1] == ["12/18", 179000.0, 180900.0, 175900.0, 178100.0]
    assert round((out[-1][4] / out[-2][4] - 1) * 100, 2) == -0.5
    h = chan.kr_daily_corrections("000660", [["12/17", 1, 1, 1, 1224000.0], ["12/18", 1229000.0, 1267000.0, 1194000.0, 1224000.0]], now)
    assert h[-1][4] == 1225000.0 and round((h[-1][4] / h[-2][4] - 1) * 100, 2) == 0.08


def test_no_correction_passthrough():
    now = datetime(2026, 12, 19, 7, 0, tzinfo=KST)
    rows = [["12/18", 1.0, 2.0, 0.5, 1.5]]
    assert chan.kr_daily_corrections("009150", rows, now) == rows


def test_close_not_cached_before_settle(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(chan, "_load", lambda p: dict(store) if p == chan.LIVE else {})
    monkeypatch.setattr(chan, "_save", lambda p, d: store.update(d))

    class R:
        def __init__(self, px): self.px = px
        def read(self): return ('[{"localDateTime":"202612181530","currentPrice":%d}]' % self.px).encode()

    calls = iter([177800, 178100])
    monkeypatch.setattr(chan.urllib.request, "urlopen", lambda *a, **k: R(next(calls)))
    early = datetime(2026, 12, 18, 15, 31, tzinfo=KST)
    assert chan._krx_close("005930", early) == 177800
    assert "krx_close:005930" not in store
    late = datetime(2026, 12, 18, 15, 41, tzinfo=KST)
    assert chan._krx_close("005930", late) == 178100
    assert store["krx_close:005930"]["px"] == 178100
