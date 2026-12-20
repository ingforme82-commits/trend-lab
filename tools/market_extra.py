"""해외 지수 · 이번 주 화제 종목 · 오늘 뉴스에 많이 나온 종목 (news.json에 함께 싣는다)

- 해외 지수: 야후 5분봉(5분 캐시). 대만 가권지수는 TWSE 장중 지수와 확정 일봉을 쓴다.
- 화제 종목: data/site.json 의 spotlight(spot.py로 켜고 끔). 하이퍼리퀴드에 없는 종목은 야후로 값을 받는다.
- 많이 나온 종목: 최근 24시간 뉴스 헤드라인에서 종목 이름·티커 언급 수를 센다(사실 집계, 추천 아님).
"""

from __future__ import annotations

import csv
import json
import math
import time
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tools" / "world_cache.json"

WORLD = [  # (심볼, 이름, 지역, 출처)
    ("TAIEX", "대만 가권지수(TAIEX)", "대만", "twse"), ("^N225", "니케이225", "일본", "yf"),
    ("000001.SS", "상하이종합", "중국", "yf"), ("000300.SS", "CSI300", "중국", "yf"), ("^HSI", "항셍", "홍콩", "yf"),
    ("GC=F", "금 선물 (COMEX GC)", "원자재", "yf"),
    ("^GDAXI", "DAX", "독일", "yf"), ("^FCHI", "CAC40", "프랑스", "yf"), ("^STOXX50E", "유로스톡스50", "유럽", "yf"),
]

EUROPE = {"^GDAXI", "^FCHI", "^STOXX50E"}

# 종목 이름 사전(언급 수 집계용): 표시 이름 → 찾을 말
NAMES = {
    "테슬라": r"테슬라|Tesla|\$TSLA", "엔비디아": r"엔비디아|Nvidia|NVIDIA|\$NVDA", "애플": r"애플|Apple\b|\$AAPL",
    "마이크로소프트": r"마이크로소프트|Microsoft|\$MSFT", "알파벳(구글)": r"알파벳|구글|Alphabet|Google|\$GOOGL?",
    "아마존": r"아마존|Amazon|\$AMZN", "메타": r"메타|Meta\b|\$META", "브로드컴": r"브로드컴|Broadcom|\$AVGO",
    "AMD": r"\bAMD\b", "마이크론": r"마이크론|Micron|\$MU\b", "TSMC": r"TSMC|\$TSM\b", "인텔": r"인텔|Intel\b|\$INTC",
    "팔란티어": r"팔란티어|Palantir|\$PLTR", "코어위브": r"코어위브|CoreWeave|\$CRWV", "오라클": r"오라클|Oracle|\$ORCL",
    "스페이스X": r"스페이스X|SpaceX|\$SPCX", "앤트로픽": r"앤트로픽|앤스로픽|Anthropic|\$ANT\b", "오픈AI": r"오픈AI|OpenAI",
    "삼성전자": r"삼성전자", "SK하이닉스": r"하이닉스|SK hynix|Hynix", "현대차": r"현대차|현대자동차|Hyundai Motor",
    "LG에너지솔루션": r"LG에너지솔루션|LG엔솔", "한화에어로스페이스": r"한화에어로", "두산에너빌리티": r"두산에너빌리티",
    "삼성전기": r"삼성전기", "셀트리온": r"셀트리온", "카카오": r"카카오", "네이버": r"네이버|NAVER",
    "코인베이스": r"코인베이스|Coinbase", "비트코인": r"비트코인|Bitcoin",
    "루멘텀": r"루멘텀|Lumentum|\$LITE", "코히런트": r"코히런트|Coherent|\$COHR", "광통신": r"광통신|광트랜시버|광모듈|CPO", "네비우스": r"네비우스|Nebius|\$NBIS",
}


def _yf(sym: str) -> dict | None:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=1d&interval=5m"
    try:
        j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=12).read())
        r = j["chart"]["result"][0]
        m = r["meta"]
        pts = [[t * 1000, round(c, 2)] for t, c in zip(r.get("timestamp") or [], r["indicators"]["quote"][0]["close"]) if c]
        px, pct = m.get("regularMarketPrice"), m.get("regularMarketChangePercent")
        # Yahoo의 중국 장중 차트 기준가는 전 거래일보다 오래된 값일 수 있다.
        prev = m.get("previousClose") or m.get("chartPreviousClose")
        if isinstance(pct, (int, float)) and math.isfinite(pct) and pct > -100 and px:
            prev = px / (1 + pct / 100)
        elif sym.endswith(".SS"):
            prev = None
        return {"px": px, "prev": prev, "at": m["regularMarketTime"] * 1000,
                "low": m.get("regularMarketDayLow"), "spark": pts}
    except Exception:  # noqa: BLE001
        return None


