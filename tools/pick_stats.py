"""⭐ 내 종목 '담기' 익명 집계 — 운영자 전용(12/5 운영자 "방문자들이 가장 많이 검색한 종목을 알 수 있나 · 운영자 전용 집계").

rt_serve.py POST /pick {"code":"TSLA"} 가 부른다. 저장하는 것은 (날짜, 종목코드, 횟수)뿐 — IP·브라우저 번호·기기·검색어 원문은 저장하지 않는다.
같은 접속 주소의 연속 담기는 메모리에서만 막는다(10분에 30번). 이 브라우저 집계 끄기(trl-analytics-off)를 누른 방문자는 보내지 않는다(mine.js).
사이트에는 공개하지 않는다(추천처럼 보일 수 있음 — 운영자 결정). 서버에서만 확인:

  python3 tools/pick_stats.py              # 오늘·최근 7일 TOP 20
  python3 tools/pick_stats.py --days 30 --top 50
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import daily_q  # noqa: E402  (종목코드 검사 같은 규칙)

KST = timezone(timedelta(hours=9))
IP_MAX, IP_WIN = 30, 600
KEEP_DAYS = 400
_lock = threading.Lock()
_ip: dict[str, list[float]] = {}


def db_path() -> Path:
    import keystore
    return keystore.state_dir() / "picks.sqlite3"


def _open(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=5)
    con.execute("CREATE TABLE IF NOT EXISTS picks(day TEXT NOT NULL, code TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(day, code))")
    return con


def _allow(ip: str, now: float) -> bool:
    with _lock:
        h = [t for t in _ip.get(ip, []) if now - t < IP_WIN]
        if len(h) >= IP_MAX:
            _ip[ip] = h
            return False
        h.append(now)
        _ip[ip] = h
        if len(_ip) > 5000:
            for k in [k for k, v in _ip.items() if not v or now - v[-1] > IP_WIN]:
                _ip.pop(k, None)
        return True


def add(payload, ip: str, path: Path | None = None, now: float | None = None) -> bool:
    """{"code": ...} 하나를 오늘 횟수에 더한다. 잘못된 값·한도 초과는 False(기록 없음)."""
    if not isinstance(payload, dict) or set(payload) != {"code"}:
        return False
    code = daily_q.valid(payload.get("code"))
    now = time.time() if now is None else now
    if not code or not _allow(ip, now):
        return False
    day = datetime.fromtimestamp(now, KST).strftime("%Y-%m-%d")
    with closing(_open(path or db_path())) as con, con:
        con.execute("INSERT INTO picks(day, code, n) VALUES(?, ?, 1) ON CONFLICT(day, code) DO UPDATE SET n = n + 1", (day, code))
        if int(now) % 97 == 0:                   # 가끔 오래된 날짜 정리
            old = datetime.fromtimestamp(now - KEEP_DAYS * 86400, KST).strftime("%Y-%m-%d")
            con.execute("DELETE FROM picks WHERE day < ?", (old,))
    return True


def top(days: int = 7, limit: int = 20, path: Path | None = None, now: float | None = None) -> list[tuple[str, int]]:
    now = time.time() if now is None else now
    since = datetime.fromtimestamp(now - (days - 1) * 86400, KST).strftime("%Y-%m-%d")
    with closing(_open(path or db_path())) as con:
        return con.execute("SELECT code, SUM(n) s FROM picks WHERE day >= ? GROUP BY code ORDER BY s DESC, code LIMIT ?",
                           (since, limit)).fetchall()


def names() -> dict[str, str]:
    try:
        d = json.loads((Path(__file__).resolve().parents[1] / "data" / "symbols.json").read_text(encoding="utf-8"))
        return {r[0]: r[1] for r in d.get("s", [])}
    except (OSError, ValueError):
        return {}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--top", type=int, default=20)
    a = ap.parse_args()
    nm = names()
    for label, d in (("오늘", 1), (f"최근 {a.days}일", a.days)):
        rows = top(d, a.top)
        print(f"== ⭐ 많이 담은 종목 · {label} (익명 횟수, 운영자 전용) ==")
        if not rows:
            print("  아직 기록 없음")
        for i, (code, n) in enumerate(rows, 1):
            print(f"  {i:>2}. {nm.get(code, code)} ({code})  {n}회")


if __name__ == "__main__":
    main()
