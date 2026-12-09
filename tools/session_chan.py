"""확장 세션 표시용 캔들. 정규장 주문 판정·기록을 덮어쓰지 않는다.

국내 오늘 OHLC는 네이버 integratedPriceInfo(KRX+NXT), 과거는 기존 일봉.
미국 오늘 OHLC는 Yahoo includePrePost=true 1분봉(미국 동부 날짜·DST). 11/18 운영자 "미국 시간외·한국장 변화 1분마다" → 5분봉에서 1분봉으로.
원천 제공 시각/봉 시작 시각과 조회 시각을 분리한다. 합성상품은 사용하지 않는다.
"""
from __future__ import annotations

import json
import math
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
NY = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0"}
MAX_AGE = {"kr": 180, "us": 180}


def number(value):
    try:
        n = float(str(value).replace(",", ""))
        return n if math.isfinite(n) and n > 0 else None
    except (TypeError, ValueError):
        return None


def ohlc(values):
    if not isinstance(values, (list, tuple)) or len(values) != 4:
        return None
    values = [number(v) for v in values]
    if any(v is None for v in values):
        return None
    o, h, l, c = values
    return values if l <= min(o, c) <= max(o, c) <= h else None


def _kr_time(value):
    try:
        at = datetime.fromisoformat(value)
        return at.astimezone(KST) if at.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def kr_final_quotes(data, now):
    """20시 통합 종가: 확인된 당일 NXT 애프터 마지막 체결 우선."""
    out = {}
    for row in data.get("datas") or []:
        code = row.get("itemCode")
        if not code or row.get("marketSessionType") != "afterMarket" or row.get("marketStatus") != "CLOSE":
            continue
        traded = _kr_time(row.get("localTradedAt"))
        if not traded or traded > now or (traded.hour, traded.minute) != (20, 0):
            continue
        px = number(row.get("closePriceRaw") or row.get("closePrice"))
        source = "consolidated"
        over = row.get("overMarketPriceInfo") or {}
        if over.get("tradingSessionType") == "AFTER_MARKET":
            at = _kr_time(over.get("localTradedAt"))
            detected = number(over.get("overPriceRaw") or over.get("overPrice"))
            if (over.get("overMarketStatus") != "CLOSE" or not at or not detected
                    or at.date() != traded.date() or at > now or not 1530 <= at.hour * 100 + at.minute <= 2000):
                continue   # 당일 NXT 종가 근거가 불충분하면 KRX 값을 20시 종가로 확정하지 않는다.
            traded, px, source = at, detected, "nxt_last"
        if px:
            out[code] = {"day": traded.date().isoformat(), "px": px, "at": int(traded.timestamp() * 1000),
                         "source": source}
    return out


def _prefer_kr_final(new, previous):
    """NXT 종가가 확인된 저장본을 기본 필드 또는 더 이른 체결로 되돌리지 않는다."""
    if not previous:
        return True
    if previous.get("source") == "nxt_last":
        return new.get("source") == "nxt_last" and new["at"] >= previous["at"]
    return new.get("source") == "nxt_last" or new["at"] >= previous["at"]


def parse_kr(data, now):
    """시가·고가·저가 없는 최근가로 가짜 캔들을 만들지 않는다."""
    out = {}
    local = now.astimezone(KST)
    for row in data.get("datas") or []:
        code = row.get("itemCode")
        if not isinstance(code, str) or len(code) != 6:
            continue
        over = row.get("overMarketPriceInfo") or {}
        # provider session wins over hard-coded schedules (e.g. delayed opening).
        use_over = over.get("tradingSessionType") in ("PRE_MARKET", "AFTER_MARKET") and bool(over.get("localTradedAt")) and (over.get("overMarketStatus") == "OPEN" or row.get("marketStatus") != "OPEN")
        current = over if use_over else row
        stamp = current.get("localTradedAt")
        try:
            at = datetime.fromisoformat(stamp)
            if at.tzinfo is None:
                continue
            at = at.astimezone(KST)
        except (TypeError, ValueError):
            continue
        if at.date() != local.date() or at.timestamp() > now.timestamp() + 120:
            continue
        integrated = row.get("integratedPriceInfo") or {}
        close = current.get("overPriceRaw") or current.get("overPrice") if use_over else row.get("closePriceRaw") or row.get("closePrice")
        values = ohlc([integrated.get(k + "Raw") or integrated.get(k) for k in ("openPrice", "highPrice", "lowPrice")] + [close])
        if not values:
            continue
        status = current.get("overMarketStatus") if use_over else row.get("marketStatus")
        session = {"PRE_MARKET": "NXT 프리", "AFTER_MARKET": "NXT 애프터"}.get(current.get("tradingSessionType"), "정규장")
        out[code] = {"day": at.date().isoformat(), "ohlc": values, "source_at": int(at.timestamp() * 1000),
                     "checked_at": int(now.timestamp() * 1000), "source": "네이버 KRX+NXT 통합",
                     "session": session, "provider_open": status == "OPEN",
                     "time_kind": "제공 시각", "max_age_seconds": MAX_AGE["kr"],
                     "history_note": "과거는 정규장 일봉 · 오늘은 KRX+NXT 통합 OHLC",
                     "scope": "KRX+NXT", "country": "kr"}
    return out