def _europe_daily(sym: str) -> dict | None:
    """Recover the last cash quote and previous session base from a multi-day chart."""
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=5d&interval=1d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        chart = json.loads(urllib.request.urlopen(req, timeout=6).read())["chart"]["result"][0]
        meta = chart["meta"]
        zone = ZoneInfo(meta["exchangeTimezoneName"])
        at, px = meta["regularMarketTime"], meta["regularMarketPrice"]
        day = datetime.fromtimestamp(at, zone).date()
        prev = next((c for t, c in reversed(list(zip(chart["timestamp"],
                     chart["indicators"]["quote"][0]["close"])))
                     if isinstance(c, (float, int)) and 0 < c < float("inf")
                     and datetime.fromtimestamp(t, zone).date() < day), None)
        if prev and 0 < px < float("inf"):
            return {"px": px, "prev": prev, "at": at * 1000, "spark": []}
    except (OSError, KeyError, ValueError, TypeError, IndexError, OverflowError, ZoneInfoNotFoundError):
        return None


def _hl_ctx() -> dict:
    try:
        req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=b'{"type":"metaAndAssetCtxs","dex":"xyz"}',
                                     headers={"Content-Type": "application/json"})
        meta, ctx = json.loads(urllib.request.urlopen(req, timeout=12).read())
        return {a["name"]: c for a, c in zip(meta["universe"], ctx)}
    except Exception:  # noqa: BLE001
        return {}


def taiex_expected_day(now: datetime):
    """가장 최근에 마감했어야 할 대만 거래일(평일 13:30 이후면 오늘, 아니면 직전 평일). 대만 휴장일은 모른다."""
    d = now.astimezone(ZoneInfo("Asia/Taipei"))
    day = d.date() if d.weekday() < 5 and d.hour * 100 + d.minute >= 1330 else d.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def taiex_daily(now: datetime, months: int = 2, minimum: int = 2) -> list:
    """TWSE 공식 일봉. 12/7 CTO: 이번 달 조회가 실패하면 예전엔 조용히 지난달로 넘어가 마지막 봉이 지난달 말(11/30 +4.61%)이
    되어 12/3 저녁 브리핑에 '오늘 등락'처럼 나갔다 → 이번 달은 한 번 더 받아 보고, 그래도 실패면 빈 목록(지난달만으로 채우지 않음)."""
    month = now.replace(day=1)
    daily = {}
    for i in range(months):
        url = f"https://www.twse.com.tw/en/indicesReport/MI_5MINS_HIST?date={month:%Y%m%d}&response=json"
        month = (month - timedelta(days=1)).replace(day=1)
        data = None
        for attempt in range(2 if i == 0 else 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                data = json.loads(urllib.request.urlopen(req, timeout=8).read())
                break
            except (OSError, ValueError, TypeError):
                if attempt == 0 and i == 0:
                    time.sleep(1)
        if data is None:
            if i == 0:
                return []
            continue
        try:
            for day, opening, high, low, close in data.get("data", []):
                at = datetime.strptime(day, "%Y/%m/%d").replace(hour=13, minute=30, tzinfo=now.tzinfo)
                o, h, l, c = (float(v.replace(",", "")) for v in (opening, high, low, close))
                if at <= now and 0 < l <= min(o, c) <= max(o, c) <= h:
                    daily[at] = [o, h, l, c]
        except (ValueError, TypeError, AttributeError):
            if i == 0:
                return []
            continue
        if len(daily) >= minimum:
            break
    return sorted(daily.items())


def _taiex(daily: list | None = None) -> dict | None:
    if daily is None:
        daily = taiex_daily(datetime.now(ZoneInfo("Asia/Taipei")))
    if len(daily) < 2:
        return None
    at, (_, high, low, px) = daily[-1]
    prev = daily[-2][1][3]
    row = {"px": px, "chg": round((px / prev - 1) * 100, 2),
           "at": int(at.timestamp() * 1000), "day": at.date().isoformat(), "high": high,
           "low": low, "rebound": round((px / low - 1) * 100, 2)}
    if at.date() < taiex_expected_day(datetime.now(ZoneInfo("Asia/Taipei"))):
        row["stale"] = True                               # 최근 거래일 봉이 없음(휴장 또는 조회 누락) — 오늘 등락으로 쓰지 않는다
    return row


def taiex_intraday(now: datetime) -> dict | None:
    """TWSE 현물 지수. 거래소 날짜·시각과 전일 종가를 함께 검증한다."""
    if now.weekday() >= 5 or not 900 <= now.hour * 100 + now.minute < 1330:
        return None
    url = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_t00.tw&json=1&delay=0"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        payload = json.loads(urllib.request.urlopen(req, timeout=8).read())
        item = payload["msgArray"][0]
        at = int(item["tlong"])
        stamp = datetime.fromtimestamp(at / 1000, now.tzinfo)
        if item["c"] != "t00" or item["d"] != now.strftime("%Y%m%d") or stamp.date() != now.date():
            return None
        if not 0 <= (now - stamp).total_seconds() <= 900:
            return None
        o, h, l, px, prev = (float(item[key]) for key in ("o", "h", "l", "z", "y"))
        if not (0 < l <= min(o, px) <= max(o, px) <= h and 0 < prev < float("inf") and h < float("inf")):
            return None
        return {"at": at, "day": stamp.date().isoformat(), "px": px, "prev": prev,
                "open": o, "high": h, "low": l, "intraday": True,
                "chg": round((px / prev - 1) * 100, 2), "rebound": round((px / l - 1) * 100, 2)}
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError):
        return None


