"""운영자 방문 현황 스냅숏 — Oracle 에서 모아 비공개 market-site 저장소 ops-stats 브랜치 visits.json 에 올린다(12/5 운영자 "방문 현황 매일 자동 업데이트").

claude.ai 의 '방문 현황' 페이지는 외부 주소를 직접 읽을 수 없어서(보안 정책), Claude 예약 작업이 매일 이 파일을 읽어 페이지를 다시 게시한다.
담는 것은 집계 숫자뿐: 카운터(abacus) 일별 방문·페이지뷰·오픈채팅 클릭, Oracle 일별 브라우저·페이지뷰, 사람 창·새/재방문·유입 채널, ★ 담기 TOP.
IP·브라우저 번호·검색어 원문은 들어가지 않는다. 공개 사이트 저장소(trend-lab)에는 올리지 않는다.

  python3 tools/ops_snapshot.py            # 화면에 JSON
  python3 tools/ops_snapshot.py --push     # market-site ops-stats/visits.json 갱신(gh 로그인 토큰 사용, 값 출력 없음)
"""
from __future__ import annotations

import base64
import json
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402
import visitor_stats  # noqa: E402

KST = timezone(timedelta(hours=9))
DAYS = 14
REPO, BRANCH, FILE = "ingforme82-commits/market-site", "ops-stats", "visits.json"


def counter(days: int, now: datetime) -> dict:
    import visit_report as vr
    rows = []
    for i in range(days - 1, -1, -1):
        d = now - timedelta(days=i)
        s = d.strftime("%Y%m%d")
        rows.append({"day": d.strftime("%Y-%m-%d"), "v": vr.get(f"v-{s}"), "pv": vr.get(f"pv-{s}"), "kakao": vr.get(f"kakao-{s}")})
    tot = {k: vr.get(f"{k}-total") for k in ("u", "v", "pv", "kakao", "quiz")}
    return {"since": vr.START, "days": rows, "total": tot}


def oracle_days(path: Path, days: int, now: datetime) -> list[dict]:
    if not path.is_file():
        return []
    start = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        return [{"day": d, "browsers": b, "pageviews": p} for d, b, p in
                db.execute("SELECT day, visits, views FROM days WHERE day>=? ORDER BY day", (start,))]


def snapshot(now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    st = keystore.state_dir()
    vis = st / "visitors.sqlite3"
    out: dict = {"at": now.strftime("%Y-%m-%d %H:%M"), "tz": "KST"}
    try:
        out["counter"] = counter(DAYS, now)
    except Exception as e:  # noqa: BLE001
        out["counter"] = {"error": type(e).__name__}
    try:
        s = visitor_stats.summary(vis, now.timestamp())
        out["oracle"] = {"days": oracle_days(vis, 30, now), "total_visits": s.get("total_visits"),
                         "total_pageviews": s.get("total_pageviews"), "since": s.get("since"), "online": s.get("online")}
    except Exception as e:  # noqa: BLE001
        out["oracle"] = {"error": type(e).__name__}
    try:
        out["channels"] = visitor_stats.channels(vis, DAYS, now.timestamp()) if vis.is_file() else {}
    except Exception as e:  # noqa: BLE001
        out["channels"] = {"error": type(e).__name__}
    try:
        import pick_stats
        nm = pick_stats.names()
        p = st / "picks.sqlite3"
        out["picks"] = {k: [[c, nm.get(c, c), n] for c, n in pick_stats.top(d, 20, p, now.timestamp())] for k, d in (("today", 1), ("d7", 7), ("d30", 30))} if p.is_file() else {}
    except Exception as e:  # noqa: BLE001
        out["picks"] = {"error": type(e).__name__}
    return out


def _api(method: str, url: str, token: str, body: dict | None = None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "trl-ops"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def push(data: dict) -> str:
    token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20).stdout.strip()
    if not token:
        return "gh 로그인 토큰 없음"
    base = f"https://api.github.com/repos/{REPO}"
    try:
        _api("GET", f"{base}/git/ref/heads/{BRANCH}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        head = _api("GET", base, token)["default_branch"]
        sha = _api("GET", f"{base}/git/ref/heads/{head}", token)["object"]["sha"]
        _api("POST", f"{base}/git/refs", token, {"ref": f"refs/heads/{BRANCH}", "sha": sha})
    sha = None
    try:
        sha = _api("GET", f"{base}/contents/{FILE}?ref={BRANCH}", token)["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    body = {"message": f"ops-stats {data['at']}", "branch": BRANCH,
            "content": base64.b64encode(json.dumps(data, ensure_ascii=False, indent=1).encode()).decode()}
    if sha:
        body["sha"] = sha
    _api("PUT", f"{base}/contents/{FILE}", token, body)
    return "올림"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    d = snapshot()
    if "--push" in sys.argv:
        print(f"{d['at']} ops-stats: {push(d)}")
    else:
        print(json.dumps(d, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
