"""💵 미국 M2 통화량(12/14 운영자 "속보 지수에 미국 M2 통화량도").

  python tools/m2.py                     # 최근 값 확인
  python tools/m2.py --write data/m2.json  # GitHub Actions(weekly-bars.yml)가 3시간마다 — 바뀐 경우만 파일을 고친다

- 자료: 연준 H.6 통화량 M2(계절조정, 월간, 단위 10억 달러). FRED 시리즈 M2SL CSV(키 없음)로 받는다. 화면에는 공급사 이름 대신
  '미 연준 H.6 · 월간 · YYYY-MM 기준'만 적는다. 발표는 보통 다음 달 넷째 주라 최신 값이 한 달 남짓 늦다.
- 결과: {"date": "YYYY-MM", "v": 10억 달러, "mom": 전월 대비 %, "yoy": 전년 같은 달 대비 %, "series": [[YYYY-MM, v], … 최근 25개월]}
- live_news(official.build)에도 같은 값이 official.m2 로 들어간다. 사실·수치만 — 해석·권유 문구 없음.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=M2SL&cosd={start}"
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


def fetch() -> dict | None:
    start = date(date.today().year - 3, 1, 1).isoformat()
    req = urllib.request.Request(URL.format(start=start), headers=UA)
    return parse(urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace"))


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