def world_and_spot() -> tuple[list[dict], list[dict]]:
    """5분마다만 새로 받고 그 사이에는 저장본을 쓴다."""
    try:
        cache = json.loads(CACHE.read_text(encoding="utf-8"))
        if datetime.now(timezone.utc).timestamp() - cache["at"] < 290:
            from asia_quotes import japan_row, japan_stocks, taiwan_stocks
            japan = japan_row()
            world = cache["world"]
            if japan:
                prior = next((row for row in world if row["sym"] == "^N225"), None)
                if not prior or japan["at"] >= prior["at"]:
                    world = [row for row in world if row["sym"] != "^N225"] + [japan]
            return world + japan_stocks() + taiwan_stocks(), cache["spot"]
    except Exception:  # noqa: BLE001
        cache = None
    hl = _hl_ctx()
    world = []
    for sym, name, region, src in WORLD:
        if src == "twse":
            from asia_quotes import taiwan_row
            quote = taiwan_row()
            if quote is None and cache:
                quote = next((row for row in cache.get("world", [])
                              if row.get("sym") == sym and not row.get("intraday")), None)
                # 12/7 CTO: 저장본 날짜를 확인하지 않아 며칠 전 등락이 계속 남았다 → 최근 거래일보다 오래됐으면 stale 표시
                if quote and quote.get("day", "") < taiex_expected_day(datetime.now(ZoneInfo("Asia/Taipei"))).isoformat():
                    quote = {**quote, "stale": True}
            if quote:
                world.append(quote)
            continue
        if src == "hl":
            c = hl.get(sym)
            if c:
                px, prev = float(c["markPx"]), float(c["prevDayPx"])
                world.append({"sym": sym, "name": name, "region": region, "px": px, "chg": round((px / prev - 1) * 100, 2),
                              "at": int(datetime.now(timezone.utc).timestamp() * 1000), "live": True})
            continue
        d = _yf(sym)
        if sym in EUROPE:
            if not d or not d["px"] or not d["prev"]:
                d = _europe_daily(sym)
            prior = next((row for row in (cache or {}).get("world", []) if row.get("sym") == sym), None)
            if prior and (not d or d["at"] < prior["at"]):
                world.append({**prior, "stale": True})
                continue
        if d and d["px"] and d["prev"]:
            row = {"sym": sym, "name": name, "region": region, "px": d["px"], "chg": round((d["px"] / d["prev"] - 1) * 100, 2),
                   "at": d["at"], "spark": d["spark"][::2]}
            if sym == "^N225":
                if d.get("low") and 0 < d["low"] <= d["px"]:
                    row.update(low=d["low"], rebound=round((d["px"] / d["low"] - 1) * 100, 2))
                from asia_quotes import add_japan_trend
                add_japan_trend(row)
            world.append(row)
    from asia_quotes import TOPIX, topix_row
    topix = topix_row()
    if topix is None and cache:
        topix = next((row for row in cache["world"] if row.get("sym") == TOPIX), None)
    if topix:
        world.append(topix)
    # 화제 종목
    spot = []
    try:
        cfg = json.loads((ROOT / "data" / "site.json").read_text(encoding="utf-8")).get("spotlight", [])
    except Exception:  # noqa: BLE001
        cfg = []
    for s in cfg:
        if not s.get("on"):
            continue
        row = {k: s.get(k) for k in ("id", "name", "market", "reason", "since", "kw", "hl", "yf", "kind")}
        if s.get("members"):                              # 종목군: 구성 종목별 오늘 등락·3개월 고점 대비
            from concurrent.futures import ThreadPoolExecutor
            from sector_watch import _quote
            syms = list(s["members"])
            with ThreadPoolExecutor(max_workers=8) as ex:
                qs = dict(zip(syms, ex.map(_quote, syms)))
            try:
                from krx import merge
                merge(qs)
            except Exception:  # noqa: BLE001
                pass
            mem = []
            for sym, nm in s["members"].items():
                qd = qs.get(sym)
                if qd and qd.get("px") and qd.get("prev"):
                    mem.append({"sym": sym, "name": nm, "cur": qd.get("cur", "USD"), "px": round(qd["px"], 2), "chg": round((qd["px"] / qd["prev"] - 1) * 100, 2),
                                "to3m": round((qd["px"] / qd["hi3m"] - 1) * 100, 1) if qd.get("hi3m") else None, "stale": bool(qd.get("stale"))})
            row["members"] = mem
            if mem:
                row["chg"] = round(sum(m["chg"] for m in mem) / len(mem), 2)       # 종목군 평균
                row["avg"] = True
        if s.get("members"):
            pass
        elif s.get("hl") and hl.get(s["hl"]):
            c = hl[s["hl"]]
            px, prev = float(c["markPx"]), float(c["prevDayPx"])
            row.update(px=px, chg=round((px / prev - 1) * 100, 2), live=True)
        elif s.get("yf"):
            d = _yf(s["yf"])
            if d and d["px"] and d["prev"]:
                row.update(px=d["px"], chg=round((d["px"] / d["prev"] - 1) * 100, 2), at=d["at"])
        spot.append(row)
    if world or not cache:
        CACHE.write_text(json.dumps({"at": datetime.now(timezone.utc).timestamp(), "world": world, "spot": spot}, ensure_ascii=False), encoding="utf-8")
    else:
        world, spot = cache["world"], cache["spot"]
    from asia_quotes import japan_stocks, taiwan_stocks
    return world + japan_stocks() + taiwan_stocks(), spot


