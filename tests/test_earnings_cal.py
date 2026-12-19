import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import earnings_cal as e


def test_merge_states():
    fh = {"date": "2026-11-26"}
    assert e.merge(fh, {"dates": ["2026-11-26"], "est": False}, "2026-11-18")["check"] == "확정"
    m = e.merge(fh, {"dates": ["2026-12-01"], "est": False}, "2026-11-18")
    assert m["date"] == "2026-12-01" and m["check"].startswith("날짜 엇갈림") and "회사 확정 2026-12-01" in m["check"]   # 12/19: 문구 변경 반영
    assert e.merge(fh, {"dates": ["2026-12-03"], "est": True}, "2026-11-18")["check"].startswith("추정")
    assert e.merge(fh, None, "2026-11-18")["check"] == "확인 1곳"   # 12/19: 화면에 공급사 이름을 쓰지 않는 규칙(AGENTS 9번) 반영


def test_merge_stale_yahoo():
    m = e.merge({"date": "2026-12-16"}, {"dates": ["2026-10-28"], "est": False}, "2026-11-18")
    assert m["date"] == "2026-12-16" and "지난 분기" in m["check"]


def test_kst_when_and_surprise():
    assert e.kst_when("2026-11-17", "amc") == "11/18 06시 이후"
    assert e.kst_when("2026-11-19", "bmo") == "11/19 밤 21~22시"
    assert e.kst_when("2026-11-24", "") == "시각 미정"
    assert e.surprise(3.86, 3.9542) == -2.4
    assert e.surprise(None, 1) is None


def test_merge_reported_keeps_date():
    # 12/19: 발표 뒤 야후가 다음 분기(3/18)로 넘어가도 발표일(12/17)을 바꾸지 않는다
    m = e.merge({"date": "2026-12-17", "epsActual": 4.06}, {"dates": ["2027-03-18"], "est": False}, "2026-12-19")
    assert m == {"date": "2026-12-17", "check": "발표 완료"}
    m = e.merge({"date": "2026-12-17"}, {"dates": ["2027-03-24"], "est": True}, "2026-12-19")
    assert m["date"] == "2026-12-17" and "다음 분기" in m["check"]


def test_prune_past():
    doc = {"items": [{"sym": "MU", "date": "2026-12-17", "kst_date": "2026-12-18"},
                     {"sym": "X", "date": "2026-12-18", "kst_date": "2026-12-19"},
                     {"sym": "INTC", "date": "2027-01-20", "kst_date": "2027-01-21"}],
           "ipos": [{"date": "2026-12-18"}, {"date": "2026-12-20"}]}
    d = e.prune(doc, "2026-12-19")
    assert [x["sym"] for x in d["items"]] == ["X", "INTC"]
    assert d["ipos"] == [{"date": "2026-12-20"}]
