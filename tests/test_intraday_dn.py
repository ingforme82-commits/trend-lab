"""장중 음봉 → 단계 하향(운영자 12/1 'CIO 정한대로') — tools/intraday_dn.py. CIO 테스트 ①~⑦·⑩(사이트 쪽), ⑧⑨는 market-site test_long_core."""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import intraday_dn as D  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def T(hm, day=1):
    h, m = map(int, hm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=KST)


def it(code, o, px, stage, day="12/01"):
    return {"code": code, "name": code, "day": day, "px": px, "stage": stage, "rows": [[day, o, max(o, px), min(o, px), px]]}


def groups(mem, idx=None, lev=None):
    g = [{"cc": "kr", "sector": "메모리 반도체", "items": mem}]
    if idx:
        g.insert(0, {"cc": "kr_index", "sector": "지수", "items": idx})
    if lev:
        g.append({"cc": "kr", "sector": "레버리지", "items": lev})
    return g


def run(seq, cfg=None):
    """seq = [(시각, groups)] → 마지막 groups 와 상태."""
    st = {}
    for t, gs in seq:
        st = D.apply(gs, t, cfg or {}, st)
    return gs, st


def one(code, o, pxs, stage, times=("10:00", "10:30", "11:00")):
    seq = [(T(t), groups([it(code, o, p, stage)])) for t, p in zip(times, pxs)]
    gs, _ = run(seq)
    return gs[0]["items"][0]


def test_1_two_checks_only():
    a = one("X", 100, [98.9], 3, ("10:00",))
    assert a["intraday"]["state"] == "watch" and a["stage_eff"] == 3 and "관찰 중" in a["intraday"]["why"]
    b = one("X", 100, [98.9, 98.5], 3)
    assert b["intraday"]["state"] == "lowered" and b["stage_eff"] == 2 and b["stage"] == 3
    assert "전일 3단계 → 오늘 장중 2단계" in b["intraday"]["why"] and "10:00·10:30" in b["intraday"]["why"]
    c = one("X", 100, [98.9, 99.5], 3)            # 두 번째가 −0.5%(−1% 안) → 확정 아님
    assert c["intraday"]["state"] == "none" and c["stage_eff"] == 3
    d = one("X", 100, [98.9], 3, ("09:50",))       # 10:00 전은 판정 없음
    assert d["intraday"]["state"] == "none"


def test_2_floor_and_stage_kept():
    a = one("X", 100, [98, 97], 1)
    assert a["stage_eff"] == 1 and a["stage"] == 1 and a["intraday"]["buy_stop"]


def test_3_one_step_per_day():
    a = one("X", 100, [98, 97, 96, 95], 3, ("10:00", "10:30", "11:00", "11:30"))
    assert a["stage_eff"] == 2


def test_4_restore_display_only():
    a = one("X", 100, [98, 97, 100.5, 101], 2, ("10:00", "10:30", "11:00", "11:30"))
    d = a["intraday"]
    assert d["state"] == "restored" and a["stage_eff"] == 2 and d["buy_stop"] and "그날 단계 매수 없음" in d["why"]
    b = one("X", 100, [98, 97, 100.5], 2, ("10:00", "10:30", "11:00"))   # 1회만 위 → 아직 하향
    assert b["stage_eff"] == 1


def test_5_next_day_reset():
    st = {}
    for t, p in (("10:00", 98), ("10:30", 97)):
        st = D.apply(groups([it("X", 100, p, 3)]), T(t), {}, st)
    g = groups([it("X", 100, 97, 3)])
    st2 = D.apply(g, T("07:50", 2), {}, st)          # 다음 날 08:00 전: 새 계산 안 함
    assert st2["day"] == "2026-12-01"
    g = groups([it("X", 100, 101, 3, "12/02")])
    st3 = D.apply(g, T("08:10", 2), {}, st)
    assert st3["day"] == "2026-12-02" and g[0]["items"][0]["stage_eff"] == 3 and not g[0]["items"][0]["intraday"]["buy_stop"]


