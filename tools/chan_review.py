"""추세선 기준 재검토 후보(12/6 CIO) — 자동으로 바꾸지 않고 '바꿀 때가 됐는지'만 알려 준다.

규칙(channels.json anchors_auto._note): ① 상단 돌파 확정(상단+1%·5일선 위 종가 2일) 또는 하단 이탈 확정(하단-1% 종가 2일)
② 그 뒤 새 스윙 고점·저점(좌우 3봉)이 각각 생김 → 운영자 확인 후 channels.json 에 새 기준점 고정.
입력: live 브랜치 news.json(또는 경로). 출력: 후보 목록(종목·사건·사건일·새 스윙)."""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json"
SIDE = 3


def review(item: dict) -> dict | None:
    rows, n = item.get("rows") or [], len(item.get("rows") or []) - 1
    if n < 10 or not isinstance(item.get("su"), (int, float)) or item.get("channel_reset"):
        return None
    up = lambda i: item["up_now"] + item["su"] * (i - n)
    lo = lambda i: item["lo_now"] + item["sl"] * (i - n)
    closes = [r[4] for r in rows]
    ma5 = lambda i: sum(closes[max(0, i - 4):i + 1]) / min(5, i + 1)
    event = None
    for i in range(max(item.get("upper_start", 0), item.get("lower_start", 0)) + 1, n + 1):
        if closes[i] > up(i) * 1.01 and closes[i] > ma5(i) and closes[i - 1] > up(i - 1) * 1.01:
            event = ("상단 돌파 확정", i); break
        if closes[i] < lo(i) * 0.99 and closes[i - 1] < lo(i - 1) * 0.99:
            event = ("하단 이탈 확정", i); break
    if not event:
        return None
    k = event[1]
    piv = lambda col, upx: [j for j in range(k + 1, n - SIDE + 1)
                            if all((rows[j][col] >= rows[m][col]) if upx else (rows[j][col] <= rows[m][col])
                                   for m in range(j - SIDE, j + SIDE + 1) if m != j)]
    hs, ls = piv(2, True), piv(3, False)
    return {"code": item["code"], "name": item.get("name"), "event": event[0], "event_day": rows[k][0],
            "new_high": rows[hs[-1]][0] if hs else None, "new_low": rows[ls[-1]][0] if ls else None,
            "ready": bool(hs and ls)}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    src = sys.argv[1] if len(sys.argv) > 1 else URL
    d = json.loads(Path(src).read_text(encoding="utf-8") if Path(src).exists() else urllib.request.urlopen(src, timeout=20).read())
    out = [r for g in d["chan"]["groups"] for it in g["items"] if (r := review(it))]
    for r in sorted(out, key=lambda r: (not r["ready"], r["event_day"])):
        mark = "🟢 재설정 준비됨" if r["ready"] else "⏳ 새 스윙 대기"
        print(f"{mark} {r['name']} ({r['code']}) · {r['event']} {r['event_day']} · 새 고점 {r['new_high'] or '-'} · 새 저점 {r['new_low'] or '-'}")
    if not out:
        print("재검토 후보 없음")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
