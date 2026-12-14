"""💵 미국 M2 통화량(12/14 운영자 "속보 지수에 미국 M2 통화량도").

  python tools/m2.py                     # 최근 값 확인
  python tools/m2.py --write data/m2.json  # GitHub Actions(weekly-bars.yml)가 3시간마다 — 바뀐 경우만 파일을 고친다

- 자료: 연준 H.6 통화량 M2(계절조정, 월간, 단위 10억 달러).
  12/14 운영자 "연준 공식 자료 연결": ① 연준 H.6 공식 발표 페이지(Releases/h6/current) 표 1의 'M2 계절조정' 열을 먼저 읽고,
  ② 실패하면 FRED 시리즈 M2SL CSV(키 없음)로 대신한다. (12/13 Actions 에서 FRED 가 응답 시간 초과로 비어 '공식 자료 대기'만 보였다.)
  화면에는 공급사 이름 대신
  '미 연준 H.6 · 월간 · YYYY-MM 기준'만 적는다. 발표는 보통 다음 달 넷째 주라 최신 값이 한 달 남짓 늦다.
- 결과: {"date": "YYYY-MM", "v": 10억 달러, "mom": 전월 대비 %, "yoy": 전년 같은 달 대비 %, "series": [[YYYY-MM, v], … 최근 25개월]}
- live_news(official.build)에도 같은 값이 official.m2 로 들어간다. 사실·수치만 — 해석·권유 문구 없음.
"""
from __future__ import annotations

import csv
import html
import io
import re
import json
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=M2SL&cosd={start}"
FED_URL = "https://www.federalreserve.gov/releases/h6/current/default.htm"
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "aug": 8,
          "sept": 9, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
UA = {"User-Agent": "Mozilla/5.0"}


def parse(text: str) -> dict | None:
    rows = []
    for r in csv.reader(io.StringIO(text)):
        if len(r) < 2 or not r[0][:4].isdigit():
            continue
        try:
            rows.append((r[0][:7], float(r[1])))
        except ValueError:
            continue                                   # '.' = 아직 없는 값
    if len(rows) < 2:
        return None
    rows.sort()
    d, v = rows[-1]
    prev = rows[-2][1]
    y, m = int(d[:4]), int(d[5:7])
    ly = dict(rows).get(f"{y - 1:04d}-{m:02d}")
    return {"date": d, "v": round(v, 1), "mom": round((v / prev - 1) * 100, 2),
            "yoy": round((v / ly - 1) * 100, 2) if ly else None, "series": [[a, round(b, 1)] for a, b in rows[-25:]]}


def _cells(row_html: str) -> list[str]:
    cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row_html, re.S | re.I)
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]


def parse_fed(page: str) -> dict | None:
    """연준 H.6 공식 발표 페이지 → 표 1의 월별 M2(계절조정). 열 순서: 날짜 · M1(SA) · M2(SA) · …"""
    lo = page.lower()
    a = lo.find("table 1")
    b = lo.find("table 2", a + 1) if a >= 0 else -1
    if a < 0:
        return None
    part = page[a:b if b > a else len(page)]
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", part, re.S | re.I):
        cells = _cells(tr)
        if len(cells) < 3:
            continue
        m = re.match(r"^([A-Za-z]+)\.?\s+(\d{4})$", cells[0])
        if not m or m.group(1).lower() not in MONTHS:
            continue
        try:
            v = float(re.sub(r"[^0-9.]", "", cells[2]))
        except ValueError:
            continue
        if not 5000 < v < 100000:                         # 10억 달러 단위 M2 범위 밖이면 표 모양이 바뀐 것 — 쓰지 않는다
            continue
        rows.append((f"{int(m.group(2)):04d}-{MONTHS[m.group(1).lower()]:02d}", v))
    rows = sorted(dict(rows).items())
    if len(rows) < 13:                                    # 전년 같은 달 대비까지 필요
        return None
    out = parse("\n".join(f"{d}-01,{v}" for d, v in rows))
    rel = re.search(r"(?i:Release Date):?\s*(?:</[^>]+>\s*)*([A-Z][a-z]+\.? \d{1,2}, \d{4})", page)
    if out and rel:
        try:
            out["released"] = datetime.strptime(rel.group(1).replace(".", ""), "%B %d, %Y").date().isoformat()
        except ValueError:
            pass
    if out:
        out["src"] = "fed_h6"
    return out


def fetch_fed() -> dict | None:
    req = urllib.request.Request(FED_URL, headers=UA)
    return parse_fed(urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace"))


def fetch_fred() -> dict | None:
    start = date(date.today().year - 3, 1, 1).isoformat()
    req = urllib.request.Request(URL.format(start=start), headers=UA)
    out = parse(urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace"))
    if out:
        out["src"] = "fred"
    return out


def fetch() -> dict | None:
    """연준 공식 페이지 먼저, 실패하면 FRED. 둘 다 있으면 더 최근 달(같으면 연준)."""
    got = []
    for f in (fetch_fed, fetch_fred):
        try:
            v = f()
            if v:
                got.append(v)
                if f is fetch_fed:
                    break
        except Exception as x:  # noqa: BLE001
            print(f"M2 {f.__name__} 실패: {type(x).__name__}", file=sys.stderr)
    return max(got, key=lambda v: v["date"]) if got else None


def write_file(path: Path) -> int:
    v = fetch()
    if not v:
        print("M2 자료 없음")
        return 1
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {}
    if {k: old.get(k) for k in v} == v:
        print(f"변경 없음 · {v['date']} {v['v']:,}")
        return 0
    path.write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"저장 · {v['date']} {v['v']:,} (전월 {v['mom']:+}% · 전년 {v['yoy']}%)")
    return 0


if __name__ == "__main__":
    if "--write" in sys.argv:
        sys.exit(write_file(Path(sys.argv[sys.argv.index("--write") + 1])))
    print(json.dumps(fetch(), ensure_ascii=False))
