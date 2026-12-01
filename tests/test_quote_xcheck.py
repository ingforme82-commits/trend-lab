import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import quote_xcheck as q
import ecos
import finnhub


def test_judge():
    assert q.judge(100, 100.4, 0, 60_000) == "일치"
    assert q.judge(100, 101, 0, 60_000) == "불일치"
    assert q.judge(100, 101, 0, 600_000) == "시차"
    assert q.judge(100, 101, 0, 0, 1.5) == "일치"


def test_kr_rows_before_ecos_update():
    kr = {"KOSPI": {"px": 4968.48, "prev": 5100.59}}
    r = q.kr_rows(kr, {"kospi": [("20261113", 5290.53), ("20261116", 5100.5)]})
    assert r[0]["res"] == "불일치" and r[0]["v"] == 5100.5


def test_kr_rows_after_ecos_update():
    kr = {"KOSPI": {"px": 4968.48, "prev": 5100.5}}
    r = q.kr_rows(kr, {"kospi": [("20261116", 5100.5), ("20261117", 4968.48)]})
    assert [x["res"] for x in r] == ["일치", "일치"]


def test_ecos_parse():
    js = {"StatisticSearch": {"row": [{"TIME": "20261117", "DATA_VALUE": "1335"}, {"TIME": "x", "DATA_VALUE": ""}]}}
    assert ecos.parse(js) == [("20261117", 1335.0)]


def test_finnhub_parse():
    assert finnhub.parse_quote({"c": 0}) is None
    assert finnhub.parse_quote({"c": 10, "dp": 1.234, "pc": 9.9, "h": 11, "l": 9, "t": 1})["chg"] == 1.23
    assert finnhub.surprise({"epsActual": 2.6, "epsEstimate": 2.5, "revenueActual": None, "revenueEstimate": 1}) == {"eps": 4.0, "rev": None}


def test_asia_codes():
    # 12/1 dev-20261201-0920: NH 현재가는 숫자 티커(JPN 접두사 거절), 홍콩 5자리, 대만·지수는 증권사 대조 없음
    assert q.kis_excd("6981.T") == ("TSE", "6981") and q.nh_symbol("285A.T") == "285A"
    assert q.kis_excd("981.HK") == ("HKS", "00981") and q.kis_excd("1347.HK") == ("HKS", "01347")
    assert q.kis_excd("688981.SS") == ("SHS", "688981")
    assert q.kis_excd("2408.TW") is None and q.kis_excd("^N225") is None


def test_asia_open():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    assert q._asia_open("jp", datetime(2026, 12, 1, 9, 20, tzinfo=kst))          # 도쿄 09:20
    assert not q._asia_open("jp", datetime(2026, 12, 1, 12, 0, tzinfo=kst))      # 점심
    assert q._asia_open("cn", datetime(2026, 12, 1, 10, 45, tzinfo=kst))         # 상하이 09:45
    assert not q._asia_open("tw", datetime(2026, 12, 5, 11, 0, tzinfo=kst))      # 토요일
