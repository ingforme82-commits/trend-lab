"""12/25: 일봉 45개 창에서 고정 기준점이 밀려 삼성전자 카드가 사라진 일 — 기준점을 덮을 만큼 일봉을 더 쓴다."""
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import chan  # noqa: E402

NOW = datetime(2026, 12, 28, 10, 0, tzinfo=ZoneInfo("Asia/Seoul"))
ANC = {"hi1": ["10/26", "10/31"], "hi2": ["11/09", "11/13"], "lo1": ["10/19", "10/24"], "lo2": ["11/03", "11/12"]}


def rows(n, end=date(2026, 12, 28)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            k = len(out)
            out.append([d.strftime("%m/%d"), 100 + k, 103 + k, 97 + k, 100 + k])
        d -= timedelta(days=1)
    return out[::-1]


def test_anchor_window_kept_and_line_drawn():
    full = rows(80)
    assert chan.channel(full[-45:], ANC, {}) is None                 # 사고 재현
    r = chan.cover_anchors(full, ANC, NOW)
    assert r[0][0] == "10/19" and r[-1] == full[-1] and chan.channel(r, ANC, {})


def test_short_or_unknown_keeps_45():
    full = rows(80)
    near = {**ANC, "hi1": ["11/20", "11/20"], "lo1": ["11/24", "11/24"]}
    assert chan.cover_anchors(full, near, NOW) == full[-45:]
    assert chan.cover_anchors(full, None, NOW) == full[-45:]
    assert chan.cover_anchors(rows(90), {**ANC, "lo1": ["08/25", "08/26"]}, NOW) == rows(90)[-45:]      # 75봉보다 오래됨
    assert chan.cover_anchors(rows(46), ANC, NOW) == rows(46)[-45:]          # 자료가 첫 기준점(10/24)까지 없음


def test_year_boundary():
    now = datetime(2027, 1, 8, 10, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    r = chan.cover_anchors(rows(85, date(2027, 1, 8)), ANC, now)
    assert r[0][0] == "10/19" and r[-1][0] == "01/08" and chan.channel(r, ANC, {})


def test_new_asia_codes_registered():
    c = json.loads(chan.CONF.read_text(encoding="utf-8"))
    codes = {k for g in c["groups"] for k, _ in g["items"]}
    assert {"2330.TW", "8035.T", "6857.T"} == set(c["auto_anchor_codes"]) and set(c["auto_anchor_codes"]) <= codes


def test_krx_holiday_makes_no_bar(tmp_path, monkeypatch):
    now = datetime(2026, 12, 25, 13, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    daily = rows(50, date(2026, 12, 24))
    monkeypatch.setattr(chan, "DAILY", tmp_path / "d.json")
    monkeypatch.setattr(chan, "LIVE", tmp_path / "l.json")
    monkeypatch.setattr(chan, "_kis_daily", lambda code: daily)
    monkeypatch.setattr(chan, "_kis_now", lambda code: ["12/25", *daily[-1][1:]])
    monkeypatch.setattr(chan, "kr_daily_corrections", lambda code, r, now: r)
    got, live = chan.bars("kr", "005930", now)
    assert got[-1][0] == "12/24" and not live and not chan._open_now("kr", now)
