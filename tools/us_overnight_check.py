"""나스닥 오버나이트(12/7 11:00 KST 시작) 출처 점검 — 조회 전용(dev-20261201-1300).

어느 출처가 거래소 오버나이트 체결을 주는지 기록한다: 야후 1분봉(includePrePost) · NH 현재가(marketperiod_cls) · 한투(NAS 거래소 / BAQ 주간거래).
KB 는 market-site trader/kb_tool.py 로 따로(매매 프로세스와 키·호출 한도 공유라 여기서 부르지 않는다).
결과: 화면 표 + keystore.state_dir()/us_overnight_check.jsonl 한 줄. 키·토큰·계좌는 출력하지 않는다.
실행: python tools/us_overnight_check.py [NVDA QQQ ...] [--out 파일] [--alert]
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import us_session as U  # noqa: E402


def yahoo(sym: str, now: float) -> dict:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?interval=1m&range=1d&includePrePost=true"
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "err": type(e).__name__}
    ts = r.get("timestamp") or []
    cl = (r["indicators"]["quote"][0].get("close") or [])
    pts = [(int(t), c) for t, c in zip(ts, cl) if c]
    over = [(t, c) for t, c in pts if U.market_session(t) == "OVERNIGHT"]
    m = r.get("meta") or {}
    last = pts[-1] if pts else None
    return {"ok": True, "periods": sorted((m.get("currentTradingPeriod") or {}).keys()), "regular": m.get("regularMarketPrice"),
            "last_px": last[1] if last else None, "last_kst": datetime.fromtimestamp(last[0], U.KST).strftime("%m/%d %H:%M") if last else None,
            "last_session": U.market_session(last[0]) if last else None, "overnight_bars": len(over),
            "overnight_last": over[-1][1] if over else None, "age_min": round((now - last[0]) / 60, 1) if last else None}


def nh(sym: str, now: float) -> dict:
    try:
        import extended
        import nh_quotes
        r = nh_quotes.current_quote(sym, extended._nh_token())
        o = r.get("Output_0") or {}
        if r.get("rsp_cd") != "00000":
            return {"ok": False, "err": "rejected"}
        q = U.from_nh(o, now) or {}
        return {"ok": True, "cls": o.get("marketperiod_cls"), "trade_date": o.get("trade_date"), "quote_time": o.get("quote_time"),
                "px": o.get("trdprc"), "regular": o.get("normal_trdprc"), "session": q.get("market_session"), "venue": q.get("venue"),
                "model_trade_date": q.get("trade_date")}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "err": type(e).__name__}


def kis(sym: str) -> dict:
    out = {}
    try:
        import kis as K
        for ex in ("NAS", "BAQ"):
            o = (K.get("/uapi/overseas-price/v1/quotations/price", "HHDFS00000300", {"AUTH": "", "EXCD": ex, "SYMB": sym}).get("output") or {})
            out[ex] = {"last": o.get("last"), "base": o.get("base"), "tvol": o.get("tvol")}
    except Exception as e:  # noqa: BLE001
        out["err"] = type(e).__name__
    return out


def run(syms: list[str]) -> dict:
    now = time.time()
    rec = {"at": datetime.fromtimestamp(now, U.KST).isoformat(timespec="seconds"), "state": U.now_state(now), "rows": {}}
    for s in syms:
        rec["rows"][s] = {"yahoo": yahoo(s, now), "nh": nh(s, now), "kis": kis(s)}
    try:
        import keystore
        p = keystore.state_dir() / "us_overnight_check.jsonl"
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        rec["saved"] = str(p)
    except Exception:  # noqa: BLE001
        pass
    return rec


def lines_of(r: dict) -> list[str]:
    st = r["state"]
    out = [f"{r['at']} KST · 지금 세션 {st['session_label']} · 미국 거래일 {st['trade_date']} · 오버나이트 거래소 {st['overnight_venues'] or '없음'}",
           "종목 | 야후 마지막(세션·나이) | 야후 오버나이트 봉 | NH 코드·세션·거래일 | 한투 NAS / BAQ"]
    for s, v in r["rows"].items():
        y, n, k = v["yahoo"], v["nh"], v["kis"]
        ys = f"{y.get('last_px')} @{y.get('last_kst')} {y.get('last_session')} {y.get('age_min')}분" if y.get("ok") else y.get("err")
        ns = f"{n.get('cls')} {n.get('session')}/{n.get('venue')} {n.get('px')} 거래일 {n.get('model_trade_date')}" if n.get("ok") else n.get("err")
        ks = " / ".join(f"{e} {(k.get(e) or {}).get('last')}" for e in ("NAS", "BAQ")) if "err" not in k else k["err"]
        out.append(f"{s} | {ys} | {y.get('overnight_bars')}개 {y.get('overnight_last') or ''} | {ns} | {ks}")
    return out


if __name__ == "__main__":
    # 12/1 운영자 '추천대로': 12/7 예약 실행용 옵션 — --out 파일(표 이어 쓰기) · --alert 텔레그램 개인 알림(tg_alert, 꺼져 있으면 outbox 기록)
    args = sys.argv[1:]
    out_path = None
    if "--out" in args:
        j = args.index("--out")
        out_path = args[j + 1]
        del args[j:j + 2]
    send_alert = "--alert" in args
    args = [a for a in args if a != "--alert"]
    r = run(args or ["NVDA", "QQQ", "SOXL"])
    lines = lines_of(r)
    if sys.stdout is not None:                       # pythonw(예약 실행)면 화면 없음
        sys.stdout.reconfigure(encoding="utf-8")
        print("\n".join(lines))
    if out_path:
        with open(out_path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n\n")
    if send_alert:
        try:
            from tg_alert import alert
            alert("오버나이트 점검", f"overnight:{r['at']}", "\n".join(lines))
        except Exception:  # noqa: BLE001
            pass
