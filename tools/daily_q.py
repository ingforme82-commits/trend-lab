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
NX_TTL = 12                                             # 12/30: 사이트가 15초마다 묻는다(전 50)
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



# 12/17: 네이버 NXT 전용 종목 응답이 빠지는 삼성전자우(005935)만 조회 전용
# 한투 NX 일별 1분봉으로 보완한다. 날짜·시장·실제 거래량·세션을 확인한 봉만 사용.
# 임의의 /nx?codes 요청이 증권사 API를 다량 호출하지 않도록 대상은 고정한다.
NX_REST_CODES = frozenset({"005935"})
_nx_krx_refs: dict[str, tuple[str, float]] = {}


def nx_minute_fallback(code: str, now: datetime, get=None) -> dict | None:
    now = now.astimezone(KST)
    hm = now.hour * 100 + now.minute
    pre = 800 <= hm < 850
    after = 1540 <= hm < 2020  # 마감 직후 마지막 봉 한 번 더 확인
    if code not in NX_REST_CODES or now.weekday() >= 5 or not (pre or after):
        return None
    try:
        if get is None:
            from kis import get
        result = get("/uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice", "FHKST03010230", {
            "FID_COND_MRKT_DIV_CODE": "NX", "FID_INPUT_ISCD": code,
            "FID_INPUT_DATE_1": now.strftime("%Y%m%d"),
            "FID_INPUT_HOUR_1": min(now.strftime("%H%M%S"), "200000"),
            "FID_PW_DATA_INCU_YN": "N", "FID_FAKE_TICK_INCU_YN": "N",
        })
        if result.get("rt_cd") != "0":
            return None
        quotes = []
        for row in result.get("output2") or []:
            if row.get("stck_bsop_date") != now.strftime("%Y%m%d"):
                continue
            clock = str(row.get("stck_cntg_hour") or "")
            if not re.fullmatch(r"\d{6}", clock):
                continue
            if not ("080000" <= clock <= "085000" if pre else "154000" <= clock <= "200000"):
                continue
            try:
                at = datetime.strptime(row["stck_bsop_date"] + clock, "%Y%m%d%H%M%S").replace(tzinfo=KST)
                px, vol = _num(row.get("stck_prpr")), _num(row.get("cntg_vol"))
                if at <= now and 0 < px < float("inf") and 0 < vol < float("inf"):
                    quotes.append((at, px))
            except (ValueError, TypeError):
                continue
        if not quotes:
            return None
        at, px = max(quotes)
        live = hm < 2000 and 0 <= (now - at).total_seconds() <= 120
        return {"px": px, "at": int(at.timestamp() * 1000), "day": now.date().isoformat(),
                "session": "프리" if pre else "애프터", "venue": "NXT",
                "status": "OPEN" if live else "CLOSE", "last_only": not live,
                "time_kind": "1분봉", "source": "KIS NX 1분봉"}
    except Exception:
        return None


def nx_ws_fallback(code: str, now: datetime, state=None) -> dict | None:
    """삼성전자우 통합 체결 WS의 실제 거래시각을 검증해 NXT 전용 값으로 사용."""
    if code not in NX_REST_CODES:
        return None
    try:
        now = now.astimezone(KST)
        if now.weekday() >= 5:
            return None
        if state is None:
            import keystore
            state = json.loads((keystore.state_dir() / "rt.json").read_text(encoding="utf-8"))
        q = (state.get("q") or {}).get("SMSNP") or {}
        if state.get("src") != "KIS-WS" or q.get("mk") != "NXT":
            return None
        received = datetime.fromtimestamp(int(q["at"])/1000, KST)
        clock = str(q["t"]).strip()
        if received.date() != now.date() or not re.fullmatch(r"[0-9]{6}", clock):
            return None
        at = datetime.strptime(now.strftime("%Y%m%d")+clock, "%Y%m%d%H%M%S").replace(tzinfo=KST)
        pre = "080000" <= clock <= "085000"
        after = "154000" <= clock <= "200000"
        hm = now.hour*100+now.minute
        # 지연 수신/이전 세션/미래 체결을 오늘 값으로 재라벨링하지 않는다.
        if not (pre and 800 <= hm < 850 or after and 1540 <= hm < 2020):
            return None
        if not (at <= received <= now and (received-at).total_seconds() <= 120):
            return None
        px = _num(q.get("px"))
        if not 0 < px < float("inf"):
            return None
        live = hm < 2000 and (now-at).total_seconds() <= 120
        return {"px":px, "at":int(at.timestamp()*1000), "day":now.date().isoformat(),
                "session":"프리" if pre else "애프터", "venue":"NXT",
                "status":"OPEN" if live else "CLOSE", "last_only":not live,
                "time_kind":"체결 시각", "source":"KIS NXT WS"}
    except (TypeError, ValueError, KeyError, OSError, OverflowError):
        return None


