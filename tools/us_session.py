"""미국 종목 세션·거래일 공통 모델 (dev-20261201-1300, 나스닥 23/5 대비).

모든 미국 시세는 아래 6개 필드를 같이 가진다(quote_fields).
  source_timestamp  원천 체결 시각(ms, UTC 기준 epoch)
  trade_date        미국 거래일 'YYYY-MM-DD' — trade_date() 하나로만 계산한다
  market_session    OVERNIGHT · PRE · REGULAR · AFTER · MAINTENANCE · CLOSED
  venue             XNAS 등 거래소 / EXCHANGE(통합시세, 거래소 미지정) / BROKER_DAY(증권사 주간거래, 블루오션 계열)
  regular_close     직전 정규장 공식 종가(등락 기준) — 오버나이트·시간외 체결로 바꾸지 않는다
  latest_price      가장 최근 체결가

거래일 규칙(나스닥 공식 nasdaq.com/23-5-trading): 동부 21:00~자정 체결은 다음 달력일 거래일, 자정~20:00 은 그날.
동부 20:00~21:00 은 업계 공통 휴지(MAINTENANCE). 휴장일 전날 밤에는 오버나이트가 없다(월요일 휴장이면 월 21:00 시작).
서머타임은 zoneinfo America/New_York 로 처리한다. 거래소 목록·시작일·휴장일은 tools/us_session.json.

채널·5일선·일봉·long_core 판정은 정규장 종가 기준 그대로다(regular_rows 로 정규장이 아직 열리지 않은 거래일 봉을 뺀다).
오버나이트 가격을 매매 판단에 쓸지는 운영자 결정 사항 — 지금은 표시만.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
KST = ZoneInfo("Asia/Seoul")
CONFIG = Path(__file__).resolve().parent / "us_session.json"

SESSIONS = ("OVERNIGHT", "PRE", "REGULAR", "AFTER", "MAINTENANCE", "CLOSED")
LABEL = {"OVERNIGHT": "오버나이트", "PRE": "프리마켓", "REGULAR": "정규장", "AFTER": "애프터마켓",
         "MAINTENANCE": "점검·휴지", "CLOSED": "휴장"}
# 예전 짧은 코드(extended.py·nh_quotes.py·news.js) ↔ 새 상태
LEGACY = {"pre": "PRE", "reg": "REGULAR", "post": "AFTER", "day": "OVERNIGHT", "overnight": "OVERNIGHT"}
TO_LEGACY = {"PRE": "pre", "REGULAR": "reg", "AFTER": "post", "OVERNIGHT": "overnight"}
# NH 해외주식 현재가 marketperiod_cls: 0 프리 · 1 정규 · 2 애프터 · 3 주간거래(증권사, 한국 낮)
NH_CODE = {"0": "PRE", "1": "REGULAR", "2": "AFTER", "3": "OVERNIGHT"}

PRE_START, REG_START, REG_END, AFTER_END = 4 * 60, 9 * 60 + 30, 16 * 60, 20 * 60


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def config(path: Path | None = None) -> dict:
    return _load(str(path or CONFIG))


def _d(x) -> date:
    return x if isinstance(x, date) and not isinstance(x, datetime) else date.fromisoformat(str(x)[:10])


def is_trading_day(d, cfg: dict | None = None) -> bool:
    d = _d(d)
    return d.weekday() < 5 and d.isoformat() not in set((cfg or config())["holidays"])


def next_trading_day(d, cfg: dict | None = None) -> date:
    d = _d(d) + timedelta(days=1)
    while not is_trading_day(d, cfg):
        d += timedelta(days=1)
    return d


def prev_trading_day(d, cfg: dict | None = None) -> date:
    d = _d(d) - timedelta(days=1)
    while not is_trading_day(d, cfg):
        d -= timedelta(days=1)
    return d


def regular_close_minute(d, cfg: dict | None = None) -> int:
    """정규장 마감(동부 분). 조기 마감일은 13:00 = 780."""
    e = (cfg or config()).get("early_close", {}).get(_d(d).isoformat())
    return _hm(e) if e else REG_END


def after_end_minute(d, cfg: dict | None = None) -> int:
    cfg = cfg or config()
    return _hm(cfg.get("early_close_after_end", "17:00")) if regular_close_minute(d, cfg) != REG_END else AFTER_END


def _ny(ts) -> datetime:
    """ts: epoch 초·ms 또는 datetime(시간대 필수)."""
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            raise ValueError("timezone-aware datetime required")
        return ts.astimezone(NY)
    t = float(ts)
    if t > 1e11:                       # ms
        t /= 1000
    return datetime.fromtimestamp(t, NY)


def overnight_venues(ts, cfg: dict | None = None) -> list[str]:
    """그 시각에 오버나이트를 연 거래소(설정의 overnight_from 이 지난 곳)."""
    cfg = cfg or config()
    t = _ny(ts)
    out = []
    for code, v in (cfg.get("venues") or {}).items():
        f = v.get("overnight_from")
        if f and t >= datetime.fromisoformat(f).replace(tzinfo=NY):
            out.append(code)
    return out


def trade_date(ts, cfg: dict | None = None) -> date:
    """미국 거래일(동부 21:00 이후 체결은 다음 거래일). 휴장·주말 시각이면 다음 거래일.
    20:00~21:00(휴지) 은 다음 거래일로 센다 — 그 시간 체결은 없고, 화면은 다음 거래일 준비 상태로 본다."""
    cfg = cfg or config()
    t = _ny(ts)
    d = t.date()
    if t.hour * 60 + t.minute >= AFTER_END:
        d += timedelta(days=1)
    while not is_trading_day(d, cfg):
        d += timedelta(days=1)
    return d


def market_session(ts, cfg: dict | None = None) -> str:
    """거래소 기준 지금 세션(6종). 오버나이트는 설정에서 시작일이 지난 거래소가 하나라도 있을 때만."""
    cfg = cfg or config()
    t = _ny(ts)
    d, m = t.date(), t.hour * 60 + t.minute
    on = bool(overnight_venues(t, cfg))
    ov = cfg.get("overnight") or {}
    o_start, o_end = _hm(ov.get("start_et", "21:00")), _hm(ov.get("end_et", "03:55"))
    today, tomorrow = is_trading_day(d, cfg), is_trading_day(d + timedelta(days=1), cfg)
    if today:
        close = regular_close_minute(d, cfg)
        if PRE_START <= m < REG_START:
            return "PRE"
        if REG_START <= m < close:
            return "REGULAR"
        if close <= m < after_end_minute(d, cfg):
            return "AFTER"
        if on and m < o_end:
            return "OVERNIGHT"                     # 전날 21:00 에 시작한 이 거래일 세션
        if on and o_end <= m < PRE_START:
            return "MAINTENANCE"                   # 03:55~04:00 전환
    if on and tomorrow and m >= o_start:
        return "OVERNIGHT"                         # 다음 거래일 세션(일요일 밤·휴장일 밤 포함)
    if on and today and tomorrow and AFTER_END <= m < o_start:
        return "MAINTENANCE"                       # 20:00~21:00 업계 공통 휴지
    return "CLOSED"


def last_regular_date(ts, cfg: dict | None = None) -> date:
    """그 시각까지 정규장이 열린(09:30 이 지난) 마지막 거래일. 일봉·5일선·채널의 마지막 날짜 상한."""
    cfg = cfg or config()
    t = _ny(ts)
    d = t.date()
    if is_trading_day(d, cfg) and t.hour * 60 + t.minute >= REG_START:
        return d
    return prev_trading_day(d, cfg)


def last_completed_regular_date(ts, cfg: dict | None = None) -> date:
    """Last completed regular session, not the Korean calendar day or current partial US session."""
    cfg = cfg or config()
    t = _ny(ts)
    d = t.date()
    if is_trading_day(d, cfg) and t.hour * 60 + t.minute >= regular_close_minute(d, cfg):
        return d
    return prev_trading_day(d, cfg)


def regular_rows(rows: list, ts, cfg: dict | None = None, key=lambda r: r[0]) -> list:
    """일봉 목록에서 정규장이 아직 열리지 않은 거래일 봉(오버나이트·프리마켓 체결로 생긴 봉)을 뺀다.
    날짜 키는 'MM/DD'·'YYYY-MM-DD'·'YYYYMMDD' 모두 받는다. MM/DD 는 ts 기준 연도(12→01 넘어감 처리)."""
    lim = last_regular_date(ts, cfg)
    t = _ny(ts).date()
    out = []
    for r in rows:
        k = str(key(r)).strip()
        try:
            if len(k) == 5 and k[2] == "/":
                d = date(t.year, int(k[:2]), int(k[3:]))
                if d > t + timedelta(days=180):
                    d = date(t.year - 1, d.month, d.day)
            elif len(k) == 8 and k.isdigit():
                d = date(int(k[:4]), int(k[4:6]), int(k[6:]))
            else:
                d = date.fromisoformat(k[:10])
        except ValueError:
            out.append(r)
            continue
        if d <= lim:
            out.append(r)
    return out


def venue_name(venue: str | None, cfg: dict | None = None) -> str:
    cfg = cfg or config()
    if not venue:
        return ""
    v = (cfg.get("venues") or {}).get(venue) or (cfg.get("broker_venues") or {}).get(venue)
    return v["name"] if v else ("통합시세" if venue == "EXCHANGE" else venue)


def quote_fields(*, ts, latest_price, regular_close, session: str | None = None, venue: str | None = None,
                 volume: float | None = None, cfg: dict | None = None) -> dict:
    """공통 시세 모델 6개 필드(+ 화면용 라벨). session 은 원천이 알려 준 값이 있으면 그것, 없으면 시각으로 계산."""
    cfg = cfg or config()
    t = _ny(ts)
    sess = session or market_session(t, cfg)
    if venue is None:
        venue = "EXCHANGE"
        if sess == "OVERNIGHT":
            vs = overnight_venues(t, cfg)
            venue = vs[0] if len(vs) == 1 else "EXCHANGE"
    out = {"source_timestamp": int(t.timestamp() * 1000), "trade_date": trade_date(t, cfg).isoformat(),
           "market_session": sess, "venue": venue, "venue_name": venue_name(venue, cfg),
           "regular_close": round(float(regular_close), 4) if regular_close else None,
           "latest_price": round(float(latest_price), 4) if latest_price else None,
           "session_label": LABEL.get(sess, sess),
           "kst": t.astimezone(KST).strftime("%H:%M")}
    if volume is not None and volume >= 0:
        out["session_volume"] = volume
    return out


def from_nh(o: dict, now: float, cfg: dict | None = None) -> dict | None:
    """NH /gbstock/quote/v1/current Output_0 → 공통 모델. 코드 3(주간거래)은 OVERNIGHT · venue BROKER_DAY.
    체결 시각 = trade_date+quote_time(동부). 오버나이트 21:00~자정 체결은 다음 날짜가 붙을 수 있어 하루 빼서 맞춘다."""
    sess = NH_CODE.get(str(o.get("marketperiod_cls")))
    try:
        px, base = float(o.get("trdprc") or 0), float(o.get("normal_trdprc") or o.get("base_prc") or 0)
    except (TypeError, ValueError):
        return None
    if not sess or px <= 0 or base <= 0:
        return None
    t = nh_time(o, now)
    vol = None
    try:
        if sess != "REGULAR" and o.get("acvol") is not None and o.get("normal_acvol") is not None:
            vol = max(0.0, float(o["acvol"]) - float(o["normal_acvol"]))
    except (TypeError, ValueError):
        vol = None
    return quote_fields(ts=t, latest_price=px, regular_close=base, session=sess,
                        venue="BROKER_DAY" if str(o.get("marketperiod_cls")) == "3" else None, volume=vol, cfg=cfg)


def nh_time(o: dict, now: float) -> float:
    """NH trade_date+quote_time(동부) → epoch 초. 미래(오버나이트 다음 날짜 표기)면 하루 빼고, 그래도 안 맞으면 조회 시각."""
    try:
        t = datetime.strptime(f"{o['trade_date']}{o['quote_time']}", "%Y%m%d%H%M%S").replace(tzinfo=NY)
    except Exception:  # noqa: BLE001
        return now
    for cand in (t, t - timedelta(days=1)):
        x = cand.timestamp()
        if now - 12 * 3600 < x <= now + 120:
            return x
    # 12/7 CTO: 주간거래(cls 3)의 trade_date 는 '직전 정규장 날짜'라 주말을 건넌 월요일 세션(일 21:00 ET~)에는
    # 금요일 날짜에 일요일 밤 시각이 붙어 온다(예: 20261204 + 234458 = 실제 12/6 23:44:58 ET). 지금 오버나이트 세션일 때만,
    # 날짜를 앞으로 옮겨 지금 세션(같은 거래일·오버나이트) 안에 드는 시각을 찾는다. 주말·휴장 시각엔 적용하지 않는다.
    if str(o.get("marketperiod_cls")) == "3" and market_session(now) == "OVERNIGHT":
        td = trade_date(now)
        for k in range(1, 5):
            x = (t + timedelta(days=k)).timestamp()
            if x <= now + 120 and market_session(x) == "OVERNIGHT" and trade_date(x) == td:
                return x
    # 12/7 CTO: 주말·휴장에 NH 는 직전 세션(금요일 애프터) 마지막 체결을 준다. 예전엔 조회 시각으로 바꿔 '지금 체결'처럼 보였다
    # → 원천 체결 시각을 그대로 돌려줘 stale 로 표시되게 한다(미래 표기만 하루 빼서 맞춤).
    for cand in (t, t - timedelta(days=1)):
        if cand.timestamp() <= now + 120:
            return cand.timestamp()
    return now


def from_yahoo_bar(t: float, px: float, regular_close: float, yahoo_sess: str | None, volume: float | None = None,
                   cfg: dict | None = None) -> dict:
    """야후 1분봉 마지막 체결 → 공통 모델. 야후 pre/post 기간 밖이면 시각으로 계산(오버나이트 봉이 '애프터'로 잘못 붙지 않게)."""
    cfg = cfg or config()
    calc = market_session(t, cfg)
    sess = calc if calc in ("OVERNIGHT", "MAINTENANCE") else (LEGACY.get(yahoo_sess or "") or calc)
    return quote_fields(ts=t, latest_price=px, regular_close=regular_close, session=sess, volume=volume, cfg=cfg)


def from_kb(o: dict, now: float, cfg: dict | None = None) -> dict | None:
    """KB GSS10030(kb_tool.nh_us_current 가 NH 모양으로 바꾼 Output_0) → 공통 모델.
    KB 응답에는 세션 코드가 없어 체결 시각으로 세션을 계산하고 venue = EXCHANGE(krx_cd NAS·NYS·AMX). 오버나이트 체결 제공 여부는 12/7 이후 확인."""
    try:
        px, base = float(o.get("trdprc") or 0), float(o.get("base_prc") or o.get("close_prc") or 0)
    except (TypeError, ValueError):
        return None
    if px <= 0 or base <= 0:
        return None
    t = nh_time(o, now)
    return quote_fields(ts=t, latest_price=px, regular_close=base, venue="EXCHANGE", cfg=cfg)


# 한투 해외주식 거래소 코드: NAS·NYS·AMS = 거래소(정규·프리·애프터), BAQ·BAY·BAA = 주간거래(증권사, 한투 공개 API 문서 기준 — 이 저장소에서 아직 호출 안 함)
KIS_DAY_EXCD = ("BAQ", "BAY", "BAA")


def from_kis(excd: str, ts, px: float, regular_close: float, cfg: dict | None = None) -> dict:
    day = str(excd).upper() in KIS_DAY_EXCD
    return quote_fields(ts=ts, latest_price=px, regular_close=regular_close, session="OVERNIGHT" if day else None,
                        venue="BROKER_DAY" if day else None, cfg=cfg)


def now_state(now: float | None = None, cfg: dict | None = None) -> dict:
    """화면 머리말용: 지금 세션·거래일·오버나이트 연 거래소."""
    import time
    now = time.time() if now is None else now
    s = market_session(now, cfg)
    return {"market_session": s, "session_label": LABEL[s], "trade_date": trade_date(now, cfg).isoformat(),
            "overnight_venues": overnight_venues(now, cfg), "at": int(now * 1000)}


if __name__ == "__main__":
    import sys
    import time
    sys.stdout.reconfigure(encoding="utf-8")
    print(now_state(time.time()))