def parse_cme(result, now):
    """11/20: CME 선물(NQ=F·ES=F)은 거의 24시간 거래 — 04~20시로 자르면 한국 낮(뉴욕 밤) 봉이 모두 빠져 '자료 확인 중'이 됐다.
    거래일 = 뉴욕 18:00 시작(다음 날짜로 셈). 하루 1시간 휴장·주말은 봉이 없으니 마지막 봉 나이로 열림을 판단."""
    ts = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    data = []
    for i, stamp in enumerate(ts):
        try:
            stamp = float(stamp)
            if not math.isfinite(stamp) or stamp > now.timestamp() + 120:
                continue
            values = ohlc([quote[k][i] for k in ("open", "high", "low", "close")])
            if values:
                dt = datetime.fromtimestamp(stamp, NY)
                data.append((stamp, (dt + timedelta(hours=6)).date(), values))
        except (KeyError, IndexError, TypeError, ValueError, OverflowError, OSError):
            continue
    if not data:
        return None
    data.sort(key=lambda r: r[0])
    day = data[-1][1]
    today = [r for r in data if r[1] == day]
    history = []
    for trading_day in sorted({r[1] for r in data}):
        group = [r for r in data if r[1] == trading_day]
        history.append({"day": trading_day.isoformat(), "ohlc": [group[0][2][0], max(r[2][1] for r in group),
                       min(r[2][2] for r in group), group[-1][2][3]]})
    values = [today[0][2][0], max(r[2][1] for r in today), min(r[2][2] for r in today), today[-1][2][3]]
    age = now.timestamp() - data[-1][0]
    return {"day": day.isoformat(), "ohlc": values, "source_at": int(data[-1][0] * 1000),
            "checked_at": int(now.timestamp() * 1000), "source": "Yahoo 1분봉(CME 24시간)",
            "session": "선물 24시간", "provider_open": age < 1800, "time_kind": "1분봉 시작",
            "max_age_seconds": MAX_AGE["us"], "history_note": "과거는 일봉 · 오늘은 뉴욕 18시부터 이어지는 선물 거래일",
            "scope": "CME 선물", "country": "us", "active_session": None, "history": history}


