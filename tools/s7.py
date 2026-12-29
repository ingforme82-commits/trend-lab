"""🏛️ S7 — 코스피 지수 영향이 큰 삼성·SK 주도 7종목 (news.json s7, 1분마다)

  python tools/s7.py        # 지금 값을 한 번 계산해서 출력(확인용)

- 종목: 삼성전자 · 삼성전자우 · SK하이닉스 · SK스퀘어 · 삼성전기 · 삼성생명 · 삼성물산 (운영자 지정 2026-10-28)
- 지수 기여도(포인트) = 코스피 전일 종가 × 종목 비중(전일 시가총액 ÷ 코스피 보통주 전일 시가총액 합계) × 종목 등락률
  · 코스피는 보통주로만 계산하므로 삼성전자우는 기여도 0(등락만 표시)
  · 코스피 보통주 전일 시가총액 합계는 네이버 시가총액 순위 전체를 하루 한 번 더해서 구한다(근사치, 지수 조정 계수는 반영 안 함)
- S7 제외 코스피 = 코스피 등락 포인트 − S7 기여 포인트, 나머지 비중으로 나눈 등락률
- 시세·거래대금(통합): 네이버 실시간 · 투자자별·프로그램 매매(코스피 전체, 억 원): 네이버 지수 화면
- 종목별 외국인·기관(확정)·외국계 창구(장중)는 tools/flows.py 와 같은 출처
- 사실 집계이며 매수·매도 권유가 아니다.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tools" / "s7_cache.json"
KST = timezone(timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
S7 = {"005930": "삼성전자", "000660": "SK하이닉스", "005935": "삼성전자우", "402340": "SK스퀘어",
      "009150": "삼성전기", "032830": "삼성생명", "028260": "삼성물산"}
UP, DOWN = {"1", "2"}, {"4", "5"}


def _get(url: str, headers: dict | None = None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


def _n(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("+", ""))
    except (TypeError, ValueError):
        return 0.0


def _sign(d: dict) -> int:
    c = str((d.get("compareToPreviousPrice") or {}).get("code", "3"))
    return -1 if c in DOWN else 1 if c in UP else 0


def is_common(code: str) -> bool:
    """보통주 코드는 끝자리가 0 (우선주 5·7·9·K 등)."""
    return code.isdigit() and code.endswith("0")


# ── 순수 계산(tests/test_s7.py) ──
def prev_mcap(mcap: float, px: float, diff: float, sign: int) -> float:
    # Naver provides a signed difference and a separate direction code; use the magnitude only once.
    prev = px - sign * abs(diff)
    return mcap * prev / px if px and prev > 0 else mcap


def calc(rows: list[dict], kospi_prev: float, kospi_pts: float, total_prev: float) -> dict:
    """rows: code·chg·pmcap(전일 시총) → 각 행에 w(비중 %)·pts(기여 포인트) 채우고 S7 합계·S7 제외 코스피."""
    s_pts = s_w = 0.0
    for r in rows:
        if is_common(r["code"]) and total_prev and r.get("pmcap"):
            w = r["pmcap"] / total_prev
            r["w"] = round(w * 100, 2)
            r["pts"] = round(kospi_prev * w * r["chg"] / 100, 2)
            s_pts += r["pts"]; s_w += w
        else:
            r["w"], r["pts"] = None, 0.0
    ex_pts = kospi_pts - s_pts
    ex_chg = ex_pts / (kospi_prev * (1 - s_w)) * 100 if kospi_prev and s_w < 1 else None
    return {"pts": round(s_pts, 2), "w": round(s_w * 100, 2),
            "share": round(s_pts / kospi_pts * 100) if kospi_pts and abs(kospi_pts) >= 0.5 else None,
            "ex_pts": round(ex_pts, 2), "ex_chg": round(ex_chg, 2) if ex_chg is not None else None}


# ── 수집 ──
def _load() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _total_prev() -> float:
    """코스피 보통주 전일 시가총액 합계(원). 네이버 시가총액 순위 전체 페이지."""
    first = _get("https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page=1&pageSize=100")
    pages = -(-int(first.get("totalCount", 0)) // 100)

    def page(p):
        try:
            return first if p == 1 else _get(f"https://m.stock.naver.com/api/stocks/marketValue/KOSPI?page={p}&pageSize=100")
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(page, range(1, pages + 1)))
    if any(r is None for r in res):
        raise RuntimeError("시가총액 페이지 일부 실패")
    tot = 0.0
    for r in res:
        for s in r.get("stocks", []):
            if s.get("stockEndType") == "stock" and is_common(s.get("itemCode", "")):
                tot += prev_mcap(_n(s.get("marketValueRaw")), _n(s.get("closePriceRaw")),
                                 abs(_n(s.get("compareToPreviousClosePriceRaw"))), _sign(s))
    return tot


def krx_regular(now: datetime | None = None) -> bool:
    """한국 정규장 시간(평일 09:00~15:30 KST)인가."""
    t = (now or datetime.now(KST)).astimezone(KST)
    return t.weekday() < 5 and 9 * 60 <= t.hour * 60 + t.minute <= 15 * 60 + 30


def public_flow(codes, today, now):
    def page(path):
        try:
            request = urllib.request.Request("https://maedong.kr" + path, headers=UA)
            return urllib.request.urlopen(request, timeout=7).read().decode("utf-8")
        except (OSError, UnicodeError):
            return ""

    def program(code):
        html = page("/stock/" + code)
        match = re.search(r'([0-9-]{10}) · 30분 구간 · 최신 ([0-9:]{5}) · 누적 <b[^>]*>([+−0-9,-]+)억</b>', html)
        if match and match[1] == today and "09:00" <= match[2] <= min(now, "15:30"):
            return {"day": today, "hm": match[2], "amt": _n(match[3].replace("−", "-")) * 100_000_000,
                    "src": "매동", "scope": "장중 잠정"}
        return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        ranking = pool.submit(page, "/supply")
        programs = {c: p for c, p in zip(codes, pool.map(program, codes)) if p}
        html = ranking.result()
    slot = re.search(r"최신 ([0-9:]{5}) 슬롯", html)
    estimates = {}
    if slot and any(p["hm"] == slot[1] for p in programs.values()):
        section = html.partition("기관 추정 순매수 상위")[2].partition("</table>")[0]
        pattern = r'/stock/([0-9]{6})#intraday[^<]*</a></td>\s*<td[^>]*>([0-9]/[0-9])</td>\s*<td[^>]*>([+−0-9,-]+)</td>'
        for code, round_, qty in re.findall(pattern, section):
            if code in codes:
                estimates[code] = {"day": today, "round": round_, "org_q": int(qty.replace(",", "").replace("−", "-")), "src": "매동"}
    return {"day": today, "programs": programs, "estimates": estimates}


def _signed_shares(value) -> int | None:
    try:
        return int(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _integrated_investors(code: str, day: str, get) -> dict | None:
    result = get("/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
        "FID_COND_MRKT_DIV_CODE": "UN", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": day.replace("-", ""),
        "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": "",
    })
    if result.get("rt_cd") != "0":
        return None
    rows = result.get("output2") or []
    if isinstance(rows, dict):
        rows = [rows]
    for row in rows:
        if str(row.get("stck_bsop_date", "")) != day.replace("-", ""):
            continue
        foreign = _signed_shares(row.get("frgn_ntby_qty"))
        institution = _signed_shares(row.get("orgn_ntby_qty"))
        if foreign is not None and institution is not None:
            return {"day": day, "frgn_qty": foreign, "org_qty": institution}
    return None


def _integrated_hynix_broker(get) -> int | None:
    quantities = []
    for market in ("J", "NX"):
        response = get("/uapi/domestic-stock/v1/quotations/inquire-member", "FHKST01010600", {
            "FID_COND_MRKT_DIV_CODE": market, "FID_INPUT_ISCD": "000660",
        })
        if response.get("rt_cd") != "0":
            return None
        qty = _signed_shares((response.get("output") or {}).get("glob_ntby_qty"))
        if qty is None:
            return None
        quantities.append(qty)
    return sum(quantities)


def _refresh_integrated(cache: dict, day: str, now: datetime) -> dict:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or 8 <= now.hour < 20:
        return {}
    today = now.date().isoformat()
    if day > today or (day == today and (now.hour < 20 or now.weekday() >= 5)):
        return {}
    saved = cache.get("integrated_s7") or {}
    if saved.get("day") != day:
        saved = {"day": day, "rows": {}}
    age = now.timestamp() - saved.get("checked", 0)
    if age >= (300 if now.hour == 20 else 1200):
        from kis import get

        def investor(code):
            try:
                return code, _integrated_investors(code, day, get)
            except Exception:  # noqa: BLE001
                return code, None

        with ThreadPoolExecutor(max_workers=3) as pool:
            for code, row in pool.map(investor, S7):
                if row is not None:
                    saved["rows"][code] = {**row, "checked_at": int(now.timestamp() * 1000)}
        # The member quote has no trading date. Only accept it on the same trading day after NXT closes.
        if day == today and now.hour >= 20:
            try:
                broker = _integrated_hynix_broker(get)
                if broker is not None:
                    saved["skhx_broker"] = {"day": day, "qty": broker, "checked_at": int(now.timestamp() * 1000)}
            except Exception:  # noqa: BLE001
                pass
        saved["checked"] = now.timestamp()
        cache["integrated_s7"] = saved
    return saved


def build() -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from flows import _trader, _trend, parse_trader, parse_trend
    now = datetime.now(KST)
    today, t, hhmm = now.strftime("%Y-%m-%d"), time.time(), now.hour * 100 + now.minute
    base = "https://polling.finance.naver.com/api/realtime/domestic"
    sd = _get(f"{base}/stock/{','.join(S7)}").get("datas", [])
    kd = (_get(f"{base}/index/KOSPI").get("datas") or [{}])[0]
    kpx, kdiff = _n(kd.get("closePriceRaw")), abs(_n(kd.get("compareToPreviousClosePriceRaw")))
    if not kpx or not sd:
        return {}
    ksign = _sign(kd)
    kprev, kpts = kpx - ksign * kdiff, ksign * kdiff
    kday = str(kd.get("localTradedAt", ""))[:10]
    is_open = kd.get("marketStatus") == "OPEN"

    cache = _load()
    integrated = _refresh_integrated(cache, kday, now)
    if cache.get("tot_day") != kday or not cache.get("tot"):
        try:
            cache["tot"], cache["tot_day"] = _total_prev(), kday
        except Exception:  # noqa: BLE001
            pass
    kb_quotes = {}
    if krx_regular():                                  # KB 현재가는 정규장(09:00~15:30)에만 — 장 끝나면 NXT 시간외 가격이 섞이므로 정규장 종가(네이버) 사용
        try:
            from kbprog import fetch_quotes
            kb_quotes = fetch_quotes(list(S7))
        except Exception:  # noqa: BLE001
            kb_quotes = {}
    rows = []
    for d in sd:
        code = d.get("itemCode")
        npx, diff, sg = _n(d.get("closePriceRaw")), abs(_n(d.get("compareToPreviousClosePriceRaw"))), _sign(d)
        px = kb_quotes.get(code, npx)                 # 현재가는 KB(있으면), 전일 종가는 네이버 값(같은 출처의 가격−대비)
        if code not in S7 or not px:
            continue
        prev = npx - sg * diff
        tot_val = _n((d.get("integratedPriceInfo") or {}).get("accumulatedTradingValueRaw"))
        val = _n(d.get("accumulatedTradingValueRaw"))
        rows.append({"code": code, "name": S7[code], "px": px, "chg": round((px / prev - 1) * 100, 2) if prev else 0.0,
                     "val": max(tot_val, val) or None, "val_krx": val or None,
                     "pmcap": prev_mcap(_n(d.get("marketValueFullRaw")), px, diff, sg)})
    s = calc(rows, kprev, kpts, cache.get("tot") or 0)

    nxt_close = now.replace(hour=20, minute=0, second=0, microsecond=0).timestamp()
    nxt_session = now.weekday() < 5 and 800 <= hhmm < 2000
    closing_window = now.weekday() < 5 and 2000 <= hhmm < 2020

    # 20시 직후에는 캐시 대기 없이 장후 집계를 조회한다.
    for index_code, cache_key in (("KOSPI", "integ"), ("KOSDAQ", "integ_kosdaq")):
        prior = (cache.get(cache_key) or {}).get("t", 0)
        if t - prior > 110 or (closing_window and prior < nxt_close):
            try:
                g = _get(f"https://m.stock.naver.com/api/index/{index_code}/integration")
                dt, pt = g.get("dealTrendInfo") or {}, g.get("programTrendInfo") or {}
                if not dt.get("bizdate") or any(dt.get(key) in (None, "") for key in ("foreignValue", "institutionalValue")):
                    continue
                record = {"t": t, "day": dt["bizdate"], "ind": _n(dt.get("personalValue")),
                          "frgn": _n(dt.get("foreignValue")), "org": _n(dt.get("institutionalValue"))}
                if index_code == "KOSDAQ" and dt.get("personalValue") in (None, ""):
                    record["ind"] = None
                if index_code == "KOSPI":
                    record.update({"arb": _n(pt.get("indexDifferenceReal")), "nonarb": _n(pt.get("indexBiDifferenceReal")),
                                   "prog": _n(pt.get("indexTotalReal")),
                                   "up": _n((g.get("upDownStockInfo") or {}).get("riseCount")) + _n((g.get("upDownStockInfo") or {}).get("upperCount")),
                                   "dn": _n((g.get("upDownStockInfo") or {}).get("fallCount")) + _n((g.get("upDownStockInfo") or {}).get("lowerCount"))})
                cache[cache_key] = record
            except Exception:  # noqa: BLE001
                pass

    # 종목별 수급(확정 30분, 장 마감 직후 10분 / 외국계 창구 장중 2분)
    tr_c, wd_c = cache.setdefault("trend", {}), cache.setdefault("trader", {})
    trend_age = 300 if is_open else 600 if 1540 <= hhmm < 1900 else 1800
    need_tr = [c for c in S7 if c not in tr_c or t - tr_c[c].get("t", 0) > trend_age]
    need_wd = []
    for code in S7:
        prior = wd_c.get(code, {})
        fetched = prior.get("t", 0)
        due = t - fetched > (120 if nxt_session or closing_window else 600)
        if not prior or (closing_window and fetched < nxt_close) or (due and (nxt_session or hhmm >= 2000 or prior.get("day") != today)):
            need_wd.append(code)

    def safe(fn, c):
        try:
            return fn(c)
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(max_workers=6) as ex:
        tr = dict(zip(need_tr, ex.map(lambda c: safe(_trend, c), need_tr)))
        wd = dict(zip(need_wd, ex.map(lambda c: safe(_trader, c), need_wd)))
    for c, items in tr.items():
        if items is not None:
            tr_c[c] = {"t": t, "items": items, "day": (items[0].get("localTradedAt") if items else "")}
    for c, data in wd.items():
        if data and str(data[0].get("date", ""))[:10] == today and (data[0].get("foreignTrader") or {}).get("netSales") not in (None, ""):
            wd_c[c] = {"t": t, "data": data, "day": today}
    try:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    try:
        from kbprog import fetch as kb_prog
        prog = kb_prog(list(S7), set(S7))
    except Exception:  # noqa: BLE001
        prog = {}
    try:                                                     # 한투 장중 수급(운영자 11/16)
        import kisflow
        kp, ke = kisflow.fetch(list(S7), set(S7))
    except Exception:  # noqa: BLE001
        kisflow, kp, ke = None, {}, {}
    try:                                                     # 키움 장중 투자자 집계(운영자 11/17, 교차 확인)
        import kwflow
        kw = kwflow.fetch(list(S7), set(S7))
    except Exception:  # noqa: BLE001
        kwflow, kw = None, {}
    fallback = cache.get("public_flow") or {}
    if fallback.get("day") != today:
        fallback = {}
    if 900 <= hhmm < 1900 and now.weekday() < 5 and t - fallback.get("t", 0) > 300:
        if any(not (kp.get(c) or prog.get(c)) or not (ke.get(c) or kw.get(c)) for c in S7):
            fresh = public_flow(list(S7), today, now.strftime("%H:%M"))
            fallback = {"day": today, "t": t, **{
                key: {**(fallback.get(key) or {}), **fresh[key]} for key in ("programs", "estimates")
            }}
            cache["public_flow"] = fallback
            try:
                CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
    for r in rows:
        r["prog"] = prog.get(r["code"])
        if kisflow:
            kisflow.merge(r, kp, ke)
        if kwflow:
            kwflow.merge(r, kw)
        r["inv"] = parse_trend((tr_c.get(r["code"]) or {}).get("items") or [], exclude_day=today if is_open else None)
        r["win"] = parse_trader((wd_c.get(r["code"]) or {}).get("data") or [], today, r["px"])
        integrated_inv = (integrated.get("rows") or {}).get(r["code"])
        if integrated_inv:
            r["inv_integrated"] = integrated_inv
        if r["code"] == "000660" and integrated.get("skhx_broker"):
            r["win_integrated"] = integrated["skhx_broker"]
        if not r["prog"]:
            r["prog"] = (fallback.get("programs") or {}).get(r["code"])
        if not is_open and r["inv"] and r["inv"].get("day") == today:
            r.pop("est", None)
            r.pop("est_kw", None)
        if (r.get("est") or {}).get("org") is None and (r.get("est_kw") or {}).get("org") is None:
            r["org_public"] = (fallback.get("estimates") or {}).get(r["code"])
        r.pop("pmcap", None)
    order = list(S7)
    rows.sort(key=lambda r: order.index(r["code"]))
    ig, qg = cache.get("integ") or {}, cache.get("integ_kosdaq") or {}
    turn = None
    try:                                                     # 12/1 운영자: 외국인 순매도 전환(코스피 현물·K200 선물) — 새 집계 때만 판정
        import frgn_turn
        naver_today = ig.get("frgn") if str(ig.get("day", "")) == today.replace("-", "") else None
        turn = frgn_turn.update(naver_today, now)
    except Exception:  # noqa: BLE001
        turn = None
    try:
        qd = (_get(f"{base}/index/KOSDAQ").get("datas") or [{}])[0]
    except Exception:  # noqa: BLE001
        qd = {}
    qpx = _n(qd.get("closePriceRaw"))
    qdiff, qsign = abs(_n(qd.get("compareToPreviousClosePriceRaw"))), _sign(qd)
    qprev = qpx - qsign * qdiff if qpx else 0
    qday = str(qd.get("localTradedAt", ""))[:10] or qg.get("day", "")
    nx = None
    try:                                                     # 12/30: 실시간 통로가 끊겨도 프리·애프터 현재가가 표에 남게 함께 싣는다
        import daily_q
        ns = daily_q.nx_session(datetime.now(KST))
        if ns:
            import nx_live
            fast = nx_live.read()
            q = (fast or {}).get("q") or daily_q.nx_fetch(list(S7), datetime.now(KST))
            nx = {"session": ns, "q": {c: v for c, v in q.items() if c in S7}}
    except Exception:  # noqa: BLE001
        nx = None
    return {"at": int(t * 1000), "open": is_open, "day": kday, **({"nx": nx} if nx else {}),
            "quote_source": "KB Open API IVU10140" if kb_quotes else "Naver realtime fallback",
            "kospi": {"px": kpx, "prev": kprev, "pts": round(kpts, 2), "chg": round(kpts / kprev * 100, 2) if kprev else 0.0,
                      **{k: ig.get(k) for k in ("ind", "frgn", "org", "arb", "nonarb", "prog", "up", "dn")},
                      "flow_day": ig.get("day"), "flow_at": int(ig.get("t", 0) * 1000) if ig.get("t") else None},
            "kosdaq": {"px": qpx or None, "prev": qprev or None, "chg": round((qpx / qprev - 1) * 100, 2) if qprev else None,
                       **{k: qg.get(k) for k in ("ind", "frgn", "org")}, "flow_day": qg.get("day"),
                       "flow_at": int(qg.get("t", 0) * 1000) if qg.get("t") else None},
            "s7": s, "rows": rows, "approx": not cache.get("tot"), **({"frgn_turn": turn} if turn else {})}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = build()
    k, s = d["kospi"], d["s7"]
    print(f"코스피 {k['px']:,.2f} ({k['chg']:+.2f}%, {k['pts']:+.2f}p)  S7 기여 {s['pts']:+.2f}p (비중 {s['w']}%, 상승분의 {s['share']}%)  "
          f"S7 제외 {s['ex_pts']:+.2f}p {s['ex_chg']}%")
    print(f"투자자(억) 개인 {k['ind']} 외국인 {k['frgn']} 기관 {k['org']} · 프로그램 차익 {k['arb']} 비차익 {k['nonarb']} 합계 {k['prog']}")
    for r in d["rows"]:
        inv, win = r["inv"] or {}, r["win"] or {}
        e = lambda v: f"{v / 1e8:+,.0f}억" if v is not None else "-"
        print(f"  {r['name']:<7} {r['chg']:+6.2f}%  기여 {r['pts']:+7.2f}p  비중 {r['w']}%  대금 {e(r['val'])}  창구 {e(win.get('amt'))}  외인 {e(inv.get('frgn'))} 기관 {e(inv.get('org'))}")
