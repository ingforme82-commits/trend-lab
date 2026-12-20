"""🌙 한국 주식 24시간 무기한 선물(perp) 아침 보고 → 슬랙 (12/21 운영자 "주식봇 내용 해석 추가 · 슬랙으로 알려줘").

평일 08:30 KST(국내 개장 전). 하이퍼리퀴드 xyz 의 코스피200·삼성전자·SK하이닉스(+현대차) 무기한 선물을
직전 KRX 정규장 종가와 비교하고, 5일선·최근 고점(저항)·전저점(지지)에서 어디쯤 출발할지, 펀딩비 방향(지수 vs 종목)을 적는다.
운영자 개인 슬랙 보고용(사이트 게시 아님). 해석은 위치·숫자 기준만 — 매수·매도 지시 문장은 쓰지 않는다.

  python3 tools/slack_perp.py           # 미리보기
  python3 tools/slack_perp.py --send    # 슬랙 전송(웹훅 SLACK_WEBHOOK_URL, 값은 출력하지 않음)
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
KST = timezone(timedelta(hours=9))
NEWS = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json"
# (하이퍼리퀴드 심볼, 이름, 사이트 chan 코드, 달러 표시 여부)
ROWS = [("xyz:KR200", "코스피200", None, False), ("xyz:SMSN", "삼성전자", "005930", True),
        ("xyz:SKHX", "SK하이닉스", "000660", True), ("xyz:HYUNDAI", "현대차", "005380", True)]


def news() -> dict:
    with urllib.request.urlopen(f"{NEWS}?t={int(time.time() // 60)}", timeout=20) as r:
        return json.load(r)


def krw(n: dict, cn: dict) -> float | None:
    """원/달러: CNBC 실시간 → 사이트 kr 칸 → 없음."""
    v = (cn.get("원/달러") or {}).get("px")
    return float(v) if v else None


def line_pos(px: float, ref: dict) -> str:
    """5일선·최근 고점·전저점 대비 위치(숫자만)."""
    out = []
    if ref.get("ma5"):
        out.append(f"5일선 {ref['ma5']:,.0f} {'위' if px >= ref['ma5'] else '아래'}")
    if ref.get("hi"):
        gap = (px / ref["hi"] - 1) * 100
        out.append(f"최근 고점 {ref['hi']:,.0f} " + ("돌파" if px > ref["hi"] else f"아래 {gap:+.2f}%"))
    if ref.get("lo"):
        out.append(f"전저점 {ref['lo']:,.0f}")
    return " · ".join(out)


def refs(d: dict) -> dict:
    """chan 일봉: 직전 정규장 종가·5일선·최근 3일 고점·현재가 아래 가장 가까운 전저점."""
    out = {}
    by = {i.get("code"): i for g in (d.get("chan") or {}).get("groups") or [] for i in g.get("items") or []}
    for code in ("KOSPI", "005930", "000660", "005380"):
        i = by.get(code)
        if not i or not i.get("rows"):
            continue
        r = i["rows"]
        c = float(r[-1][4])
        lows = [float(x[3]) for k, x in enumerate(r[2:-2], 2)
                if float(x[3]) <= min(float(y[3]) for y in r[k - 2:k + 3]) and float(x[3]) < c]
        out[code] = {"close": c, "day": r[-1][0], "ma5": i.get("ma5"), "hi": max(float(x[2]) for x in r[-3:]),
                     "lo": max(lows) if lows else None}
    kr2 = (d.get("kr") or {}).get("KR200") or {}
    if kr2.get("px"):
        out["KR200"] = {"close": float(kr2["px"])}
    return out


def report(ctx: dict, d: dict, fx: float | None, now: datetime) -> str:
    rf = refs(d)
    lines = [f"🌙 *한국 주식 24시간 무기한 선물* · {now:%m/%d %H:%M} KST · 직전 KRX 정규장 종가 대비"]
    fund = {}
    k200 = None
    for sym, name, code, usd in ROWS:
        x = ctx.get(sym)
        if not x or not float(x.get("markPx") or 0):
            continue
        px = float(x["markPx"]) * (fx if usd and fx else 1)
        if usd and not fx:
            continue
        ref = rf.get(code or "KR200") or {}
        f8 = float(x.get("funding") or 0) * 8 * 100        # 하이퍼리퀴드 funding = 1시간 비율 → 8시간 %
        fund[name] = f8
        if not ref.get("close"):
            lines.append(f"• {name} {px:,.2f} (기준 종가 없음) · 펀딩 {f8:+.3f}%/8h")
            continue
        chg = (px / ref["close"] - 1) * 100
        if name == "코스피200":
            k200 = chg
        lines.append(f"• *{name}* {px:,.2f} ({chg:+.2f}%, 종가 {ref['close']:,.2f}) · 펀딩 {f8:+.3f}%/8h"
                     + (f"\n   └ {line_pos(px, ref)}" if ref.get("ma5") else ""))
    ko = rf.get("KOSPI")
    if ko and k200 is not None:
        est = ko["close"] * (1 + k200 / 100)
        lines.append(f"• 코스피 환산 ≈ *{est:,.0f}* (종가 {ko['close']:,.2f} × 코스피200 선물 등락) · {line_pos(est, ko)}")
    # 펀딩 방향: 지수 vs 종목
    if "코스피200" in fund:
        st = [v for k, v in fund.items() if k != "코스피200"]
        if st and fund["코스피200"] > 0 and all(v < 0 for v in st):
            lines.append("• 펀딩: 지수 +, 종목 − → 지수 롱·대형주 숏(헤지) 쪽으로 쏠림 — 고점에서 종목이 무거울 수도, 돌파 시 숏 정리로 탄력이 붙을 수도")
        elif st and all(v < 0 for v in st + [fund["코스피200"]]):
            lines.append("• 펀딩: 지수·종목 모두 − → 숏 쏠림")
        elif st and all(v > 0 for v in st + [fund["코스피200"]]):
            lines.append("• 펀딩: 지수·종목 모두 + → 롱 쏠림")
    lines.append(f"_원/달러 {fx:,.1f} 환산 · 무기한 선물은 유동성이 얇아 정규장 시가와 다를 수 있음_" if fx else "_원/달러 확인 불가 — 종목은 생략_")
    return "\n".join(lines)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    from market_extra import _hl_ctx
    from brief import cnbc_fx
    now = datetime.now(KST)
    ctx = _hl_ctx()
    if not ctx:
        sys.exit("하이퍼리퀴드 조회 실패 — 보내지 않음")
    d = news()
    cn = cnbc_fx()
    text = report(ctx, d, krw(d, cn), now)
    print(text)
    if "--send" in sys.argv:
        from slack_visits import webhook
        w = webhook()
        if not w:
            sys.exit("SLACK_WEBHOOK_URL 없음 — 보내지 않음")
        req = urllib.request.Request(w, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f"슬랙 전송: {r.status}")


if __name__ == "__main__":
    main()
