"""Publish Taiwanese and Japanese index snapshots independently of live news."""
import base64
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time
from zoneinfo import ZoneInfo

from chan import (CONF, NBARS, ODD, _yahoo, best_anchors, candle, channel, cover_anchors, levels, state,
                  twse_daily_corrections, twse_fill_gaps)
from market_extra import _taiex, _yf, taiex_daily, taiex_intraday
from nh_quotes import REPO, gh


# 12/8 CTO "일본·대만 실시간 갱신 안 됨" — 12/11 다시 적용(12/8 전달분에서 토픽스만 반영되고 이 부분이 빠졌다).
# main() 이 이전 파일을 심볼별로 덮어쓰기만 하고 아무것도 지우지 않아서, 수집에서 빠진 종목이 옛 값을 영원히 달고 남았다
# (3037·2408·00663L·00675L.TW 가 전날 종가 -9%대를 '현재가'처럼 들고 있었다 — 대만 일일 상·하한 ±10% 로 잠기면 체결이 끊긴다).
# 규칙: 그 시장이 오늘 장을 연 뒤에도 갱신되지 않은 지난 거래일 값은 버린다.
# 주말·야간·휴장 중에는 직전 거래일 종가를 그대로 보여준다 — 장이 열린 평일에만 버린다(fail-closed).
MARKET_OPEN = {"대만": ("Asia/Taipei", 900), "일본": ("Asia/Tokyo", 900)}


def expired(row, now=None):
    """장이 열린 뒤에도 갱신되지 않은 지난 거래일 값이면 True. now 는 시험용(tz 가 붙은 시각)."""
    market = MARKET_OPEN.get(row.get("region"))
    at = row.get("at")
    if not market or not isinstance(at, (int, float)):
        return False
    zone = ZoneInfo(market[0])
    local = now.astimezone(zone) if now is not None else datetime.now(zone)
    traded = datetime.fromtimestamp(at / 1000, zone)
    if traded.date() >= local.date():
        return False
    return local.weekday() < 5 and local.hour * 100 + local.minute >= market[1]


def trend(row, bars, config, live, source):
    if len(bars) < 20:
        return
    full = bars
    # 12/7 CTO: 종목별 기준점(anchors_by_code)이 있으면 그것 — 가권은 코스피용 공통 기준점으로 그려 폭 53% '재설정 필요'였다
    anchors = (config.get("anchors_by_code") or {}).get(row["sym"]) or config["anchors"]
    # 12/29 CTO "난야·왈신 차트 안 보임": 45봉으로 먼저 자르면 오래된 기준점(난야 10/23·왈신 10/13)이 창 밖으로 밀려 trend 가 통째로
    # 빠졌다. chan.py(12/26)와 같은 규칙 — 기준점까지 봉을 늘리고, 그래도 안 되면 자체 일봉에서 다시 고른다.
    rules = {**(config.get("contact_rules") or {}), "exclude_days": ODD.get(row["sym"]) or []}
    bars = cover_anchors(full, anchors, datetime.now(ZoneInfo("Asia/Seoul")))
    result = channel(bars, anchors, rules, last_closed=not live)
    if result is None:
        anchors = best_anchors(bars, rules)
        result = channel(bars, anchors, rules, last_closed=not live) if anchors else None
    if result is None:
        return
    if len(bars) > NBARS:
        result.update(levels(bars[-NBARS:], bars[-1][4], exclude_days=rules["exclude_days"]))
    day, o, h, l, px = bars[-1]
    prev = bars[-2][4]
    row["trend"] = {
        **result, "code": row["sym"], "name": row["name"], "day": day, "live": live,
        "px": px, "chg": round((px / prev - 1) * 100, 2), "base": prev,
        "candle": candle(o, h, l, px, prev), "state": state(result, px, live),
        "rows": bars, "source": source, "source_at": row["at"],
    }
    odd = [bar[0] for bar in bars if bar[0] in rules["exclude_days"]]
    if odd:
        row["trend"]["odd_days"] = odd


def add_japan_trend(row, config=None):
    try:
        if config is None:
            config = json.loads(CONF.read_text(encoding="utf-8"))
        bars = _yahoo("^N225", "3mo", "1d")
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return
    tokyo = ZoneInfo("Asia/Tokyo")
    now = datetime.now(tokyo)
    traded = datetime.fromtimestamp(row["at"] / 1000, tokyo)
    if not bars or bars[-1][0] != traded.strftime("%m/%d"):
        return
    day, opening, high, low, _ = bars[-1]
    # The two Yahoo requests can return snapshots from different times.
    # Use the already collected quote for the latest candle and card.
    px = row["px"]
    bars[-1] = [day, opening, max(high, px), min(low, row.get("low", px)), px]
    live = traded.date() == now.date() and traded.hour * 100 + traded.minute < 1530
    trend(row, bars, config, live, "Yahoo 일봉")
    if "trend" in row:
        row["trend"]["chg"] = row["chg"]


