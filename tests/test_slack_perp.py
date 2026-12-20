"""12/21 운영자: 한국 주식 24시간 무기한 선물 아침 슬랙 — 종가 대비·5일선/고점 위치·펀딩 갈림."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import slack_perp as S  # noqa: E402

D = {"kr": {"KR200": {"px": 788.84}}, "chan": {"groups": [{"items": [
    {"code": "KOSPI", "ma5": 5097.0, "rows": [["12/14", 1, 5100, 4900, 5000], ["12/15", 1, 5050, 4911, 4950], ["12/16", 1, 5079, 4862, 5039],
                                              ["12/17", 1, 5192, 5103, 5153], ["12/18", 1, 5236.44, 5113, 5150.48]]},
    {"code": "005930", "ma5": 176100, "rows": [["12/14", 1, 170000, 168000, 169000], ["12/15", 1, 172000, 169000, 170000],
                                               ["12/16", 1, 175100, 166700, 174000], ["12/17", 1, 181000, 176200, 179000], ["12/18", 1, 180900, 175900, 177800]]}]}]}}
CTX = {"xyz:KR200": {"markPx": "801.94", "funding": "0.00003"}, "xyz:SMSN": {"markPx": "122.0", "funding": "-0.0000064"}}


def test_report():
    t = S.report(CTX, D, 1471.69, datetime(2026, 12, 21, 8, 30, tzinfo=timezone(timedelta(hours=9))))
    assert "*코스피200* 801.94 (+1.66%" in t and "펀딩 +0.024%/8h" in t
    assert "*삼성전자* 179,546.18 (+0.98%" in t and "5일선 176,100 위" in t and "최근 고점 181,000 아래 -0.80%" in t
    assert "코스피 환산 ≈ *5,236*" in t
    assert "지수 롱·대형주 숏" in t
    assert not any(w in t for w in ("매수하", "매도하", "사세요", "파세요"))