def trending(items: list[dict], hours: int = 24) -> list[dict]:
    """최근 뉴스 헤드라인에서 종목 언급 수(같은 소식 중복은 이미 걸러진 목록 기준)."""
    now = datetime.now(timezone.utc).timestamp() * 1000
    recent = [it for it in items if now - it["ts"] < hours * 3600_000]
    out = []
    for name, pat in NAMES.items():
        rx = re.compile(pat)
        hits = [it for it in recent if rx.search(it["text"] + " " + it.get("orig", "") + " " + it.get("sub", ""))]
        if len(hits) >= 2:
            out.append({"name": name, "n": len(hits), "kw": pat, "last": max(h["ts"] for h in hits)})
    out.sort(key=lambda x: (-x["n"], -x["last"]))
    return out[:10]


def dow() -> dict:
    """다우존스: 지수(^DJI, 미국 정규장)와 미니 다우 선물(YM=F, 거의 24시간). 1분마다."""
    out = {}
    for key, sym in (("idx", "^DJI"), ("fut", "YM=F")):
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=1d&interval=1m"
        try:
            m = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]["meta"]
            px, prev = m.get("regularMarketPrice"), m.get("previousClose") or m.get("chartPreviousClose")
            if px and prev:
                out[key] = {"px": px, "chg": round((px / prev - 1) * 100, 2), "at": m.get("regularMarketTime", 0) * 1000}
        except Exception:  # noqa: BLE001
            pass
    return out