def test_6_leveraged_etf_uses_index():
    seq = []
    for t, kp, ep in (("10:00", 99.5, 97), ("10:30", 99.4, 96.5)):   # 지수 −0.5%(음봉 아님), ETF 자체는 −3%
        seq.append((T(t), groups([it("005930", 100, 100, 1)], [it("KOSPI", 100, kp, 2)], [it("122630", 100, ep, 2)])))
    gs, _ = run(seq)
    lev = gs[2]["items"][0]
    assert lev["stage_eff"] == 2 and lev["intraday"]["basis"] == "KOSPI" and lev["intraday"]["state"] == "none"
    seq = [(T(t), groups([it("005930", 100, 100, 1)], [it("KOSPI", 100, kp, 2)], [it("122630", 100, 99, 2)]))
           for t, kp in (("10:00", 98.9), ("10:30", 98.8))]
    gs, _ = run(seq)
    lev = gs[2]["items"][0]
    assert lev["stage_eff"] == 1 and lev["intraday"]["reason"] == "기초 지수" and "기초 코스피" in lev["intraday"]["why"]


def mem(p1, p2, p3, p4):
    return [it("005930", 100, p1, 2), it("005935", 100, p2, 2), it("000660", 100, p3, 3), it("402340", 100, p4, 3)]


def test_7_sector_majority_and_lead():
    # 과반(3/4)이 음봉이지만 대장(005930·000660) 둘 다 아님 → 섹터 음봉 아님
    gs, _ = run([(T(t), groups(mem(100, 98, 100, 98)[:2] + [it("000660", 100, 100, 3), it("402340", 100, 98, 3),
                                                            it("009999", 100, 98, 2)])) for t in ("10:00", "10:30")])
    assert gs[0]["items"][0]["intraday"]["sector_dn"] is False
    # 과반 + 대장 하이닉스 음봉 → 섹터 음봉 → 양봉인 삼성전자도 표시 하향·매수 멈춤, 축소 묻기는 아님
    gs, _ = run([(T(t), groups(mem(100.5, 98, 98, 98))) for t in ("10:00", "10:30")])
    sam = gs[0]["items"][0]
    assert sam["intraday"]["sector_dn"] and sam["stage_eff"] == 1 and sam["intraday"]["reason"] == "섹터"
    assert sam["intraday"]["buy_stop"] and not sam["intraday"]["ask_ok"] and "섹터 음봉 3/4" in sam["intraday"]["why"]
    hy = gs[0]["items"][2]
    assert hy["stage_eff"] == 2 and hy["intraday"]["ask_ok"]


def test_10_samsung_1201_real():
    """12/1 실제: 삼성전자 시가 194,100 · 09:42 현재 191,200(시가 대비 −1.49%), 하이닉스 시가 1,275,000 · 09:33 1,244,000.
    10:00·10:30 이 값이 유지되면: 하이닉스 3→2(축소 묻기 대상), 삼성전자 1 유지(바닥)·매수 멈춤, 코스닥 레버리지 유지."""
    seq = []
    for t in ("09:42", "10:00", "10:30"):
        m = [it("005930", 194100, 191200, 1), it("005935", 157400, 154700, 2), it("000660", 1275000, 1244000, 3), it("402340", 786000, 775000, 3)]
        seq.append((T(t), groups(m, [it("KOSPI", 5275.4, 5244.0, 2), it("KOSDAQ", 736.12, 743.9, 3)],
                                 [it("122630", 58120, 57050, 2), it("233740", 4890, 4985, 3)])))
    gs, _ = run(seq)
    by = {x["code"]: x for g in gs for x in g["items"]}
    assert by["005930"]["intraday"]["vs_open"] == -1.49 and by["005930"]["stage_eff"] == 1 and by["005930"]["intraday"]["buy_stop"]
    assert by["000660"]["stage_eff"] == 2 and by["000660"]["intraday"]["ask_ok"]
    assert by["233740"]["stage_eff"] == 3 and by["233740"]["intraday"]["state"] == "none"
    assert by["122630"]["stage_eff"] == 2                     # 코스피 −0.6% → 기초 지수 음봉 아님(섹터 연동 없음)
    # 09:42 첫 계산은 판정 시각 전 — 확인 기록 없음
    assert [c[0] for c in by["005930"]["intraday"]["checks"]] == ["10:00", "10:30"]


def test_inverse_and_off():
    g = [{"cc": "kr", "sector": "인버스", "inverse": True, "items": [it("252670", 100, 97, 0)]}]
    D.apply(g, T("10:00"), {}, {})
    assert "intraday" not in g[0]["items"][0]
    g = groups([it("X", 100, 97, 3)])
    D.apply(g, T("10:00"), {"intraday_dn": {"on": False}}, {})
    assert "intraday" not in g[0]["items"][0]


import unittest  # noqa: E402


class IntradayDn(unittest.TestCase):
    pass


for _n, _f in list(globals().items()):
    if _n.startswith("test_") and callable(_f):
        setattr(IntradayDn, _n, staticmethod(_f))

if __name__ == "__main__":
    unittest.main()
