"""다음 회차 자동 등록 — 시리즈에 남은 일정이 없으면 커리큘럼·선정 도서에서 다음 회차를 studies.json 에 넣는다.

12/28 운영자 "어디서 계속 오류가 나는지 찾아봐": 회차가 끝날 때마다 사람이 다음 회차를 등록해야 해서, 빠뜨리면 사이트·CTA 에서 일정이 사라졌다.
- 정기 스터디: data/curriculum.json 의 다음 회차(날짜·주제 그대로, 오전 10시).
- 독서 토론: data/books.json 의 다음 선정 도서. 날짜는 다음 달 마지막 주 월요일을 '예정'으로만 넣고(date_note) 시간은 비운다.
  확정되면: python study.py edit <id> --date YYYY-MM-DD --time HH:MM --push  (--date 를 주면 예정 안내가 지워진다)
- 후보 도서(books.more)는 확정 전이라 자동 등록하지 않는다.

  python3 tools/study_roll.py            # 필요하면 등록(이미 있으면 아무것도 안 함)
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import study_cta as sc  # noqa: E402


def last_monday(y: int, m: int) -> dt.date:
    d = dt.date(y, m, calendar.monthrange(y, m)[1])
    return d - dt.timedelta(days=d.weekday())


def _new(sid: str, series: str, no: int, time: str, title: str, book: str, place: str) -> dict:
    return {"id": sid, "series": series, "no": no, "date": sid, "time": time, "title": title, "theme": "", "book": book,
            "place": place, "summary": "", "highlights": [], "notes": [], "reviews": [], "photos": [], "materials": []}


def missing(studies: list, cur: dict, books: dict, place: str, today: str, hm: str = "") -> list[dict]:
    have = {s["series"] for s in sc.upcoming(studies, today, hm)}
    dates = {s["date"] for s in studies}
    out = []
    if "regular" not in have:
        its = [i for p in cur.get("parts", []) for i in p.get("items", []) if len(i.get("date", "")) == 10]
        it = next((i for i in sorted(its, key=lambda i: i["date"]) if i["date"] >= today and i["date"] not in dates), None)
        if it:
            out.append(_new(it["date"], "regular", it["no"], "10:00", it["topic"], "", place))
    if "book" not in have:
        rows = books.get("books", [])
        i = next((n for n, b in enumerate(rows) if not b.get("study")), None)
        done = [s["date"] for s in studies if s.get("series") == "book"]
        if i is not None and done:
            y, m = map(int, max(done)[:7].split("-"))
            while True:
                y, m = (y + 1, 1) if m == 12 else (y, m + 1)
                d = last_monday(y, m)
                if d.isoformat() > today:
                    break
            s = _new(d.isoformat(), "book", i + 1, "", rows[i]["title"], f"『{rows[i]['title']}』 — {rows[i]['author']}", place)
            s["date_note"] = f"{d.month}/{d.day}(월) 예정 · 날짜와 시간은 단톡방에서 확정 안내"
            out.append(s)
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    now = dt.datetime.now(sc.KST)
    studies = sc._load("studies.json")
    add = missing(studies, sc._load("curriculum.json"), sc._load("books.json"), sc._load("site.json").get("place", ""),
                  now.date().isoformat(), now.strftime("%H:%M"))
    if not add:
        print("다음 회차가 모두 등록돼 있습니다")
        return
    studies = sorted(studies + add, key=lambda s: s["date"], reverse=True)
    (ROOT / "data/studies.json").write_text(json.dumps(studies, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    bp = ROOT / "data/books.json"
    text = bp.read_text(encoding="utf-8")
    for s in add:
        if s["series"] == "book":       # 도서 목록 줄에 회차 연결(파일 모양은 그대로)
            text, n = re.subn(r'("title": "' + re.escape(s["title"]) + r'"[^}]*"study": )""', lambda m: m.group(1) + f'"{s["id"]}"', text, count=1)
            if n != 1:
                raise SystemExit(f"books.json 연결 실패: {s['title']}")
        print(f"등록: {s['series']} {s['no']}회 {s['date']} {s['title']}")
    json.loads(text)
    bp.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
