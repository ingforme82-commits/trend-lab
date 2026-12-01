"""TRL 시세 교차 확인 — 게시된 news.json 값을 Finnhub · Alpaca(IEX) · 한국은행 ECOS와 대조.

운영자 11/18: "출처들 항상 크로스체크". (속보 문장 대조는 xcheck.py, 이 파일은 숫자 대조)
- 0.5% 넘게 어긋나고 조회 시각 차이가 5분 안이면 '불일치', 시각 차이가 크면 '시차'(다른 시점끼리 비교하지 않음)
- 한국 지수: TRL 전일 종가 ↔ ECOS 공식 종가(ECOS 는 하루 늦게 들어옴)
- 아시아(12/1 dev-20261201-0920): 채널 목록의 일본·중국·홍콩 종목을 NH·한투(둘 다 무료 15분 지연)·야후와, 대만은 TWSE 공식 체결과 야후를 대조.
  원천 체결 시각이 있는 쌍(NH·야후·TWSE)만 '시차' 판정, 한투 현재가는 시각이 없어 NH 와 가격만 대조(허용 1%). 장 중인 시장만 본다.
결과: tools/quote_xcheck.log(한 줄 JSON) · --alert 이면 불일치를 tg_alert 개인 알림(같은 종목 하루 1번)
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import keystore  # noqa: E402

NEWS = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json"
LOG = HERE / "quote_xcheck.log"
TOL_PCT, TOL_MS = 0.5, 5 * 60_000
US = ("SOXL", "KORU", "SKHY", "MU", "DRAM")
LEV = {"SOXL", "KORU"}                     # 3배 ETF 는 1분에도 1% 움직임 → 허용폭 1.5%


def judge(a: float, b: float, at_a: int, at_b: int, tol: float = TOL_PCT) -> str:
    if not a or not b:
        return "없음"
    if abs(at_a - at_b) > TOL_MS:
        return "시차"
    return "일치" if abs(a / b - 1) * 100 <= tol else "불일치"


def _iso_ms(s: str) -> int:
    s = s.replace("Z", "")
    if "." in s:
        a, b = s.split(".", 1)
        s = f"{a}.{b[:6]}"
    return int(datetime.fromisoformat(s + "+00:00").timestamp() * 1000)


def alpaca_trades(syms) -> dict:
    p = keystore.pair("ALPACA_API_KEY", "ALPACA_SECRET_KEY") or keystore.pair("APCA_API_KEY_ID", "APCA_API_SECRET_KEY")
    if not p or not syms:
        return {}
    req = urllib.request.Request(f"https://data.alpaca.markets/v2/stocks/trades/latest?symbols={','.join(syms)}&feed=iex",
                                 headers={"APCA-API-KEY-ID": p[0], "APCA-API-SECRET-KEY": p[1]})
    d = json.loads(urllib.request.urlopen(req, timeout=15).read()).get("trades", {})
    return {s: {"px": t["p"], "at": _iso_ms(t["t"])} for s, t in d.items()}


def kr_rows(kr: dict, ser: dict) -> list[dict]:
    """TRL 종가(px)가 ECOS 어느 날 종가와 같으면 그날·전날을 대조, 아직 ECOS 에 없으면 전일 종가(prev)만 마지막 ECOS 값과 대조."""
    out = []
    for k, n in (("KOSPI", "kospi"), ("KOSDAQ", "kosdaq")):
        t, rows = kr.get(k), ser.get(n) or []
        if not t or not rows:
            continue
        hit = [i for i, (_, v) in enumerate(rows) if abs(v - t["px"]) < 0.02]
        if hit:
            i = hit[-1]
            out.append({"item": f"{k} 종가({rows[i][0]})", "trl": t["px"], "src": "ECOS", "v": rows[i][1], "res": "일치"})
            if i > 0:
                out.append({"item": f"{k} 전일 종가({rows[i-1][0]})", "trl": round(t["prev"], 2), "src": "ECOS", "v": rows[i - 1][1],
                            "res": "일치" if abs(t["prev"] - rows[i - 1][1]) < 0.02 else "불일치"})
        else:
            d, v = rows[-1]
            out.append({"item": f"{k} 전일 종가({d})", "trl": round(t["prev"], 2), "src": "ECOS", "v": v,
                        "res": "일치" if abs(t["prev"] - v) < 0.02 else "불일치"})
    return out


ASIA_TOL = 1.0                             # 15분 지연 소스끼리 몇 분 어긋난 스냅샷 → 1%
ASIA_OPEN = {"jp": ("Asia/Tokyo", ((900, 1130), (1230, 1545))), "tw": ("Asia/Taipei", ((900, 1335),)),
             "cn": ("Asia/Shanghai", ((930, 1145), (1300, 1615)))}   # 지연 15분을 감안해 마감 뒤 15분까지
NH_KEYFILES = (r"D:\Desktop\NH.txt", str(Path.home() / ".nhplug" / ".env"))


def _asia_open(cc: str, now: datetime | None = None) -> bool:
    from zoneinfo import ZoneInfo
    tz, spans = ASIA_OPEN[cc]
    t = (now or datetime.now().astimezone()).astimezone(ZoneInfo(tz))
    hm = t.hour * 100 + t.minute
    return t.weekday() < 5 and any(a <= hm <= b for a, b in spans)


def kis_excd(code: str) -> tuple[str, str] | None:
    """야후 코드 → 한투 해외 (EXCD, SYMB). 지수(^)·대만은 없음."""
    if code.endswith(".T"):
        return "TSE", code[:-2]
    if code.endswith(".HK"):
        return "HKS", code[:-3].zfill(5)
    if code.endswith(".SS"):
        return "SHS", code[:-3]
    if code.endswith(".SZ"):
        return "SZS", code[:-3]
    return None


def nh_symbol(code: str) -> str | None:
    """NH 해외 현재가 iem_cd = 숫자 티커(JPN·HKG 접두사는 IGW40019 거절, 12/1 확인). 홍콩은 5자리."""
    x = kis_excd(code)
    return x[1] if x else None


def _yahoo_last(code: str) -> dict | None:
    import urllib.parse
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(code)}?range=1d&interval=1m"
    m = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]["meta"]
    return {"px": float(m["regularMarketPrice"]), "at": int(m["regularMarketTime"]) * 1000} if m.get("regularMarketPrice") else None


def _nh_asia(codes: list[str], tz_of: dict) -> dict:
    import os
    from zoneinfo import ZoneInfo
    import nh_quotes
    kf = next((Path(p) for p in (os.environ.get("NH_APP_KEY_FILE"), *NH_KEYFILES) if p and Path(p).is_file()), None)
    if not kf:
        return {}
    tok, out = nh_quotes.access_token(kf), {}
    for c in codes:
        try:
            r = nh_quotes.current_quote(nh_symbol(c), tok)
            q = r.get("Output_0") or {}
            d, t = str(q.get("trade_date") or ""), str(q.get("quote_time") or "").zfill(6)
            if r.get("rsp_cd") == "00000" and float(q.get("trdprc") or 0) > 0 and len(d) == 8:
                at = datetime.strptime(d + t, "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo(tz_of[c]))
                out[c] = {"px": float(q["trdprc"]), "at": int(at.timestamp() * 1000)}
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.25)
    return out


def _twse(codes: list[str]) -> dict:
    import urllib.parse
    ch = "|".join(f"tse_{c[:-3]}.tw" for c in codes)
    u = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?" + urllib.parse.urlencode({"ex_ch": ch, "json": 1, "delay": 0})
    rows = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read()).get("msgArray", [])
    out = {}
    for q in rows:
        try:
            out[q["c"] + ".TW"] = {"px": float(q["z"]), "at": int(q["tlong"])}   # 체결 없으면 z='-' → 건너뜀
        except (KeyError, ValueError, TypeError):
            pass
    return out


def asia_rows(now: datetime | None = None) -> list[dict]:
    """일본·중국·홍콩: NH ↔ 야후(시각 대조), NH ↔ 한투(가격만). 대만: TWSE ↔ 야후. 장 중인 시장만."""
    conf = json.loads((HERE.parent / "data" / "channels.json").read_text(encoding="utf-8"))
    tz = {"jp": "Asia/Tokyo", "cn": "Asia/Shanghai", "tw": "Asia/Taipei"}
    codes = {c: g["cc"] for g in conf["groups"] if g.get("cc") in tz for c, _ in g["items"] if not c.startswith("^") and c != "000001.SS"}
    live = {c: cc for c, cc in codes.items() if _asia_open(cc, now)}
    nh_codes = [c for c, cc in live.items() if cc in ("jp", "cn")]
    tz_of = {c: ("Asia/Hong_Kong" if c.endswith(".HK") else tz[live[c]]) for c in nh_codes}
    nh = _nh_asia(nh_codes, tz_of) if nh_codes else {}
    tw = [c for c, cc in live.items() if cc == "tw" and c.endswith(".TW")]
    try:
        tw_q = _twse(tw) if tw else {}
    except Exception:  # noqa: BLE001
        tw_q = {}
    import kis
    rows: list[dict] = []
    for c in sorted(live):
        try:
            y = _yahoo_last(c)
        except Exception:  # noqa: BLE001
            y = None
        base, src = (nh.get(c), "NH") if c in nh_codes else (tw_q.get(c), "TWSE")
        if base and y:
            rows.append({"item": c, "trl": base["px"], "trl_src": src, "src": "Yahoo", "v": y["px"], "dt_s": round(abs(base["at"] - y["at"]) / 1000),
                         "res": judge(base["px"], y["px"], base["at"], y["at"], ASIA_TOL), "asia": True})
        x = kis_excd(c)
        if base and x and src == "NH":
            o = kis.get("/uapi/overseas-price/v1/quotations/price", "HHDFS00000300", {"AUTH": "", "EXCD": x[0], "SYMB": x[1]}).get("output") or {}
            try:
                k = float(o.get("last") or 0)
            except ValueError:
                k = 0.0
            if k:
                rows.append({"item": c, "trl": base["px"], "trl_src": "NH", "src": "한투", "v": k,
                             "res": "일치" if abs(base["px"] / k - 1) * 100 <= ASIA_TOL else "불일치", "asia": True})
            time.sleep(0.3)
    return rows


def run(alert: bool = False) -> list[dict]:
    import finnhub
    trl = json.loads(urllib.request.urlopen(f"{NEWS}?t={int(time.time())}", timeout=20).read())
    rows: list[dict] = []
    lev = {i["sym"]: i for i in (trl.get("lev") or {}).get("items", [])}
    live = [s for s in US if s in lev and lev[s].get("open")]
    try:
        al = alpaca_trades(live)
    except Exception:  # noqa: BLE001
        al = {}
    for s in live:
        t = lev[s]
        at = t.get("at") or trl["updated"]
        tol = 1.5 if s in LEV else TOL_PCT
        try:
            f = finnhub.quote(s)
        except Exception:  # noqa: BLE001
            f = None
        if f:
            rows.append({"item": s, "trl": t["px"], "src": "Finnhub", "v": f["px"], "dt_s": round(abs(at - f["at"]) / 1000),
                         "res": judge(t["px"], f["px"], at, f["at"], tol)})
        if s in al:
            rows.append({"item": s, "trl": t["px"], "src": "Alpaca IEX", "v": al[s]["px"], "dt_s": round(abs(at - al[s]["at"]) / 1000),
                         "res": judge(t["px"], al[s]["px"], at, al[s]["at"], tol)})
        time.sleep(0.2)
    try:
        import ecos
        rows += kr_rows(trl.get("kr") or {}, {n: ecos.series(n) for n in ("kospi", "kosdaq")})
    except Exception:  # noqa: BLE001
        pass
    try:
        rows += asia_rows()
    except Exception:  # noqa: BLE001
        pass
    rec = {"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "trl_updated": trl.get("updated"), "rows": rows}
    with LOG.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
    bad = [r for r in rows if r["res"] == "불일치" and r.get("src") != "한투"]   # 한투 현재가는 시각이 없어 기록만
    if alert and bad:
        try:
            import tg_alert
            for r in bad:
                tg_alert.alert("quote_xcheck", f"{datetime.now():%Y%m%d}-{r['item']}-{r['src']}",
                               f"TRL 시세 불일치 {r['item']}: TRL {r['trl']} / {r['src']} {r['v']}")
        except Exception:  # noqa: BLE001
            pass
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for r in run("--alert" in sys.argv):
        print(f"{r['item']:<14} {r.get('trl_src', 'TRL')} {r['trl']:<10} {r['src']:<10} {r['v']:<10} {r['res']}  시각차 {r.get('dt_s', '-')}초")