_UST: dict = {}
UST_MAX_AGE_MS = 30 * 60_000
# SIFMA 2026 미국 채권시장 휴장 권고일. 주식시장 휴장일과 구분한다.
UST_HOLIDAYS_2026 = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-10-12",
    "2026-11-11", "2026-11-26", "2026-12-25",
}


def ust_market_note(now_ms: int) -> str:
    """미국 현지 날짜 기준 휴장 안내. 시세의 원천 시각은 바꾸지 않는다."""
    local = datetime.fromtimestamp(now_ms / 1000, ZoneInfo("America/New_York"))
    if local.strftime("%Y-%m-%d") in UST_HOLIDAYS_2026:
        return "미국 채권시장 휴장일 · 마지막 시세"
    if local.weekday() >= 5:
        return "미국 채권시장 주말 · 마지막 시세"
    return ""



def ust() -> dict:
    """미 국채 금리 2년·10년·30년(CNBC 실시간, 아시아 시간에도 갱신). 실패하면 10·30년은 야후(^TNX·^TYX). 변화는 bp."""
    if _UST.get("t") and datetime.now(timezone.utc).timestamp() - _UST["t"] < 50:
        return _UST["v"]
    out = {}
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    u = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=US2Y%7CUS10Y%7CUS30Y"
         "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
    try:
        qs = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())
        for q in qs["FormattedQuoteResult"]["FormattedQuote"]:
            px, prev = float(str(q["last"]).rstrip("%")), float(str(q["previous_day_closing"]).rstrip("%"))
            at = int(datetime.fromisoformat(q["last_time"]).timestamp() * 1000)
            out[q["symbol"].replace("US", "")] = {"px": round(px, 3), "bp": round((px - prev) * 100, 1), "prev": round(prev, 3), "at": at, "src": "CNBC"}
    except Exception:  # noqa: BLE001
        pass
    for k, sym in (("10Y", "%5ETNX"), ("30Y", "%5ETYX")):
        current = out.get(k) or {}
        at = current.get("at") or 0
        if not current or not at or now_ms - at > UST_MAX_AGE_MS or at > now_ms + 60_000:
            y = _yield_yf(sym)
            y_at = (y or {}).get("at") or 0
            if y and y_at > 0 and y_at <= now_ms + 60_000 and (not current or y_at > at or at > now_ms + 60_000):
                out[k] = y
    note = ust_market_note(now_ms)
    for row in out.values():
        at = row.get("at") or 0
        row["stale"] = not at or now_ms - at > UST_MAX_AGE_MS or at > now_ms + 60_000
        if note:
            row["market_note"] = note
    _UST.update(t=datetime.now(timezone.utc).timestamp(), v=out)
    return out


def _spread_rows(data: str, start: str, end: str) -> list[list]:
    points = {}
    for row in csv.DictReader(data.splitlines()):
        day = row.get("observation_date") or row.get("DATE") or ""
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day) or not start <= day <= end:
            continue
        try:
            value = float(row.get("T10Y2Y") or "")
        except ValueError:
            continue
        if math.isfinite(value):
            points[day] = round(value * 100, 1)
    return [[day, points[day]] for day in sorted(points)]


def treasury_spread() -> list[list]:
    """FRED 10년−2년 금리차의 최근 약 10년 일별 관측값 (bp)."""
    import keystore

    cache = keystore.state_dir() / "treasury_spread_10y.json"
    now = datetime.now(ZoneInfo("America/New_York"))
    start, end = (now.date() - timedelta(days=3653)).isoformat(), now.date().isoformat()
    try:
        saved = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    rows = [row for row in saved.get("rows", []) if start <= row[0] <= end]
    if now.timestamp() - saved.get("checked", 0) < 3600:
        return rows
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y&cosd={start}&coed={end}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=7) as response:
            latest = _spread_rows(response.read().decode("utf-8-sig"), start, end)
        if len(latest) >= 2000:
            rows = latest
    except (OSError, ValueError):
        pass
    # 12/5 운영자 '금리 변화 매일 업데이트(12/2 멈춤)': Oracle 에서 FRED 접속이 안 돼 rows 가 비었다(official.py 와 같은 사정).
    # 재무부 공식 일별 수익률 곡선(FRED T10Y2Y 의 원자료, 같은 값)으로 FRED 에 없는 날을 채운다. 화면은 data/ 장기 파일과 합친다.
    try:
        have = {row[0] for row in rows}
        rows = sorted(rows + [r for r in treasury_spread_official(now.year) if r[0] not in have and start <= r[0] <= end])
    except Exception as e:  # noqa: BLE001
        print(f"금리차 재무부 대체 실패: {type(e).__name__}")
    try:
        keystore.write_private(cache, json.dumps({"checked": now.timestamp(), "rows": rows}))
    except OSError:
        pass
    return rows


