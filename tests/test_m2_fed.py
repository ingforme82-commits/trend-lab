"""12/14 운영자 "연준 공식 자료 연결": 연준 H.6 발표 페이지 표 1에서 M2(계절조정)를 읽는다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import m2  # noqa: E402

MONTHS = ["Oct. 2025", "Nov. 2025", "Dec. 2025", "Jan. 2026", "Feb. 2026", "Mar. 2026", "Apr. 2026", "May 2026",
          "June 2026", "July 2026", "Aug. 2026", "Sept. 2026", "Oct. 2026"]
M2 = [22000.0, 22100.0, 22200.0, 22300.0, 22400.0, 22500.0, 22600.0, 22700.0, 22800.0, 23177.3, 23300.8, 23414.3, 23532.8]


def page(th=True):
    cell = "th scope=\"row\"" if th else "td"
    rows = "".join(f"<tr><{cell}>{d}</{cell.split()[0]}><td>18,{i:03d}.0</td><td>{v:,.1f}</td><td>6,000.0</td></tr>"
                   for i, (d, v) in enumerate(zip(MONTHS, M2)))
    t2 = "<h3>Table 2</h3><table><tr><td>Oct. 2026</td><td>1.0</td><td>99,999.0</td></tr></table>"
    return f"<p><strong>Release Date:</strong> November 24, 2026</p><h3>Table 1</h3><table>{rows}</table>{t2}"


def test_parse_fed_table1():
    for th in (True, False):
        v = m2.parse_fed(page(th))
        assert v["date"] == "2026-10" and v["v"] == 23532.8
        assert v["mom"] == round((23532.8 / 23414.3 - 1) * 100, 2)
        assert v["yoy"] == round((23532.8 / 22000.0 - 1) * 100, 2)
        assert v["released"] == "2026-11-24" and v["src"] == "fed_h6"
        assert v["series"][-1] == ["2026-10", 23532.8]


def test_parse_fed_rejects_odd_page():
    assert m2.parse_fed("<html>no table</html>") is None
    assert m2.parse_fed(page().replace("23,532.8", "1.5")) is None   # 범위 밖 값이 빠져 13개월이 안 되면 쓰지 않는다(fail-closed)