def parse_us(result, now):
    """검증된 동일 미국 거래일의 04~20시 1분봉을 시간순으로 합친다."""
    if str((result.get("meta") or {}).get("symbol", "")).endswith("=F"):
        return parse_cme(result, now)
    ts = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    data = []
    for i, stamp in enumerate(ts):
        try:
            stamp = float(stamp)
            if not math.isfinite(stamp) or stamp > now.timestamp() + 120:
                continue
            dt = datetime.fromtimestamp(stamp, NY)
            if dt.weekday() >= 5 or not (240 <= dt.hour * 60 + dt.minute < 1200):
                continue
            values = ohlc([quote[k][i] for k in ("open", "high", "low", "close")])
            if values:
                data.append((stamp, dt, values))
        except (KeyError, IndexError, TypeError, ValueError, OverflowError, OSError):
            continue
    if not data:
        return None
    data.sort(key=lambda r: r[0])
    day = data[-1][1].date()
    today = [r for r in data if r[1].date() == day]
    first, last = today[0], today[-1]
    history = []
    for trading_day in sorted({r[1].date() for r in data}):
        group = [r for r in data if r[1].date() == trading_day]
        history.append({"day": trading_day.isoformat(), "ohlc": [group[0][2][0], max(r[2][1] for r in group),
                       min(r[2][2] for r in group), group[-1][2][3]]})
    values = [first[2][0], max(r[2][1] for r in today), min(r[2][2] for r in today), last[2][3]]
    periods = (result.get("meta") or {}).get("currentTradingPeriod") or {}
    active = None
    for key, name in (("pre", "프리마켓"), ("regular", "정규장"), ("post", "애프터마켓")):
        p = periods.get(key) or {}
        if p.get("start", 0) <= now.timestamp() < p.get("end", 0):
            active = name
    minute = last[1].hour * 60 + last[1].minute
    last_session = "프리마켓" if minute < 570 else "정규장" if minute < 960 else "애프터마켓"
    for key, name in (("pre", "프리마켓"), ("regular", "정규장"), ("post", "애프터마켓")):
        p = periods.get(key) or {}
        if p.get("start", 0) <= last[0] < p.get("end", 0):
            last_session = name
    # In a new session, an earlier-session last bar is not a live quote.
    is_open = active == last_session and day == now.astimezone(NY).date()
    return {"day": day.isoformat(), "ohlc": values, "source_at": int(last[0] * 1000),
            "checked_at": int(now.timestamp() * 1000), "source": "Yahoo 확장세션 1분봉",
            "session": last_session, "provider_open": is_open, "time_kind": "1분봉 시작",
            "max_age_seconds": MAX_AGE["us"], "history_note": "과거는 정규장 일봉 · 오늘은 프리+정규+애프터",
            "scope": "미국 확장세션", "country": "us", "active_session": active, "history": history}


