"""국내 장중 음봉 → 3단계 표시·단계 매수 한 단계 하향 (운영자 12/1 09:4x 'CIO 정한대로, 일단 해봐').

근거: trl-company reports/daily/cio-2026-12-01-장중음봉-단계하향.md 1·2절, decisions/pending.md 12/1 결정 줄.
판정 함수는 여기 하나뿐 — 사이트(chan.py → news.json chan 항목 intraday·stage_eff)와 자동매매(market-site long_core·kr_guard,
news.json 값을 읽음)가 같은 값을 쓴다. 수치는 data/channels.json "intraday_dn" 한 곳(코드 기본값은 같은 확정값).

규칙(확정값):
  · 종목 음봉 = 현재가가 KRX 시가 대비 −1% 이하. 10:00부터 30분마다(10:00·10:30…15:00, 판정 끝 15:20) 한 번씩 확인, 2회 연속이면 확정.
    1회만이면 '관찰 중'. 지수 레버리지 ETF(122630·233740)는 기초 지수(코스피·코스닥)로 판정, 섹터 음봉 연동 없음.
  · 섹터 음봉 = 동조 묶음(사이트 채널 그룹) 과반이 음봉 확정 + 대장(leads) 1곳 이상 음봉 확정.
  · 하향 = 표시 단계 −1(하루 한 번·한 단계, 바닥 1 — 장중 0단계 없음) + 그날 단계 매수 멈춤(buy_stop).
    보유 1단위 축소는 묻기만(종목 자신이 음봉 확정일 때, ask_ok) — 주문은 market-site kr_guard 확인 창 뒤에만.
  · 복귀 = 같은 날 시가 이상 2회 연속(섹터 하향이면 섹터 음봉도 2회 연속 풀림) → 표시만 복귀, 그날 단계 매수는 계속 멈춤.
  · 다음 날 해제: 상태는 날짜(KST)별 — 새 날 08:00 뒤 첫 계산부터 처음부터.
원래 stage(채널 3단계)는 건드리지 않는다. stage_eff 는 별도 칸(long_core stage_bought 를 지우지 않게).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

DEFAULT = {
    "on": True,
    "dn_pct": -1.0,             # KRX 시가 대비 이 % 이하 = 음봉
    "first": "10:00",           # 첫 확인
    "step_min": 30,             # 확인 간격
    "end": "15:20",             # 판정 끝(정규장)
    "confirm": 2,               # 연속 확인 수
    "restore": 2,               # 시가 위 연속 확인 수(표시 복귀)
    "floor": 1,                 # 장중 하향 바닥 단계
    "reset": "08:00",           # 다음 날 해제 시각
    "base_index": {"122630": "KOSPI", "233740": "KOSDAQ"},
    "leads": {"메모리 반도체": ["005930", "000660"]},
    "ask_sell_cap_pct": 50,     # 축소 묻기 하루 매도 한도(보유 대비 %)
    "ask_skip_loss_pct": -1.0,  # 매수가 −1% 안(0 > 손익률 ≥ −1%) 로트·보유는 축소 묻기 제외
    "ask_per_day": 1,
}
NAMES = {1: "1단계 · 하락 채널 탈출", 2: "2단계 · 강한 반등", 3: "3단계 · 상승 전환 확정"}


def conf(c: dict | None) -> dict:
    return {**DEFAULT, **((c or {}).get("intraday_dn") or {})}


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def slot_of(now: datetime, cfg: dict) -> str | None:
    """지금이 속한 확인 슬롯(10:00·10:30…). 평일 판정 시간(first~end) 밖이면 None."""
    if now.weekday() >= 5:
        return None
    m = now.hour * 60 + now.minute
    a, b, step = _hm(cfg["first"]), _hm(cfg["end"]), int(cfg["step_min"])
    if m < a or m > b:
        return None
    s = a + (m - a) // step * step
    return f"{s // 60:02d}:{s % 60:02d}"


def mark(pct: float, cfg: dict) -> str:
    return "dn" if pct <= float(cfg["dn_pct"]) else "up" if pct >= 0 else "mid"


def _run(checks: list, kind: str) -> int:
    """마지막에서부터 같은 kind 가 몇 번 연속인가."""
    n = 0
    for c in reversed(checks):
        if c[2] != kind:
            break
        n += 1
    return n


def _today(it: dict, now: datetime) -> bool:
    return bool(it.get("rows")) and it.get("day") == now.strftime("%m/%d") and bool(it["rows"][-1][1])


def apply(groups: list[dict], now: datetime, c: dict | None, state: dict) -> dict:
    """groups = chan.build 의 그룹 목록(항목 dict 를 바로 고친다). state = 이전 상태(파일에서 읽은 dict) → 새 상태를 돌려준다.
    국내(kr·kr_index) 항목에만, 인버스·표시용 그룹 제외. 각 항목에 intraday·stage_eff 를 넣는다."""
    cfg = conf(c)
    day = now.strftime("%Y-%m-%d")
    if not cfg.get("on"):
        return state
    if state.get("day") != day:
        if now.hour * 60 + now.minute < _hm(cfg["reset"]):
            return state                                   # 08:00 전: 전날 상태 그대로(새 날 계산 안 함)
        state = {"day": day, "codes": {}, "sectors": {}}
    codes, sectors = state.setdefault("codes", {}), state.setdefault("sectors", {})
    slot = slot_of(now, cfg)
    hm = now.strftime("%H:%M")
    items: dict[str, tuple[dict, dict]] = {}
    for g in groups:
        if g.get("cc") not in ("kr", "kr_index") or g.get("inverse") or g.get("display_only"):
            continue
        for it in g.get("items") or []:
            if it.get("ipo") or not _today(it, now):
                continue
            items[it["code"]] = (g, it)
    # 1) 확인 기록(슬롯마다 한 번, 그 슬롯의 첫 계산 값)
    for code, (g, it) in items.items():
        k = codes.setdefault(code, {"checks": []})
        if "base" not in k:
            k["base"] = int(it.get("stage") or 0)          # 그날 처음 본 단계(전일 종가 채널 기준) = 하향 기준
        o, px = float(it["rows"][-1][1]), float(it["px"])
        pct = (px / o - 1) * 100 if o else 0.0
        k.update(open=o, px=px, pct=round(pct, 2))
        if slot and (not k["checks"] or k["checks"][-1][0] != slot):
            k["checks"].append([slot, round(pct, 2), mark(pct, cfg)])
    basis = {code: cfg["base_index"].get(code) if cfg["base_index"].get(code) in codes else code for code in items}

    def own(code: str) -> dict:
        return codes.get(basis.get(code, code)) or {"checks": []}

    n_conf, n_rest = int(cfg["confirm"]), int(cfg["restore"])
    confirmed = {code: _run(own(code)["checks"], "dn") >= n_conf for code in items}
    # 2) 섹터 음봉: 과반 확정 + 대장 1곳 이상 확정(지수·레버리지 ETF 그룹은 섹터가 아님 — 기초 지수로만)
    sec_of: dict[str, str] = {}
    for g in groups:
        if g.get("cc") != "kr" or g.get("inverse") or g.get("display_only"):
            continue
        mem = [it["code"] for it in g.get("items") or [] if it["code"] in items and it["code"] not in cfg["base_index"]]
        if not mem:
            continue
        name = g.get("sector") or mem[0]
        leads = [x for x in (cfg["leads"].get(name) or [mem[0]]) if x in mem] or [mem[0]]
        n_dn = sum(confirmed[x] for x in mem)
        raw_dn = sum(bool(own(x)["checks"]) and own(x)["checks"][-1][2] == "dn" for x in mem)
        s = sectors.setdefault(name, {"checks": []})
        dn_now = n_dn * 2 > len(mem) and any(confirmed[x] for x in leads)
        raw_now = raw_dn * 2 > len(mem) and any(bool(own(x)["checks"]) and own(x)["checks"][-1][2] == "dn" for x in leads)
        if slot and (not s["checks"] or s["checks"][-1][0] != slot):
            s["checks"].append([slot, raw_dn, "dn" if raw_now else "ok"])
        s.update(n=len(mem), n_dn=n_dn, leads=leads, dn=dn_now or bool(s.get("dn_at") and not s.get("ok_at")))
        if dn_now and not s.get("dn_at"):
            s["dn_at"] = slot or hm
        if s.get("dn_at") and not s.get("ok_at") and _run(s["checks"], "ok") >= n_rest:
            s["ok_at"] = slot or hm
        for x in mem:
            sec_of[x] = name
    # 3) 항목별 하향·복귀
    for code, (g, it) in items.items():
        k = codes[code]
        b = own(code)
        ref = basis[code]
        sec = sec_of.get(code)
        s = sectors.get(sec) if sec else None
        sec_dn = bool(s and s.get("dn_at") and not s.get("ok_at"))
        if not k.get("dn_at"):
            if confirmed[code]:
                k.update(dn_at=b["checks"][-1][0], reason="기초 지수" if ref != code else "종목")
            elif sec_dn:
                k.update(dn_at=s["dn_at"], reason="섹터")
        if k.get("dn_at"):
            k["buy_stop"] = True                           # 하루 한 번 하향되면 그날 단계 매수 끝(복귀해도)
            if confirmed[code]:
                k["ask_ok"] = True                         # 종목(또는 기초 지수) 자신이 음봉 확정 — 축소 묻기 대상
            if not k.get("restored_at"):
                own_up = _run(b["checks"], "up") >= n_rest
                sec_ok = k.get("reason") != "섹터" or (s and s.get("ok_at"))
                if own_up and sec_ok and b["checks"][-1][0] != k["dn_at"]:
                    k["restored_at"] = b["checks"][-1][0]
        it["intraday"] = view(code, it, k, b, ref, sec, s, cfg, hm)
        it["stage_eff"] = it["intraday"]["stage_eff"]
    return state


def eff_stage(stage: int, base: int, lowered: bool, floor: int = 1) -> int:
    """표시 단계. 하향 중이면 그날 기준 단계 −1(바닥 floor), 지금 채널 단계가 더 낮으면 그 값."""
    if not lowered or base < floor:
        return stage
    return min(stage, max(floor, base - 1))


def view(code: str, it: dict, k: dict, b: dict, ref: str, sec: str | None, s: dict | None, cfg: dict, hm: str) -> dict:
    stage, base = int(it.get("stage") or 0), int(k.get("base") or 0)
    lowered = bool(k.get("dn_at")) and not k.get("restored_at")
    eff = eff_stage(stage, base, lowered, int(cfg["floor"]))
    dn_n = _run(b["checks"], "dn")
    pct = float(b.get("pct") or 0)
    slots = [x[0] for x in b["checks"][-dn_n:]] if dn_n else []
    st = "restored" if k.get("restored_at") else "lowered" if k.get("dn_at") else "watch" if dn_n >= 1 else "none"
    who = "기초 " + ("코스피" if ref == "KOSPI" else "코스닥" if ref == "KOSDAQ" else ref) + " " if ref != code else ""
    if st == "lowered":
        if k.get("reason") == "섹터" and s:
            cause = f"{sec} 섹터 음봉 {s.get('n_dn')}/{s.get('n')}·대장 포함, {k['dn_at']} 확정"
        else:
            dn_slots = [x[0] for x in b["checks"] if x[2] == "dn"]
            cause = f"{who}시가 대비 {pct:+.1f}% 음봉, {'·'.join(dn_slots[-int(cfg['confirm']):] or [k['dn_at']])} 확인"
        why = f"전일 {base}단계 → 오늘 장중 {eff}단계({cause})" if base >= 1 else f"장중 음봉 확정({cause}) · 단계 없음"
    elif st == "restored":
        why = f"장중 표시 복귀({k['restored_at']} 시가 위 {int(cfg['restore'])}회) · 그날 단계 매수 없음"
    elif st == "watch":
        why = f"장중 음봉 관찰 중({who}시가 대비 {b['checks'][-1][1]:+.1f}%, {'·'.join(slots)} {dn_n}회 · {int(cfg['confirm'])}회면 하향)"
    else:
        why = ""
    o, px = float(k.get("open") or 0), float(k.get("px") or 0)
    return {"day": it.get("day"), "open": o, "px": px, "vs_open": k.get("pct"),
            "candle": "음봉" if px < o else "양봉" if px > o else "보합",
            "basis": ref if ref != code else None, "basis_vs_open": b.get("pct") if ref != code else None,
            "checks": b["checks"][-12:], "dn_n": dn_n, "state": st, "stage_base": base, "stage_eff": eff,
            "sector": sec, "sector_dn": bool(s and s.get("dn_at") and not s.get("ok_at")),
            "lowered_at": k.get("dn_at"), "reason": k.get("reason"), "restored_at": k.get("restored_at"),
            "buy_stop": bool(k.get("buy_stop")), "ask_ok": bool(k.get("ask_ok")), "why": why}


def load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save(p: Path, d: dict) -> None:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
