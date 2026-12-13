"""🏛 공식 발표 데이터(무료) — 미 재무부 국채 종가 · EIA 주간 석유 재고 · BLS 물가·고용 · 한국은행 ECOS(11/18, 키 필요). news.json official.

- 재무부: home.treasury.gov 일별 수익률 곡선 CSV(공식 종가, 장 마감 후 갱신) — 3개월·2년·10년·30년, 10년−2년, 10년−3개월
- EIA: ir.eia.gov/wpsr/table1.csv (주간 석유 현황 보고서 표1, 백만 배럴) — 상업용 원유·SPR·휘발유·정제유, 전주 대비
- BLS: publicAPI v1(키 없이 하루 25회) — CPI·근원 CPI·PPI(전년 대비), 비농업 고용(전월 대비 증감), 실업률
- 캐시: 재무부·EIA 3시간, BLS 12시간(tools/official_cache.json). 수치·기준일만(해석 없음)
FRED 는 이 PC에서 접속이 끊겨 재무부 원자료로 대신한다. FRED·EIA API 키는 무료지만 운영자가 직접 발급해야 한다.
"""

from __future__ import annotations

import csv
import io
import json
import re
from html import unescape
import time
import urllib.request
from datetime import datetime
from fractions import Fraction
from zoneinfo import ZoneInfo
from pathlib import Path

CACHE = Path(__file__).resolve().parent / "official_cache.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TTL = {"ust": 3 * 3600, "eia": 3 * 3600, "bls": 12 * 3600, "bok": 3 * 3600, "fed": 3 * 3600, "fed_target": 86400, "real": 3 * 3600, "m2": 6 * 3600}
# 12/7 운영자 "연준 기준금리도 속보 지수에": 뉴욕 연준 공식 API(키 없음) — 실효 연방기금금리(EFFR)와 그날 목표 범위
FED_URL = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/400.json"
# FOMC 결정일(둘째 날, 미 동부 14:00 발표). 출처: 연준 FOMC 일정 · 2027년은 11/12/2026 수정 발표분
FOMC_DECISIONS = ["2026-12-09", "2027-01-27", "2027-03-17"]
BLS = {"CUUR0000SA0": "CPI", "CUUR0000SA0L1E": "근원 CPI", "WPUFD4": "PPI(최종 수요)", "CES0000000001": "비농업 고용", "LNS14000000": "실업률"}
EIA_ROWS = {"Commercial (Excluding SPR)": "상업용 원유", "Strategic Petroleum Reserve (SPR)": "전략비축유(SPR)",
            "Total Motor Gasoline": "휘발유", "Distillate Fuel Oil": "정제유(디젤 등)"}


FED_NOTE = "https://www.federalreserve.gov/newsevents/pressreleases/monetary{}a1.htm"
DECEMBER_TARGET = {"target_date": "2026-12-10", "lo": 4.0, "hi": 4.25}


def parse_fed_target(html: str) -> dict | None:
    """Read the effective date and target range from the Fed implementation note."""
    clean = " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())
    number = r"(\d+(?:\.\d+|[- ]\d+/\d+)?)"
    match = re.search(r"Effective ([A-Za-z]+ \d{1,2}, \d{4}).{0,350}?"
                      r"target range of " + number + r" to " + number + r" percent", clean, re.I)
    if not match:
        return None

    def rate(value: str) -> float:
        return float(sum(Fraction(part) for part in value.replace("-", " ").split()))

    day, low, high = match.groups()
    lo, hi = rate(low), rate(high)
    if 0 <= lo <= hi <= 25:
        return {"target_date": datetime.strptime(day, "%B %d, %Y").date().isoformat(), "lo": lo, "hi": hi}


def merge_fed_target(effr: dict, target: dict, next_fomc: str | None) -> dict:
    if not target or target["target_date"] <= effr.get("date", ""):
        return {**effr, "next_fomc": next_fomc}
    out = {**effr, **target, "next_fomc": next_fomc}
    if "hi" in effr and effr["hi"] != target["hi"]:
        out.update(changed=target["target_date"], bp=round((target["hi"] - effr["hi"]) * 100))
    elif "hi" not in effr and target == DECEMBER_TARGET:
        out.update(changed=target["target_date"], bp=25)
    return out


