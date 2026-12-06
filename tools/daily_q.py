"""⭐ 내 종목 — 사이트가 원래 받지 않는 종목의 일봉을 그때그때 조회(12/5 운영자 "테슬라가 안 보임 · 일봉 없는 종목도 모두 분석").

rt_serve.py GET /q?code=TSLA 가 부른다. 공개 시세(일봉 종가)만 내보내고 키·토큰은 서버 밖으로 나가지 않는다.
- 국내(6자리): 네이버 일봉 → 야후(.KS/.KQ) → 한투 일봉. 미국(티커): 야후 일봉.
- 같은 종목은 10분 동안 저장해 둔 값을 쓴다(증권사·야후 호출 최소화). 실패도 1분 저장(같은 실패 반복 방지).
- 접속 주소당 10분에 60번, 서버 전체 1분에 120번까지. 넘으면 빈 결과(사이트는 '일봉 자료 없음' 그대로).
- 추정값으로 채우지 않는다: 받은 봉만 그대로, 마지막 봉 날짜(d)를 함께 보내 사이트가 '종가 기준 날짜'를 표시한다.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0 (trlab.net daily)"}
KR = re.compile(r"^[0-9][0-9A-Z]{5}$")
US = re.compile(r"^[A-Z][A-Z0-9]{0,5}(?:[.-][A-Z]{1,2})?$")
TTL, FAIL_TTL = 600, 60
IP_MAX, IP_WIN = 60, 600
ALL_MAX, ALL_WIN = 120, 60
BARS = 60

_lock = threading.Lock()
_cache: dict[str, tuple[float, dict]] = {}
_ip: dict[str, list[float]] = {}
_all: list[float] = []


def valid(code: str) -> str | None:
    c = str(code or "").strip().upper()
    return c if (KR.match(c) or US.match(c)) else None


def _num(v) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def _naver(code: str) -> list[list]:
    u = f"https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count={BARS + 10}&requestType=0"
    raw = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read().decode("euc-kr", "replace")
    return [[f"{d[:4]}-{d[4:6]}-{d[6:]}", float(o), float(h), float(l), float(c)]
            for d, o, h, l, c in re.findall(r'data="(\d{8})\|(\d+)\|(\d+)\|(\d+)\|(\d+)\|', raw) if float(c) > 0]


def _yahoo(sym: str) -> list[list]:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=6mo&interval=1d"
    j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read())["chart"]["result"][0]
    q, tz = j["indicators"]["quote"][0], timezone(timedelta(seconds=j["meta"].get("gmtoffset", 0)))
    out = []
    for t, o, h, l, c in zip(j.get("timestamp") or [], q["open"], q["high"], q["low"], q["close"]):
        if None not in (o, h, l, c) and c > 0:
            out.append([datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d"), round(o, 4), round(h, 4), round(l, 4), round(c, 4)])
    return out


def _kis(code: str) -> list[list]:
    import kis
    now = datetime.now(timezone(timedelta(hours=9)))
    d = kis.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100",
                {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": (now - timedelta(days=120)).strftime("%Y%m%d"),
                 "FID_INPUT_DATE_2": now.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"})
    rows = [[f"{r['stck_bsop_date'][:4]}-{r['stck_bsop_date'][4:6]}-{r['stck_bsop_date'][6:]}", _num(r["stck_oprc"]), _num(r["stck_hgpr"]),
             _num(r["stck_lwpr"]), _num(r["stck_clpr"])] for r in (d.get("output2") or []) if _num(r.get("stck_clpr"))]
    return rows[::-1]


def fetch(code: str) -> dict:
    """조회 순서대로 시도해 첫 성공을 돌려준다. 모두 실패하면 rows 빈 목록."""
    tries = ([("naver", lambda: _naver(code)), ("yahoo", lambda: _yahoo(code + ".KS")), ("yahoo", lambda: _yahoo(code + ".KQ")),
              ("kis", lambda: _kis(code))] if KR.match(code) else [("yahoo", lambda: _yahoo(code.replace(".", "-")))])
    for src, fn in tries:
        try:
            rows = fn()
        except Exception:
            continue
        if len(rows) >= 2:
            rows = rows[-BARS:]
            return {"code": code, "src": src, "d": rows[-1][0], "rows": rows, "cc": "kr" if KR.match(code) else "us"}
    return {"code": code, "rows": []}


def _allow(ip: str, now: float) -> bool:
    hist = [t for t in _ip.get(ip, []) if now - t < IP_WIN]
    glob = [t for t in _all if now - t < ALL_WIN]
    _all[:] = glob
    if len(hist) >= IP_MAX or len(glob) >= ALL_MAX:
        _ip[ip] = hist
        return False
    hist.append(now)
    _ip[ip] = hist
    _all.append(now)
    if len(_ip) > 5000:                       # 오래된 주소 정리
        for k in [k for k, v in _ip.items() if not v or now - v[-1] > IP_WIN]:
            _ip.pop(k, None)
    return True


def get(code: str, ip: str, fetcher=fetch, now: float | None = None) -> dict:
    c = valid(code)
    if not c:
        return {"code": str(code)[:12], "rows": [], "err": "code"}
    now = time.time() if now is None else now
    with _lock:
        hit = _cache.get(c)
        if hit and now - hit[0] < (TTL if hit[1]["rows"] else FAIL_TTL):
            return hit[1]
        if not _allow(ip, now):
            return {"code": c, "rows": [], "err": "busy"}
    out = fetcher(c)
    with _lock:
        _cache[c] = (now, out)
        if len(_cache) > 3000:
            for k, _ in sorted(_cache.items(), key=lambda x: x[1][0])[:500]:
                _cache.pop(k, None)
    return out


# ── 넥장(NXT) 프리·애프터 현재가 (12/7 운영자 "8시 프리장까지 각 종목 반영") ──
# 네이버 NXT 실시간(chan.py 와 같은 주소) → 체결가·시각. 등락은 KRX 직전 종가(네이버 일봉, 오늘 봉은 애프터에만) 대비로 서버에서 계산.
# 장 밖(08:50~15:30·20:00 이후·주말)이나 오늘 체결이 아니면 내보내지 않는다(어제 값을 현재가로 보이지 않게).
NX_TTL = 50
_nx: dict[str, tuple[float, dict | None]] = {}
_ref: dict[str, tuple[float, list]] = {}
KST = timezone(timedelta(hours=9))


def nx_session(now: datetime) -> str | None:
    hm = now.hour * 100 + now.minute
    if now.weekday() >= 5:
        return None
    return "프리" if 800 <= hm < 850 else "애프터" if 1530 <= hm < 2000 else None


def _krx_ref(code: str, now: datetime, session: str) -> tuple[float, str] | None:
    """등락 기준 = KRX 종가. 프리 → 오늘 전 마지막 봉, 애프터 → 오늘 봉(정규장 종가)."""
    hit = _ref.get(code)
    if not hit or time.time() - hit[0] > 600:
        try:
            hit = (time.time(), _naver(code))
        except Exception:
            return None
        _ref[code] = hit
    today = now.strftime("%Y-%m-%d")
    rows = [r for r in hit[1] if (r[0] < today if session == "프리" else r[0] <= today)]
    if not rows or (session == "애프터" and rows[-1][0] != today):
        return None
    return rows[-1][4], rows[-1][0]


def nx_fetch(codes: list[str], now: datetime) -> dict:
    from krx import BASE, _parse
    u = f"{BASE}/NXT/stock/{','.join(codes)}"
    rows = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read()).get("datas", [])
    today, out = now.strftime("%Y-%m-%d"), {}
    for row in rows:
        stamp, code = str(row.get("localTradedAt") or ""), row.get("itemCode")
        clock = stamp[11:16]
        if code not in codes or stamp[:10] != today or not ("08:00" <= clock <= "08:50" or "15:30" <= clock <= "20:00"):
            continue
        p = _parse(row)
        if not p:
            continue
        session = "프리" if clock < "09:00" else "애프터"
        q = {"px": p["px"], "at": p["at"], "session": session}
        ref = _krx_ref(code, now, session)
        if ref:
            q["ref"], q["ref_day"] = ref
            q["chg"] = round((p["px"] / ref[0] - 1) * 100, 2)
        out[code] = q
    return out


def nx(codes_raw: str, ip: str, fetcher=nx_fetch, now: datetime | None = None) -> dict:
    """GET /nx?codes=005930,000660 → {"session": "프리"|"애프터"|null, "q": {code: {px, at, chg, ref, ref_day, session}}}"""
    now = now or datetime.now(KST)
    session = nx_session(now)
    codes = [c for c in dict.fromkeys(str(codes_raw or "").split(",")) if KR.match(c)][:20]
    if not session or not codes:
        return {"session": session, "q": {}}
    t = time.time()
    with _lock:
        need = [c for c in codes if c not in _nx or t - _nx[c][0] > NX_TTL]
        if need and not _allow(ip, t):
            need = []
    if need:
        try:
            got = fetcher(need, now)
        except Exception:
            got = {}
        with _lock:
            for c in need:
                _nx[c] = (t, got.get(c))
    with _lock:
        return {"session": session, "q": {c: _nx[c][1] for c in codes if c in _nx and _nx[c][1]}}
