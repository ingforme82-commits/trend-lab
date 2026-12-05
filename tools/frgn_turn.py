"""🔄 외국인 순매도 전환 감지 — 코스피 현물(주) · 코스피200 선물(보조). 조회 전용, 사실 집계(매매 권유 아님).

운영자 12/1 확정: "최소 금액이 아니라 순매도 시. 시간은 외국인 수급 발표에 맞춰서."
- 판정 시점 = 새 집계가 나왔을 때만. NH 투자자별 매매현황(/krfuture/quote/v1/tradingStatus, 30초 주기 요청)의
  마지막 행 시각(bsop_hour)이 바뀌었을 때만 판정한다(12/1 실측: 코스피 현물 약 90초, 선물 약 30초마다 새 행).
  예정 시각으로 바꾸지 않는다.
- 전환 = 당일 누적 외국인 순매수 금액의 부호가 순매수(또는 장 시작 전 0) → 순매도(< 0)로 바뀐 순간. 금액 기준 없음.
  전환마다 1번(다시 순매수로 돌아갔다가 또 순매도가 되면 다시 1번), 같은 상태가 이어지면 다시 알리지 않는다.
- 순매도 → 순매수 재전환은 기록·화면 표시만(알림 없음 — 운영자 지시는 '순매도 시').
- 교차 확인: 코스피 현물은 네이버 지수 화면 외국인 값(s7 이 이미 받는 값)을 알림 문장에 함께 적는다. 선물은 NH 1곳. 계약 수는 동일 API의 수량 모드와 동일 집계 시각으로 결합한다.
- 알림은 tools/tg_alert.py(켜진 PC 에서만 전송, 꺼져 있거나 Oracle 은 alert_outbox.log 기록만).
- 단위: NH frgn_val = 백만원(12/1 12:44 NH 603,292 ↔ 네이버 +6,033억 일치) → 억 원 = /100.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402

KST = timezone(timedelta(hours=9))
STATE = keystore.state_dir() / "frgn_turn.json"
MARKETS = {"kospi": ("1", "코스피 현물"), "fut": ("3", "코스피200 선물")}
KEEP_UPDATES = 400
DAILY_FLOW_HOUR, DAILY_FLOW_MINUTE = 16, 7
NXT_FLOW_HOUR, NXT_FLOW_MINUTE = 20, 7          # 12/5: 넥스트레이드는 20:00 마감 → 20:07 이후 확정으로 본다


def side_of(val: float | None, prev: str | None) -> str | None:
    """부호 → 'buy'/'sell'. 0 이면 직전 상태 유지(장 시작 전은 None)."""
    if val is None:
        return prev
    return "sell" if val < 0 else "buy" if val > 0 else prev


def judge(st: dict, mkt: str, hour: str, val: float, at: str) -> dict | None:
    """새 집계(hour 가 바뀜)일 때만 판정. 전환이면 이벤트를 돌려준다. st[mkt] 를 고친다."""
    m = st.setdefault(mkt, {"hour": None, "val": None, "side": None, "events": [], "updates": []})
    if not hour or hour == m.get("hour"):
        return None
    prev_side = m.get("side")
    new_side = side_of(val, prev_side)
    m["updates"] = (m.get("updates") or [])[-(KEEP_UPDATES - 1):] + [[at, hour]]
    m.update(hour=hour, val=val, side=new_side, at=at)
    if new_side == prev_side or new_side is None:
        return None
    if new_side == "buy" and prev_side is None:          # 장 시작 뒤 처음 순매수 — 전환 아님(기록만)
        return None
    ev = {"kind": "turn_sell" if new_side == "sell" else "turn_buy", "hour": hour, "at": at, "val": val,
          "n": sum(1 for e in m["events"] if e["kind"] == ("turn_sell" if new_side == "sell" else "turn_buy")) + 1}
    m["events"] = (m.get("events") or [])[-19:] + [ev]
    return ev


def _amount(value) -> float | None:
    try:
        amount = float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return amount / 100 if math.isfinite(amount) else None


def _contracts(value) -> int | None:
    try:
        return int(str(value).strip().replace(",", ""))
    except ValueError:
        return None


def _rows(mkt_code: str, token, nh_quotes, *, daily: bool = False, quantity: bool = False, market: str = "KRX") -> list:
    # 12/5 Oracle 실측(flow_scope_check): market_cd=NXT 는 넥스트레이드만, UN·SOR·ALL 은 KRX 와 같은 값(통합 아님)
    #   → 증권사 앱의 '통합' = KRX + NXT 를 직접 더한다(12/4 외국인 -10,103.33 + -4,259.44 = -14,362.77억, 앱과 일치).
    r = nh_quotes.request("/krfuture/quote/v1/tradingStatus", {"Input_0": {
        "market_cd": market, "mrkt_cls_code": mkt_code, "cycle_cls_code": "2" if daily else "1",
        "opt_cls_code": "2" if quantity else "1", "cnt": "2" if daily else "3" if quantity else "1"}}, token)
    return (r.get("Output_0") or []) if r.get("rsp_cd") == "00000" else []


def _quantity_at(rows: list, stamp: str) -> tuple[int | None, int | None]:
    # In quantity mode NH returns contracts in the same fields used for money in amount mode.
    row = next((r for r in rows if r.get("bsop_hour") == stamp), {})
    return _contracts(row.get("frgn_val")), _contracts(row.get("orgn_val"))


def _quantity_rows(mkt_code: str, token, nh_quotes, *, daily: bool = False) -> list:
    try:
        return _rows(mkt_code, token, nh_quotes, daily=daily, quantity=True)
    except Exception:  # noqa: BLE001 — retain the amount update when the second request fails.
        return []


def _fetch(mkt_code: str, token, nh_quotes) -> tuple[str, float, float | None, int | None, int | None, float | None] | None:
    rows = _rows(mkt_code, token, nh_quotes)
    if not rows:
        return None
    row = rows[0]
    hour = str(row.get("bsop_hour") or "")
    foreign = _amount(row.get("frgn_val"))
    if len(hour) != 8 or hour[2] != ":" or foreign is None:
        return None
    foreign_qty, institution_qty = _quantity_at(_quantity_rows(mkt_code, token, nh_quotes), hour) if mkt_code == MARKETS["fut"][0] else (None, None)
    return hour, foreign, _amount(row.get("orgn_val")), foreign_qty, institution_qty, _amount(row.get("prsn_val"))


def _daily_flow(rows: list, now: datetime, quantity_rows: list | None = None, final_hm: tuple[int, int] | None = None) -> dict | None:
    hh, mm = final_hm or (DAILY_FLOW_HOUR, DAILY_FLOW_MINUTE)
    final = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    records = []
    for row in rows:
        raw_day = str(row.get("bsop_hour") or "")
        try:
            day = datetime.strptime(raw_day, "%y/%m/%d").date()
        except ValueError:
            continue
        if day > now.date() or (day == now.date() and now < final):
            continue
        foreign = _amount(row.get("frgn_val"))
        institution = _amount(row.get("orgn_val"))
        if foreign is not None and institution is not None:
            foreign_qty, institution_qty = _quantity_at(quantity_rows or [], raw_day)
            records.append({"day": day.isoformat(), "val": foreign, "org": institution, "ind": _amount(row.get("prsn_val")),   # 12/5 개인도
                            "frgn_qty": foreign_qty, "org_qty": institution_qty})
    return max(records, key=lambda record: record["day"], default=None)


def combine_daily(d: dict) -> None:
    """KRX·NXT 가 같은 거래일이면 통합(KRX+NXT) = 두 값의 합. 한쪽만 있으면 통합은 지운다(섞인 날짜 방지)."""
    krx, nxt = d.get("kospi"), d.get("kospi_nxt")
    if krx and nxt and krx.get("day") == nxt.get("day") and None not in (krx.get("val"), krx.get("org"), nxt.get("val"), nxt.get("org")):
        d["kospi_all"] = {"day": krx["day"], "val": round(krx["val"] + nxt["val"], 2), "org": round(krx["org"] + nxt["org"], 2),
                          "ind": round(krx["ind"] + nxt["ind"], 2) if None not in (krx.get("ind"), nxt.get("ind")) else None}
    else:
        d.pop("kospi_all", None)


def update(naver_kospi_frgn: float | None = None, now: datetime | None = None, fetch=None, alert=None) -> dict:
    """장중에는 NH 금액과 선물 계약 수, 장후에는 거래일별 확정 집계를 조회한다."""
    now = now or datetime.now(KST)
    day, hm = now.strftime("%Y-%m-%d"), now.hour * 100 + now.minute
    try:
        st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        st = {}
    if st.get("day") != day:
        st = {"day": day}
    errs = []
    intraday = now.weekday() < 5 and 900 <= hm <= 1540
    checked = st.get("daily_checked", 0)
    final = now.replace(hour=DAILY_FLOW_HOUR, minute=DAILY_FLOW_MINUTE, second=0, microsecond=0)
    daily = not intraday and fetch is None and (
        now.timestamp() - checked >= 600 or checked < final.timestamp() <= now.timestamp()
    )
    token = None
    if fetch is None and (intraday or daily):
        import nh_quotes
        keyfile = next((p for p in (Path.home() / ".nhplug" / ".env", keystore.keys_file()) if p and p.is_file()), None)
        token = nh_quotes.access_token(keyfile) if keyfile else None

        def fetch(code):
            return _fetch(code, token, nh_quotes) if token else None

    if daily:
        st["daily_checked"] = now.timestamp()
        if token:
            for mkt, (code, _) in MARKETS.items():
                try:
                    rows = _rows(code, token, nh_quotes, daily=True)
                    quantities = _quantity_rows(code, token, nh_quotes, daily=True) if rows and mkt == "fut" else []
                    record = _daily_flow(rows, now, quantities)
                except Exception:  # noqa: BLE001
                    continue
                if record:
                    st.setdefault("daily", {})[mkt] = record
            try:                                              # 코스피 현물 넥스트레이드(NXT)분 — 20:07 이후 확정
                nxt = _daily_flow(_rows(MARKETS["kospi"][0], token, nh_quotes, daily=True, market="NXT"), now,
                                  final_hm=(NXT_FLOW_HOUR, NXT_FLOW_MINUTE))
            except Exception:  # noqa: BLE001
                nxt = None
            if nxt:
                st.setdefault("daily", {})["kospi_nxt"] = {k: nxt.get(k) for k in ("day", "val", "org", "ind")}
    combine_daily(st.get("daily") or {})

    if intraday:
        for mkt, (code, name) in MARKETS.items():
            try:
                got = fetch(code)
            except Exception as e:  # noqa: BLE001
                errs.append(f"{name} {type(e).__name__}")
                continue
            if not got:
                errs.append(f"{name} 응답 없음")
                continue
            hour, foreign, *institution = got
            individual = institution[3] if len(institution) > 3 else None        # 12/5: (org, frgn_qty, org_qty, 개인)
            institution = institution[:3]
            ev = judge(st, mkt, hour, foreign, now.strftime("%H:%M:%S"))
            if institution and (institution[0] is not None or st[mkt].get("org_hour") != hour):
                st[mkt].update(org=institution[0], org_hour=hour)
            if individual is not None or st[mkt].get("ind_hour") != hour:
                st[mkt].update(ind=individual, ind_hour=hour)
            if mkt == "fut":
                if st[mkt].get("qty_hour") != hour:
                    st[mkt].update(frgn_qty=None, org_qty=None)
                for key, value in zip(("frgn_qty", "org_qty"), institution[1:]):
                    if value is not None:
                        st[mkt][key] = value
                st[mkt]["qty_hour"] = hour
            if ev and ev["kind"] == "turn_sell":
                cross = f" · 네이버 {naver_kospi_frgn:+,.0f}억" if mkt == "kospi" and naver_kospi_frgn is not None else " · 출처 NH 1곳" if mkt == "fut" else ""
                text = (f"🔄 외국인 {name} 순매도 전환({ev['n']}번째) — 오늘 누적 {ev['val']:+,.0f}억 "
                        f"(NH 집계 {ev['hour']}, 확인 {ev['at']}){cross}. 장중 잠정 집계, 사실만.")
                ev["text"] = text
                try:
                    if alert is None:
                        from tg_alert import alert as tg
                        tg("외국인 순매도 전환", f"{day}-{mkt}-{ev['n']}", text)
                    else:
                        alert("외국인 순매도 전환", f"{day}-{mkt}-{ev['n']}", text)
                except Exception:  # noqa: BLE001
                    pass
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    out = {"day": day, "src": "NH tradingStatus", "errs": errs}
    out["daily"] = st.get("daily", {})
    for mkt, (_, name) in MARKETS.items():
        m = st.get(mkt) or {}
        if m:
            out[mkt] = {"name": name, "hour": m.get("hour"), "val": m.get("val"), "org": m.get("org"), "ind": m.get("ind"), "side": m.get("side"), "at": m.get("at"),
                        **({key: m.get(key) for key in ("frgn_qty", "org_qty")} if mkt == "fut" else {}),
                        "events": [{k: e[k] for k in ("kind", "hour", "val", "n")} for e in (m.get("events") or [])[-5:]]}
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(update(alert=lambda *a: print("알림(미리 보기):", a[2])), ensure_ascii=False, indent=1))