def taiwan_row(config=None):
    if config is None:
        config = json.loads(CONF.read_text(encoding="utf-8"))
    now = datetime.now(ZoneInfo("Asia/Taipei"))
    daily = taiex_daily(now, months=4, minimum=NBARS)
    closed = _taiex(daily)
    live = taiex_intraday(now)
    quote = live if live and (not closed or live["at"] > closed["at"]) else closed
    if not quote:
        return None
    row = {**quote, "sym": "TAIEX", "name": "가권지수", "region": "대만"}
    bars = [[at.strftime("%m/%d"), *ohlc] for at, ohlc in daily]
    if quote is live:
        # Draw a live candle only if its official previous close matches the daily series.
        if bars and abs(bars[-1][4] - live["prev"]) < 0.01:
            bars.append([now.strftime("%m/%d"), live["open"], live["high"], live["low"], live["px"]])
            trend(row, bars, config, True, "TWSE 장중 지수")
    else:
        trend(row, bars, config, False, "대만증권거래소 공식 일봉")
    return row


def japan_row(config=None):
    japan = _yf("^N225")
    if not japan or not japan["px"] or not japan["prev"]:
        return None
    px, low = japan["px"], japan.get("low")
    row = {"sym": "^N225", "name": "니케이225", "region": "일본", "px": px,
           "at": japan["at"], "chg": round((px / japan["prev"] - 1) * 100, 2)}
    if low and 0 < low <= px:
        row.update(low=low, rebound=round((px / low - 1) * 100, 2))
    add_japan_trend(row, config)
    return row


TOPIX = "998405.T"