def _fed_schedule(now: float) -> tuple[str | None, str | None]:
    ny, seoul = ZoneInfo("America/New_York"), ZoneInfo("Asia/Seoul")
    releases = [datetime.fromisoformat(d + "T14:00").replace(tzinfo=ny) for d in FOMC_DECISIONS]
    previous = next((d for d in reversed(releases) if d.timestamp() <= now), None)
    upcoming = next((d for d in releases if d.timestamp() > now), None)
    return (previous.strftime("%Y%m%d") if previous else None,
            upcoming.astimezone(seoul).strftime("%Y-%m-%d %H:%M") if upcoming else None)


def _get(url: str, data: bytes | None = None, headers: dict | None = None, timeout: int = 20) -> str:
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")


# ── 순수 파싱(tests/test_official.py) ──
def parse_treasury_real(text: str) -> dict | None:
    """재무부 실질수익률 곡선(TIPS, 공식 종가) CSV → 5·10·30년 실질금리와 10년 전일 대비 bp. 최신이 맨 위.
    12/7 운영자 'FRED 스프레드도': FRED(DFII10)는 이 PC·Oracle 모두 CSV 접속이 끊겨 재무부 원자료로 대신한다."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if len(rows) < 2:
        return None
    f = lambda r, k: float(r[k]) if r.get(k) not in (None, "", "N/A") else None
    a, b = rows[0], rows[1]
    r10, p10 = f(a, "10 YR"), f(b, "10 YR")
    if r10 is None:
        return None
    m, d, y = a["Date"].split("/")
    return {"date": f"{y}-{m}-{d}", "r5": f(a, "5 YR"), "r10": r10, "r30": f(a, "30 YR"),
            "bp": round((r10 - p10) * 100) if p10 is not None else None, "src": "미 재무부(TIPS 실질수익률)"}


def parse_fed(j: dict, today: str | None = None) -> dict | None:
    """뉴욕 연준 EFFR 응답 → 목표 범위·실효금리·마지막 변경(날짜·폭)·다음 FOMC 결정(한국 시각). 수치·날짜만."""
    from datetime import date as _date
    from zoneinfo import ZoneInfo
    rows = sorted((r for r in (j or {}).get("refRates") or [] if r.get("targetRateTo") is not None),
                  key=lambda r: r["effectiveDate"])
    if not rows:
        return None
    last = rows[-1]
    lo, hi = float(last["targetRateFrom"]), float(last["targetRateTo"])
    changed, prev = None, None
    for a, b in zip(rows, rows[1:]):
        if (a["targetRateFrom"], a["targetRateTo"]) != (b["targetRateFrom"], b["targetRateTo"]):
            changed, prev = b["effectiveDate"], (float(a["targetRateFrom"]), float(a["targetRateTo"]))
    out = {"date": last["effectiveDate"], "effr": float(last["percentRate"]), "lo": lo, "hi": hi, "src": "뉴욕 연준(EFFR)"}
    if changed:
        out.update(changed=changed, prev_lo=prev[0], prev_hi=prev[1], bp=round((hi - prev[1]) * 100))
    today = today or _date.today().isoformat()
    nxt = next((d for d in FOMC_DECISIONS if d >= today), None)
    if nxt:
        t = datetime.fromisoformat(nxt + "T14:00").replace(tzinfo=ZoneInfo("America/New_York")).astimezone(ZoneInfo("Asia/Seoul"))
        out["next_fomc"] = t.strftime("%Y-%m-%d %H:%M")
    return out



def parse_treasury(text: str) -> dict | None:
    rows = list(csv.DictReader(io.StringIO(text)))
    if len(rows) < 2:
        return None
    a, b = rows[0], rows[1]                                   # 최신이 맨 위
    f = lambda r, k: float(r[k]) if r.get(k) not in (None, "", "N/A") else None
    cur = {k: f(a, c) for k, c in (("3M", "3 Mo"), ("2Y", "2 Yr"), ("10Y", "10 Yr"), ("30Y", "30 Yr"))}
    prev = {k: f(b, c) for k, c in (("3M", "3 Mo"), ("2Y", "2 Yr"), ("10Y", "10 Yr"), ("30Y", "30 Yr"))}
    out = {"date": datetime.strptime(a["Date"], "%m/%d/%Y").strftime("%Y-%m-%d"),
           "rates": {k: {"v": v, "bp": round((v - prev[k]) * 100) if v is not None and prev[k] is not None else None} for k, v in cur.items()}}
    if cur["10Y"] is not None and cur["2Y"] is not None:
        out["s10_2"] = round((cur["10Y"] - cur["2Y"]) * 100)
    if cur["10Y"] is not None and cur["3M"] is not None:
        out["s10_3m"] = round((cur["10Y"] - cur["3M"]) * 100)
    return out


def parse_eia(text: str) -> dict | None:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or len(rows[0]) < 4:
        return None
    week = datetime.strptime(rows[0][1], "%m/%d/%y").strftime("%Y-%m-%d")
    items = []
    for r in rows[1:]:
        if r and r[0] in EIA_ROWS:
            items.append({"name": EIA_ROWS[r[0]], "v": float(r[1]), "chg": float(r[3]), "yoy": float(r[7]) if len(r) > 7 and r[7] else None})
    return {"week": week, "items": items} if items else None


def parse_bls(js: dict) -> list[dict]:
    out = []
    for s in (js.get("Results") or {}).get("series", []):
        sid, d = s["seriesID"], [x for x in s.get("data", []) if x.get("period", "").startswith("M") and x["period"] != "M13"]
        if not d:
            continue
        cur = d[0]
        name = BLS.get(sid, sid)
        row = {"name": name, "period": f"{cur['year']}-{cur['period'][1:]}"}
        val = float(cur["value"])
        if sid in ("CES0000000001",):                            # 고용: 전월 대비 증감(천 명)
            row["v"] = round(val - float(d[1]["value"])) if len(d) > 1 else None
            row["unit"] = "천 명(전월 대비)"
        elif sid == "LNS14000000":
            row["v"], row["unit"] = val, "%"
        else:                                                     # 물가: 전년 같은 달 대비 %
            ya = next((x for x in d if x["year"] == str(int(cur["year"]) - 1) and x["period"] == cur["period"]), None)
            row["v"] = round((val / float(ya["value"]) - 1) * 100, 1) if ya else None
            row["unit"] = "% (전년 대비)"
        out.append(row)
    return out


# ── 수집(캐시) ──
def _load() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def build() -> dict:
    c, now = _load(), time.time()
    yr = datetime.now().year

    def fresh(k):
        return c.get(k) and now - c[k].get("t", 0) < TTL[k]
    if not fresh("ust"):
        try:
            u = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yr}/all"
                 f"?type=daily_treasury_yield_curve&field_tdr_date_value={yr}&page&_format=csv")
            v = parse_treasury(_get(u))
            if v:
                c["ust"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    if not fresh("eia"):
        try:
            v = parse_eia(_get("https://ir.eia.gov/wpsr/table1.csv"))
            if v:
                c["eia"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    if not fresh("bls"):
        try:
            body = json.dumps({"seriesid": list(BLS)}).encode()
            v = parse_bls(json.loads(_get("https://api.bls.gov/publicAPI/v1/timeseries/data/", body, {"Content-Type": "application/json"}, 30)))
            if v:
                c["bls"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    if not fresh("bok"):                                          # 11/18 한국은행 ECOS(키 ECOS_API_KEY) — 원/달러 매매기준율·국고채 3년·기준금리
        try:
            import ecos
            v = {k: x for k, x in ecos.build().items() if k in ("usdkrw", "ktb3y", "base")}
            if v:
                c["bok"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    if not fresh("real"):
        try:
            u = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{yr}/all"
                 f"?type=daily_treasury_real_yield_curve&field_tdr_date_value={yr}&page&_format=csv")
            v = parse_treasury_real(_get(u))
            if v:
                c["real"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    if not fresh("fed"):
        try:
            v = parse_fed(json.loads(_get(FED_URL)))
            if v:
                c["fed"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    if not fresh("m2"):                                           # 12/14 운영자: 미국 M2 통화량(연준 H.6, 월간) — tools/m2.py
        try:
            from m2 import fetch as m2_fetch
            v = m2_fetch()
            if v:
                c["m2"] = {"t": now, "v": v}
        except Exception:  # noqa: BLE001
            pass
    decision, upcoming = _fed_schedule(now)
    cached_target = c.get("fed_target", {})
    if decision and (cached_target.get("decision") != decision or not fresh("fed_target")):
        try:
            target = parse_fed_target(_get(FED_NOTE.format(decision), timeout=6))
            if target:
                c["fed_target"] = {"decision": decision, "t": now, "v": target}
        except (OSError, ValueError, ZeroDivisionError):
            pass
    try:
        CACHE.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    out = {k: c[k]["v"] for k in ("ust", "eia", "bls", "bok", "fed", "real", "m2") if c.get(k)}
    target = c.get("fed_target", {}).get("v") or (DECEMBER_TARGET if decision else {})
    if target or "fed" in out:
        out["fed"] = merge_fed_target(out.get("fed", {}), target, upcoming)
    return out


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    CACHE.unlink(missing_ok=True)
    print(json.dumps(build(), ensure_ascii=False, indent=1))
