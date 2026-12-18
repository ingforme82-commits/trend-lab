"""미국 종목 일봉 원천 대조(조회 전용) — 12/18 운영자 "원천은 api 각 증권사별 확인해봐".

사이트 추세 흐름 카드의 일봉 두 가지(정규장 rows · 시간외 포함 ext_chart/display)를 증권사·공개 시세와 날짜별로 맞춰 본다.
  · 한투 해외 일봉(HHDFS76240000) = 정규장 시·고·저·종
  · 한투 해외 5분봉(HHDFS76950200, 시간외 포함) = 최근 며칠 확장세션 시·고·저·종
  · NH 해외 현재가(/gbstock/quote/v1/current) = 지금 값 하나
  · 공개 시세 1d(정규장)·5m 시간외 포함(최근 60일)
  · 사이트 live news.json 의 rows(정규장)·ext_chart/display(시간외 포함)
키 값은 출력하지 않는다. 주문·계좌 TR 은 kis·nhfut 모듈에서 막혀 있다.

  python3 tools/daily_xcheck.py TSMX            # 기본 최근 15거래일, 1% 넘게 다른 칸에 '◀'
  python3 tools/daily_xcheck.py TSMX TSM --days 20
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
NY = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0"}
LIVE = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json"
EXCD = {"SOXL": "AMS", "KORU": "AMS", "SOXS": "AMS", "EWY": "AMS", "DRAM": "AMS"}


def _f(v):
    try:
        x = float(str(v).replace(",", ""))
        return x if x > 0 else None
    except (TypeError, ValueError):
        return None


def _get(u: str) -> dict:
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15).read())


def kis_daily(sym: str) -> tuple[str, dict]:
    import kis
    for ex in [EXCD.get(sym)] + ["NAS", "AMS", "NYS"]:
        if not ex:
            continue
        out = kis.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000",
                      {"AUTH": "", "EXCD": ex, "SYMB": sym, "GUBN": "0", "BYMD": "", "MODP": "1"}).get("output2") or []
        rows = {}
        for r in out:
            d = str(r.get("xymd") or "")
            v = [_f(r.get(k)) for k in ("open", "high", "low", "clos")]
            if len(d) == 8 and all(v):
                rows[f"{d[4:6]}/{d[6:]}"] = v
        if rows:
            return ex, rows
    return "", {}


def kis_ext(sym: str, ex: str) -> dict:
    """한투 5분봉(시간외 포함, 최근 120개 = 며칠) → 날짜별 확장세션 OHLC."""
    import kis
    out = kis.get("/uapi/overseas-price/v1/quotations/inquire-time-itemchartprice", "HHDFS76950200",
                  {"AUTH": "", "EXCD": ex or "NAS", "SYMB": sym, "NMIN": "5", "PINC": "1", "NEXT": "", "NREC": "120", "FILL": "", "KEYB": ""}).get("output2") or []
    bars = []
    for r in out:
        try:
            t = datetime.strptime(str(r["xymd"]) + str(r["xhms"]).zfill(6), "%Y%m%d%H%M%S")
            v = [_f(r.get(k)) for k in ("open", "high", "low", "last")]
            if all(v) and _f(r.get("evol")):
                bars.append((t, v))
        except (KeyError, ValueError):
            continue
    return _agg(sorted(bars))


def _agg(bars) -> dict:
    days: dict = {}
    for t, (o, h, l, c) in bars:
        k = t.strftime("%m/%d")
        d = days.get(k)
        days[k] = [d[0], max(d[1], h), min(d[2], l), c] if d else [o, h, l, c]
    return days


def nh_now(sym: str) -> float | None:
    import nhfut
    o = nhfut._first(nhfut._call("/gbstock/quote/v1/current", {"iem_cd": sym}), "Output_0")
    return _f(o.get("trdprc"))


def yahoo(sym: str, interval: str, rng: str, prepost: bool) -> dict:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval={interval}&includePrePost={'true' if prepost else 'false'}"
    r = _get(u)["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    bars = []
    for t, o, h, l, c in zip(r.get("timestamp") or [], q["open"], q["high"], q["low"], q["close"]):
        if None not in (o, h, l, c):
            bars.append((datetime.fromtimestamp(t, NY), [o, h, l, c]))
    return _agg(bars)


def site(sym: str) -> tuple[dict, dict]:
    n = _get(LIVE)
    for g in (n.get("chan") or {}).get("groups") or []:
        for it in g.get("items") or []:
            if it.get("code") == sym:
                ext = (it.get("ext_chart") or it.get("display") or {}).get("rows") or []
                return {r[0]: r[1:5] for r in it.get("rows") or []}, {r[0]: r[1:5] for r in ext}
    return {}, {}


def safe(fn, *a, default=None):
    try:
        return fn(*a)
    except Exception as x:  # noqa: BLE001
        print(f"  · {getattr(fn, '__name__', fn)} 실패: {type(x).__name__}")
        return default


def report(sym: str, days: int) -> None:
    print(f"\n===== {sym} =====")
    ex, kd = safe(kis_daily, sym, default=("", {}))
    cols = {
        "한투 일봉(정규)": kd,
        "공개 1d(정규)": safe(yahoo, sym, "1d", "3mo", False, default={}),
        "사이트 정규": {},
        "한투 5분(시간외)": safe(kis_ext, sym, ex, default={}),
        "공개 5m(시간외)": safe(yahoo, sym, "5m", "1mo", True, default={}),
        "사이트 시간외": {},
    }
    cols["사이트 정규"], cols["사이트 시간외"] = safe(site, sym, default=({}, {}))
    print(f"  한투 거래소 코드: {ex or '확인 안 됨'} · NH 지금 값: {safe(nh_now, sym)}")
    dates = sorted({d for c in cols.values() for d in c}, key=lambda d: (d[:2] < "06", d))[-days:]
    ref_reg, ref_ext = cols["한투 일봉(정규)"], cols["한투 5분(시간외)"]
    for d in dates:
        print(f"  {d}")
        for name, c in cols.items():
            v = c.get(d)
            if not v:
                continue
            ref = (ref_ext if "시간외" in name else ref_reg).get(d) or (cols["공개 5m(시간외)"] if "시간외" in name else cols["공개 1d(정규)"]).get(d)
            bad = ref and any(abs(a / b - 1) > 0.01 for a, b in zip(v, ref))
            print(f"    {name:12s} 시 {v[0]:>10.4f} 고 {v[1]:>10.4f} 저 {v[2]:>10.4f} 종 {v[3]:>10.4f}{'  ◀ 1% 넘게 다름' if bad else ''}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="+")
    ap.add_argument("--days", type=int, default=15)
    a = ap.parse_args()
    for s in a.codes:
        report(s.upper(), a.days)


if __name__ == "__main__":
    main()
