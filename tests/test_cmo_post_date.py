"""CMO 마감 시각 결측 회귀: 2026-12-23 Oracle 오류."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import cmo_post as c


def fixture():
    return {"updated": 1798033254972,
            "kr": {"KOSPI": {"at": None, "px": 5223.44, "chg": 0.97, "open": False},
                   "KOSDAQ": {"px": 740.53, "chg": -0.5}},
            "s7": {"day": "2026-12-23", "kospi": {"px": 5223.44}}}


def test_null_quote_timestamp_uses_matching_s7():
    d = fixture()
    now = dt.datetime(2026, 12, 23, 22, 42, tzinfo=c.KST)
    assert c.kospi_trade_date(d) == now.date()
    title, body, tags = c.render(d, now)
    # 12/28 운영자: 숫자를 늘어놓는 마감 시황은 만들지 않는다 — CTA 만
    assert "5,223.44" not in title + body and "외국인" not in title + body and not tags
    assert "코스피 5" not in title and "1/9(토)" in body


def test_no_closing_slot():
    import cmo_board
    assert [x[0] for x in cmo_board.SLOTS] == ["1200"]


def test_premarket_draft_still_made():
    d = fixture()
    title, body, _ = c.render(d, dt.datetime(2026, 12, 24, 7, 0, tzinfo=c.KST))
    assert "장전 시황" in title and "야간선물" in body


def test_missing_or_conflicting_date_is_not_invented():
    d = fixture()
    d["s7"]["kospi"]["px"] = 5173.41
    assert c.kospi_trade_date(d) is None
    try:
        c.render(d, dt.datetime(2026, 12, 23, 22, 42, tzinfo=c.KST))
    except ValueError as exc:
        assert "거래일 미확인" in str(exc)
    else:
        raise AssertionError("거래일 미확인 원고가 생성됨")


def test_actual_timestamp_takes_precedence():
    d = fixture()
    t = dt.datetime(2026, 12, 22, 15, 30, tzinfo=c.KST)
    d["kr"]["KOSPI"]["at"] = int(t.timestamp() * 1000)
    assert c.kospi_trade_date(d) == t.date()