def topix_row(config=None):
    """Build TOPIX from completed Tokyo daily bars."""
    now = datetime.now(ZoneInfo("Asia/Tokyo"))
    daily = {}
    try:
        for page in (1, 2, 3):
            request = urllib.request.Request(
                f"https://finance.yahoo.co.jp/quote/{TOPIX}/history?page={page}",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(request, timeout=8) as response:
                html = response.read().decode("utf-8")
            for date, cells in re.findall(
                r'<th scope="row"[^>]*>(\d{4}/\d+/\d+)</th>(.*?)</tr>', html, re.S
            ):
                values = re.findall(r'>([\d,]+\.\d+)</span>', cells)
                if len(values) != 4:
                    continue
                day = datetime.strptime(date, "%Y/%m/%d").date()
                closing = datetime.combine(day, time(15, 30), now.tzinfo)
                opening, high, low, close = (float(v.replace(",", "")) for v in values)
                if closing <= now and 0 < low <= min(opening, close) <= max(opening, close) <= high:
                    daily[closing] = [closing.strftime("%m/%d"), opening, high, low, close]
    except (OSError, ValueError):
        pass
    if len(daily) < 20:
        return None
    days = sorted(daily)[-NBARS:]
    bars = [daily[day] for day in days]
    config = config if config is not None else json.loads(CONF.read_text(encoding="utf-8"))
    anchors = best_anchors(bars, config.get("contact_rules"))
    px, prev = bars[-1][4], bars[-2][4]
    row = {"sym": TOPIX, "name": "TOPIX", "region": "일본", "px": px,
           "at": int(days[-1].timestamp() * 1000), "chg": round((px / prev - 1) * 100, 2)}
    if anchors:
        trend(row, bars, {**config, "anchors_by_code": {TOPIX: anchors}}, False, "Yahoo Japan")
    return row



def japan_stocks():
    config = json.loads(CONF.read_text(encoding="utf-8"))
    now = datetime.now(ZoneInfo("Asia/Tokyo"))
    if now.weekday() >= 5 or not 900 <= now.hour * 100 + now.minute <= 1600:
        return []

    def stock(item):
        sym, name = item
        quote = _yf(sym)
        if not quote or not quote["px"] or not quote["prev"]:
            return None
        traded = datetime.fromtimestamp(quote["at"] / 1000, now.tzinfo)
        if traded.date() != now.date() or traded > now or traded.hour < 9:
            return None
        try:
            bars = _yahoo(sym, "3mo", "1d")
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None
        if not bars or bars[-1][0] != traded.strftime("%m/%d"):
            return None
        px, prev = quote["px"], quote["prev"]
        day, op, hi, lo, _ = bars[-1]
        bars[-1] = [day, op, max(hi, px), min(lo, px), px]
        row = {"sym": sym, "name": name, "region": "일본", "px": px,
               "chg": round((px / prev - 1) * 100, 2), "at": quote["at"]}
        trend(row, bars, config, traded.hour * 100 + traded.minute < 1530, "Yahoo Finance · 지연 가능")
        if "trend" in row:
            row["trend"].update(chg=row["chg"], base=prev, candle=candle(op, max(hi, px), min(lo, px), px, prev))
            return row
        return None

    items = [item for group in config["groups"] if group["cc"] == "jp" for item in group["items"]]
    with ThreadPoolExecutor(max_workers=5) as pool:
        return [row for row in pool.map(stock, items) if row]


def taiwan_stocks():
    config = json.loads(CONF.read_text(encoding="utf-8"))
    now = datetime.now(ZoneInfo("Asia/Taipei"))
    if now.weekday() >= 5 or not 900 <= now.hour * 100 + now.minute <= 1345:
        return []
    items = {sym.removesuffix(".TW"): (sym, name)
             for group in config["groups"] if group["cc"] == "tw"
             for sym, name in group["items"] if sym.endswith(".TW")}
    channels = "|".join(f"tse_{code}.tw" for code in items)
    url = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?" + urllib.parse.urlencode(
        {"ex_ch": channels, "json": 1, "delay": 0})
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=8) as response:
            quotes = json.load(response).get("msgArray", [])
    except (OSError, ValueError):
        return []

    def stock(quote):
        try:
            sym, name = items[quote["c"]]
            at = int(quote["tlong"])
            traded = datetime.fromtimestamp(at / 1000, now.tzinfo)
            age = (datetime.now(now.tzinfo) - traded).total_seconds()
            if (quote["d"] != now.strftime("%Y%m%d") or traded.date() != now.date() or
                    not 900 <= traded.hour * 100 + traded.minute <= 1330 or age < 0):
                return None
            op, hi, lo, px, prev = (float(quote[key]) for key in ("o", "h", "l", "z", "y"))
            if not (0 < lo <= min(op, px) <= max(op, px) <= hi < float("inf") and 0 < prev < float("inf")):
                return None
        except (KeyError, ValueError, TypeError, OverflowError):
            return None
        row = {"sym": sym, "name": name, "region": "대만", "px": px, "at": at,
               "chg": round((px / prev - 1) * 100, 2), "prev": prev,
               "day": traded.strftime("%m/%d"), "source": "TWSE 체결", "intraday": traded.hour * 100 + traded.minute < 1330,
               "ohlc": [op, hi, lo, px]}                      # 12/29: trend 가 없어도 화면이 오늘 봉을 그릴 수 있게
        try:
            bars = _yahoo(sym, "3mo", "1d")
            if bars and bars[-1][0] == row["day"]:
                bars.pop()
            if bars:
                # 야후 일봉에 직전 거래일이 빠지면(12/17·12/28) 전일 종가가 안 맞아 차트가 사라졌다 → 거래소 일별 시세로 먼저 채움
                bars.append([row["day"], op, hi, lo, px])
                bars = twse_fill_gaps(sym, twse_daily_corrections(sym, bars, now), now)
            if len(bars) > 1 and bars[-1][0] == row["day"] and abs(bars[-2][4] - prev) < 0.01:
                trend(row, bars, config, row["intraday"], row["source"])
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            pass
        return row

    with ThreadPoolExecutor(max_workers=8) as pool:
        return [row for row in pool.map(stock, quotes) if row]


def collect():
    config = json.loads(CONF.read_text(encoding="utf-8"))
    return [row for row in (taiwan_row(config), japan_row(config), topix_row(config), *japan_stocks(), *taiwan_stocks()) if row]


def main():
    rows = collect()
    if not rows:
        raise RuntimeError("Asian index sources unavailable")
    endpoint = f"repos/{REPO}/contents/asia-quotes.json"
    try:
        current = gh([endpoint + "?ref=quotes"])
    except RuntimeError:
        current = {}
    previous = json.loads(base64.b64decode(current["content"])) if current else []
    merged = {row["sym"]: row for row in previous if not expired(row)}
    for row in rows:
        old = merged.get(row["sym"], {})
        if row["at"] >= old.get("at", 0):
            merged[row["sym"]] = {**old, **row} if row["at"] == old.get("at") else row
    updated = list(merged.values())
    if updated == previous:
        return
    payload = {"branch": "quotes", "message": "Update Asian index quotes",
               "content": base64.b64encode(json.dumps(updated, ensure_ascii=False).encode()).decode()}
    if current:
        payload["sha"] = current["sha"]
    gh(["--method", "PUT", endpoint], payload)


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            from kr_credit import publish as publish_kr_credit
            publish_kr_credit()
        except Exception as err:
            print(f"Korean credit statistics: {err}")
