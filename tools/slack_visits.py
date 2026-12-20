"""📊 매일 방문 통계를 슬랙으로(12/20 운영자 "통계 고치고 슬랙 통해서 매일 방문 통계도 알려줘").

오라클에서 ops_snapshot.snapshot() 집계 숫자만 읽어 슬랙 웹훅으로 보낸다. IP·브라우저 번호·검색어 원문 없음.
조회 실패는 0이 아니라 「확인 불가」로 적는다.

  python3 tools/slack_visits.py           # 미리보기(보내지 않음)
  python3 tools/slack_visits.py --send    # 슬랙 전송(웹훅: SLACK_WEBHOOK_URL — 환경변수 → ~/.config/trendlab/keys.env)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
KST = timezone(timedelta(hours=9))
KEYS = Path(os.environ.get("TRL_KEYS_FILE", str(Path.home() / ".config/trendlab/keys.env")))
SRC = {"direct": "직접", "internal": "사이트 안", "naver": "네이버", "google": "구글", "search": "기타 검색", "blog": "블로그",
       "kakao": "카카오", "telegram": "텔레그램", "yt": "유튜브", "sns": "SNS", "qr": "QR", "clip": "링크 복사", "threads": "스레드",
       "meetup": "소모임", "en": "영문", "other": "기타"}


def n(v) -> str:
    return "확인 불가" if v is None else f"{v:,}"


def report(d: dict, now: datetime) -> str:
    y = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    t = now.strftime("%Y-%m-%d")
    lines = [f"📊 *trlab.net 방문 통계* · {now:%m/%d %H:%M} KST 기준"]
    c = d.get("counter") or {}
    rows = {r["day"]: r for r in c.get("days") or []}
    if "error" in c:
        lines.append("• 카운터: 확인 불가")
    else:
        ry, rt = rows.get(y, {}), rows.get(t, {})
        lines.append(f"• 어제({y[5:]}) 방문 {n(ry.get('v'))} · 페이지뷰 {n(ry.get('pv'))} · 오픈채팅 클릭 {n(ry.get('kakao'))}")
        lines.append(f"• 오늘({t[5:]}) 지금까지 방문 {n(rt.get('v'))} · 페이지뷰 {n(rt.get('pv'))}")
        last7 = [rows[k]["v"] for k in sorted(rows)[-8:-1] if k in rows]
        if last7 and None not in last7:
            lines.append(f"• 최근 7일 방문 {sum(last7):,} (하루 평균 {sum(last7) / len(last7):.0f})")
        elif last7:
            lines.append(f"• 최근 7일 방문: 일부 날짜 확인 불가({last7.count(None)}일)")
        tot = c.get("total") or {}
        lines.append(f"• 누적 방문 {n(tot.get('v'))} · 처음 온 브라우저 {n(tot.get('u'))} · 오픈채팅 클릭 {n(tot.get('kakao'))}")
    ch = d.get("channels") or {}
    cd = {r["day"]: r for r in ch.get("days") or []} if isinstance(ch, dict) else {}
    r = cd.get(y)
    if r:
        src = sorted((r.get("sources") or {}).items(), key=lambda kv: -kv[1])[:5]
        lines.append(f"• 어제 사람 창 {r.get('human_windows', 0):,} · 새 방문 {r.get('new') or 0:,} · 재방문 {r.get('returning') or 0:,}")
        if src:
            lines.append("• 어제 유입: " + " · ".join(f"{SRC.get(k, k)} {v}" for k, v in src))
    rr = ch.get("return_rate_30d") if isinstance(ch, dict) else None
    if rr and rr.get("new_browsers"):
        lines.append(f"• 30일 재방문율 {rr['came_back'] / rr['new_browsers'] * 100:.0f}% ({rr['came_back']}/{rr['new_browsers']})")
    o = d.get("oracle") or {}
    if o.get("online") is not None:
        lines.append(f"• 지금 보고 있는 창 {o['online']}")
    lines.append("_브라우저 기준 근사치 · 같은 사람의 다른 기기는 따로 셈_")
    return "\n".join(lines)


def webhook() -> str:
    w = os.environ.get("SLACK_WEBHOOK_URL", "")
    if not w and KEYS.exists():
        for line in KEYS.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("SLACK_WEBHOOK_URL="):
                w = line.split("=", 1)[1].strip()
    return w if w.startswith("https://hooks.slack.com/services/") else ""


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    import ops_snapshot
    now = datetime.now(KST)
    text = report(ops_snapshot.snapshot(now), now)
    print(text)
    if "--send" in sys.argv:
        w = webhook()
        if not w:
            sys.exit("SLACK_WEBHOOK_URL 없음 — 보내지 않음")
        req = urllib.request.Request(w, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f"슬랙 전송: {r.status}")


if __name__ == "__main__":
    main()
