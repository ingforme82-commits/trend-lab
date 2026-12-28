"""📅 다가오는 그룹 스터디 안내 문구(짧은 CTA) — data/studies.json · data/site.json 에서 자동으로 만든다.

12/20 운영자(CMO): "날짜 지난 거 업데이트할 때 신경써서 수정해. 자동 갱신해두고"
- 지난 회차(한국 날짜가 오늘 이전)는 넣지 않는다. 시리즈(정기 스터디·독서 토론)마다 다음 회차 하나씩, 날짜순.
- 날짜·시간·장소는 studies.json 그대로. 확정 전 안내(date_note)가 있으면 그 줄을 함께 적는다 — 확정 안 된 날짜를 확정처럼 쓰지 않는다.
- 시간이 비어 있으면 시리즈 규칙(site.json series.rule)의 시각을 쓴다.
- 주차·무료 안내·카톡 링크는 site.json 그대로(문구를 손으로 다시 쓰지 않는다).

  python3 tools/study_cta.py              # 화면에 출력 + ~/.local/state/trendlab/study-cta.txt
  python3 tools/study_cta.py --md         # 카톡 링크를 [글자](주소) 형태로
  python3 tools/study_cta.py --push       # + 비공개 market-site ops-stats/study-cta.txt (바뀐 때만)
cmo_post.py --push(오라클 10분마다)가 같이 불러서 늘 최신으로 둔다.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))
WD = "월화수목금토일"
SITE_URL = "https://trlab.net/?from=blog"


def _load(name: str):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def _hour(hm: str) -> str:
    """'10:00' → '오전 10시', '13:30' → '오후 1시 30분'."""
    m = re.match(r"(\d{1,2}):(\d{2})", hm or "")
    if not m:
        return ""
    h, mi = int(m.group(1)), int(m.group(2))
    ap = "오전" if h < 12 else "오후"
    h12 = h if h <= 12 else h - 12
    return f"{ap} {h12}시" + (f" {mi}분" if mi else "")


def _end(hm: str) -> str:
    m = re.match(r"(\d{1,2}):(\d{2})", hm or "")
    if not m:
        return ""
    h, mi = int(m.group(1)), int(m.group(2))
    # 시작 시각과 같은 12시간제로 — 16:00 은 '~16시'가 아니라 '~4시'(12/26 운영자: 오후 2시~4시)
    h12 = h if h <= 12 else h - 12
    return f"~{h12}시" + (f" {mi}분" if mi else "")


def _rule_time(rule: str) -> str:
    """'매월 둘째 주 토요일 오전 10시' → '10:00'."""
    m = re.search(r"(오전|오후)\s*(\d{1,2})시(?:\s*(\d{1,2})분)?", rule or "")
    if not m:
        return ""
    h = int(m.group(2)) % 12 + (12 if m.group(1) == "오후" else 0)
    return f"{h:02d}:{int(m.group(3) or 0):02d}"


def ended(s: dict, today: str, hm: str = "") -> bool:
    """끝난 회차인가 — 지난 날짜, 또는 오늘이고 종료 시각(없으면 시작+2시간)이 지난 것.
    12/28 사고: 날짜만 봐서 오후 4시에 끝난 독서 토론이 자정까지 '다가오는' 칸에 남았다. app.js·study.html 의 studyOver 와 같은 규칙."""
    d = s.get("date", "")
    if d != today or not hm:
        return d < today
    end = s.get("end") or ""
    if not end and s.get("time"):
        h, m = map(int, s["time"].split(":"))
        end = f"{min(h + 2, 24):02d}:{m:02d}"
    return bool(end) and hm >= end


def upcoming(studies: list, today: str, hm: str = "") -> list:
    """시리즈마다 아직 끝나지 않은 가장 가까운 회차 하나(숨김·취소 제외), 날짜순."""
    nxt: dict[str, dict] = {}
    for s in studies:
        d = s.get("date", "")
        if not d or ended(s, today, hm) or s.get("hidden") or s.get("cancelled"):
            continue
        k = s.get("series", "")
        if k not in nxt or d < nxt[k]["date"]:
            nxt[k] = s
    return sorted(nxt.values(), key=lambda s: s["date"])


def curriculum_line(s: dict, cur: dict | None = None) -> str:
    """정기 스터디 회차가 커리큘럼(data/curriculum.json) 어느 PART 인지 + 그 PART 주제 흐름(12/21 운영자 "CTA도 최신 커리큘럼 보고").
    회차 번호(또는 날짜)가 커리큘럼과 맞을 때만. 뒤 회차 날짜는 확정 전이라 주제만 적는다."""
    if s.get("series") != "regular":
        return ""
    try:
        cur = cur if cur is not None else _load("curriculum.json")
    except (OSError, ValueError):
        return ""
    for part in cur.get("parts") or []:
        items = part.get("items") or []
        hit = [i for i, it in enumerate(items) if (s.get("no") and it.get("no") == s.get("no")) or it.get("date") == s.get("date")]
        if hit:
            rest = [it.get("topic", "") for it in items[hit[0]:] if it.get("topic")]
            return f"📚 커리큘럼 {part.get('name', '')} — " + " → ".join(rest)
    return ""


def build(today: str | None = None, md: bool = False, hm: str | None = None) -> str:
    now = dt.datetime.now(KST)
    today = today or now.date().isoformat()
    if hm is None:      # 오늘 문구면 지금 시각까지 보고, 끝난 회차는 바로 뺀다
        hm = now.strftime("%H:%M") if today == now.date().isoformat() else ""
    site, studies = _load("site.json"), _load("studies.json")
    series = site.get("series", {})
    out = ["조영근 추세추종 리서치 랩 | Trend Research Lab", "📅 다가오는 그룹 스터디"]
    ups = upcoming(studies, today, hm)
    for s in ups:
        sr = series.get(s.get("series"), {})
        d = dt.date.fromisoformat(s["date"])
        # 시간이 비어 있으면 시리즈 규칙 시각 — 단, 확정 전 안내(date_note·time_note)가 있으면 채우지 않는다
        note = s.get("date_note") or s.get("time_note")
        t = s.get("time") or ("" if note else _rule_time(sr.get("rule", "")))
        when = f"{d.month}/{d.day}({WD[d.weekday()]})"
        # 시각이 없으면 time_note('오후' 등)를 그대로 — 규칙 시각(오전 10시)을 멋대로 쓰지 않는다
        tm = (_hour(t) + _end(s.get("end", ""))) if t else (s.get("time_note") or "")
        if s.get("date_note") and not s.get("time"):
            when = "날짜 확정 전"     # 12/20 운영자: 투표 중인 날짜를 하나로 적지 않는다 — 후보는 아래 ※ 줄
        no = f" {s['no']}회" if s.get("no") else ""
        out.append(f"{sr.get('short', '그룹 스터디')}{no} · {when}{' ' + tm if tm else ''}")
        if s.get("series") == "book" and s.get("book"):
            out.append(f"도서: {s['book']}")
        elif s.get("title"):
            out.append(f"주제: {s['title']}")
            cl = curriculum_line(s)
            if cl:
                out.append(cl)
        if s.get("date_note"):
            out.append(f"※ {s['date_note']}")
    if not ups:
        out.append("다음 일정은 확정되는 대로 카카오톡 단톡방에서 안내드립니다.")
    place = ups[0].get("place") if ups else site.get("place", "")
    out.append(f"📍 장소: {place or site.get('place', '')}")
    pk = [x.strip() for x in site.get("parking", "").split(" · ") if x.strip()]
    if pk:
        out.append(f"🚗 주차: {pk[0]}")
        out.extend(pk[1:])
    if site.get("free"):
        out.append(f"☕ {site['free']}")
    kakao = site.get("kakao", "")
    out.append(f"[💬 카카오톡 단톡방에서 참가 신청하기]({kakao})" if md else "💬 카카오톡 단톡방에서 참가 신청하기")
    if not md:
        out.append(kakao)
    out.append(f"🌐 TRL 사이트: {SITE_URL}")
    return "\n".join(out) + "\n"


def stale_dates(text: str, today: str | None = None) -> list[str]:
    """CTA 원문(손으로 쓴 cta.html 등)에서 오늘보다 지난 날짜를 찾는다 — 'YYYY. M. D' · 'YYYY년 M월 D일' · 'M/D(요일)'."""
    today_d = dt.date.fromisoformat(today or dt.datetime.now(KST).date().isoformat())
    plain = re.sub(r"<[^>]+>", " ", text)
    found = []
    for m in re.finditer(r"(20\d\d)\s*(?:\.|년)\s*(\d{1,2})\s*(?:\.|월)\s*(\d{1,2})", plain):
        try:
            d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        if d < today_d:
            found.append(m.group(0).strip())
    for m in re.finditer(r"(?<![\d.])(\d{1,2})/(\d{1,2})\s*\(([월화수목금토일])\)", plain):
        mo, da = int(m.group(1)), int(m.group(2))
        for y in (today_d.year, today_d.year + 1):     # 요일이 맞는 해로 판단(12월에 쓴 1/9 는 내년)
            try:
                d = dt.date(y, mo, da)
            except ValueError:
                continue
            if WD[d.weekday()] == m.group(3):
                if d < today_d:
                    found.append(m.group(0))
                break
    return list(dict.fromkeys(found))


def save_push(text: str, push: bool) -> str:
    sys.path.insert(0, str(ROOT / "tools"))
    import keystore
    out = keystore.state_dir() / "study-cta.txt"
    out.write_text(text, encoding="utf-8")
    if not push:
        return f"{out}"
    import cmo_board
    import cmo_post
    if (cmo_post.gh("study-cta.txt") or "") == text:
        return f"{out} · 변경 없음"
    return f"{out} · " + cmo_board.push(text, dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "study-cta.txt")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    txt = build(md="--md" in sys.argv)
    print(txt, end="")
    print("—", save_push(build(), "--push" in sys.argv), file=sys.stderr)