def _request(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.loads(response.read(5_000_000))


def apply_cme_live(quotes, errors, live=None):
    """11/20: 야후 CME 선물(NQ=F·ES=F) 1분봉은 약 10분 늦어 '자료 확인 중'이 됐다 → NH 실시간 현재가로 오늘 봉 종가·고가·저가와 제공 시각을 바꾼다.
    NH가 없으면 야후 값 그대로(지연 표시 유지)."""
    if live is None:
        try:
            from nhfut import cme_live as live
        except Exception:  # noqa: BLE001
            return
    for code, quote in quotes.items():
        try:
            o, h, l, c = quote["ohlc"]
            q = live(code, ref=c)
        except Exception:  # noqa: BLE001
            q = None
        if not q:
            if code in ("NQ=F", "ES=F"):
                errors.append(f"{code} NH 실시간 없음 — 야후(약 10분 지연)")
                # '자료 확인 중'으로 판단을 숨기지 않고, 지연을 밝힌 채 판단한다(11/20 운영자: 선물도 추세 판단이 보여야 함)
                quote["max_age_seconds"] = max(quote.get("max_age_seconds") or 0, 900)
                quote["source"] = "Yahoo 1분봉(CME 약 10분 지연)"
            continue
        quote["ohlc"] = [o, max(h, q["px"]), min(l, q["px"]), q["px"]]
        quote["source_at"] = q["at"]
        quote["source"] = f"{q['src']}({q.get('code') or ''}) · 봉은 Yahoo 1분봉"
        quote["time_kind"] = "증권사 조회 시각"
        quote["settlement"] = number(q.get("ref"))


def collect(groups, now, cache_path: Path):
    """새 확장 경로가 실패해도 정규장 차트·주문 판정은 계속된다."""
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    tasks = []
    kr = [code for g in groups if g["cc"] == "kr" for code, _ in g["items"]]
    if kr:
        tasks.append(("kr", "https://polling.finance.naver.com/api/realtime/domestic/stock/" + ",".join(kr)))
    for g in groups:
        if g["cc"] == "us":
            for code, _ in g["items"]:
                symbol = urllib.request.quote(code, safe="")
                tasks.append((code, f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=7d&interval=1m&includePrePost=true"))
    def one(task):
        key, url = task
        cached = cache.get(key) or {}
        if 0 <= time.time() - cached.get("t", 0) < 55:
            return key, cached.get("raw"), None, cached["t"]
        try:
            return key, _request(url), None, time.time()
        except Exception as exc:  # no URLs/keys or server error body
            return key, None, type(exc).__name__, time.time()
    quotes, errors = {}, []
    archive = cache.get("_history") or {}
    finals = cache.get("_kr_final") or {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(one, tasks))
    for key, raw, error, fetched_at in responses:
        if error:
            errors.append(f"{key} 확장세션 {error}")
            continue
        try:
            if key == "kr":
                for code, quote in kr_final_quotes(raw, now).items():
                    saved = finals.get(code) or {}
                    if _prefer_kr_final(quote, saved.get(quote["day"])):
                        saved[quote["day"]] = quote
                        finals[code] = dict(sorted(saved.items())[-90:])
                parsed = parse_kr(raw, now)
                for code, item in parsed.items():
                    final = (finals.get(code) or {}).get(item["day"])
                    if final:
                        o, h, l, _ = item["ohlc"]
                        px = final["px"]
                        item.update(ohlc=[o, max(h, px), min(l, px), px],
                                    session="통합 마감", provider_open=False, source_at=final["at"],
                                    time_kind="NXT 마지막 체결" if final.get("source") == "nxt_last" else "제공 시각")
                for item in parsed.values():
                    item["checked_at"] = int(fetched_at * 1000)
                quotes.update(parsed)
            else:
                quote = parse_us(raw["chart"]["result"][0], now)
                if quote:
                    quote["checked_at"] = int(fetched_at * 1000)
                    quotes[key] = quote
            cache[key] = {"t": fetched_at, "raw": raw}
        except (KeyError, TypeError, IndexError, ValueError):
            errors.append(f"{key} 확장세션 형식 확인")
    apply_cme_live(quotes, errors)
    for code, quote in quotes.items():
        saved = archive.get(code) or {}
        for entry in quote.get("history") or []:
            if ohlc(entry.get("ohlc")) and entry["day"] <= quote["day"]:
                saved[entry["day"]] = entry["ohlc"]
        saved[quote["day"]] = quote["ohlc"]
        saved = dict(sorted(saved.items())[-90:])
        archive[code] = saved
        quote["history"] = [{"day": day, "ohlc": value} for day, value in sorted(saved.items())]
    cache["_history"] = archive
    cache["_kr_final"] = finals
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cache_path)
    except OSError:
        pass
    return quotes, errors


def split_fit(values, regular_close):
    """11/21 운영자 'SNDK 8:1 분할 차트 정정': 저장된 확장세션 봉이 분할 전 가격이면(정규장 종가와 2배 넘게 차이)
    정수 분할 비율(2·3·4·5·8·10·20…)로 나눠 맞춘다. 비율이 정수에 안 맞으면 그 봉은 쓰지 않는다(정규장 봉 유지)."""
    if not values or not regular_close or regular_close <= 0:
        return values
    r = values[3] / regular_close
    if 0.5 <= r <= 2:
        return values
    for k in (r, 1 / r):
        n = round(k)
        if n >= 2 and abs(k / n - 1) <= 0.15:
            f = 1 / n if k is r else n
            return [v * f for v in values]
    return None



def closed_nxt_quote(day_ohlc, nxt, now):
    """마감 뒤 같은 거래일 NXT 최종 체결로 통합 봉 종가를 확정한다."""
    if not isinstance(nxt, dict) or nxt.get("venue") == "KRX" or nxt.get("session") != "애프터":
        return None
    day = nxt.get("day")
    try:
        traded_at = int(nxt.get("at") or 0)
        traded = datetime.fromtimestamp(traded_at / 1000, KST)
        px = number(nxt.get("px"))
    except (TypeError, ValueError, OSError, OverflowError):
        return None
    if not day or not px or traded_at <= 0 or traded.date().isoformat() != day:
        return None
    if not (15 * 60 + 40 <= traded.hour * 60 + traded.minute <= 20 * 60):
        return None
    values = ohlc(day_ohlc)
    if not values:
        return None
    values[1] = max(values[1], px)
    values[2] = min(values[2], px)
    values[3] = px
    return {
        "day": day, "ohlc": values, "source_at": traded_at,
        "checked_at": int(now.timestamp() * 1000),
        "source": "NXT 최종 체결 · 보존된 통합 OHLC",
        "session": "NXT 애프터", "provider_open": False,
        "time_kind": "최종 체결 시각", "max_age_seconds": MAX_AGE["kr"],
        "history_note": "마감 후 보존된 KRX+NXT 당일 고가·저가",
        "scope": "KRX+NXT", "country": "kr",
    }


def display(rows, quote, anchors, rules, *, now, channel, candle, state):
    """정규장 데이터는 보존하고 화면용 projection만 반환. signals 대상 아님."""
    from copy import deepcopy
    values = ohlc(quote.get("ohlc") or [])
    if not values or len(rows) < 6:
        return None
    target = datetime.fromisoformat(quote["day"]).date()
    md = target.strftime("%m/%d")
    zone = KST if quote["country"] == "kr" else NY
    local_day = now.astimezone(zone).date()
    recent = datetime.strptime(f"{local_day.year}/{rows[-1][0]}", "%Y/%m/%d").date()
    if recent > local_day + timedelta(days=30):
        recent = recent.replace(year=recent.year - 1)
    if target < recent or target > local_day:
        return None
    merged = deepcopy(rows)
    # 확보한 통합/확장 봉은 과거 날짜도 유지한다. 미수집 구간을 가짜 통합봉으로 만들지 않는다.
    history = {entry["day"]: ohlc(entry.get("ohlc")) for entry in quote.get("history") or []
               if isinstance(entry, dict) and isinstance(entry.get("day"), str)}
    for row in merged:
        year = local_day.year - (1 if row[0] > local_day.strftime("%m/%d") else 0)
        day_key = f"{year}/{row[0]}".replace("/", "-")
        if history.get(day_key) and day_key < quote["day"]:
            hv = split_fit(history[day_key], row[4])
            if hv:
                row[1:5] = hv
    bar = [md] + values
    if merged[-1][0] == md:
        merged[-1] = bar
    else:
        merged.append(bar)
    merged = merged[-45:]
    ch = channel(merged, anchors, rules)
    if not ch:
        return None
    # 11/20 운영자: 매수·매도 기준이 5일선이라 5일선은 NH·KRX와 같은 '정규장 종가' 4개 + 오늘 현재가로 계산한다.
    # (확장세션 봉의 종가 = 애프터마켓 마지막 가격이라 SOXL 5일선이 51.20 → 52.34 로 틀어졌음)
    prior = [r[4] for r in rows if r[0] != md and number(r[4])][-4:]
    if len(prior) == 4:
        ch["ma5"] = (sum(prior) + values[3]) / 5
    reg_closes = [[r[0], r[4]] for r in rows if r[0] != md][-60:]
    age = (now.timestamp() * 1000 - quote["source_at"]) / 1000
    fresh = -120 <= age <= quote["max_age_seconds"]
    live = quote["provider_open"] and fresh
    stale = bool(quote["provider_open"] and not fresh)
    phase_mismatch = quote.get("active_session") and quote["active_session"] != quote["session"]
    stale = stale or bool(phase_mismatch)
    # 등락률 기준은 통합 과거봉이 아니라 원본 정규장 종가다.
    same_day = rows[-1][0] == md
    pre = "프리" in quote["session"]
    regular_session = quote["session"] == "정규장"
    fut24 = "선물" in quote["session"]                # 11/21: CME 24시간 선물은 오늘 거래일 봉이 진행 중 → 전일 정산 대비(−0.02%로 보이던 문제)
    base_row = rows[-2] if same_day and (pre or regular_session or fut24) else rows[-1]
    settlement = number(quote.get("settlement")) if fut24 else None
    px, prev = values[3], settlement or base_row[4]
    if not number(prev):
        return None
    st = state(ch, px, True)  # never confirm a regular-close breakout from extended prices
    if quote["session"] != "정규장" or not live:
        st = st.replace("(장중)", "(세션 참고)")
    return {**ch, "rows": merged, "reg_closes": reg_closes, "ma5_basis": "정규장 종가 4일 + 현재가", "integrated_history_days": len([v for v in history.values() if v]), "day": md, "px": px, "chg": round((px / prev - 1) * 100, 2),
            "ma5": ch["ma5"], "above_ma5": px > ch["ma5"],
            "base": prev, "base_day": base_row[0], "change": round(px - prev, 4),
            "change_basis": ("전일 정산가" if settlement else "전일 선물 종가") if fut24 else "전일 정규장 종가" if regular_session else "정규장 종가",
            "gap_low": round((ch["lo_now"] / px - 1) * 100, 2),
            "candle": candle(*values, prev), "state": "자료 확인 중" if stale else st,
            "live": live, "stale": stale, "session": quote["session"], "source": quote["source"],
            "source_at": quote["source_at"], "checked_at": quote["checked_at"],
            "time_kind": quote["time_kind"], "history_note": quote["history_note"],
            "scope": quote["scope"], "reference_only": True, "signal_eligible": False,
            "quality_note": "지연·세션 확인 필요" if stale else "진행 중" if live else "마감·마지막 제공값"}