def _treasury_rows(text: str) -> list[list]:
    """재무부 daily-treasury-rates.csv → [[YYYY-MM-DD, 10년−2년 bp]] (FRED T10Y2Y 와 같은 소수 1자리 bp)."""
    out = []
    for row in csv.DictReader(text.splitlines()):
        try:
            day = datetime.strptime(row["Date"], "%m/%d/%Y").strftime("%Y-%m-%d")
            v = round((float(row["10 Yr"]) - float(row["2 Yr"])) * 100, 1)
        except (KeyError, ValueError):
            continue
        if math.isfinite(v):
            out.append([day, v])
    return sorted(out)


def treasury_spread_official(year: int) -> list[list]:
    rows = []
    for yr in ((year - 1, year) if datetime.now().month == 1 else (year,)):
        u = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yr}/all"
             f"?type=daily_treasury_yield_curve&field_tdr_date_value={yr}&page&_format=csv")
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            rows += _treasury_rows(r.read().decode("utf-8-sig", "replace"))
    return rows


def equity_recent() -> list[list]:
    """data/treasury-equity-history.json(2016-12-05 종가=100, 12/2까지 고정) 뒤의 나스닥 종합·S&P500 일별 종가를 같은 기준으로 이어 붙인다.
    야후 일봉 — 고정 파일 마지막 날 종가로 비율을 맞춘다. 정규장 마감 전 오늘 봉은 뺀다."""
    hist = json.loads((ROOT / "data" / "treasury-equity-history.json").read_text(encoding="utf-8"))
    last_day, last_n, last_s = hist[-1]
    today = datetime.now(ZoneInfo("America/New_York"))
    closes = {}
    for sym in ("^IXIC", "^GSPC"):
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?interval=1d&range=3mo"
        r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]
        days = [datetime.fromtimestamp(t, ZoneInfo("America/New_York")).strftime("%Y-%m-%d") for t in r.get("timestamp") or []]
        closes[sym] = {d: c for d, c in zip(days, r["indicators"]["quote"][0].get("close") or []) if c}
    n, s = closes["^IXIC"], closes["^GSPC"]
    if last_day not in n or last_day not in s:
        return []
    day = today.strftime("%Y-%m-%d")
    closed = today.hour * 60 + today.minute >= 16 * 60 + 15            # 정규장 마감 뒤에만 오늘 종가를 넣는다
    return [[d, round(last_n * n[d] / n[last_day], 2), round(last_s * s[d] / s[last_day], 2)]
            for d in sorted(set(n) & set(s)) if last_day < d and (d < day or (closed and d == day))]


def kospi_recent() -> list[list]:
    """12/11 운영자 "금리차에 코스피도": data/treasury-kospi-history.json(2016-12-05 종가=100, 12/10까지 고정) 뒤의
    코스피 일별 종가를 같은 기준으로 이어 붙인다. 야후 ^KS11 일봉 — 정규장 마감(15:30) 전 오늘 봉은 뺀다."""
    hist = json.loads((ROOT / "data" / "treasury-kospi-history.json").read_text(encoding="utf-8"))
    last_day, last_v = hist[-1]
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%5EKS11?interval=1d&range=3mo"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]
    tz = ZoneInfo("Asia/Seoul")
    days = [datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d") for t in r.get("timestamp") or []]
    k = {d: c for d, c in zip(days, r["indicators"]["quote"][0].get("close") or []) if c}
    if last_day not in k:
        return []
    now = datetime.now(tz)
    day = now.strftime("%Y-%m-%d")
    closed = now.hour * 60 + now.minute >= 15 * 60 + 40
    return [[d, round(last_v * k[d] / k[last_day], 4)] for d in sorted(k) if last_day < d and (d < day or (closed and d == day))]


def us10y() -> dict:
    """미 10년물 국채 금리(%). ust()의 10년물(CNBC) — 없으면 야후 ^TNX."""
    return ust().get("10Y") or _yield_yf("%5ETNX") or {}


def _yield_yf(sym: str) -> dict:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1d&interval=1m"
    try:
        m = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]["meta"]
        px, prev = m.get("regularMarketPrice"), m.get("previousClose") or m.get("chartPreviousClose")
        if px and prev:
            return {"px": round(px, 3), "bp": round((px - prev) * 100, 1), "prev": round(prev, 3), "at": m.get("regularMarketTime", 0) * 1000, "src": "야후"}
    except Exception:  # noqa: BLE001
        pass
    return {}


