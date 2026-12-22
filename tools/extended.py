"""🌙 미국 시간외(프리마켓·애프터마켓) 시세 — 정규장 값과 따로 둔다(2026-10-28 코덱스 점검 반영).

- 출처: NH투자증권 해외주식 현재가 API 먼저(운영자 11/9 지시), 실패하면 야후 1분봉(includePrePost=true)의 마지막 유효 체결. 호가·즉시 체결 보장 값이 아니다.
- 기준가: 직전 정규장 종가(meta.regularMarketPrice). chartPreviousClose 는 하루 더 앞 종가일 수 있어 쓰지 않는다.
- 세션 구분: meta.currentTradingPeriod 의 pre·regular·post 시간(미국 동부, 서머타임·휴장 반영은 야후 값을 따름)
- 지금 시간외 세션이 아니거나 마지막 체결이 15분보다 오래되면 stale=True. checked_at은 조회 시각, at은 원천 체결 시각이다.
- 하이퍼리퀴드 24시간 가격과 섞지 않는다(다른 상품).
- 12/1 dev-20261201-1300: 모든 값에 공통 모델 필드(tools/us_session.py — source_timestamp·trade_date·market_session·venue·regular_close·latest_price)를 붙인다.
  sess 코드: pre · post · day(증권사 주간거래) · overnight(거래소 오버나이트, 12/7 11:00 KST 시작). 기준가는 언제나 직전 정규장 종가.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import us_session

STALE_S = 15 * 60


def session_of(t: int, reg_time: int, per: dict) -> str:
    """마지막 체결 시각 t(초) → 'pre' / 'reg' / 'post' (순수 함수, tests/test_extended.py)."""
    def inside(k):
        p = per.get(k) or {}
        return p.get("start", 0) <= t < p.get("end", 0)
    if inside("pre"):
        return "pre"
    if inside("regular"):
        return "reg"
    if inside("post"):
        return "post"
    return "post" if t > reg_time else "reg"              # 지난 거래일 애프터마켓 / 정규장 체결


def build_one(meta: dict, ts: list, closes: list, now: float, vols: list | None = None) -> dict | None:
    base = meta.get("regularMarketPrice")
    idx = [i for i, c in enumerate(closes or []) if c]
    if not base or not idx:
        return None
    i = idx[-1]
    t, px = int(ts[i]), float(closes[i])
    per = meta.get("currentTradingPeriod") or {}
    sess = session_of(t, int(meta.get("regularMarketTime") or 0), per)
    # 12/1 dev-20261201-1300: 나스닥 오버나이트(동부 21:00~03:55) 체결은 야후 pre·post 기간 밖이라 'post'(애프터)로 잘못 붙었다 → 시각으로 다시 본다
    model = us_session.from_yahoo_bar(t, px, float(base), sess)
    if model["market_session"] == "OVERNIGHT":
        sess = "overnight"
    if sess == "reg":
        return None
    if sess == "overnight":
        live = us_session.market_session(now) == "OVERNIGHT" and us_session.trade_date(now) == us_session.trade_date(t)
        ny = datetime.fromtimestamp(t, us_session.NY)
        d0 = ny.date() - timedelta(days=1) if ny.hour < 12 else ny.date()
        start = int(datetime(d0.year, d0.month, d0.day, 21, tzinfo=us_session.NY).timestamp())   # 이 세션 시작(동부 21:00)
    else:
        p = per.get("pre" if sess == "pre" else "post") or {}
        live = p.get("start", 0) <= now < p.get("end", 0)
        start = p.get("start", t)
    vol = None
    if vols:
        vol = sum(v or 0 for x, v in zip(ts, vols) if start <= int(x) <= t)
        model = {**model, "session_volume": vol}
    return {"sess": sess, "px": round(px, 4), "base": round(float(base), 4), "change": round(px - base, 4), "chg": round((px / base - 1) * 100, 2),
            "at": t * 1000, "checked_at": int(now * 1000), "live": live, "stale": (not live) or now - t > STALE_S, **model}


NH_SESS = {"0": "pre", "2": "post", "3": "day"}   # 1=정규장(야후·정규장 자료로) · 3=주간거래(한국 낮 시간, 공통 모델 OVERNIGHT·venue BROKER_DAY)
_nh_lock = threading.Lock()
_nh_down_until = 0.0
_nh_gap = threading.Lock()
_nh_last = 0.0


# 모의매매(같은 앱 키)가 주문을 내는 시간대 — 이때만 NH 시세를 쉬고 야후로 (KST HHMM 구간)
TRADER_BUSY = ((900, 920), (1058, 1106), (1428, 1436), (1505, 1522))


def nh_gap(now: float) -> float | None:
    """NH 호출 간격(초). None 이면 지금은 NH를 쓰지 않는다.
    평일 한국장(08:50~15:40)에는 간격을 1초로 늘리고 모의매매 주문 시간대는 건너뛴다 — 호출 한도(IGW42902)를 나눠 쓰므로."""
    # 12/5 운영자 '오라클 NH 호출 줄이기': 미국 정규장에는 NH 가 marketperiod_cls=1(NH_SESS 에 없음)이라 nh_quote 가 늘 None →
    # 호출만 쓰고 야후로 넘어갔다. 같은 시간 PC 모의매매(같은 앱 키)가 IGW42902 를 12월 141번 맞음(전부 KST 23~06시) → 정규장엔 NH 를 부르지 않는다.
    try:
        import us_session
        if us_session.market_session(now) == "REGULAR":
            return None
    except Exception:  # noqa: BLE001 — 세션 판단 실패는 기존 규칙대로
        pass
    t = datetime.fromtimestamp(now, ZoneInfo("Asia/Seoul"))
    hm = t.hour * 100 + t.minute
    if t.weekday() < 5 and 850 <= hm <= 1540:
        return None if any(a <= hm <= b for a, b in TRADER_BUSY) else 1.0
    return 0.35


def _nh_token(force: bool = False):
    """NH 시세용 토큰(키 파일 ~/.nhplug/.env, 토큰은 모의 자동매매와 같은 공유 파일을 읽기만 — nh_quotes.access_token)."""
    import nh_quotes
    with _nh_lock:
        return nh_quotes.access_token(Path(os.environ.get("NH_APP_KEY_FILE") or Path.home() / ".nhplug" / ".env"), force)


def nh_quote(sym: str, now: float, gap: float = 0.35) -> dict | None:
    """NH투자증권 해외주식 현재가(프리·애프터 세션 체결가, 기준가=직전 정규장 종가). 운영자 11/9 지시."""
    import nh_quotes
    global _nh_last
    tok = _nh_token()
    with _nh_gap:                                  # 초당 호출 건수 제한(IGW42902) — 호출 사이 NH_GAP 초
        time.sleep(max(0.0, _nh_last + gap - time.time()))
        _nh_last = time.time()
    try:
        r = nh_quotes.request("/gbstock/quote/v1/current", {"Input_0": {"iem_cd": sym}}, tok)
    except urllib.error.HTTPError as e:
        if e.code != 400 or "IGW40043" not in e.read().decode("utf-8", "replace"):
            raise
        r = nh_quotes.request("/gbstock/quote/v1/current", {"Input_0": {"iem_cd": sym}}, _nh_token(force=True))   # 무효 토큰 → 새로 받고 한 번 더
    o = r.get("Output_0") or {}
    if r.get("rsp_cd") != "00000":
        raise ValueError("NH quote rejected")
    sess = NH_SESS.get(str(o.get("marketperiod_cls")))
    px, base = float(o.get("trdprc") or 0), float(o.get("normal_trdprc") or 0)
    if not sess or px <= 0 or base <= 0:
        return None
    # 체결 시각(동부). 12/1: 오버나이트 21:00~자정 체결은 다음 날짜가 붙을 수 있어 하루 빼서 맞추고, 그래도 안 맞으면 조회 시각
    t = us_session.nh_time(o, now)
    model = us_session.from_nh(o, now) or {}
    # 12/7 CTO: NH 구분은 '마지막 체결 세션'이라 주말·휴장(예: 월 08:41 KST = 일 18:41 ET)에도 '애프터'를 준다.
    # 지금 미국 세션이 그 세션과 같을 때만 live. 아니면 직전 세션 마감가(stale)로만 표시한다.
    live = us_session.market_session(now) == model.get("market_session") and now - t <= 12 * 3600
    return {"sess": sess, "px": round(px, 4), "base": round(base, 4), "change": round(px - base, 4), "chg": round((px / base - 1) * 100, 2),
            "at": int(t * 1000), "checked_at": int(now * 1000), "live": live, "stale": now - t > STALE_S, "src": "NH", **model}


def quote(sym: str) -> dict | None:
    """NH 먼저, 실패하면 야후. 호출 한도 초과(429)는 그 종목만 야후로, 그 밖의 NH 오류는 10분 동안 야후만 쓴다.
    12/7 CTO: 나스닥 오버나이트(12/6 21:00 ET 개시) 체결은 NH·야후에 없다 — 오버나이트 시간에 받은 값이 지난 체결이면 나스닥 공식 시세로 바꾼다."""
    global _nh_down_until
    now = time.time()
    gap = nh_gap(now)
    q = None
    if now >= _nh_down_until and gap is not None:
        try:
            q = nh_quote(sym, now, gap)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                _nh_down_until = now + 600
        except Exception:  # noqa: BLE001
            _nh_down_until = now + 600
    if not q:
        try:
            q = yahoo_quote(sym)
        except Exception:  # noqa: BLE001
            q = None
        if q:
            q["src"] = "야후"
    if us_session.market_session(now) == "OVERNIGHT" and (not q or not q.get("live") or q.get("stale")):
        try:
            n = nasdaq_quote(sym, now, (q or {}).get("base"))
        except Exception:  # noqa: BLE001
            n = None
        if n and (not q or n["at"] > q["at"]):
            return n
    return q


_nasdaq_class: dict[str, str] = {}


def parse_nasdaq(data: dict, now: float, base: float | None = None) -> dict | None:
    """나스닥 quote/info 응답의 data → 오버나이트 체결(순수 함수, tests/test_extended.py).
    primaryData = 지금 세션 마지막 체결(오버나이트면 'Global Trading Session'), 시각은 분 단위 'Dec 6, 2026 11:43 PM ET'.
    기준가 = 직전 정규장 종가: 다른 원천이 준 base 우선, 없으면 lastSalePrice - netChange."""
    p = (data or {}).get("primaryData") or {}
    if not p.get("isRealTime"):
        return None
    try:
        px = float(str(p["lastSalePrice"]).replace("$", "").replace(",", ""))
        ts = datetime.strptime(str(p["lastTradeTimestamp"]).replace(" ET", ""), "%b %d, %Y %I:%M %p").replace(tzinfo=us_session.NY).timestamp()
        if not base:
            base = px - float(str(p.get("netChange") or "nan").replace(",", ""))
    except (KeyError, TypeError, ValueError):
        return None
    if not (px > 0 and base and base > 0) or ts > now + 120:
        return None
    model = us_session.quote_fields(ts=ts, latest_price=px, regular_close=base)
    if model["market_session"] != "OVERNIGHT":
        return None
    live = us_session.market_session(now) == "OVERNIGHT" and us_session.trade_date(now) == us_session.trade_date(ts)
    return {"sess": "overnight", "px": round(px, 4), "base": round(base, 4), "change": round(px - base, 4),
            "chg": round((px / base - 1) * 100, 2), "at": int(ts * 1000), "checked_at": int(now * 1000), "live": live,
            "stale": (not live) or now - ts > STALE_S, "src": "나스닥", **model}


def nasdaq_quote(sym: str, now: float, base: float | None = None) -> dict | None:
    """나스닥 공식 시세(api.nasdaq.com, 실시간 표시). 종목/ETF 구분은 처음 성공한 쪽을 기억한다."""
    for cls in ([_nasdaq_class[sym]] if sym in _nasdaq_class else ["stocks", "etf"]):
        u = f"https://api.nasdaq.com/api/quote/{urllib.request.quote(sym)}/info?assetclass={cls}"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        data = json.loads(urllib.request.urlopen(req, timeout=8).read()).get("data")
        if data:
            _nasdaq_class[sym] = cls
            return parse_nasdaq(data, now, base)
    return None


def yahoo_quote(sym: str) -> dict | None:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?interval=1m&range=1d&includePrePost=true"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return build_one(r["meta"], r.get("timestamp") or [], q.get("close") or [], time.time(), q.get("volume"))


def yahoo_market_quote(sym: str) -> dict | None:
    """검색용 미국 현재가. 정규장은 야후 1분봉 + 직전 종가, 그 밖 세션은 기존 시간외 모델을 그대로 쓴다."""
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?interval=1m&range=1d&includePrePost=true"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    ts, closes, vols = r.get("timestamp") or [], q.get("close") or [], q.get("volume") or []
    idx = [i for i, c in enumerate(closes) if c]
    if not idx:
        return None
    i = idx[-1]
    t, px = int(ts[i]), float(closes[i])
    now = time.time()
    sess = us_session.market_session(t)
    if sess != "REGULAR":
        return build_one(r["meta"], ts, closes, now, vols)
    base = r["meta"].get("chartPreviousClose") or r["meta"].get("previousClose")
    try:
        base = float(base)
    except (TypeError, ValueError):
        return None
    if base <= 0:
        return None
    volume = None
    try:
        volume = float(vols[i]) if i < len(vols) and vols[i] is not None else None
    except (TypeError, ValueError):
        volume = None
    model = us_session.quote_fields(ts=t, latest_price=px, regular_close=base, session="REGULAR", volume=volume)
    live = us_session.market_session(now) == "REGULAR" and us_session.trade_date(now) == us_session.trade_date(t)
    return {"sess": "reg", "px": round(px, 4), "base": round(base, 4), "change": round(px - base, 4),
            "chg": round((px / base - 1) * 100, 2), "at": t * 1000, "checked_at": int(now * 1000), "live": live,
            "stale": (not live) or now - t > STALE_S, "src": "야후", **model}


def market_quote(sym: str) -> dict | None:
    """종목 검색용 세션 인지 현재가. 정규장=실시간 1분봉, 프리·애프터·오버나이트=기존 검증 경로."""
    now = time.time()
    if us_session.market_session(now) != "REGULAR":
        try:
            q = quote(sym)
        except Exception:  # noqa: BLE001
            q = None
        if q:
            return q
    try:
        return yahoo_market_quote(sym)
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    for s in ("SOXL", "KORU", "EWY"):
        print(s, quote(s))
