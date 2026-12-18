"""12/18 운영자 "일봉 주봉 똑같이 시간외 포함": 일봉 화면의 주봉 저항(wk_res)도 시간외·NXT 포함 주봉과 카드 현재가로."""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import chan  # noqa: E402

NOW = datetime(2026, 12, 18, 22, 56, tzinfo=ZoneInfo("Asia/Seoul"))
WEEKS = [["2026-11-09", 7, 8, 6.5, 7.5], ["2026-11-16", 7.5, 8.2, 7, 7.2], ["2026-11-23", 7.2, 8.5, 7, 8],
         ["2026-11-30", 8, 8.96, 6.9, 7.6], ["2026-12-07", 6.98, 8.01, 6.4, 6.64], ["2026-12-14", 6.9, 7.07, 5.56, 7.03]]


def test_ext_weeks_rebuilds_from_daily_chart():
    daily = [["12/03", 8.1, 9.28, 7.9, 8.2], ["12/04", 7.5, 7.6, 6.64, 6.93], ["12/07", 7.36, 8.37, 7.1, 8.0], ["12/11", 6.5, 6.9, 6.22, 6.74],
             ["12/17", 6.9, 7.05, 5.25, 6.9], ["12/18", 6.5, 6.6, 6.1, 6.17]]
    w = chan.ext_weeks(WEEKS, daily, NOW)
    assert w[3] == ["2026-11-30", 8, 9.28, 6.64, 7.6]          # 첫 주는 고저만 넓힘
    assert w[4] == ["2026-12-07", 7.36, 8.37, 6.22, 6.74]       # 일봉으로 다시
    assert w[5] == ["2026-12-14", 6.9, 7.05, 5.25, 6.17]


def test_attach_uses_ext_chart_and_card_price():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "weekly.json"
        p.write_text(json.dumps({"items": {"KORU": {"rows": WEEKS}}}), encoding="utf-8")
        it = {"code": "KORU", "px": 7.03, "rows": [["12/17", 6.9, 7.07, 5.56, 7.03]],
              "ext_chart": {"px": 6.17, "rows": [["12/03", 8.1, 9.28, 7.9, 8.2], ["12/17", 6.9, 7.05, 5.25, 6.9], ["12/18", 6.5, 6.6, 6.1, 6.17]]}}
        chan.attach_wk_res([{"cc": "us", "items": [it]}], p, NOW)
        assert it["wk_res"] == {"v": 9.28, "d": "2026-11-30"}   # 정규장 주봉이면 8.96