def kr_now() -> dict:
    """한국 증시: 코스피·코스닥·코스피200·삼성전자·SK하이닉스. 등락은 전일 종가 대비.
    키움(조회 전용) 먼저, 빠진 항목만 네이버(11/15 — 키움 IP 등록 안 된 PC는 전부 네이버)."""
    out = {}
    try:                                                  # 증권사 교차 확인(키움·한투·NH·네이버 다수 일치 값, 11/15) — 정규장 기준
        from xbroker import check
        import kiwoom
        x = check().get("KRX") or {}
        live = kiwoom.in_session()
        # 12/20: 키움 분봉이 실패해도(오라클 주말 등) 교차 확인 결과 전체를 버리고 네이버 단독으로 떨어지지 않게 —
        #   시각만 비우고(=확인된 체결 시각 없음) 교차 확인 값은 그대로 쓴다.
        try:
            last = kiwoom.index_minutes("001", hours=24 * 5)
        except Exception:  # noqa: BLE001
            last = []
        at = int(time.time() * 1000) if live else (last[-1][0] + 60_000 if last else None)
        for k, v in x.items():
            if v.get("px") and v.get("chg") is not None:
                out[k] = {"px": v["px"], "prev": round(v["px"] / (1 + v["chg"] / 100), 2), "chg": v["chg"], "at": at, "open": live,
                          "src": "·".join(v["agree"]), "xc": f"{len(v['agree'])}/{len(v['srcs'])}", **({"off": v["off"]} if v["off"] else {})}
    except Exception:  # noqa: BLE001
        out = {}
    if len(out) >= 5:
        return out
    try:
        from kiwoom import kr_quotes
        for k, v in kr_quotes().items():
            out.setdefault(k, v)
    except Exception:  # noqa: BLE001
        pass
    if len(out) >= 5:
        return out
    try:
        from krx import quotes
        q = quotes(["^KS11", "^KQ11", "^KS200", "005930.KS", "000660.KS"])
    except Exception:  # noqa: BLE001
        return out
    names = {"^KS11": "KOSPI", "^KQ11": "KOSDAQ", "^KS200": "KR200", "005930.KS": "SMSN", "000660.KS": "SKHX"}
    for k, v in q.items():
        out.setdefault(names[k], {"px": v["px"], "prev": v["prev"], "chg": v["chg"], "at": v["at"], "open": v["status"] == "OPEN", "src": "네이버"})
    return out


REG = {"SP500": "^GSPC", "XYZ100": "^NDX", "EWY": "EWY", "KORU": "KORU", "SOXL": "SOXL"}
REG_CACHE = ROOT / "tools" / "reg_cache.json"


def reg_quotes() -> dict:
    """하이퍼리퀴드 24시간 종목의 '정규장 기준' 비교값(야후). 키: 하이퍼리퀴드 코드.
    px·prev(전일 정규장 종가)·chg·at(마지막 정규장 체결)·open(지금 정규장 중인지). 5분마다만 새로 받는다."""
    try:
        c = json.loads(REG_CACHE.read_text(encoding="utf-8"))
        if datetime.now(timezone.utc).timestamp() - c["at"] < 290:
            return c["data"]
    except Exception:  # noqa: BLE001
        pass
    out = {}
    now = datetime.now(timezone.utc).timestamp()
    for k, sym in REG.items():
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=1d&interval=1m"
        try:
            m = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]["meta"]
            px, prev = m.get("regularMarketPrice"), m.get("chartPreviousClose") or m.get("previousClose")
            r = m.get("currentTradingPeriod", {}).get("regular", {})
            if px and prev:
                out[k] = {"px": px, "prev": prev, "chg": round((px / prev - 1) * 100, 2), "at": int(m.get("regularMarketTime", 0)) * 1000,
                          "open": bool(r) and r.get("start", 0) <= now < r.get("end", 0)}
        except Exception:  # noqa: BLE001
            continue
    REG_CACHE.write_text(json.dumps({"at": now, "data": out}), encoding="utf-8")
    return out
