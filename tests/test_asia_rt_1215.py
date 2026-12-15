"""12/15 운영자: 아시아 지수 실시간 — 텐센트 형식 읽기·세션·지연 표시."""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import asia_rt  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def _f(px, prev, o, stamp, hi, lo):
    f = ["1", "名", "000001", str(px), str(prev), str(o)] + ["0"] * 24 + [stamp, "0", "0", str(hi), str(lo)]
    return "~".join(f)


def test_parse_tencent_index_and_hk():
    now = datetime(2026, 12, 15, 11, 0, 30, tzinfo=KST)                  # 상하이 10:00:30
    text = (f'v_sh000001="{_f(3350.0, 3340.0, 3342.0, "20261215100000", 3355.0, 3338.0)}";\n'
            f'v_hkHSI="{_f(25100.0, 25000.0, 25010.0, "2026/12/15 10:00:00", 25150.0, 24990.0)}";')
    rows = {r["sym"]: r for r in asia_rt.parse_tencent(text, now)}
    sh = rows["000001.SS"]
    assert sh["px"] == 3350.0 and sh["chg"] == round((3350 / 3340 - 1) * 100, 2)
    assert sh["lag_s"] == 30 and sh["session"] == "장중" and sh["day"] == "2026-12-15"
    assert rows["^HSI"]["region"] == "홍콩" and rows["^HSI"]["lag_s"] == 30


def test_bad_values_dropped():
    now = datetime(2026, 12, 15, 11, 0, tzinfo=KST)
    text = f'v_sh000300="{_f(9000.0, 3000.0, 3000.0, "20261215100000", 9000.0, 3000.0)}";'   # +200% → 잘못 읽은 값
    assert asia_rt.parse_tencent(text, now) == []
    assert asia_rt.parse_tencent('v_sh000001="1~x~y";', now) == []


def test_sessions_kst():
    d = lambda h, m: datetime(2026, 12, 15, h, m, tzinfo=KST)  # noqa: E731
    assert asia_rt.session("일본", d(9, 0)) == "장중"
    assert asia_rt.session("일본", d(11, 45)) == "점심 휴장"
    assert asia_rt.session("대만", d(9, 30)) == "장 전" and asia_rt.session("대만", d(10, 0)) == "장중"
    assert asia_rt.session("대만", d(14, 30)) == "장 마감"
    assert asia_rt.session("중국", d(13, 0)) == "점심 휴장" and asia_rt.session("중국", d(15, 59)) == "장중"
    assert asia_rt.session("홍콩", d(16, 30)) == "장중"
    assert asia_rt.session("일본", datetime(2026, 12, 19, 10, 0, tzinfo=KST)) == "휴장"
