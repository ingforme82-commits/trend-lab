"""아시아 지수 실시간(12/15 운영자 "대만·일본·중국 한국장 보면서 바로 볼 수 있게").

rt_serve GET /asia 가 15초마다 이 snapshot() 을 부른다(사이트는 장중 15초마다 조회).
- 대만 가권: 대만증권거래소 장중 지수(5초 갱신) — market_extra.taiex_intraday 그대로(날짜·전일 종가 검증 포함)
- 중국 상하이종합·CSI300, 홍콩 항셍: 텐센트 시세(장중 실시간), 실패하면 야후 1분봉
- 일본 니케이225: 야후 1분봉
값마다 원천 체결 시각(at)과 지연(lag_s)을 붙인다 — 지연된 원천이면 화면이 'N분 지연'으로 밝힌다(오래된 값에 현재 시각을 붙이지 않는다).
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

KST = ZoneInfo("Asia/Seoul")
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}
# 한국 시간 기준 정규장(점심 휴장 포함). 일본 = 한국과 같은 시간대, 대만·중국·홍콩 = 한국 −1시간
SESSIONS = {
    "일본": [(900, 1130), (1230, 1530)],
    "대만": [(1000, 1430)],
    "중국": [(1030, 1230), (1400, 1600)],
    "홍콩": [(1030, 1300), (1400, 1700)],
}
TENCENT = (("sh000001", "000001.SS", "상하이종합", "중국", "Asia/Shanghai"),
           ("sh000300", "000300.SS", "CSI300", "중국", "Asia/Shanghai"),
           ("hkHSI", "^HSI", "항셍", "홍콩", "Asia/Hong_Kong"))
_CACHE: dict = {"t": 0.0, "out": None}


def session(region: str, now: datetime) -> str:
    """'장중' · '점심 휴장' · '장 전' · '장 마감' · '휴장'(주말)."""
    k = now.astimezone(KST)
    if k.weekday() >= 5:
        return "휴장"
    hm = k.hour * 100 + k.minute
    spans = SESSIONS[region]
    if any(a <= hm < b for a, b in spans):
        return "장중"
    if hm < spans[0][0]:
        return "장 전"
    if hm >= spans[-1][1]:
        return "장 마감"
    return "점심 휴장"


def _row(sym: str, name: str, region: str, px: float, prev: float, at_ms: int, now: datetime, **extra) -> dict | None:
    if not (px > 0 and prev > 0) or abs(px / prev - 1) > 0.2:      # 하루 ±20% 넘으면 잘못 읽은 값
        return None
    return {"sym": sym, "name": name, "region": region, "px": round(px, 2), "prev": round(prev, 2),
            "chg": round((px / prev - 1) * 100, 2), "at": int(at_ms),
            "lag_s": max(0, int(now.timestamp() - at_ms / 1000)), "session": session(region, now), "rt": True, **extra}


def parse_tencent(text: str, now: datetime) -> list[dict]:
    """v_sh000001="1~上证指数~000001~현재가~전일종가~시가~…[30]시각[33]고가[34]저가…" 형식."""
    out = []
    want = {code: (sym, name, region, zone) for code, sym, name, region, zone in TENCENT}
    for code, body in re.findall(r'v_(\w+)="([^"]*)"', text):
        if code not in want:
            continue
        sym, name, region, zone = want[code]
        f = body.split("~")
        try:
            px, prev, o = float(f[3]), float(f[4]), float(f[5])
            digits = re.sub(r"\D", "", f[30])[:14]
            stamp = datetime.strptime(digits, "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo(zone))
            hi, lo = float(f[33]), float(f[34])
        except (IndexError, ValueError):
            continue
        r = _row(sym, name, region, px, prev, int(stamp.timestamp() * 1000), now,
                 day=stamp.date().isoformat(), open=o, high=hi, low=lo)
        if r:
            out.append(r)
    return out


def _get(url: str, headers: dict | None = None, timeout: int = 6) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=timeout).read()


def tencent(now: datetime) -> list[dict]:
    try:
        raw = _get("https://qt.gtimg.cn/q=" + ",".join(c for c, *_ in TENCENT))
        return parse_tencent(raw.decode("gbk", "ignore"), now)
    except Exception:  # noqa: BLE001
        return []


def yahoo(sym: str, name: str, region: str, now: datetime) -> dict | None:
    try:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=1d&interval=1m"
        m = json.loads(_get(u, {"User-Agent": "Mozilla/5.0"}))["chart"]["result"][0]["meta"]
        px, prev = m.get("regularMarketPrice"), m.get("previousClose") or m.get("chartPreviousClose")
        pct = m.get("regularMarketChangePercent")
        if isinstance(pct, (int, float)) and px:
            prev = px / (1 + pct / 100)
        return _row(sym, name, region, float(px), float(prev), int(m["regularMarketTime"]) * 1000, now,
                    high=m.get("regularMarketDayHigh"), low=m.get("regularMarketDayLow"))
    except Exception:  # noqa: BLE001
        return None


def taiwan(now: datetime) -> dict | None:
    try:
        from market_extra import taiex_intraday
        q = taiex_intraday(now.astimezone(ZoneInfo("Asia/Taipei")))
    except Exception:  # noqa: BLE001
        q = None
    if not q:
        return None
    return _row("TAIEX", "가권지수", "대만", q["px"], q["prev"], q["at"], now,
                day=q["day"], open=q["open"], high=q["high"], low=q["low"], intraday=True)


def collect(now: datetime | None = None) -> dict:
    now = now or datetime.now(KST)
    rows = [r for r in (taiwan(now), yahoo("^N225", "니케이225", "일본", now)) if r]
    cn = tencent(now)
    have = {r["sym"] for r in cn}
    for _code, sym, name, region, _zone in TENCENT:
        if sym not in have:
            r = yahoo(sym, name, region, now)
            if r:
                cn.append(r)
    return {"at": int(now.timestamp() * 1000), "rows": rows + cn,
            "sessions": {k: session(k, now) for k in SESSIONS}}


def snapshot(ttl: float = 15.0) -> dict:
    if _CACHE["out"] is None or time.time() - _CACHE["t"] >= ttl:
        _CACHE["out"] = collect()
        _CACHE["t"] = time.time()
    return _CACHE["out"]


if __name__ == "__main__":
    for r in collect()["rows"]:
        print(r["region"], r["name"], r["px"], f"{r['chg']:+.2f}%", datetime.fromtimestamp(r["at"] / 1000, KST).strftime("%H:%M:%S"),
              f"지연 {r['lag_s']}초", r["session"])