def nx_over_fallback(code: str, now: datetime, data=None) -> dict | None:
    """일괄 NXT에서 누락됐어도 국내 현재가의 명시적 NXT 확장 세션 필드 조회."""
    if code not in NX_REST_CODES:
        return None
    try:
        now = now.astimezone(KST)
        hm = now.hour*100+now.minute
        pre = 800 <= hm < 850
        after = 1540 <= hm < 2020
        if now.weekday() >= 5 or not(pre or after):
            return None
        if data is None:
            url = f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}"
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=5).read())
        if not isinstance(data,dict):
            return None
        for row in data.get("datas") or []:
            if row.get("itemCode") != code:
                continue
            over = row.get("overMarketPriceInfo") or {}
            if over.get("tradingSessionType") != ("PRE_MARKET" if pre else "AFTER_MARKET"):
                continue
            # 공급자가 KRX로 명시했다면 NXT로 사용하지 않는다.
            if any(str(over.get(k,"")).upper() == "KRX" for k in ("market","marketCode","exchange","venue")):
                continue
            at = datetime.fromisoformat(over.get("localTradedAt") or "")
            if at.tzinfo is None:
                continue
            at = at.astimezone(KST)
            clock = at.strftime("%H%M%S")
            if at.date() != now.date() or at > now or not ("080000" <= clock <= "085000" if pre else "154000" <= clock <= "200000"):
                continue
            px = _num(over.get("overPriceRaw") or over.get("overPrice"))
            if not 0 < px < float("inf"):
                continue
            live = hm < 2000 and over.get("overMarketStatus") == "OPEN" and (now-at).total_seconds() <= 120
            return {"px":px,"at":int(at.timestamp()*1000),"day":now.date().isoformat(),
                    "session":"프리" if pre else "애프터","venue":"NXT","status":"OPEN" if live else "CLOSE",
                    "last_only":not live,"time_kind":"제공 시각","source":"NXT 확장 세션"}
    except (TypeError, ValueError, KeyError, OSError, OverflowError):
        return None
    return None


def nx_verified_fallback(code: str, now: datetime) -> dict | None:
    # WS 최신 체결이 있으면 추가 REST 호출하지 않는다. 실패해도 기존 1분봉·보조 세션 확인.
    ws = nx_ws_fallback(code, now)
    if ws and not ws["last_only"]:
        return ws
    q = nx_over_fallback(code, now)
    if q and not q["last_only"]:
        return q
    minute = nx_minute_fallback(code, now)
    return max((x for x in (ws,q,minute) if x),key=lambda x:x["at"],default=None)


def nx_krx_close(code: str, now: datetime) -> tuple[float, str] | None:
    """애프터 비교 기준: 통합 일봉이 아닌 정확한 15:30 KRX 종가 봉."""
    day = now.date().isoformat()
    hit = _nx_krx_refs.get(code)
    if hit and hit[0] == day:
        return hit[1], day
    try:
        key = now.strftime("%Y%m%d") + "1530"
        url = (f"https://api.stock.naver.com/chart/domestic/item/{code}/minute"
               f"?startDateTime={key}&endDateTime={key}")
        data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=8).read())
        px = next((_num(r.get("currentPrice")) for r in data
                   if str(r.get("localDateTime", "")).startswith(key)), 0)
        if 0 < px < float("inf"):
            _nx_krx_refs[code] = (day, px)
            return px, day
    except Exception:
        pass
    return None


def nx_fetch(codes: list[str], now: datetime) -> dict:
    from krx import BASE, _parse
    u = f"{BASE}/NXT/stock/{','.join(codes)}"
    try:
        rows = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read()).get("datas", [])
    except Exception:
        rows = []
    today, out = now.strftime("%Y-%m-%d"), {}
    for row in rows:
        stamp, code = str(row.get("localTradedAt") or ""), row.get("itemCode")
        clock = stamp[11:16]
        if code not in codes or stamp[:10] != today or not ("08:00" <= clock <= "08:50" or "15:30" <= clock <= "20:00"):
            continue
        try:
            p = _parse(row)
        except (ValueError, TypeError):
            continue
        if not p:
            continue
        session = "프리" if clock < "09:00" else "애프터"
        q = {"px": p["px"], "at": p["at"], "session": session}
        # 12/30: 이 시각은 '응답한 순간'이라 요청 전에 잰 now 보다 늘 조금 뒤 → 미래 체결로 보고 전부 버려 /nx 가 비어 있었다. 1분까지 허용하고 now 로 맞춘다.
        now_ms = int(now.timestamp() * 1000)
        if session != nx_session(now) or not 0 < p["at"] <= now_ms + 60000:
            continue
        q["at"] = min(p["at"], now_ms)
        if q["at"] >= (out.get(code) or {}).get("at", 0):
            out[code] = q
    for code in NX_REST_CODES.intersection(codes):
        old = out.get(code) or {}
        if int(now.timestamp() * 1000) - old.get("at", 0) > 120000:
            fresh = nx_verified_fallback(code, now)
            if fresh and fresh["at"] > old.get("at", 0):
                out[code] = fresh
    for code, q in out.items():
        session = q["session"]
        ref = nx_krx_close(code, now) if code in NX_REST_CODES and session == "애프터" else _krx_ref(code, now, session)
        if ref and ref[0] > 0:
            q["ref"], q["ref_day"] = ref
            q["chg"] = round((q["px"] / ref[0] - 1) * 100, 2)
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
