"""오늘 방문자 수 한눈에(운영자용, Oracle 에서): 카운터(abacus)와 Oracle 익명 집계를 나란히. 개인 식별값은 출력하지 않는다.

  cd ~/projects/trend-lab-site && python3 tools/visits_today.py
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402
import visitor_stats  # noqa: E402

KST = timezone(timedelta(hours=9))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    now = datetime.now(KST)
    d, y = now.strftime("%Y%m%d"), (now - timedelta(days=1)).strftime("%Y%m%d")
    print(f"== trlab.net 방문 현황 · {now:%m/%d %H:%M} KST ==")
    try:
        import visit_report as vr
        g = lambda k: vr.get(k)  # noqa: E731
        print(f"카운터  오늘 방문자 {g(f'v-{d}')} · 페이지뷰 {g(f'pv-{d}')} · 오픈채팅 클릭 {g(f'kakao-{d}')}")
        print(f"카운터  어제 방문자 {g(f'v-{y}')} · 페이지뷰 {g(f'pv-{y}')} · 순방문자 누적 {g('u-total')}")
    except Exception as e:  # noqa: BLE001
        print(f"카운터  조회 실패({type(e).__name__})")
    vis = keystore.state_dir() / "visitors.sqlite3"
    s = visitor_stats.summary(vis, time.time())
    if s.get("available"):
        t = s.get("today") or {}
        print(f"Oracle  오늘 브라우저 {t.get('browsers')} · 페이지뷰 {t.get('pageviews')} · 지금 보는 중 {s.get('online')}")
        try:
            ch = visitor_stats.channels(vis, 1, time.time())
            day = (ch.get("days") or [{}])[-1]
            src = day.get("sources") or {}
            if src:
                print("유입    " + " · ".join(f"{k} {v}" for k, v in sorted(src.items(), key=lambda x: -x[1])))
            if "new" in day or "returning" in day:
                print(f"방문    새 방문 {day.get('new', '-')} · 재방문 {day.get('returning', '-')}")
        except Exception:  # noqa: BLE001
            pass
    else:
        print(f"Oracle  집계 없음({s.get('reason')})")


if __name__ == "__main__":
    main()
