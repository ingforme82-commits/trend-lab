"""📐 추세 판단 — 종목별 하락 채널·5일선·실시간 캔들 모양(운영자 11/17). 사이트 맨 위 '추세 판단' 칸(news.json 'chan').

  python tools/chan.py        # 지금 계산 결과(확인용)

- 설정: data/channels.json (종목 묶음·채널 기준 날짜 구간·판단 기준 문장)
- 일봉: 한국 = 한투 일봉(FHKST03010100, 하루 한 번), 미국·일본 = 야후 일봉 + 최근 5일 시간봉(야후 일봉의 마지막 날 누락 보완)
- 실시간 캔들: 한국 = 한투 현재가(시가·고가·저가·현재가, 09:00 이후), 미국·일본 = 야후 시간봉으로 오늘 봉을 다시 만든다(1분 캐시)
- 상태: 채널 안 / 상단 근접(다음 거래일 상단까지 3% 안) / 채널 위·5일선 아래(돌파 미확인) / 돌파 시도(장중 상단 +1%·5일선 위) /
        돌파 확인(종가 상단 +1%·5일선 위) / 하단 이탈
- 캔들: 장대양봉·장대음봉·망치형(아래꼬리)·윗꼬리·도지·양봉·음봉 — 오늘(진행 중) 봉 기준
- 넥장(NXT, 11/18 운영자 "추세판단 업데이트"): 한국 종목은 08:00~08:50 프리·15:30 이후 애프터 체결가로 '넥장 기준' 위치를 따로 계산한다
        (it['nxt']). 거래소(KRX) 일봉·상태·5일선 시그널은 그대로 두고 섞지 않는다. 출처 = 네이버 NXT 실시간(체결 시각 오늘인 것만).
- 통합/시간외 차트: session_chan.py가 화면용 display를 만든다. 국내 오늘 KRX+NXT 통합 OHLC, 미국 프리+정규+애프터 1분봉을 날짜별 통합하고 확보 이력을 유지. 정규장 상태·주문용 signals는 보존한다.
- 기록: 상태·눈에 띄는 캔들이 바뀌면 state_dir/chan_log.json 에 쌓고 최근 것을 사이트 '기록'에 보여 준다
사실과 숫자만 계산한다. 매수·매도 권유가 아니다. 키·토큰은 출력하지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402
import us_session  # noqa: E402  12/1 dev-20261201-1300 미국 세션·거래일 공통

KST = timezone(timedelta(hours=9))
CONF = ROOT / "data" / "channels.json"
DAILY = keystore.state_dir() / "chan_daily.json"
LIVE = keystore.state_dir() / "chan_live.json"
LOG = keystore.state_dir() / "chan_log.json"
KRX_CLOSED = {"2026-12-25", "2026-12-31", "2027-01-01"}   # 12/26: 평일 휴장 — 증권사가 직전 거래일 값을 돌려줘 가짜 오늘 봉이 생겼다(12/25). 새해 휴장일은 KRX 공지로 더한다
NBARS = 45
NBARS_MAX = 75                                          # 12/26: 고정 기준점이 45봉보다 오래되면 여기까지 늘려 선을 그대로 유지
UA = {"User-Agent": "Mozilla/5.0"}
INDEX_META: dict[str, dict] = {}
ODD: dict[str, list[str]] = {}                         # 종목별 비정상 일봉 날짜(odd_bars) — 채널 기준점·접촉 후보에서 뺌
ERRS: list[str] = []                                   # 이번 계산에서 빠진 종목·대체 경로(사이트 데이터 'errs' 로 보임)


def _n(v) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


# ── 순수 함수(tests/test_chan.py) ──
def candle(o: float, h: float, l: float, c: float, prev: float) -> dict:
    """오늘 봉 모양. 몸통·꼬리 비율과 전일 대비 크기로 이름을 붙인다."""
    rng = h - l
    if rng <= 0 or not o:
        return {"name": "보합", "kind": "flat"}
    body = abs(c - o); upw = h - max(o, c); low = min(o, c) - l
    big = prev and body / prev >= 0.03
    if low >= 2 * body and low >= 0.6 * rng and upw <= 0.2 * rng:     # 꼬리 판정이 먼저(몸통이 작아도 한쪽 꼬리가 길면 망치·윗꼬리)
        name, kind = "망치형 — 아래꼬리(저가 매수 유입)", "hammer"
    elif upw >= 2 * body and upw >= 0.6 * rng and low <= 0.2 * rng:
        name, kind = "윗꼬리 — 위에서 매도", "shoot"
    elif body / rng <= 0.1:
        name, kind = "도지 — 방향 탐색", "doji"
    elif big and body / rng >= 0.6:
        name, kind = ("장대양봉" if c > o else "장대음봉"), ("bigup" if c > o else "bigdn")
    else:
        name, kind = ("양봉" if c > o else "음봉"), ("up" if c > o else "dn")
    return {"name": name, "kind": kind, "body": round(body / rng * 100), "upw": round(upw / rng * 100), "low": round(low / rng * 100),
            "vs_open": round((c / o - 1) * 100, 2)}


def levels(rows: list[list], px: float, k: int = 2, exclude_days: list | None = None) -> dict:
    """가장 최근 아직 돌파/이탈되지 않은 전고점·전저점(화면과 동일)."""
    n = len(rows); odd = _odd_idx(rows, {"exclude_days": exclude_days})
    res = sup = None
    max_after, min_after = -float("inf"), float("inf")
    for i in range(n-1, max(k-1,n-81), -1):
        if i in odd:
            continue
        h,l = rows[i][2:4]
        if i <= n-1-k and i >= k:
            win = [j for j in range(i-k,i+k+1) if j!=i and j not in odd]
            if not res and h > px and h > max_after and win and all(rows[j][2] <= h for j in win):
                res = i,h
            if not sup and l < px and l < min_after and win and all(rows[j][3] >= l for j in win):
                sup = i,l
        max_after, min_after = max(max_after,h), min(min_after,l)
    return {"res_h": res[1] if res else None, "res_day": rows[res[0]][0] if res else None,
            "sup_h": sup[1] if sup else None, "sup_day": rows[sup[0]][0] if sup else None}


def swing_levels(rows: list[list], side: int = 2, window: int = 40, n: int = 2, spacing: int = 3,
                 exclude_days: list | None = None) -> dict:
    """11/30 티켓(레버리지·인버스 화면): 가까운 전저점·전고점 수평선 = 최근 window 봉의 스윙 저점·고점(좌우 side 봉보다 낮/높음) 중
    가장 최근 n 개(최신 먼저). 마지막 봉(판정 대상)은 후보에서 빼고, 오른쪽 이웃은 있는 만큼만 본다. 가까운 두 스윙(spacing 봉 미만)은 더 극단 값 하나로."""
    last = len(rows) - 2
    first = max(side, last - window + 1)

    odd = _odd_idx(rows, {"exclude_days": exclude_days})   # 11/30 2차: 비정상 봉은 전고점·전저점 후보·이웃 비교에서 뺀다

    def piv(k, up):
        out = []
        for i in range(first, last + 1):
            if i in odd:
                continue
            nb = [rows[j][k] for j in range(i - side, min(len(rows), i + 1 + side)) if j != i and j not in odd]
            if nb and (all(rows[i][k] >= v for v in nb) if up else all(rows[i][k] <= v for v in nb)):
                if out and i - out[-1] < spacing:
                    if (rows[i][k] > rows[out[-1]][k]) if up else (rows[i][k] < rows[out[-1]][k]):
                        out[-1] = i
                    continue
                out.append(i)
        return [[rows[i][0], rows[i][k]] for i in out[::-1][:n]]
    return {"lows": piv(3, False), "highs": piv(2, True)}


def res_gap(ch: dict, px: float) -> float:
    """다음 거래일 채널 상단과 수평 저항(전고점) 중 더 높은 쪽까지 거리(%). 운영자 11/19: 상단은 채널 저항·전고점을 같이 본다."""
    g = ch["gap_next"]
    if ch.get("res_h"):
        g = max(g, (ch["res_h"] / px - 1) * 100)
    return g


def channel(rows: list[list], anchors: dict, contact_rules: dict | None = None,
            *, last_closed: bool = False) -> dict | None:
    """기존 하락 구간의 두 기준점으로 선을 고정하고 추가 접촉 횟수만 표시."""
    from channel_fit import anchored_side
    rules = contact_rules or {}
    tolerance = float(rules.get("tolerance_pct", 0.75))
    spacing = int(rules.get("min_spacing_bars", 3))
    required = 2
    dates = [r[0] for r in rows]
    high = [r[2] for r in rows]
    low = [r[3] for r in rows]
    # 마지막 봉은 돌파·이탈을 검사할 대상이므로 마감 여부와 무관하게 선 계산에서 제외한다.
    last = len(rows) - 2
    odd = _odd_idx(rows, rules)                           # 11/30 2차: 비정상 봉(odd_bars)은 기준점·접촉 후보에서 뺀다

    def seed(values, window, choose):
        eligible = [i for i in range(last + 1) if window[0] <= dates[i] <= window[1] and i not in odd]
        return choose(eligible, key=lambda i: values[i]) if eligible else None

    h1, l1 = seed(high, anchors["hi1"], max), seed(low, anchors["lo1"], min)
    if h1 is None or l1 is None:
        return None
    kwargs = dict(tolerance_pct=tolerance, min_spacing=spacing, exclude=odd)
    upper = anchored_side(high, dates, h1, anchors["hi2"][0], last, True,
                          second_end=anchors["hi2"][1], **kwargs)
    lower = anchored_side(low, dates, l1, anchors["lo2"][0], last, False,
                          second_end=anchors["lo2"][1], **kwargs)
    if not upper or not lower:
        return None
    up = lambda i: upper["slope"] * i + upper["intercept"]
    lo = lambda i: lower["slope"] * i + lower["intercept"]
    n = len(rows) - 1
    px = rows[n][4]
    width_valid = all(up(i) > lo(i) > 0 for i in range(max(upper["start"], lower["start"]), n + 2))
    reset_why = slope_reset_why(upper["slope"], lower["slope"])
    max_w = rules.get("max_width_reset")                  # 운영자 컨펌 전 후보(기본 끔): 폭이 현재가의 이 비율을 넘으면 재설정 필요
    if not reset_why and max_w and px > 0 and (up(n) - lo(n)) / px > float(max_w):
        reset_why = f"폭 과대(현재가의 {(up(n) - lo(n)) / px * 100:.0f}%)"
    verified = upper["verified"] and lower["verified"] and width_valid and not reset_why
    closes = [r[4] for r in rows]
    return {"hi": upper["touches"], "lo": lower["touches"],
            "hi_anchors": upper["anchors"], "lo_anchors": lower["anchors"],
            **channel_shape(up, lo, max(upper["start"], lower["start"]), n),
            "upper_start": upper["start"], "lower_start": lower["start"],
            "su": upper["slope"], "sl": lower["slope"],
            "up_now": up(n), "lo_now": lo(n), "up_next": up(n + 1), "lo_next": lo(n + 1),
            "pos": (px - lo(n)) / (up(n) - lo(n)) * 100 if up(n) > lo(n) else None,
            "ma5": sum(closes[-5:]) / min(5, len(closes)), "gap_next": (up(n + 1) / px - 1) * 100,
            "dd": (px / high[h1] - 1) * 100, "peak": high[h1], "peak_day": dates[h1],
            "upper_touch_count": len(upper["touches"]), "lower_touch_count": len(lower["touches"]),
            "upper_verified": upper["verified"], "lower_verified": lower["verified"],
            "upper_reinforced": len(upper["touches"]) >= 3, "lower_reinforced": len(lower["touches"]) >= 3,
            "line_method": "fixed_two_anchor",
            "channel_reset": bool(reset_why), **({"reset_why": reset_why} if reset_why else {}),
            "channel_valid": verified, "channel_width_valid": width_valid,
            "touch_tolerance_pct": tolerance, "touch_min_spacing": spacing, "touch_required": required,
            "touch_lookback_bars": len(rows),
            "upper_overlap_pct": upper["max_overlap_pct"], "lower_overlap_pct": lower["max_overlap_pct"],
            **levels(rows, px, exclude_days=rules.get("exclude_days"))}


def _odd_idx(rows: list[list], rules: dict | None) -> frozenset:
    days = set((rules or {}).get("exclude_days") or ())
    return frozenset(i for i, r in enumerate(rows) if r[0] in days) if days else frozenset()


ODD_VOL_RATIO = 0.5                                       # 거래량이 직전 20봉 중앙값의 50% 미만(데이터 품질 기준 — 매매 수치 아님, 00663L 11/24 = 0.33)


def odd_bars(rows: list[list], vols: list, ratio: float = ODD_VOL_RATIO, look: int = 20) -> list[str]:
    """11/30 운영자 "가권 2배·fubon 2배 상단 채널선 이상" (티켓 dev-20261130-2300 2차): 하루 종일 한 값에 묶인 봉
    (시가=종가=고가 또는 시가=종가=저가, 고저폭 1% 이하)이면서 거래량이 직전 look 봉 중앙값의 ratio 미만(또는 0·없음)인 봉의 날짜.
    예: 대만 11/24 일괄 상한가 고정봉(00675L 226.65 거래량 66.9만 vs 평소 570만~2,500만). 봉은 지우지 않고(종가·5일선은 그대로)
    채널 기준점·접촉·전고점/전저점 후보에서만 뺀다 — 실제 거래일일 수 있어서."""
    out = []
    for i, r in enumerate(rows):
        _, o, h, l, c = r[:5]
        if not c or (h - l) / c > 0.01 or not (o == c and (o == h or o == l)):
            continue
        prev = sorted(v for v in vols[max(0, i - look):i] if v)
        v = vols[i] if i < len(vols) else None
        if not v or (prev and v < prev[len(prev) // 2] * ratio):
            out.append(r[0])
    return out


def slope_reset_why(su: float, sl: float) -> str | None:
    """11/30 운영자 승인(티켓 dev-20261130-2300): 하락 채널은 상단·하단 기울기가 둘 다 0 이하(상승 채널·인버스 거울은 둘 다 0 이상).
    두 선 기울기 부호가 반대면 채널이 아니라 쐐기(하단 상승·상단 하락)·확산(상단 상승·하단 하락) → 억지로 그리지 않고 '채널 재설정 필요'."""
    if su < 0 < sl:
        return "쐐기(상단 하락·하단 상승)"
    if sl < 0 < su:
        return "확산(상단 상승·하단 하락)"
    return None


def channel_shape(up, lo, start: int, n: int, band: float = 0.25) -> dict:
    """11/30 운영자 "채널은 평행이 좋다 · 평행이 안 되면 따로 설명": 상단·하단은 각자 기준점 두 개로 그어 기울기가 다를 수 있다.
    두 선이 함께 시작한 봉의 채널 폭 대비 지금 폭(width_ratio)으로 평행(±25% 안)·수렴형·확산형을 나눈다.
    기울기는 지금 채널 중간값 대비 하루(봉) 변화율(%)."""
    w0, w1 = up(start) - lo(start), up(n) - lo(n)
    mid = (up(n) + lo(n)) / 2
    su = (up(n) - up(n - 1)) / mid * 100 if mid > 0 else None
    sl = (lo(n) - lo(n - 1)) / mid * 100 if mid > 0 else None
    if not (w0 > 0 and w1 > 0):
        return {"shape": None, "width_ratio": None, "su_pct": su, "sl_pct": sl}
    r = w1 / w0
    shape = "parallel" if 1 - band <= r <= 1 / (1 - band) else ("converging" if r < 1 else "widening")
    return {"shape": shape, "width_ratio": round(r, 3),
            "su_pct": round(su, 3) if su is not None else None, "sl_pct": round(sl, 3) if sl is not None else None}


def swing_anchors(rows: list[list], window: int = 30, spacing: int = 3, side: int = 2,
                  lo_spacing: int | None = None, exclude: frozenset | set = frozenset()) -> dict | None:
    """11/28 운영자 "중국·홍콩 추세선 2점씩 잘 연결": 종목 일봉 최근 window 봉에서 채널 기준점 날짜를 고른다(종목별 anchors 용).
    상단: 가장 높은 스윙 고점 뒤에 스윙 고점이 또 있으면 (최고점 → 뒤 고점, 하락·횡보), 없으면 (바로 앞 스윙 고점 → 최고점, 상승).
    하단: 가장 낮은 스윙 저점 기준 같은 방식. 스윙 = 좌우 side 봉보다 높/낮음. 마지막 봉은 판정 대상이라 제외."""
    last = len(rows) - 2
    first = max(side, last - window + 1)
    if last - first < 2 * spacing + 2:
        return None
    dates = [r[0] for r in rows]

    def piv(vals, up):
        out = []
        for i in range(first, last - side + 1):
            if i in exclude:                              # 11/30 2차: 비정상 봉은 기준점 후보·이웃 비교에서 뺀다
                continue
            nb = [vals[j] for j in range(i - side, min(len(vals), i + 1 + side)) if j != i and j not in exclude]
            if all(vals[i] >= v for v in nb) if up else all(vals[i] <= v for v in nb):
                if not out or i - out[-1] >= spacing:
                    out.append(i)
                elif (vals[i] > vals[out[-1]]) if up else (vals[i] < vals[out[-1]]):
                    out[-1] = i
        return out

    def pick(vals, up):
        ps = piv(vals, up)
        if len(ps) < 2:
            return None
        gap = spacing if up or lo_spacing is None else max(spacing, int(lo_spacing))   # 저점 두 기준점 최소 간격(운영자 컨펌 전 기본 = spacing)
        ext = (max if up else min)(ps, key=lambda i: vals[i])
        later = [i for i in ps if i - ext >= gap]
        if later:
            return ext, later[0]
        earlier = [i for i in ps if ext - i >= gap]
        return (earlier[-1], ext) if earlier else None
    hp, lp = pick([r[2] for r in rows], True), pick([r[3] for r in rows], False)
    if not hp or not lp:
        return None
    return {"hi1": [dates[hp[0]], dates[hp[0]]], "hi2": [dates[hp[1]], dates[last]],
            "lo1": [dates[lp[0]], dates[lp[0]]], "lo2": [dates[lp[1]], dates[last]]}


def best_anchors(rows: list[list], contact_rules: dict | None = None, window: int = 40, spacing: int = 3, side: int = 2,
                 max_width: float = 0.40) -> dict | None:
    """swing_anchors 보완: 최근 window 봉의 스윙 고점·저점을 첫 점 후보로 놓고, 채널 폭이 유효(교차·음수 없음)하면서
    두 선 기울기(가격 대비)가 가장 비슷한 조합을 고른다 — 한쪽 선만 가팔라 벌어지는 채널을 피함. 선이 짧으면 감점."""
    rules = contact_rules or {}
    lo_gap = max(spacing, int(rules.get("anchor_min_gap_lo") or spacing))   # 11/30 티켓: 저점 두 기준점 최소 간격 N봉 — 운영자 컨펌 전 기본 = spacing(현재 동작)
    odd = _odd_idx(rows, rules)
    base = swing_anchors(rows, window, spacing, side, lo_gap, odd)
    last = len(rows) - 2
    first = max(side, last - window + 1)
    dates = [r[0] for r in rows]

    def piv(k, up):
        vals = [r[k] for r in rows]
        gap = spacing if up else lo_gap
        def ok(i):
            nb = [vals[j] for j in range(i - side, min(len(vals), i + 1 + side)) if j != i and j not in odd]
            return all(vals[i] >= v for v in nb) if up else all(vals[i] <= v for v in nb)
        return [i for i in range(first, last - gap + 1) if i not in odd and ok(i)]
    px = rows[-1][4]
    best, best_score = None, None
    if base:
        ch = channel(rows, base, contact_rules)
        if ch and not ch.get("channel_reset"):              # 11/30: 쐐기·확산(기울기 부호 반대) 기준점은 쓰지 않는다
            best = base
        if ch and ch["channel_width_valid"] and not ch.get("channel_reset"):
            w = (ch["up_now"] - ch["lo_now"]) / px
            best_score = abs(ch["su"] - ch["sl"]) / px * 100 + w * 2 + (100 if w > max_width else 0)
    for h in piv(2, True):
        for l in piv(3, False):
            a = {"hi1": [dates[h], dates[h]], "hi2": [dates[h + spacing], dates[last]],
                 "lo1": [dates[l], dates[l]], "lo2": [dates[l + lo_gap], dates[last]]}
            ch = channel(rows, a, contact_rules)
            if not ch or not ch["channel_width_valid"] or not ch["lo_now"] > 0 or ch.get("channel_reset"):
                continue
            short = max(0, 12 - (last - min(h, l))) * 0.05      # 12봉보다 짧은 선은 감점
            w = (ch["up_now"] - ch["lo_now"]) / px                # 11/28: 폭이 현재가의 40% 넘는 채널은 뒤로(AMD·MRVL 등 너무 벌어진 선)
            sc = abs(ch["su"] - ch["sl"]) / px * 100 + short + w * 2 + (100 if w > max_width else 0)
            if best_score is None or sc < best_score - 0.05:
                best, best_score = a, sc
    return best


def reviewed_anchors(rows: list[list], rules: dict | None = None, *, after: int = 0,
                     prefer: dict | None = None) -> dict | None:
    """검증된 좌우 3개 마감봉 스윙만 사용. 두 점 사이 관통·역방향·폭 과대 금지.
    이미 검증된 기준점은 가능한 유지하고, 확정 사건 뒤 새 기준선을 검토할 때는 after 사용."""
    rules = rules or {}
    odd = _odd_idx(rows, rules)
    end = len(rows) - 2  # 진행 여부와 무관하게 최근 봉은 새 기준점 후보에서 제외
    start = max(3, end - 39, after)
    days = [r[0] for r in rows]
    spacing = int(rules.get("min_spacing_bars", 3))
    lo_gap = max(spacing, int(rules.get("anchor_min_gap_lo", spacing)))
    tol = float(rules.get("tolerance_pct", .75))

    def pairs(col, upper, gap):
        piv = [i for i in range(start, end - 2)
               if i not in odd and all(j not in odd for j in range(i-3, i+4))
               and all((rows[i][col] >= rows[j][col] if upper else rows[i][col] <= rows[j][col])
                       for j in range(i-3, i+4) if j != i)
               and any(rows[i][col] != rows[j][col] for j in range(i-3, i+4) if j != i)]
        out = []
        for i in piv:
            for j in piv:
                if j-i < gap:
                    continue
                a, b = rows[i][col], rows[j][col]
                slope = (b-a)/(j-i)
                if all(k in odd or (a+slope*(k-i)>0 and
                       ((rows[k][col]/(a+slope*(k-i))-1) if upper else (1-rows[k][col]/(a+slope*(k-i))))*100 <= tol+1e-8)
                       for k in range(i,j+1)):
                    out.append((i,j))
        return out

    px = rows[-1][4]
    best = None
    for h1,h2 in pairs(2,True,spacing):
        for l1,l2 in pairs(3,False,lo_gap):
            a = {key:[days[i],days[i]] for key,i in
                 (("hi1",h1),("hi2",h2),("lo1",l1),("lo2",l2))}
            ch = channel(rows,a,rules)
            if not ch or not ch["channel_valid"]:
                continue
            width = (ch["up_now"]-ch["lo_now"])/px
            # 검증된 기존 한쪽 기준을 살릴 수 있으면 우선. 그 다음 최근성·기울기·폭.
            keep = 0
            if prefer:
                for key in ("hi1","hi2","lo1","lo2"):
                    if prefer[key][0] <= a[key][0] <= prefer[key][1]:
                        keep += 1
            score = (-keep, abs(ch["su"]-ch["sl"])/px*100 + width*2 +
                     (end-min(h2,l2))*.08 + max(0,12-min(h2-h1,l2-l1))*.02)
            if best is None or score < best[0]:
                best = score,a
    return best[1] if best else None


ANCHOR_STATE = keystore.state_dir() / "chan_anchors.json"


def auto_anchors(code: str, rows: list[list], c: dict, today: str | None = None, rules: dict | None = None) -> dict | None:
    """11/28 운영자: 종목별 기준점(anchors_by_code)은 일주일마다 자동으로 다시 골라 최신화, 필요하면 며칠 내로도.
    channels.json anchors_auto = {"refresh_days": 7, "set": "YYYY-MM-DD"(저장 기준점을 고른 날), "reset": "YYYY-MM-DD"(이 날짜 이후 강제 갱신)}.
    고른 결과는 state_dir/chan_anchors.json 에 {code: {"set", "a"}} 로 두고 재사용. 새로 못 고르면 직전 값 유지."""
    stored = (c.get("anchors_by_code") or {}).get(code)
    auto = c.get("anchors_auto") or {}
    if not stored or not auto or int(auto.get("refresh_days", 7)) <= 0:   # 12/6 운영자 "기준 그대로": 0 이면 자동 재선정 안 함(저장값 고정)
        return stored
    today = today or datetime.now(KST).strftime("%Y-%m-%d")
    days = max(1, int(auto.get("refresh_days", 7)))
    st = _load(ANCHOR_STATE)
    ent = st.get(code) or {"set": auto.get("set", "2000-01-01"), "a": stored}
    age = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(ent["set"], "%Y-%m-%d")).days
    if age < days and ent["set"] >= auto.get("reset", "2000-01-01"):
        return ent["a"]
    a = best_anchors(rows, rules if rules is not None else c.get("contact_rules"))
    if a:
        st[code] = {"set": today, "a": a}
        _save(ANCHOR_STATE, st)
        return a
    return ent["a"]


CHAN_MIN_ROWS = 20                                          # 채널(추세선)을 그리는 최소 일봉 수 — 상장 초기 종목은 이만큼 쌓이면 채널 카드로 전환


def ipo_graduated(it: dict | None) -> bool:
    """상장 초기 카드가 채널 카드로 넘어갈 때인가: 상장 뒤 일봉(오늘 봉 포함)이 CHAN_MIN_ROWS 개 이상."""
    return bool(it) and int(it.get("daily_n") or 0) >= CHAN_MIN_ROWS


STAGE_NAMES = {1: "1단계 · 하락 채널 탈출", 2: "2단계 · 강한 반등", 3: "3단계 · 상승 전환 확정"}


def stage(rows: list[list], ch: dict, px: float) -> dict:
    """운영자 11/30 "추천대로 · 사이트와 자동매매 같은 기준": 3단계 분할 매수 신호(news.js chStage 와 같은 규칙).
    1단계 = 채널 상단 +1% 종가 돌파 + 5일선 위(하락 채널 탈출, 선이 내려와 생긴 돌파를 5일선으로 거름)
    2단계 = 1단계 + (저점 적삼병: 최근 3봉 연속 양봉·종가 상승·3봉 저점이 직전 20봉 저점 +5% 안
                     · 20일선 위 · 돌파 후 눌림이 상단선(이제 지지) 위에서 버티고 오늘 상승) 중 하나
    3단계 = 1단계 + 가장 최근 고점(스윙 고점) 위 — 상승 전환 확정(운영자 11/30: 코스닥150 은 11/13 고점을 11/27·11/30 에
           1차 돌파 = 3단계, 그 위 10/28 고점은 '다음 저항(2차)'). 채널 미검증·5일선 없음이면 0."""
    out = {"stage": 0, "stage_why": []}
    up, ma5, su = ch.get("up_now"), ch.get("ma5"), ch.get("su") or 0.0
    n = len(rows) - 1
    if (ch.get("channel_valid") is False or ch.get("channel_width_valid") is False or not up or not ma5 or n < 6
            or not (px >= up * 1.01 and px > ma5)):
        return out
    closes = [r[4] for r in rows]
    why2 = []
    if n >= 22:
        last3 = rows[-3:]
        if all(r[4] > r[1] for r in last3) and (last3[0][4] < last3[1][4] < last3[2][4]
                and min(r[3] for r in last3) <= min(r[3] for r in rows[-23:-3]) * 1.05):
            why2.append("저점 적삼병")
    if len(closes) >= 20 and px > sum(closes[-20:]) / 20:
        why2.append("20일선 위")
    line = lambda i: up + su * (i - n)                       # noqa: E731
    brk = None
    for i in range(max(1, n - 10), n):
        if closes[i] >= line(i) * 1.01 and closes[i - 1] < line(i - 1) * 1.01:
            brk = i
    if brk is not None and px > closes[n - 1] and any(
            rows[j][3] <= line(j) * 1.01 and closes[j] >= line(j) for j in range(brk + 1, n)):
        why2.append("돌파 후 눌림 지지·재상승")
    last_hi = last_swing_high(rows)
    lv = 3 if (last_hi is None or px > last_hi[1]) else 2 if why2 else 1
    why = ["채널 상단 +1% 돌파·5일선 위"] + why2
    if lv == 3:
        why.append(f"직전 고점 {rows[last_hi[0]][0]} 돌파" if last_hi else "위 고점 없음")
    res = ch.get("res_h")
    nxt = {"stage_next": round(res, 4), "stage_next_day": ch.get("res_day")} if lv == 3 and res and res > px else {}
    return {"stage": lv, "stage_why": why, **nxt}


def last_swing_high(rows: list[list], k: int = 3) -> tuple[int, float] | None:
    """가장 최근 스윙 고점(좌우 k봉보다 높음, levels 와 같은 규칙 · 최근 80봉 · 마지막 2봉 제외)."""
    n = len(rows)
    for i in range(n - 3, max(0, n - 80) + k - 1, -1):
        win = [j for j in range(i - k, min(n - 1, i + k) + 1) if j != i]
        if all(rows[j][2] <= rows[i][2] for j in win):
            return i, rows[i][2]
    lo = max(0, n - 80)                                      # 스윙 고점이 없으면(계속 하락) 구간 최고가 = 왼쪽 위 고점
    if n - 2 <= lo:
        return None
    i = max(range(lo, n - 2), key=lambda j: rows[j][2])
    return i, rows[i][2]


def breakout_watch(ch: dict, px: float) -> bool:
    """현재 채널 상단에서 3% 이내이고 5일선을 넘어선 종목."""
    return (ch.get("channel_valid") is not False and ch.get("channel_width_valid") is not False
            and px > ch["ma5"] and abs(ch["up_now"] / px - 1) <= 0.03)


RESET_STATE = "채널 재설정 필요"


def state(ch: dict, px: float, live: bool) -> str:
    if ch.get("channel_reset"):
        return RESET_STATE
    if ch.get("channel_width_valid") is False:
        return "채널선 교차·재확인"
    if ch.get("channel_valid") is False:
        return "접촉 검증 대기"
    above = px > ch["up_now"] * 1.01
    over_res = not ch.get("res_h") or px > ch["res_h"]      # 운영자 11/19: 채널 상단 +1%와 수평 저항(전고점)을 둘 다 넘어야 돌파
    if above and px > ch["ma5"] and over_res:
        return "돌파 시도(장중)" if live else "돌파 확인"
    if above and px > ch["ma5"]:
        return "채널 돌파·전고점 아래"
    if above:
        return "채널 위·5일선 아래"
    if px < ch["lo_now"]:
        return "하단 이탈"
    if breakout_watch(ch, px):
        return "돌파 관찰·상단 근접"
    if res_gap(ch, px) <= 3:
        return "상단 근접"
    return "채널 안"


# ── 데이터 ──
# 12/7 운영자 "S&P500·나스닥 실시간 추세": CME 지수 선물(ES=F·NQ=F)은 일~금 18:00~다음 날 17:00 ET 하루 23시간 거래.
# 야후 선물 일봉은 세션 날짜(전날 18:00 시작분 포함)로 묶이는데 진행 중 세션만 실제 시각(일 23:45 → '12/06')으로 찍힌다
# → 봉 날짜에 6시간을 더해 세션 날짜로 맞추고, 장중 판정도 정규장(09:30~16:00)이 아니라 CME 거래 시간으로 본다.
FUT_SHIFT_H = 6
NY_TZ = ZoneInfo("America/New_York")


def fut_session_day(now: datetime) -> str:
    """CME 선물 세션 날짜('MM/DD'): 동부 18:00 이후는 다음 날 세션."""
    return (now.astimezone(NY_TZ) + timedelta(hours=FUT_SHIFT_H)).strftime("%m/%d")


def cme_open(now: datetime) -> bool:
    """CME 지수 선물 거래 중: 일 18:00 ~ 금 17:00 ET, 매일 17:00~18:00 휴지. 거래소 휴장일은 반영하지 않는다(야후 봉이 없으면 장중 아님)."""
    t = now.astimezone(NY_TZ)
    wd, hm = t.weekday(), t.hour * 100 + t.minute
    if wd == 5 or (wd == 6 and hm < 1800) or (wd == 4 and hm >= 1700):
        return False
    return not 1700 <= hm < 1800


def adjust_div(o: float, h: float, l: float, c: float, adj: float | None) -> tuple[float, float, float, float]:
    """배당·분배 조정: adjclose/close 비율을 시·고·저·종에 곱한다(조정 없음·값 없음이면 그대로)."""
    if not adj or not c or abs(adj / c - 1) < 1e-6:
        return o, h, l, c
    f = adj / c
    return o * f, h * f, l * f, adj


YH_AT: dict[str, int] = {}                                 # _yahoo 가 받은 종목별 마지막 체결 시각(ms, 원천 regularMarketTime)
YH_REG: dict[str, tuple] = {}                              # _yahoo 정규장 가격·시각(초) — 정규장 밖 오늘 봉 종가를 공식 종가로(12/16)
LIVE_AT: dict[str, int] = {}                               # 대만·중국 오늘 봉의 마지막 체결 시각(ms) — 카드 source_at


def _yahoo(sym: str, rng: str, iv: str, odd: list | None = None, shift_h: float = 0) -> list[list]:
    """odd 리스트를 주면 일봉 비정상 봉 날짜(odd_bars, 거래량 기준)를 채운다(11/30 2차).
    shift_h: 봉 날짜를 정할 때 더할 시간 — CME 선물은 FUT_SHIFT_H(전날 18:00 ET 시작 세션을 그 거래일로)."""
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range={rng}&interval={iv}"
    j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=12).read())["chart"]["result"][0]
    q = j["indicators"]["quote"][0]; tz = timezone(timedelta(seconds=j["meta"].get("gmtoffset", 0)))
    YH_AT[sym] = int((j["meta"].get("regularMarketTime") or 0) * 1000)   # 12/14 운영자 "대만·중국도 현재 시각": 마지막 체결 시각
    if j["meta"].get("regularMarketPrice") and j["meta"].get("regularMarketTime"):     # 12/16 CTO: 정규장 공식 가격(애프터·오버나이트 체결 아님)
        YH_REG[sym] = (float(j["meta"]["regularMarketPrice"]), int(j["meta"]["regularMarketTime"]))
    n = len(j["timestamp"])
    # 12/11 운영자 "TSMX 등락률 차이": 12/10 배당락($7.515 분배) 전 종가 45.44를 기준가로 써 -25.9%(실제 -11.2%)로 표시됐다.
    # 일봉은 야후 배당·분배 조정 종가(adjclose) 비율로 시가·고가·저가·종가를 맞춘다(증권사 기준가 방식, 분할은 원래 반영됨).
    adj = (((j["indicators"].get("adjclose") or [{}])[0].get("adjclose")) if iv == "1d" else None) or [None] * n
    days: dict[str, list] = {}
    vol: dict[str, float] = {}
    for t, o, h, l, c, v, a in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"], q.get("volume") or [None] * n, adj):
        if None in (o, h, l, c):
            continue
        o, h, l, c = adjust_div(o, h, l, c, a)
        k = datetime.fromtimestamp(t + shift_h * 3600, tz).strftime("%m/%d")
        x = days.get(k)
        days[k] = [k, o, h, l, c] if not x else [k, x[1], max(x[2], h), min(x[3], l), c]
        vol[k] = vol.get(k, 0) + (v or 0)
    rows = list(days.values())
    if odd is not None and iv == "1d":
        odd.extend(odd_bars(rows, [vol.get(r[0]) for r in rows]))
    return rows




def _nh_jp_client():
    import nh_quotes
    candidates = [
        Path(os.environ.get("NH_APP_KEY_FILE", "")).expanduser() if os.environ.get("NH_APP_KEY_FILE") else None,
        Path.home() / ".nhplug" / ".env",
        keystore.keys_file(),
    ]
    keyfile = next((p for p in candidates if p and p.is_file()), None)
    if keyfile is None:
        raise FileNotFoundError("NH credentials")
    return nh_quotes, keyfile, nh_quotes.access_token(keyfile)


def _nh_jp_daily(code: str, now: datetime) -> list[list]:
    """NH 해외주식 기간별시세 Output_1의 일본 종목 일봉만 사용한다."""
    nh_quotes, keyfile, token = _nh_jp_client()
    # Period API uses the bare ticker (e.g. AAPL); JPN prefix is only for current quote.
    symbol = code.removesuffix(".T")
    payload = {"Input_0": {
        "iem_cd": symbol,
        "end_dt": now.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y%m%d"),
        "count": "90",
        "maxavg": "0",
        "gubun": "3",
        "xtick": "0001",
        "today_cls": "0",
        "market_cls": "1",
    }}
    response = nh_quotes.request("/gbstock/quote/v1/period", payload, token)
    if response.get("rsp_cd") == "IGW40043":
        token = nh_quotes.access_token(keyfile, force=True)
        response = nh_quotes.request("/gbstock/quote/v1/period", payload, token)
    if response.get("rsp_cd") != "00000":
        raise ValueError("NH Japan daily rejected")
    raw = response.get("Output_1")
    if not isinstance(raw, list):
        raise ValueError("NH Japan daily Output_1 missing")
    rows = []
    for bar in raw:
        date = str(bar.get("bsop_date") or bar.get("trade_date") or bar.get("date") or "")
        if len(date) != 8 or not date.isdigit():
            continue
        op = _n(bar.get("open_prc"))
        hi = _n(bar.get("high"))
        lo = _n(bar.get("low"))
        close = _n(bar.get("close_prc"))
        if not all((op > 0, hi > 0, lo > 0, close > 0)) or not lo <= min(op, close) <= max(op, close) <= hi:
            continue
        rows.append([date, op, hi, lo, close])
    rows.sort(key=lambda row: row[0])
    if len(rows) < 20:
        raise ValueError(f"NH Japan daily bars insufficient: {len(rows)}")
    return [[datetime.strptime(r[0], "%Y%m%d").strftime("%m/%d"), *r[1:]] for r in rows[-90:]]

JP_AT: dict[str, int] = {}                                 # 일본 NH 현재가 체결 시각(ms) — 카드 source_at


def _nh_jp_bar(code: str, now: datetime, fallback: list[list]) -> list | None:
    """NH 일본 현재가를 오늘 일봉에 반영한다. 날짜/가격이 검증되지 않으면 일봉만 표시한다."""
    try:
        nh_quotes, keyfile, token = _nh_jp_client()
        # 12/1 CTO: 'JPN6981' 은 IGW40019(종목코드 확인)로 거절 → 현재가도 일봉처럼 숫자 티커(6981). 마스터 GIC 'JPN6981' 은 웹소켓용
        symbol = code.removesuffix(".T")
        response = nh_quotes.current_quote(symbol, token)
        if response.get("rsp_cd") == "IGW40043":
            token = nh_quotes.access_token(keyfile, force=True)
            response = nh_quotes.current_quote(symbol, token)
        if response.get("rsp_cd") != "00000":
            ERRS.append(f"{code} NH 현재가 응답 {response.get('rsp_cd', '없음')}")
            return None
        q = response.get("Output_0") or {}
        px = _n(q.get("trdprc"))
        base = _n(q.get("normal_trdprc"))
        if px <= 0 or base <= 0:
            ERRS.append(f"{code} NH 현재가 필드 확인")
            return None
        raw_day = str(q.get("bsop_date") or q.get("trade_date") or q.get("trd_date") or q.get("local_date") or "")
        digits = "".join(ch for ch in raw_day if ch.isdigit())
        if len(digits) >= 8:
            day = digits[:4] + "-" + digits[4:6] + "-" + digits[6:8]
        elif _open_now("jp", now):
            day = now.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d")
        else:
            ERRS.append(f"{code} NH 거래일 미확인")
            return None
        today = now.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d")
        if day != today:
            ERRS.append(f"{code} NH 시세 날짜 불일치")
            return None
        hhmmss = "".join(ch for ch in str(q.get("quote_time") or q.get("trd_time") or "") if ch.isdigit())[-6:]
        if hhmmss and len(hhmmss) == 6:
            minute = int(hhmmss[:2]) * 60 + int(hhmmss[2:4])
            if minute < 9 * 60 or (minute > 11 * 60 + 30 and minute < 12 * 60 + 30) or minute > 15 * 60 + 30:
                ERRS.append(f"{code} NH 체결 시각 확인")
                return None
            # NH 아시아 무료 시세는 15분 지연(12/1 09:17 KST 조회 → 체결 시각 09:02:26 JST). 화면에 체결 시각을 그대로 보인다
            tk = now.astimezone(ZoneInfo("Asia/Tokyo"))
            JP_AT[code] = int(tk.replace(hour=int(hhmmss[:2]), minute=int(hhmmss[2:4]), second=int(hhmmss[4:6]), microsecond=0).timestamp() * 1000)
        old = next((row for row in fallback if row[0] == now.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%m/%d")), None)
        def field(*keys):
            return next((_n(q.get(key)) for key in keys if _n(q.get(key)) > 0), 0.0)
        op = field("open_prc", "open_price", "oprc") or (old[1] if old else px)
        hi = field("high", "high_prc", "high_price", "hgpr") or (old[2] if old else max(op, px))
        lo = field("low", "low_prc", "low_price", "lwpr") or (old[3] if old else min(op, px))
        return [now.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%m/%d"), op, max(hi, px), min(lo, px), px]
    except Exception as error:  # noqa: BLE001
        ERRS.append(f"{code} NH 일본 현재가 {type(error).__name__}")
        return None

def _kis_daily(code: str) -> list[list]:
    import kis
    now = datetime.now(KST)
    d = kis.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100",
                {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": (now - timedelta(days=130)).strftime("%Y%m%d"),
                 "FID_INPUT_DATE_2": now.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"})
    rows = [[r["stck_bsop_date"][4:6] + "/" + r["stck_bsop_date"][6:8], _n(r["stck_oprc"]), _n(r["stck_hgpr"]), _n(r["stck_lwpr"]), _n(r["stck_clpr"])]
            for r in (d.get("output2") or []) if _n(r.get("stck_clpr"))]
    return rows[::-1]


def _kiwoom_daily(code: str) -> list[list]:
    """키움 주식일봉(ka10081) — 한투 일봉이 안 될 때만. 마지막 날 전일 대비(pred_pre)로 전날 종가를 맞춘다
    (11/17 확인: 키움 일봉 11/13 종가 209,000 vs 거래소 206,000 — 다른 기준이 섞여 있어 전날 종가는 pred_pre 로 보정)."""
    import kiwoom
    j, _ = kiwoom.call("ka10081", "/api/dostk/chart", {"stk_cd": code, "base_dt": datetime.now(KST).strftime("%Y%m%d"), "upd_stkpc_tp": "1"})
    raw = (j.get("stk_dt_pole_chart_qry") or [])[:90]
    rows = [[r["dt"][4:6] + "/" + r["dt"][6:8], abs(_n(r["open_pric"])), abs(_n(r["high_pric"])), abs(_n(r["low_pric"])), abs(_n(r["cur_prc"]))]
            for r in raw if _n(r.get("cur_prc"))][::-1]
    if len(rows) >= 2 and raw and _n(raw[0].get("pred_pre")):
        rows[-2][4] = rows[-1][4] - _n(raw[0]["pred_pre"])
    return rows


def _naver_daily(code: str) -> list[list]:
    """네이버 일봉(인증 없음) — 한투·키움이 서버에서 안 될 때(11/17)."""
    import re
    u = f"https://fchart.stock.naver.com/sise.nhn?symbol={code}&timeframe=day&count=90&requestType=0"
    raw = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=10).read().decode("euc-kr", "replace")
    out = []
    for m in re.finditer(r'data="(\d{8})\|(\d+)\|(\d+)\|(\d+)\|(\d+)\|', raw):
        d, o, h, l, c = m.groups()
        out.append([d[4:6] + "/" + d[6:8], float(o), float(h), float(l), float(c)])
    return out


def _kis_now(code: str) -> list | None:
    import kis
    q = kis.get("/uapi/domestic-stock/v1/quotations/inquire-price", "FHKST01010100", {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}).get("output") or {}
    o, h, l, c = (_n(q.get(k)) for k in ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_prpr"))
    if o and c:
        return [datetime.now(KST).strftime("%m/%d"), o, h, l, c]
    try:                                                   # 11/17: 서버에서 한투가 안 되면 네이버 실시간(거래소 시가·고가·저가·현재가)
        u = f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}"
        x = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read())["datas"][0]
        if str(x.get("localTradedAt", ""))[:10] != datetime.now(KST).strftime("%Y-%m-%d"):
            return None                                    # 오늘 체결이 아직 없음(장 전)
        o, h, l, c = (_n(x.get(k)) for k in ("openPriceRaw", "highPriceRaw", "lowPriceRaw", "closePriceRaw"))
        return [datetime.now(KST).strftime("%m/%d"), o, h, l, c] if o and c else None
    except Exception:  # noqa: BLE001
        return None


def _jp_fill_kis(code: str, rows: list[list], now: datetime) -> list[list]:
    """NH 일본 일봉에 빠진 최근 거래일 봉을 한투 해외 일봉(HHDFS76240000, EXCD=TSE)으로 뒤에 붙인다.
    Yahoo 일봉도 11/27 종가가 비어(None) 있어 한투를 쓴다(키옥시아 11/27 8,450엔 +8.86% = 네이버·한투 대조)."""
    try:
        import kis
        out = kis.get("/uapi/overseas-price/v1/quotations/dailyprice", "HHDFS76240000",
                      {"AUTH": "", "EXCD": "TSE", "SYMB": code.split(".")[0], "GUBN": "0", "BYMD": "", "MODP": "1"}).get("output2") or []
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"{code} 한투 일본 일봉 {type(x).__name__}")
        return rows
    last = _iso(rows[-1][0], now)
    add = []
    for r in out:
        d = str(r.get("xymd") or "")
        o, h, l, c = (_n(r.get(k)) for k in ("open", "high", "low", "clos"))
        if len(d) == 8 and f"{d[:4]}-{d[4:6]}-{d[6:]}" > last and o and h and l and c:
            add.append([f"{d[4:6]}/{d[6:]}", o, h, l, c])
    if add:
        ERRS.append(f"{code} NH 일봉 {rows[-1][0]}까지 → 한투 일봉 {len(add)}일 보충")
    return rows + add[::-1]                                # 한투는 최신 날짜부터 준다


def _krx_close(code: str, now: datetime) -> float | None:
    """오늘 KRX 종가 = 네이버 15:30 분봉(종가 단일가). 11/20: 장 마감 뒤 네이버 현재가·일봉의 종가 자리에 넥장(NXT) 애프터 가격이
    들어와(SK하이닉스 KRX 1,113,000 → 1,109,000) 등락률·상태가 틀어지던 문제. 하루 한 번만 받아 LIVE 캐시에 둔다."""
    day = now.strftime("%Y-%m-%d")
    lc = _load(LIVE)
    k = f"krx_close:{code}"
    # 12/19 CTO: 12/18 삼성전자 177,800(실제 KRX 종가 178,100)·SK하이닉스 1,224,000(1,225,000) — 15:30 직후 받은 봉이
    # 종가 단일가 체결 전 값이었는데 '하루 한 번' 캐시로 그날 내내 고정됐다. 15:40 이후 받은 값만 캐시한다.
    hit = lc.get(k) or {}
    if hit.get("day") == day and hit.get("hm", "0000") >= KRX_CLOSE_SETTLED:
        return hit["px"]
    try:
        u = (f"https://api.stock.naver.com/chart/domestic/item/{code}/minute?startDateTime={now:%Y%m%d}1530"
             f"&endDateTime={now:%Y%m%d}1530")
        x = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read())
        b = next((r for r in x if str(r.get("localDateTime", "")).startswith(f"{now:%Y%m%d}1530")), None)
        px = _n(b.get("currentPrice")) if b else 0
    except Exception:  # noqa: BLE001
        return None
    if not px:
        return None
    hm = now.strftime("%H%M")
    if hm >= KRX_CLOSE_SETTLED:
        lc[k] = {"day": day, "px": px, "hm": hm}
        _save(LIVE, lc)
    return px


KRX_CLOSE_SETTLED = "1540"
KR_CORRECTIONS = ROOT / "data" / "kr-daily-corrections.json"


def kr_daily_corrections(code: str, rows: list[list], now: datetime) -> list[list]:
    """확인된 KRX 정규장 종가로 그날 봉의 종가를 바로잡는다({YYYY-MM-DD: 종가} 또는 [시가, 고가, 저가, 종가]).
    고가·저가는 종가를 품도록 넓힌다. 차트 창 안 날짜만, 없는 날은 붙이지 않는다."""
    fix = (_load(KR_CORRECTIONS) or {}).get(code) or {}
    if not rows or not fix:
        return rows
    out = []
    for r in rows:
        v = fix.get(_iso(r[0], now))
        if v is None:
            out.append(r)
        elif isinstance(v, list) and len(v) == 4:
            out.append([r[0], *map(float, v)])
        else:
            c = float(v)
            out.append([r[0], r[1], max(r[2], c), min(r[3], c), c])
    return out


def nxt_window(now: datetime) -> bool:
    """넥스트레이드 시간: 평일 08:00~08:50 프리마켓, 15:30 이후 애프터마켓(20:00 마감 뒤엔 마지막 체결을 '마감'으로)."""
    hm = now.hour * 100 + now.minute
    return now.weekday() < 5 and (800 <= hm < 850 or hm >= 1530)


def _nxt_quotes(codes: list[str], now: datetime) -> dict:
    """네이버 NXT 체결. 이전 체결은 시각과 함께 마지막 값으로만 보존한다."""
    if not codes:
        return {}
    lc = _load(LIVE)
    cached = lc.get("_nxt") or {}
    quotes = cached.get("q") or {}
    now_ms = int(now.timestamp() * 1000)
    active = nxt_window(now) and now.hour < 20
    delay = 55 if active else 300
    premarket_day = now.date().isoformat() if active and now.hour == 8 else None
    entering_premarket = premarket_day is not None and cached.get("premarket_day") != premarket_day
    if entering_premarket or time.time() - cached.get("t", 0) >= delay or not set(codes) <= set(cached.get("codes", [])):
        from krx import BASE, _parse

        try:
            u = f"{BASE}/NXT/stock/{','.join(codes)}"
            rows = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read()).get("datas", [])
            quotes = {**quotes}
            for row in rows:
                stamp = str(row.get("localTradedAt") or "")
                code = row.get("itemCode")
                clock = stamp[11:16]
                if code not in codes or not ("08:00" <= clock <= "08:50" or "15:40" <= clock <= "20:00"):
                    continue
                try:
                    traded = datetime.fromisoformat(stamp)
                except ValueError:
                    continue
                if traded.tzinfo is None:
                    traded = traded.replace(tzinfo=now.tzinfo)
                parsed = _parse(row)
                if not parsed or not 0 < traded.timestamp() * 1000 <= now_ms + 60000:
                    continue
                at = int(traded.timestamp() * 1000)
                if at < (quotes.get(code) or {}).get("at", 0):
                    continue
                quotes[code] = {"px": parsed["px"], "chg": parsed.get("chg"), "prev": parsed.get("prev"), "at": at,
                                "status": row.get("marketStatus", ""), "day": stamp[:10],
                                "session": "프리" if stamp[11:16] < "09:00" else "애프터"}
        except Exception as error:  # noqa: BLE001
            ERRS.append(f"넥장 시세 {type(error).__name__}")
        # 12/17 삼성전자우: NXT 전용 원천 누락 시 날짜가 있는 NX 1분봉(조회 전용)으로 보완.
        from daily_q import NX_REST_CODES, nx_verified_fallback
        for code in NX_REST_CODES.intersection(codes):
            old = quotes.get(code) or {}
            closing_check = 2000 <= now.hour * 100 + now.minute < 2020
            if old.get("venue") == "KRX" or now_ms - old.get("at", 0) > 120000 or closing_check:
                fresh = nx_verified_fallback(code, now)
                if fresh and (old.get("venue") == "KRX" or fresh["at"] > old.get("at", 0)):
                    quotes[code] = fresh
        # NXT 선정 종목이 아닌 종목도 KRX 시간외에서 체결될 수 있다.
        # NXT 응답에 없는 종목만 네이버 국내 통합 현재가로 보완하고, 오늘 시간외 체결이
        # 2분 이내로 확인될 때만 사용한다. 소스가 달라 NXT 시세와 합치지 않는다.
        hm = now.hour * 60 + now.minute
        if now.weekday() < 5 and hm >= 16 * 60:
            today = now.date().isoformat()
            missing = [code for code in codes if code not in NX_REST_CODES and (not quotes.get(code)
                       or quotes[code].get("day") != today
                       or quotes[code].get("status") != "OPEN"
                       or now_ms - quotes[code].get("at", 0) > 120000)]
            if missing:
                # KRX 별도 애프터마켓은 NXT 피드와 분리된다.
                # Naver 당일 기준가로 거래일을 확인한 뒤 KIS 시간외 체결 TR을 조회한다.
                try:
                    from krx import quotes as krx_quotes
                    current = krx_quotes([f"{code}.KS" for code in missing])
                except Exception as error:  # noqa: BLE001
                    current = {}
                    ERRS.append(f"KRX 시간외 거래일 확인 {type(error).__name__}")
                eligible = [code for code in missing
                            if (current.get(f"{code}.KS") or {}).get("day") == today]
                try:
                    import kis
                    for code in eligible:
                        result = kis.get(
                            "/uapi/domestic-stock/v1/quotations/inquire-time-overtimeconclusion",
                            "FHPST02310000",
                            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_HOUR_CLS_CODE": "1"},
                        )
                        output = result.get("output1") or {}
                        rows = list(result.get("output2") or [])
                        # KIS output1도 최신 시간외 체결 시각·현재가를 제공한다.
                        if output.get("stck_cntg_hour") and _n(output.get("ovtm_untp_prpr")) > 0:
                            rows.append({"stck_cntg_hour": output["stck_cntg_hour"],
                                         "stck_prpr": output["ovtm_untp_prpr"]})
                        trades = []
                        for row in rows:
                            clock = str(row.get("stck_cntg_hour") or "").zfill(6)
                            if len(clock) != 6 or not clock.isdigit() or int(clock) < 160000:
                                continue
                            at = int(now.replace(hour=int(clock[:2]), minute=int(clock[2:4]),
                                                 second=int(clock[4:6]), microsecond=0).timestamp() * 1000)
                            px = _n(row.get("stck_prpr"))
                            if 0 < px and at <= now_ms:
                                trades.append((at, px))
                        if not trades:
                            continue
                        at, px = max(trades)
                        raw_pct = output.get("ovtm_untp_prdy_ctrt")
                        prev = (current.get(f"{code}.KS") or {}).get("prev")
                        pct = _n(raw_pct) if raw_pct not in (None, "") else ((px / prev - 1) * 100 if prev else 0)
                        old = quotes.get(code) or {}
                        if at > old.get("at", 0):
                            quotes[code] = {"px": px, "chg": round(pct, 2), "at": at,
                                            "status": "OPEN", "day": today, "session": "애프터",
                                            "venue": "KRX", "source": "한국투자증권 KRX 시간외 체결"}
                except Exception as error:  # noqa: BLE001
                    ERRS.append(f"KRX 시간외 한투 {type(error).__name__}")
                remaining = [code for code in eligible if (quotes.get(code) or {}).get("venue") != "KRX"]
                if remaining:
                    try:
                        for code in remaining:
                            q = current.get(f"{code}.KS") or {}
                            at = int(q.get("at") or 0)
                            if (q.get("px", 0) > 0 and at > 0 and 0 <= now_ms - at <= 120000
                                    and datetime.fromtimestamp(at / 1000, now.tzinfo).date().isoformat() == today
                                    and datetime.fromtimestamp(at / 1000, now.tzinfo).hour * 60
                                    + datetime.fromtimestamp(at / 1000, now.tzinfo).minute >= 16 * 60):
                                old = quotes.get(code) or {}
                                if at > old.get("at", 0):
                                    quotes[code] = {"px": q["px"], "chg": q.get("chg"), "at": at,
                                                    "status": "OPEN", "day": today, "session": "애프터",
                                                    "venue": "KRX"}
                    except Exception as error:  # noqa: BLE001
                        ERRS.append(f"KRX 시간외 보완 {type(error).__name__}")
        lc["_nxt"] = {"t": time.time(), "codes": codes, "q": quotes, "premarket_day": premarket_day}
        _save(LIVE, lc)
    return {code: {**quote, "last_only": (not active or quote.get("day") != now.date().isoformat()
                                         or quote.get("status") != "OPEN"
                                         or now_ms - quote["at"] > 120000)}
            for code, quote in quotes.items()
            if code in codes and not (code == "005935" and quote.get("venue") == "KRX")
            and -60000 <= now_ms - (quote.get("at") or 0) < 7 * 86400_000}


def _krx_after_quotes(codes: list[str], nxq: dict, now: datetime) -> dict:
    """삼성전자우처럼 NXT 원천이 비어 있는 종목의 KRX 애프터 현재가(표시만, 판정·NXT 칸에는 쓰지 않음)."""
    from daily_q import NX_REST_CODES
    need = sorted(c for c in NX_REST_CODES.intersection(codes) if (nxq.get(c) or {}).get("last_only", True))
    if not need or now.weekday() >= 5 or not 1540 <= now.hour * 100 + now.minute < 2000:
        return {}
    try:
        from krx import quotes as krx_quotes
        return {sym.split(".")[0]: q for sym, q in krx_quotes([f"{c}.KS" for c in need]).items()}
    except Exception as error:  # noqa: BLE001
        ERRS.append(f"KRX 애프터 {type(error).__name__}")
        return {}


def nxt_view(rows: list[list], ch: dict, px: float, today: str) -> dict:
    """넥장 가격을 오늘 종가 자리에 넣었을 때의 위치. 프리마켓(오늘 봉 없음)은 다음 칸 선, 애프터는 오늘 칸 선."""
    closes = [r[4] for r in rows]
    if rows[-1][0] == today:                               # 애프터마켓: 거래소 오늘 봉이 있음
        up, lo, up_nx = ch["up_now"], ch["lo_now"], ch["up_next"]
        ma5 = (sum(closes[-5:-1]) + px) / 5
    else:                                                  # 프리마켓: 오늘 봉 전
        up, lo, up_nx = ch["up_next"], ch["lo_next"], ch["up_next"] + (ch["up_next"] - ch["up_now"])
        ma5 = (sum(closes[-4:]) + px) / 5
    st = state({**ch, "up_now": up, "lo_now": lo, "ma5": ma5, "gap_next": (up_nx / px - 1) * 100}, px, True)
    return {"state": st.replace("(장중)", "(넥장)"), "ma5": round(ma5, 2), "above_ma5": px > ma5,
            "up": round(up, 2), "lo": round(lo, 2), "gap_up": round((up / px - 1) * 100, 2), "session": "애프터" if rows[-1][0] == today else "프리"}


# ── 11/20 운영자 "통합 종가로 하자 · KRX 종가도 따로 표시해 체크(종가가 지금은 기준가)" ──
# 대조(SK하이닉스 11/18): KRX 정규장 종가 1,144,000(한투·NH·네이버 15:30봉) / 통합 종가 1,164,000(넥장 20:00 마지막 체결 = 네이버 일봉).
# 5일선 = 통합 종가, 등락률 기준가 = KRX 종가. 둘 다 카드에 따로 보인다.
KRX_SEED = ROOT / "data" / "kr_krx_closes.json"
KRX_ARCH = keystore.state_dir() / "kr_krx_closes.json"


def _iso(md: str, now: datetime) -> str:
    y = now.year - (1 if md > now.strftime("%m/%d") else 0)
    return f"{y}-{md[:2]}-{md[3:5]}"


def uni_closes(code: str, now: datetime) -> dict:
    """{MM/DD: 통합 종가} — 네이버 일봉(넥장 20:00 마감 반영), 하루 한 번. 오늘 값은 쓰지 않는다(진행 중)."""
    dc = _load(DAILY); k = f"uni:{code}"; e = dc.get(k) or {}
    today = now.strftime("%Y-%m-%d")
    if e.get("day") != today:
        try:
            e = {"day": today, "c": {r[0]: r[4] for r in _naver_daily(code)}}
            dc[k] = e; _save(DAILY, dc)
        except Exception as x:  # noqa: BLE001
            ERRS.append(f"{code} 통합 종가 {type(x).__name__}")
    return {d: v for d, v in (e.get("c") or {}).items() if d != now.strftime("%m/%d")}


def krx_closes(code: str) -> dict:
    """{YYYY-MM-DD: KRX 종가} — 저장본(NH 일봉) + 서버가 매일 보탠 네이버 기준가."""
    seed = (_load(KRX_SEED).get("closes") or {}).get(code) or {}
    return {**seed, **((_load(KRX_ARCH).get(code)) or {})}


def _krx_prev(codes: list[str], now: datetime) -> dict:
    """{code: [시세 날짜 YYYY-MM-DD, 전일 KRX 종가]} — 네이버 거래소 시세의 '전일 대비'로 거꾸로 구한 기준가. 10분 캐시."""
    lc = _load(LIVE); c = lc.get("_krxprev") or {}
    if time.time() - c.get("t", 0) < 600 and set(codes) <= set(c.get("codes", [])):
        return c.get("q") or {}
    from krx import BASE, _parse
    q = {}
    try:
        u = f"{BASE}/stock/{','.join(codes)}"
        for d in json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=8).read()).get("datas", []):
            r = _parse(d)
            if r and r.get("prev") and r.get("day"):
                q[d["itemCode"]] = [r["day"], round(r["prev"])]
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"KRX 기준가 {type(x).__name__}")
        return c.get("q") or {}
    lc["_krxprev"] = {"t": time.time(), "codes": codes, "q": q}
    _save(LIVE, lc)
    return q


def archive_krx(prev: dict, now: datetime) -> None:
    """기준가(전일 KRX 종가)를 그 전 거래일 날짜로 저장. 전 거래일 = 통합 일봉에서 시세 날짜 바로 앞 날."""
    a = _load(KRX_ARCH); changed = False
    for code, (day, px) in prev.items():
        before = sorted(d for d in (_iso(m, now) for m in uni_closes(code, now)) if d < day)
        if before and (a.get(code) or {}).get(before[-1]) != px:
            a.setdefault(code, {})[before[-1]] = px; changed = True
    if changed:
        _save(KRX_ARCH, a)


def kr_basis(code: str, rows: list[list], now: datetime, nq: dict | None, finals: dict | None = None) -> dict:
    """통합·KRX 두 기준의 종가 줄·5일선·기준가. rows 마지막 봉 = 오늘(장중·마감) 또는 전일(장 전)."""
    U, K = uni_closes(code, now), krx_closes(code)
    finals = finals or {}
    md = now.strftime("%m/%d")
    last_today = rows[-1][0] == md
    hm = now.hour * 100 + now.minute
    u, k, miss_u, miss_k = [], [], 0, 0
    # 11/28 운영자: 통합 종가 = 넥장 20:00 마지막 체결. 네이버 일봉은 가장 최근 거래일 종가 자리에 KRX 종가를 넣어 둬서
    # (삼성전자 11/27 KRX 179,500 / NXT 179,400) 장 마감 뒤·주말엔 그날 넥장 애프터 마지막 체결로 바꾼다.
    nq_day = nq.get("day") if nq and nq.get("session") == "애프터" and nq.get("px", 0) > 0 else None
    # 12/14 운영자 "프리장 하닉·삼전 수치 오류": 다음 날 넥장 프리 시세의 '전일 대비'는 넥장 직전 종가(20시 마지막 체결) 기준이다
    # (SK하이닉스 1,207,000 · 넥장 +3.61% / KRX 1,194,000 대비 +1.09%). 20시 저장본·네이버 일봉이 KRX 종가로 채워져
    # 통합 종가가 KRX 와 같게(0.00%) 보이던 것을, 프리 시세의 전일가로 바로잡는다.
    pre_prev = (float(nq["prev"]) if nq and not last_today and nq.get("session") == "프리" and nq.get("day") == now.date().isoformat()
                and (nq.get("prev") or 0) > 0 and rows else None)
    nq_hm = datetime.fromtimestamp(nq["at"] / 1000, KST).strftime("%H%M") if nq_day and nq.get("at") else ""
    for i, r in enumerate(rows):
        day = _iso(r[0], now)
        if pre_prev and i == len(rows) - 1:
            kv = K.get(day)
            k.append(float(kv) if kv else r[4]); u.append(pre_prev)
            continue
        if day in finals:
            kv = r[4] if last_today and i == len(rows) - 1 else K.get(day) or r[4]
            k.append(float(kv)); u.append(float(finals[day]["px"]))
            continue
        if (i == len(rows) - 1 and not last_today and nq_day == _iso(r[0], now) and nq_hm >= "1530"):
            kv = K.get(_iso(r[0], now))
            k.append(float(kv) if kv else r[4]); u.append(float(nq["px"]))
            continue
        if i == len(rows) - 1 and last_today:
            kx = r[4]                                          # 장중 현재가 / 15:31 뒤 KRX 종가
            trade = datetime.fromtimestamp(nq["at"] / 1000, KST) if nq and nq.get("at") else None
            current_nxt = (trade and trade.date().isoformat() == day and (nq.get("day") or day) == day
                           and nq.get("venue") != "KRX" and nq.get("session") in (None, "애프터")
                           and "1540" <= trade.strftime("%H%M") <= "2000" and trade <= now)
            u.append(nq["px"] if current_nxt and hm >= 1530 else kx); k.append(kx)
            continue
        kv, uv = K.get(_iso(r[0], now)), U.get(r[0])
        if i >= len(rows) - 6:
            miss_u += uv is None; miss_k += kv is None
        k.append(float(kv) if kv else r[4]); u.append(float(uv) if uv else (float(kv) if kv else r[4]))
    done_k = not last_today or hm >= 1531
    done_u = not last_today or hm >= 2000
    closed_rows = rows if done_u else rows[:-1]
    closed = []
    for row in closed_rows[-5:]:
        if pre_prev and row is rows[-1]:
            closed.append(pre_prev)
        elif _iso(row[0], now) in finals:
            closed.append(float(finals[_iso(row[0], now)]["px"]))
        elif last_today and row[0] == md:
            if (nq and nq.get("day") == now.date().isoformat()
                    and nq.get("session") == "애프터" and nq.get("px", 0) > 0):
                closed.append(float(nq["px"]))
            else:
                break
        elif row is rows[-1] and nq_day == _iso(row[0], now) and nq_hm >= "1530":
            closed.append(float(nq["px"]))
        elif U.get(row[0]):
            closed.append(float(U[row[0]]))
        else:
            break
    uni_sma5_closed = sum(closed) / 5 if len(closed) == 5 else None
    uni_below_sma5 = closed[-1] < uni_sma5_closed if uni_sma5_closed is not None else None
    final = finals.get(_iso(rows[-1 if done_u else -2][0], now))
    return {"uni_final_at": final["at"] if final else None, "uni_sma5_closed": uni_sma5_closed, "uni_below_sma5": uni_below_sma5,
            "u": u, "k": k, "ma5": sum(u[-5:]) / 5, "ma5_krx": sum(k[-5:]) / 5,
            # 11/28: 장 마감 뒤·주말·다음 날 장 전에도 마지막 거래일의 정규장 등락(전일 KRX 종가 대비). 예전엔 k[-1](자기 자신) 대비라 0.00%
            "base": k[-2] if len(k) > 1 else k[-1],
            "nxt_none": not nq_day and not (nq and nq.get("px", 0) > 0),
            "krx_close": k[-1] if done_k else k[-2], "krx_close_day": rows[-1 if done_k else -2][0],
            "uni_close": u[-1] if done_u else u[-2], "uni_close_day": rows[-1 if done_u else -2][0],
            "miss_u": miss_u, "miss_k": miss_k}


OVERNIGHT_KEYS = ("px", "chg", "change", "base", "at", "live", "stale", "sess", "src", "source_timestamp", "trade_date", "market_session",
                  "venue", "venue_name", "regular_close", "latest_price", "session_label", "session_volume")


def ext_overnight(code: str, now: datetime, cache: dict | None = None) -> dict | None:
    """12/1 dev-20261201-1300: 오버나이트(거래소)·주간거래(증권사) 체결 — ext_board 1분 캐시에서 표시용으로만 가져온다.
    채널·5일선·state·signals 계산에는 넣지 않는다(reference_only). 오버나이트를 매매 판단에 쓸지는 운영자 결정 사항."""
    c = cache if cache is not None else _load(Path(__file__).resolve().parent / "ext_board_cache.json")
    d = c.get("data") or {}
    if not d or not 0 <= now.timestamp() - float(c.get("at") or 0) <= 300:
        return None
    r = next((x for x in d.get("rows") or [] if x.get("sym") == code), None)
    if not r or r.get("market_session") not in EXT_LIVE_SESSIONS or not r.get("live") or not (r.get("px") or 0) > 0:
        return None
    return {**{k: r.get(k) for k in OVERNIGHT_KEYS if k in r}, "reference_only": True}


ON_BARS = Path(__file__).resolve().parent / "chan_on_bars.json"   # 12/14 오버나이트·프리 진행 봉(저장소 밖)


def on_bar(code: str, on: dict, path: Path | None = None, hist_path: Path | None = None) -> dict:
    """12/14 운영자 "추세 흐름이 12/11 종가로 멈춰 있다 — 차트 안에 시간외 흐름을": 그 미국 거래일(trade_date)의
    오버나이트·프리 체결을 관측할 때마다 시·고·저·종으로 모은다. 새 거래일이면 ext_hist(1분 기록)에서 같은 거래일 점으로 시작한다.
    표시용 — 채널·5일선 판정·signals 에 쓰지 않는다. 관측한 체결만 쓰므로 관측 사이의 고가·저가는 빠질 수 있다."""
    px, at, td = on.get("px"), on.get("at"), on.get("trade_date")
    if not (isinstance(px, (int, float)) and px > 0 and isinstance(at, (int, float)) and isinstance(td, str) and len(td) == 10):
        return on
    path = path or ON_BARS
    store = _load(path)
    e = store.get(code) or {}
    if e.get("trade_date") != td:
        e = {"trade_date": td, "o": px, "h": px, "l": px, "c": px, "first_at": at, "at": at}
        hp = hist_path or Path(__file__).resolve().parent / "ext_hist.json"
        pts = [p for p in (_load(hp).get(code) or {}).get("pts") or []
               if isinstance(p, list) and len(p) >= 2 and p[1] and p[0] <= at and
               datetime.fromtimestamp(p[0] / 1000 + 4 * 3600, NY_TZ).date().isoformat() == td]
        if pts:
            e.update(o=pts[0][1], h=max(max(p[1] for p in pts), px), l=min(min(p[1] for p in pts), px), first_at=pts[0][0])
    elif at >= e.get("at", 0):
        e.update(h=max(e["h"], px), l=min(e["l"], px), c=px, at=at)
    store[code] = e
    _save(path, store)
    return {**on, "ohlc": [e["o"], e["h"], e["l"], e["c"]], "ohlc_from": e["first_at"]}


OVERNIGHT_EXTRA_TTL = 55
# 12/4: 프리마켓(18:00 KST~)에도 NH 체결을 바로 붙인다. 야후 1분봉 프리마켓은 거래가 쌓이기 전까지 비어
#   카드가 전날 '애프터마켓 마지막 체결'에 멈춰 있었다. 애프터마켓도 NH 값이 있으면 같은 칸에 쓴다. 필드 이름(overnight)은 화면 호환용.
EXT_LIVE_SESSIONS = ("OVERNIGHT", "PRE", "AFTER")


def overnight_extra(codes: list[str], now: datetime, board: dict | None = None, path: Path | None = None, fetch=None) -> dict:
    """12/4 운영자 '시간외 미국장 문제': 오버나이트(주간거래) 체결은 ext_board 시세판 19종목에만 있어서
    채널 카드의 나머지 미국 종목(MRVL·SOXS·ARM 등)은 오버나이트 중에도 '애프터마켓 마지막 체결(09:59)'에 멈춰 있었다.
    → 시세판에 없는 채널 미국 종목만 같은 extended.quote()(NH 먼저·야후 대체)로 받아 ext_board 캐시와 같은 모양으로 돌려준다.
    오버나이트·프리·애프터 세션일 때만 호출하고 55초 캐시. 표시용(reference_only) — 채널·5일선 판정에는 쓰지 않는다."""
    path = path or Path(__file__).resolve().parent / "chan_overnight_cache.json"
    import us_session
    if us_session.market_session(now.timestamp()) not in EXT_LIVE_SESSIONS:
        return {}
    have = {r.get("sym") for r in ((board or {}).get("data") or {}).get("rows") or []}
    want = [c for c in codes if c not in have and not c.startswith("^") and not c.endswith("=F")]
    if not want:
        return {}
    c = _load(path)
    if 0 <= now.timestamp() - float(c.get("at") or 0) < OVERNIGHT_EXTRA_TTL and set(want) <= set(c.get("asked") or []):
        return c
    if fetch is None:
        from extended import quote as fetch

    def one(code):
        try:
            q = fetch(code)
            return {"sym": code, **q} if q else None
        except Exception:  # noqa: BLE001 — 한 종목 실패가 카드 전체를 막지 않게
            return None
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, want) if r]
    out = {"at": now.timestamp(), "asked": want, "data": {"rows": rows}}
    _save(path, out)
    return out


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save(p: Path, d: dict) -> None:
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


# 12/11 운영자 "지수 선물 양봉인데 마이너스": 일봉 캐시를 한국 날짜로 하루 한 번 받으면 00시(동부 10시) 진행 중이던
# 전날 봉이 그대로 굳어 '전일 기준가'가 됐다(ES 12/10 실제 7,053 → 화면 7,253). 캐시 날짜를 그 시장 날짜로 —
# CME 선물은 세션 날짜(동부 18시 = 정산 뒤 넘어감), 미국·유럽 등은 현지 날짜 — 로 바꿔 전날 봉이 끝난 뒤 다시 받게 한다.
CACHE_ZONES = {"us": "America/New_York", "vix": "America/New_York", "eu": "Europe/Berlin", "tw": "Asia/Taipei",
               "cn": "Asia/Shanghai", "crypto": "UTC"}


def daily_cache_day(cc: str, code: str, now: datetime) -> str:
    """일봉 캐시를 다시 받을 기준 날짜(그 시장의 날짜)."""
    if cc == "us" and code.endswith("=F"):
        return "fut:" + (now.astimezone(NY_TZ) + timedelta(hours=FUT_SHIFT_H)).strftime("%Y-%m-%d")
    zone = CACHE_ZONES.get(cc)
    return now.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d") if zone else now.strftime("%Y-%m-%d")


def twse_daily_corrections(code, rows, now):
    """Restore verified TWSE closes within the current daily chart window."""
    if not rows:
        return rows
    local_day = now.astimezone(ZoneInfo("Asia/Taipei")).date()
    corrections = _load(ROOT / "data" / "twse-daily-corrections.json").get(code, {})
    if not corrections:
        return rows

    def trading_day(md):
        year = local_day.year - (md > local_day.strftime("%m/%d"))
        return datetime.strptime(f"{year}/{md}", "%Y/%m/%d").date()

    by_day = {row[0]: row for row in rows}
    first_day = trading_day(rows[0][0])
    for iso, values in corrections.items():
        day = datetime.fromisoformat(iso).date()
        if first_day <= day <= local_day:
            md = day.strftime("%m/%d")
            by_day[md] = [md, *values]
    return sorted(by_day.values(), key=lambda row: trading_day(row[0]))


TWSE_DAILY = keystore.state_dir() / "twse_daily.json"


def _twse_month(code: str, month: str) -> dict[str, list[float]]:
    """TWSE 공식 일별 시세(STOCK_DAY) 한 달 → {YYYY-MM-DD: [시가, 고가, 저가, 종가]}. 조회 전용·키 없음."""
    u = ("https://www.twse.com.tw/exchangeReport/STOCK_DAY?" +
         urllib.parse.urlencode({"response": "json", "date": f"{month}01", "stockNo": code.split(".")[0]}))
    j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=10).read())
    out = {}
    if j.get("stat") != "OK":
        return out
    for r in j.get("data") or []:
        try:
            y, m, d = (int(x) for x in str(r[0]).split("/"))
            o, h, l, c = (float(str(v).replace(",", "")) for v in r[3:7])
            out[f"{y + 1911:04d}-{m:02d}-{d:02d}"] = [o, h, l, c]
        except (ValueError, IndexError):
            continue                                          # '--'(거래 없음) 등
    return out


def twse_fill_gaps(code: str, rows: list[list], now: datetime, fetch=None) -> list[list]:
    """12/18 CTO(Codex 12/18 대만 인계 후속): 야후 '5d' 병합 뒤에도 00663L·00675L 은 12/17 봉이 빠져 12/18 등락률이 이틀치(+11.6%)로
    나왔다. 최근 10봉 안에 빠진 평일이 있으면 TWSE 공식 일별 시세로 그 날만 채운다(휴장일은 TWSE 에도 없어 그대로). 상장(.TW)만,
    같은 달 조회는 30분에 한 번(상태 폴더 캐시). 실패하면 그대로 둔다."""
    if not rows or not code.endswith(".TW"):
        return rows
    tz = ZoneInfo("Asia/Taipei")
    local = now.astimezone(tz).date()

    def day_of(md: str):
        year = local.year - (md > local.strftime("%m/%d"))
        return datetime.strptime(f"{year}/{md}", "%Y/%m/%d").date()

    tail = [day_of(r[0]) for r in rows[-10:]]
    missing = []
    for a, b in zip(tail, tail[1:]):
        d = a + timedelta(days=1)
        while d < b:
            if d.weekday() < 5:
                missing.append(d)
            d += timedelta(days=1)
    if not missing:
        return rows
    cache = _load(TWSE_DAILY)
    got: dict[str, list[float]] = {}
    for month in sorted({d.strftime("%Y%m") for d in missing}):
        ent = (cache.get(code) or {}).get(month) or {}
        if time.time() - float(ent.get("at") or 0) > 1800:
            try:
                ent = {"at": time.time(), "rows": (fetch or _twse_month)(code, month)}
                cache.setdefault(code, {})[month] = ent
                _save(TWSE_DAILY, cache)
            except Exception as x:  # noqa: BLE001
                ERRS.append(f"{code} TWSE 일별 {type(x).__name__}")
        got.update(ent.get("rows") or {})
    by = {r[0]: r for r in rows}
    added = 0
    for d in missing:
        v = got.get(d.isoformat())
        if v:
            md = d.strftime("%m/%d")
            by[md] = [md, *v]
            added += 1
    if not added:
        return rows
    return sorted(by.values(), key=lambda r: day_of(r[0]))


def reg_close_fix(code: str, live: list[list]) -> list[list]:
    """12/16 CTO: 정규장 밖 야후 '5d 1d' 마지막 봉 종가에 애프터 체결이 들어간 때가 있다(12/16 10:13~13:29 KST SOXL 31.10 —
    실제 12/15 정규장 종가 30.14). 그 봉 날짜가 원천 정규장 시각(regularMarketTime)의 뉴욕 날짜와 같으면 종가를 정규장 가격으로."""
    reg = YH_REG.get(code)
    if not live or not reg:
        return live
    px, ts = reg
    d = datetime.fromtimestamp(ts, NY_TZ).strftime("%m/%d")
    b = live[-1]
    if b[0] != d or not px or abs(px / b[4] - 1) < 1e-6:
        return live
    ERRS.append(f"{code} 오늘 봉 종가 {b[4]:.4g} → 정규장 종가 {px:.4g}")
    return live[:-1] + [[b[0], b[1], max(b[2], px), min(b[3], px), px]]


def us_fill_missing(code: str, rows: list[list], now: datetime, fetch=None) -> list[list]:
    """12/16 CTO: 뉴욕 자정 직후(14:04 KST) 받은 일봉에 12/15 봉이 빠져 그날 하루 종일(22:07 까지) 미국 종목이 12/14 값으로 보였다.
    정규장이 끝난 마지막 거래일 봉이 없으면 '5d 1d' 로 그 봉을 채우고, 다음 실행에 일봉을 다시 받게 캐시 날짜를 지운다(10분 간격)."""
    if not rows:
        return rows
    lim = us_session.last_regular_date(now)
    t = now.astimezone(NY_TZ)
    if lim == t.date() and t.hour * 60 + t.minute < 16 * 60 + 10:
        lim = us_session.prev_trading_day(lim)           # 오늘 정규장이 아직 안 끝났으면 전 거래일까지만 '끝난 봉'
    want = lim.strftime("%m/%d")
    have = {r[0] for r in rows}
    if want in have:
        return rows
    ERRS.append(f"{code} 일봉에 {want} 봉 없음(마지막 {rows[-1][0]}) → 5일 일봉으로 채움·일봉 다시 받기")
    dc = _load(DAILY)
    e = dc.get(code) or {}
    if time.time() - e.get("miss_try", 0) >= 600:
        dc[code] = {**e, "day": "", "miss_try": time.time()}
        _save(DAILY, dc)
    try:
        got = (fetch or (lambda c: _yahoo(c, "5d", "1d")))(code)
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"{code} 5일 일봉 {type(x).__name__}")
        return rows
    add = [r for r in got if r[0] not in have and rows[-1][0] < r[0] <= want]
    if add and add[-1][0] == want:
        add = add[:-1] + reg_close_fix(code, add[-1:])
    return rows + add


def cover_anchors(rows: list[list], anchors: dict | None, now: datetime) -> list[list]:
    """12/26 CTO: 일봉을 45개로 자르면 고정 기준점이 하루에 하나씩 창 밖으로 밀려, 선이 저절로 다른 기준점으로 바뀌거나
    (KODEX 레버리지) 카드가 통째로 사라졌다(12/25 삼성전자·삼성전자우·0193W0·0193L0 — 10/23 저점).
    운영자 "기준은 한번 정하면 그대로" → 첫 기준점 창이 들어올 때까지 일봉을 더 쓴다. NBARS_MAX 를 넘으면 45봉(기존 대체 규칙)."""
    short = rows[-NBARS:]
    if not anchors or len(rows) <= NBARS:
        return short
    try:
        need = min(_iso(anchors[k][0], now) for k in ("hi1", "lo1"))
    except (KeyError, IndexError, TypeError, ValueError):
        return short
    i = next((n for n, r in enumerate(rows) if _iso(r[0], now) >= need), len(rows))
    n = len(rows) - i
    if n <= NBARS or n > NBARS_MAX or (i == 0 and any(_iso(rows[0][0], now) > _iso(anchors[k][1], now) for k in ("hi1", "lo1"))):
        return short
    return rows[i:]


def bars(cc: str, code: str, now: datetime, keep: int = NBARS) -> tuple[list[list], bool]:
    """(일봉 + 오늘 봉, 오늘 봉이 진행 중인가). keep = 돌려줄 최대 봉 수."""
    if cc == "kr_index":
        from index_chan import bars as index_bars
        rows, live, meta = index_bars(code, now, daily_path=DAILY, live_path=LIVE, yahoo=_yahoo, keep=keep)
        INDEX_META[code] = meta
        return rows, live
    today = now.strftime("%Y-%m-%d")
    cache_day = daily_cache_day(cc, code, now)
    dc = _load(DAILY)
    e = dc.get(code) or {}
    refresh_split = code == "SNDK" and e.get("schema") != "sndk-split-20261120"
    jp_after_close = cc == "jp" and now.weekday() < 5 and now.hour * 100 + now.minute >= 1531
    refresh_jp = jp_after_close and (e.get("day") != today or not e.get("closed"))
    yahoo_daily = cc not in ("kr", "jp")
    refresh_odd = yahoo_daily and "odd" not in e                # 11/30 2차: 비정상 봉 표시가 없는 캐시는 한 번 다시 받음
    refresh_adj = yahoo_daily and not e.get("adj")               # 12/11: 배당 조정(adjclose) 전 캐시는 한 번 다시 받음
    fut = cc == "us" and code.endswith("=F")
    refresh_fut = fut and e.get("schema") != "fut-session-20261207"   # 12/7: 세션 날짜 기준으로 한 번 다시 받음
    if refresh_fut or refresh_split or refresh_jp or refresh_odd or refresh_adj or e.get("day") != cache_day or not e.get("rows"):  # 원본 일봉은 (그 시장 날짜로) 하루 한 번
        rows, odd = [], []
        try:
            if cc == "kr":
                rows = _kis_daily(code)
            elif cc == "jp":
                rows = _nh_jp_daily(code, now)
            else:
                rows = _yahoo(code, "6mo", "1d", odd, shift_h=FUT_SHIFT_H) if fut else _yahoo(code, "6mo", "1d", odd)
        except Exception as x:  # noqa: BLE001
            ERRS.append(f"{code} 일봉 {type(x).__name__}")
        fetched = bool(rows)
        if not rows and cc == "jp":
            try:
                rows = _yahoo(code, "6mo", "1d")
                if rows:
                    ERRS.append(f"{code} NH 일봉 실패 → Yahoo 일봉 임시 사용")
            except Exception as x:  # noqa: BLE001
                ERRS.append(f"{code} Yahoo 대체 일봉 {type(x).__name__}")
        if not rows and cc == "kr":                              # 11/17: 서버에서 한투 일봉 실패 → 키움 일봉(ka10081)으로
            ERRS.append(f"{code} 한투 일봉 없음 → 키움")
            try:
                rows = _kiwoom_daily(code)
            except Exception as x:  # noqa: BLE001
                ERRS.append(f"{code} 키움 일봉 {type(x).__name__}")
        if not rows and cc == "kr":
            try:
                rows = _naver_daily(code)
                ERRS.append(f"{code} 네이버 일봉 사용")
            except Exception as x:  # noqa: BLE001
                ERRS.append(f"{code} 네이버 일봉 {type(x).__name__}")
        if not rows and refresh_split:
            return [], False
        if not rows and cc != "jp":
            rows = e.get("rows") or []
        if rows:
            dc[code] = {"day": cache_day, "rows": rows[-90:]}
            if yahoo_daily:
                dc[code]["odd"] = odd if fetched else list(e.get("odd") or [])
                if fetched:
                    dc[code]["adj"] = 1
            if code == "SNDK":
                dc[code]["schema"] = "sndk-split-20261120"
            if fut:
                dc[code]["schema"] = "fut-session-20261207"
            if cc == "jp":
                dc[code]["closed"] = jp_after_close and rows[-1][0] == now.strftime("%m/%d")
            _save(DAILY, dc)
        e = dc.get(code) or {}
    rows = [list(r) for r in e.get("rows") or []]
    ODD[code] = list(e.get("odd") or [])
    if cc == "jp":                                         # NH 일봉은 거래량이 없어 하루 종일 한 값(시=고=저=종, 스톱高 고정 등)만 비정상 봉으로
        ODD[code] = [r[0] for r in rows if r[1] == r[2] == r[3] == r[4]]
    if cc == "jp" and rows and jp_daily_stale(rows[-1][0], now) and time.time() - e.get("kis_try", 0) >= 600:
        rows = _jp_fill_kis(code, rows, now)                # 11/28: NH 일봉에 최근 거래일(11/27) 봉이 없으면 한투 해외 일봉으로 채움
        dc[code] = {**e, "rows": rows[-90:], "kis_try": time.time()}
        _save(DAILY, dc)
    lc = _load(LIVE); le = lc.get(code) or {}
    live = None
    if time.time() - le.get("t", 0) < 55 and (code != "SNDK" or le.get("interval") == "1d"):
        live = le.get("bars")
        if le.get("at"):
            LIVE_AT[code] = le["at"]
    else:
        try:
            if cc == "kr":
                hm = now.hour * 100 + now.minute
                live = [_kis_now(code)] if now.weekday() < 5 and hm >= 900 and today not in KRX_CLOSED else []
                live = [b for b in live if b]
            elif cc == "jp":
                # Closed market: use the latest daily close; do not query the live quote endpoint.
                if _open_now("jp", now):
                    nh_bar = _nh_jp_bar(code, now, rows)
                    live = [nh_bar] if nh_bar else []
                else:
                    live = []
            elif cc == "tw":
                # 종가 한 건만 붙이면 캐시에 없는 직전 거래일이 빠져 다일 등락률이 된다.
                live = _yahoo(code, "5d", "1d")
            elif cc in ("vix", "crypto") or code == "SNDK":
                # 분할 조정된 일봉의 시가·고가·저가를 마지막 시간봉으로 덮지 않는다.
                live = _yahoo(code, "5d", "1d")[-1:]
            elif cc == "us" and not code.endswith("=F") and not _open_now("us", now, code):
                # 11/28 운영자 "조기 마감 종가 위주": 정규장 밖에서는 60분봉 마지막 값(AVGO 310.70, 13:00 종가 경매 빠짐)이 아니라
                # 일봉 종가(정규장 공식 종가 312.34)를 쓴다. 애프터마켓은 카드 보조 줄로 따로.
                live = reg_close_fix(code, _yahoo(code, "5d", "1d")[-1:])
            else:
                live = (_yahoo(code, "5d", "60m", shift_h=FUT_SHIFT_H) if fut else _yahoo(code, "5d", "60m"))[-1:]   # 오늘(마지막 날)만 — 전날은 일봉 종가 그대로
            lc[code] = {"t": time.time(), "bars": live}
            if cc in ("tw", "cn") and live and YH_AT.get(code):
                lc[code]["at"] = LIVE_AT[code] = YH_AT[code]
            if code == "SNDK":
                lc[code]["interval"] = "1d"
            _save(LIVE, lc)
        except Exception:  # noqa: BLE001
            # 12/1 CTO: 조회 실패 때 오래된 저장본을 '지금 값'처럼 쓰지 않는다 — 5분 넘은 저장본은 버리고 일봉(지난 값 표시)으로
            fresh = time.time() - le.get("t", 0) < 300
            live = (le.get("bars") or []) if fresh and (code != "SNDK" or le.get("interval") == "1d") else []
            ERRS.append(f"{code} 현재가 실패 → {'직전 저장본(5분 안)' if live else '일봉만'}")
    if code == "SNDK" and rows and live and not 0.4 <= live[-1][4] / rows[-1][4] <= 2.5:
        ERRS.append("SNDK 분할 가격 기준 불일치")
        live = []
    if cc == "us" and live:                                # 11/20: CME 선물은 야후가 약 10분 늦다 → NH 실시간 현재가로 오늘 봉 종가
        try:
            from nhfut import cme_live
            q = cme_live(code, ref=live[-1][4])
            if q:
                from nhfut import roll_spread               # 12/14: 월물이 다르면 야후 월물 수준으로 환산(차트·판정 일관)
                prev_close = live[-2][4] if len(live) > 1 else (rows[-1][4] if rows and rows[-1][0] != live[-1][0] else None)
                sp = roll_spread(q, prev_close)
                px = q["px"] - sp if sp else q["px"]
                d, o, h, l, _ = live[-1][:5]
                live = live[:-1] + [[d, o, max(h, px), min(l, px), px]]
        except Exception:  # noqa: BLE001
            pass
    if cc in ("jp", "tw") and live:
        recent = {r[0]: r for r in live}
        rows = [recent.pop(r[0], r) for r in rows]
        # Backfill missing recent sessions in chronological order, including year rollover.
        rows.extend(recent.values())
        if cc == "tw":
            today = now.astimezone(ZoneInfo("Asia/Taipei")).strftime("%m/%d")
            rows.sort(key=lambda r: (r[0] <= today, r[0]))
        else:
            rows.sort(key=lambda r: (r[0] > now.strftime("%m/%d"), r[0]))
    for b in ([] if cc in ("jp", "tw") else live) or []:                                   # 같은 날짜는 바꾸고, 새 날짜는 붙인다
        if rows and rows[-1][0] == b[0]:
            rows[-1] = b
        elif not rows or b[0] > rows[-1][0] or (rows[-1][0][:2] == "12" and b[0][:2] == "01"):
            rows.append(b)
    if cc == "us" and not code.endswith("=F"):
        # 12/1 dev-20261201-1300: 나스닥 오버나이트(한국 11:00~)·프리마켓 체결로 '정규장이 아직 안 열린 거래일' 일봉이 생기면
        # 그 봉을 빼고 직전 정규장 종가까지만 쓴다 — 채널·5일선·일봉·long_core 판정은 정규장 종가 기준 유지
        rows = us_session.regular_rows(rows, now)
        rows = us_fill_missing(code, rows, now)
    if cc == "kr" and rows and now.weekday() < 5 and now.hour * 100 + now.minute >= 1531 and rows[-1][0] == now.strftime("%m/%d"):
        kc = _krx_close(code, now)                         # 장 마감 뒤 종가는 KRX 값만(넥장은 it['nxt']로 따로)
        if kc:
            d, o, h, l, _ = rows[-1][:5]
            rows[-1] = [d, o, max(h, kc), min(l, kc), kc]
    if cc == "kr":
        rows = kr_daily_corrections(code, rows, now)
    if cc == "tw":
        rows = twse_daily_corrections(code, rows, now)
        rows = twse_fill_gaps(code, rows, now)
    in_session = _is_current_session_bar(cc, live, rows, now, code)
    return rows[-keep:], in_session


# 11/30 운영자: 지수(상해종합·항셍·VIX)는 통화가 아니라 포인트로 표시하고 가격제한폭을 따지지 않는다.
# 12/6 CIO: 채널을 억지로 긋지 않고 전고점·전저점 수평선으로 보는 종목 — 기준점 자동 대체(12/12)도 하지 않는다
NO_CHANNEL = {"^VIX", "8046.TW"}   # 12/14 운영자 "섹터별 추세선 다시": NVDQ·SOXS·SKDD·다이요유덴·삼성 인버스 2X 코스닥150 은 새 기준점(channels.json anchors_trial_20261214)으로 채널 다시 그림
POINT_CODES = {"000001.SS", "^HSI", "^VIX", "^SOX", "^GSPC", "^IXIC", "^GDAXI", "^FCHI", "^STOXX50E"}   # ^SOX: 12/1 표시용 반도체 지수(코드명 SOX 아님 — long_core SOXL chan ["SOX",…] 이 켜지지 않게)


def hk_code(code: str) -> bool:
    """홍콩 거래소 종목·지수(거래시간 09:30~12:00·13:00~16:00, HK$)."""
    return code.endswith(".HK") or code == "^HSI"


def cn_limit_pct(code: str) -> float | None:
    """중국 본토 가격제한폭(%): 커촹반 688·촹예반 300/301 = 20, 그 밖 상하이·선전 = 10. 홍콩은 없음(None). ST 종목은 따지지 않음."""
    if hk_code(code) or code in POINT_CODES:
        return None
    return 20.0 if code.startswith(("688", "689", "300", "301")) else 10.0


def cn_limit_state(code: str, chg: float | None) -> str | None:
    """등락률이 가격제한폭에 닿았으면(0.05%p 안) '상한가'·'하한가'."""
    lim = cn_limit_pct(code)
    if lim is None or chg is None:
        return None
    return "상한가" if chg >= lim - 0.05 else "하한가" if chg <= -lim + 0.05 else None


# NYSE 조기 마감(현지 13:00 = 분 780)·휴장일은 tools/us_session.json 한 곳에서(12/1 dev-20261201-1300)


def _open_now(cc: str, now: datetime, code: str = "") -> bool:
    if cc == "kr":
        hm = now.hour * 100 + now.minute
        return now.weekday() < 5 and 900 <= hm < 1530 and now.strftime("%Y-%m-%d") not in KRX_CLOSED
    if cc == "jp":
        hm = now.hour * 100 + now.minute
        return now.weekday() < 5 and (900 <= hm < 1130 or 1230 <= hm < 1530)
    if cc == "tw":
        local = now.astimezone(ZoneInfo("Asia/Taipei"))
        return local.weekday() < 5 and 900 <= local.hour * 100 + local.minute < 1330
    if cc == "crypto":                                      # 11/30 운영자: 비트코인은 24시간 거래
        return True
    if cc == "eu":                                          # 12/7 운영자 "유럽 지수도": 프랑크푸르트·파리 09:00~17:30(현지, 서머타임 자동)
        local = now.astimezone(ZoneInfo("Europe/Berlin"))
        return local.weekday() < 5 and 900 <= local.hour * 100 + local.minute < 1730
    if cc == "cn":                                          # 11/28: 홍콩 09:30~12:00·13:00~16:00, 상하이·선전 09:30~11:30·13:00~15:00(현지)
        local = now.astimezone(ZoneInfo("Asia/Shanghai"))
        hm = local.hour * 100 + local.minute
        if hk_code(code):
            return local.weekday() < 5 and (930 <= hm < 1200 or 1300 <= hm < 1600)
        return local.weekday() < 5 and (930 <= hm < 1130 or 1300 <= hm < 1500)
    if cc == "us" and code.endswith("=F"):
        return cme_open(now)
    # 미국 정규장(09:30~16:00 동부, DST·휴장일·조기 마감 13:00 반영 — 11/28 운영자 조기 마감 종가 기준). 오버나이트·프리·애프터는 장중 아님
    return us_session.market_session(now) == "REGULAR"


def _is_current_session_bar(cc: str, live: list[list], rows: list[list], now: datetime, code: str = "") -> bool:
    """장중 표시는 해당 시장의 오늘 날짜 봉이 실제로 있을 때만 허용한다."""
    zones = {"kr": "Asia/Seoul", "jp": "Asia/Tokyo", "tw": "Asia/Taipei", "us": "America/New_York", "cn": "Asia/Shanghai",
             "vix": "America/New_York", "crypto": "UTC", "eu": "Europe/Berlin"}
    zone = zones.get(cc)
    if not zone or not live or not rows:
        return False
    day = fut_session_day(now) if cc == "us" and code.endswith("=F") else now.astimezone(ZoneInfo(zone)).strftime("%m/%d")
    return live[-1][0] == rows[-1][0] == day and _open_now(cc, now, code)


def wk_res(rows: list, px: float, k: int = 2) -> dict | None:
    """12/18 운영자 "주봉 저항 확실히": 주봉(이번 주 봉 제외) 고점 중 앞뒤 2주보다 높은 봉, 지금 가격 위 가장 가까운 것.
    사이트 news.js chWkRes·market-site long_pick.next_res 와 같은 규칙."""
    r = rows[:-1]
    best = None
    for i in range(k, len(r)):
        h = float(r[i][2])
        if all((r[j][2] < h if j < i else r[j][2] <= h) for j in range(i - k, min(len(r), i + k + 1)) if j != i) and h > px * 1.002:
            if not best or h < best["v"]:
                best = {"v": round(h, 6), "d": r[i][0]}
    return best


def ext_weeks(w: list, daily: list, now: datetime | None = None) -> list:
    """12/18 운영자 "일봉 주봉 똑같이 시간외 포함": 받은 주봉(정규장)을 일봉 차트 봉(미국 시간외·한국 NXT 포함)으로 다시 만든다.
    사이트 news.js chWkRows 와 같은 규칙 — 일봉이 있는 주는 시·고·저·종을 그 주 일봉으로, 첫 주(일부만 있음)는 고저만 넓힘,
    일봉이 없는 옛 주는 받은 주봉 그대로, 주봉에 없는 새 주는 일봉으로 만든다."""
    from chan_weekly import md_date, monday
    now = now or datetime.now(KST)
    rows = [list(r) for r in w]
    by = {r[0]: r for r in rows}
    dw: dict = {}
    for d in daily or []:
        try:
            if not (float(d[2]) > 0 and float(d[3]) > 0):
                continue
            dt = md_date(d[0], now)
        except (TypeError, ValueError, IndexError):
            continue
        if not dt:
            continue
        k = monday(dt).isoformat()
        r = dw.get(k)
        dw[k] = [k, r[1], max(r[2], d[2]), min(r[3], d[3]), d[4]] if r else [k, d[1], d[2], d[3], d[4]]
    first = min(dw) if dw else None
    for k, b in dw.items():
        r = by.get(k)
        if r is None:
            rows.append(list(b))
        elif k == first and rows:
            r[2], r[3] = max(r[2], b[2]), min(r[3], b[3])
        else:
            r[1:5] = b[1:5]
    rows.sort(key=lambda r: r[0])
    return rows


def attach_wk_res(groups: list, path: Path | None = None, now: datetime | None = None) -> None:
    """일봉 카드에 주봉 저항(wk_res)을 붙인다 — 사이트는 주봉 자료를 따로 받지 않고도 일봉 화면에 그린다.
    12/18: 주봉은 일봉 차트 봉(시간외·NXT 포함)으로 다시 만든 것, 기준 가격은 카드 현재가(시간외 포함)."""
    p = path or Path(__file__).resolve().parents[1] / "data" / "weekly.json"
    items = (_load(p).get("items") or {})
    for g in groups:
        for it in g["items"]:
            view = it.get("ext_chart") or it.get("display") or {}
            daily = view.get("rows") or it.get("rows") or []
            px = view.get("px") or it.get("px")
            w = (items.get(it["code"]) or {}).get("rows") or []
            if it["code"] != "998405.T":
                w = ext_weeks(w, daily, now)
            if len(w) > 3 and px:
                r = wk_res(w, float(px))
                if r:
                    it["wk_res"] = r


def build(now: datetime | None = None) -> dict:
    realtime_clock = now is None
    now = now or datetime.now(KST)
    ERRS.clear()
    INDEX_META.clear()
    c = json.loads(CONF.read_text(encoding="utf-8"))
    from session_chan import collect as collect_sessions, display as display_session, closed_nxt_quote, krx_after_quote, ohlc as session_ohlc
    session_cache_path = keystore.state_dir() / "chan_sessions.json"
    session_quotes, session_errors = collect_sessions(c["groups"], now, session_cache_path)
    session_cache = _load(session_cache_path)
    session_archive = session_cache.get("_history") or {}
    session_finals = session_cache.get("_kr_final") or {}
    ext_cache = _load(Path(__file__).resolve().parent / "ext_board_cache.json")   # 12/1 오버나이트 표시용(판정 제외)
    try:                                                        # 12/4: 시세판 밖 채널 미국 종목의 오버나이트도 받는다(표시용)
        on_extra = overnight_extra([code for g in c["groups"] if g["cc"] == "us" for code, _ in g["items"]], now, ext_cache)
    except Exception:  # noqa: BLE001
        on_extra = {}
    groups, events = [], []
    contact_policy = json.dumps(c.get("contact_rules") or {}, sort_keys=True)
    log = _load(LOG); prev = log.get("last", {}) if log.get("contact_policy") == contact_policy else {}; hist = log.get("events", [])
    signals = [s for s in log.get("signals", []) if now.timestamp() * 1000 - s["ts"] < 20 * 3600_000 and s.get("contact_policy") == contact_policy]   # 오늘(20시간 안) 시그널만
    watch_signals = [s for s in log.get("watch_signals", [])
                     if now.timestamp() * 1000 - s["ts"] < 20 * 3600_000 and s.get("contact_policy") == contact_policy]
    resists = [s for s in log.get("resists", []) if now.timestamp() * 1000 - s["ts"] < 20 * 3600_000 and s.get("contact_policy") == contact_policy]   # 5일선 저항(11/18), 주문용 signals 와 따로
    kr_codes = [code for g in c["groups"] if g["cc"] == "kr" for code, _ in g["items"]]
    nxq = _nxt_quotes(kr_codes, now)
    krx_after = _krx_after_quotes(kr_codes, nxq, now)
    try:                                                        # 11/20: 매일 기준가(전일 KRX 종가)를 모아 KRX 종가 줄을 잇는다
        archive_krx(_krx_prev(kr_codes, now), now)
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"KRX 종가 저장 {type(x).__name__}")
    ipo_cfg = c.get("ipo") or {}
    monitor_codes = set((c.get("leveraged_monitor") or {}).get("codes") or [])
    auto_codes = set(c.get("auto_anchor_codes") or [])          # 12/26: 새로 넣은 해외 종목 — 자체 일봉으로 기준점을 한 번 골라 고정
    monitor_new = set((c.get("leveraged_monitor") or {}).get("new_codes") or []) | auto_codes
    monitor_codes |= auto_codes
    monitor_state = keystore.state_dir() / "chan_monitor_anchors.json"
    monitor_anchors = _load(monitor_state)

    def pending(code, name, rows, live, reason):
        item = {"code": code, "name": name, "history_pending": reason, "daily_n": len(rows),
                "live": bool(live), "stale": not live, "rows": rows, "dd": 0}   # 12/15 운영자: 일봉이 모자라도 시세가 살아 있으면 등락률 순위(금·은·동)에 넣는다
        if rows:
            item.update(day=rows[-1][0], px=rows[-1][4],
                        ma5=round(sum(r[4] for r in rows[-5:]) / 5, 4) if len(rows) >= 5 else None)
        if len(rows) >= 2 and rows[-2][4] > 0:
            item["chg"] = round((rows[-1][4] / rows[-2][4] - 1) * 100, 2)
        on = ext_overnight(code, now, ext_cache) or (ext_overnight(code, now, on_extra) if on_extra else None)
        if on:
            item["overnight"] = on_bar(code, on)
        return item
    for g in c["groups"]:
        items = []
        for code, name in g["items"]:
            if code in ipo_cfg:                                 # 11/20 운영자: 상장 초기 종목(ANT)은 채널 대신 공모가·시가·고점 기준 카드
                try:
                    it = ipo_item(code, name, ipo_cfg[code], now)
                except Exception as x:  # noqa: BLE001
                    it = None
                    ERRS.append(f"{code} 상장 초기 시세 {type(x).__name__}")
                # 11/30 22시 운영자 "추세는 잡히면 표시": 상장 뒤 일봉이 채널 기준(CHAN_MIN_ROWS)을 채우면 다른 종목과 같은 채널 카드로 자동 전환
                if not ipo_graduated(it):
                    if it:
                        items.append(it)
                    else:
                        ERRS.append(f"{code} 상장 초기 시세 없음")
                    continue
            fcc = "kr_index" if code in POINT_CODES else "hk" if g["cc"] == "cn" and hk_code(code) else g["cc"]   # 금액 표기(홍콩 HK$·본토 위안·지수 pt)
            try:
                observed_at = datetime.now(KST) if realtime_clock and g["cc"] == "kr_index" else now
                full, live = bars(g["cc"], code, observed_at, 90)
                rows = full[-NBARS:]
            except Exception as x:  # noqa: BLE001
                ERRS.append(f"{code} 시세 {type(x).__name__}")
                if code in monitor_codes:
                    items.append(pending(code, name, [], False, "시세 확인 중"))
                continue
            if len(rows) < CHAN_MIN_ROWS:
                ERRS.append(f"{code} 일봉 {len(rows)}개뿐")
                if code in monitor_codes:
                    items.append(pending(code, name, rows, live, "일봉 축적 중"))
                continue
            rules = {**(c.get("contact_rules") or {}), "exclude_days": ODD.get(code) or []}
            if code in monitor_new and code not in (c.get("anchors_by_code") or {}):
                anc = monitor_anchors.get(code)
                if not anc:
                    anc = best_anchors(rows, rules)
                    if anc:
                        monitor_anchors[code] = anc
                        _save(monitor_state, monitor_anchors)
                if not anc:
                    items.append(pending(code, name, rows, live, "채널 기준점 검증 대기"))
                    continue
            else:
                anc = auto_anchors(code, rows, c, rules=rules) or (best_anchors(rows, rules) if code in ipo_cfg else None) or c["anchors"]   # 상장 초기에서 넘어온 종목은 공통 기준점 날짜가 상장 전이라 자기 일봉으로 고름   # 11/28: 종목별 기준점(중국·홍콩) 우선, 일주일마다 자동 갱신
            if g.get("inverse") and code not in (c.get("anchors_by_code") or {}):   # 종목별 기준점은 그 종목 자체 일봉으로 고른 것이라 뒤집지 않음(11/28 SOXS)
                # 11/21 운영자 "SKDD 하방 지지선 오류": 인버스는 기초자산과 반대로 움직이므로
                anc = {"hi1": anc["lo1"], "hi2": anc["lo2"], "lo1": anc["hi1"], "lo2": anc["hi2"]}   # 기초자산 저점 구간 = 인버스 고점 구간
            rows = cover_anchors(full, anc, now)
            index_stale = g["cc"] == "kr_index" and INDEX_META.get(code, {}).get("stale")
            provisional = index_stale and rows[-1][0] == observed_at.strftime("%m/%d")
            ch = channel(rows, anc, rules, last_closed=not (live or provisional))
            if not ch and code not in NO_CHANNEL:                 # 12/26: 공통 기준점을 쓰는 종목(삼성전자 등)도 같은 대체
                # 12/12 운영자 "S&P500 안 보임": 고정 기준점 날짜(10/08 등)가 45봉 창 밖으로 밀리면 채널이 안 그려져 카드가 통째로 빠졌다
                # → 그 종목 자체 일봉에서 기준점을 다시 고른다(12/7 CTO 방침 '자체 일봉 best_anchors'와 같은 방식). 고정값은 그대로 두고 기록만 남긴다.
                alt = best_anchors(rows, rules)
                ch = channel(rows, alt, rules, last_closed=not (live or provisional)) if alt else None
                if ch:
                    ERRS.append(f"{code} 고정 기준점이 일봉 범위 밖 → 자체 일봉 기준점 사용")
            if not ch:
                ERRS.append(f"{code} 채널 기준점 없음")
                if code in monitor_codes or g["cc"] in ("kr", "kr_index"):   # 12/26: 국내는 선을 못 그어도 시세 카드는 남긴다(매매 판정이 값을 읽음)
                    items.append(pending(code, name, rows, live, "채널 기준점 검증 대기"))
                continue
            if len(rows) > NBARS:                                  # 전고점·전저점은 지금까지처럼 최근 45봉에서만
                ch.update(levels(rows[-NBARS:], rows[-1][4], exclude_days=rules.get("exclude_days")))
            kb = None
            if g["cc"] == "kr":                                   # 11/20 운영자: 5일선 = 통합 종가, 기준가 = KRX 종가
                try:
                    kb = kr_basis(code, rows, now, nxq.get(code), session_finals.get(code))
                    ch["ma5"] = kb["ma5"]
                except Exception as x:  # noqa: BLE001
                    ERRS.append(f"{code} 통합·KRX 종가 {type(x).__name__}")
            o, h, l, px = rows[-1][1:5]
            pc = kb["base"] if kb else rows[-2][4]
            pcu = kb["u"][-2] if kb else pc                       # 시그널 '어제 종가'는 5일선과 같은 통합 기준
            cd = candle(o, h, l, px, pc)
            st = state(ch, px, live)
            if index_stale and st == "돌파 확인":
                st = "돌파 관찰·상단 근접"
            was0 = (prev.get(code) or {}).get("state")       # 11/17: 3% 경계에서 오락가락(채널 안↔상단 근접) 막기 — 나갈 때는 3.5%
            if was0 == "상단 근접" and st == "채널 안" and res_gap(ch, px) <= 3.5:
                st = "상단 근접"
            market_stale = g["cc"] != "kr_index" and _open_now(g["cc"], now, code) and not live
            if g["cc"] == "jp" and not market_stale and jp_daily_stale(rows[-1][0], now):   # 11/28: NH 일봉에 전 거래일 봉이 없으면 지난 값 표시
                market_stale = True
            it = {"code": code, "name": name, "day": rows[-1][0], "live": live, "stale": market_stale, "px": px, "chg": round((px / pc - 1) * 100, 2),
                  "candle": cd, "state": st, **stage(rows, ch, px), "rows": [[r[0]] + [round(x, 2) for x in r[1:5]] for r in rows],
                  **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in ch.items()}}
            odd_days = [r[0] for r in rows if r[0] in set(ODD.get(code) or [])]
            if odd_days:                                          # 11/30 2차: 화면·점검용 — 기준점·접촉에서 뺀 비정상 봉
                it["odd_days"] = odd_days
            if g["cc"] == "jp":
                it["source"] = "NH투자증권 · 15분 지연"
                if live and JP_AT.get(code):
                    it["source_at"] = JP_AT[code]
                it["base_day"] = rows[-2][0]
                if market_stale:
                    it["stale_note"] = f"{it['day']} 기준 지난 값(최근 거래일 봉 없음)"
            if g["cc"] == "tw":
                it["source"] = "Yahoo 일봉 · 지연 가능"
            if g["cc"] == "cn":                                   # 11/28 1b: 중국·홍콩 — Yahoo 일봉 + 당일 60분봉(일봉 당일 값이 비어 옴)
                it["source"] = "Yahoo 일봉·60분봉 · 지연 가능"
            if g["cc"] in ("tw", "cn") and live and LIVE_AT.get(code):   # 12/14 운영자: 오늘 봉의 마지막 체결 시각(화면 'HH:MM KST')
                at_day = datetime.fromtimestamp(LIVE_AT[code] / 1000, ZoneInfo("Asia/Taipei" if g["cc"] == "tw" else "Asia/Shanghai")).strftime("%m/%d")
                if at_day == rows[-1][0] and LIVE_AT[code] <= time.time() * 1000 + 60000:
                    it["source_at"] = LIVE_AT[code]
                it["limit_pct"] = cn_limit_pct(code)
                lim = cn_limit_state(code, it["chg"])
                if lim:
                    it["limit"] = lim
                    it["name"] = f"{name} · {lim}"
            if g["cc"] == "kr_index":
                index_meta = INDEX_META.get(code, {})
                it.update(index_meta)
                if index_meta.get("stale"):
                    ERRS.append(f"{code} 지수 실시간 원천 미확인 · {index_meta.get('live_diagnostic', '갱신 대기')}")
            if kb:
                it.update(ma5_krx=round(kb["ma5_krx"], 2), krx_close=kb["krx_close"], krx_close_day=kb["krx_close_day"],
                          uni_close=kb["uni_close"], uni_close_day=kb["uni_close_day"], uni_final_at=kb["uni_final_at"],
                          uni_sma5_closed=kb["uni_sma5_closed"], uni_below_sma5=kb["uni_below_sma5"], base=kb["base"],
                          reg_closes=[[r[0], round(v, 2)] for r, v in zip(rows, kb["u"])][:-1],
                          ma5_basis="통합 종가(KRX+넥장 20시) 4일 + 현재가" + (f" · 통합 {kb['miss_u']}일 KRX로 대체" if kb["miss_u"] else ""),
                          krx_missing=kb["miss_k"], nxt_none=kb["nxt_none"])
            if g["cc"] == "kr" and code in nxq:
                nq = nxq[code]
                it["nxt"] = nq
            if g["cc"] == "kr" and code in nxq and not nxq[code].get("last_only"):
                it["nxt"] = {**nq, "vs_krx": round((nq["px"] / px - 1) * 100, 2) if rows[-1][0] == now.strftime("%m/%d") else None,
                             **nxt_view([r[:4] + [v] for r, v in zip(rows, kb["u"])] if kb else rows, ch, nq["px"], now.strftime("%m/%d"))}
            if g["cc"] in ("kr", "us"):
                sq = session_quotes.get(code)
                # Keep the combined high even when the after-hours quote is secondary.
                if not code.endswith("=F"):
                    day_key = _iso(rows[-1][0], now)
                    combined = session_ohlc((session_archive.get(code) or {}).get(day_key))
                    if combined:
                        it["session_high"] = {"day": rows[-1][0], "high": combined[1]}
                nq = nxq.get(code) if g["cc"] == "kr" else None
                if g["cc"] == "kr" and nq and nq.get("session") == "애프터" and nq.get("day") == _iso(rows[-1][0], now):
                    archived = (session_archive.get(code) or {}).get(nq["day"])
                    closed = closed_nxt_quote(archived, nq, now)
                    if closed and not (kb and kb["uni_final_at"]) and (not sq or not sq.get("provider_open") or sq.get("day") != nq["day"]):
                        sq = closed
                if g["cc"] == "kr" and not sq and not nq and code in krx_after and rows[-1][0] == now.strftime("%m/%d"):
                    sq = krx_after_quote(rows[-1][1:5], krx_after[code], now)
                if sq:
                    try:
                        view = display_session(rows, sq, anc, c.get("contact_rules"), now=now,
                                               channel=channel, candle=candle, state=state)
                        if view and kb:                    # 통합 5일선·KRX 기준가로 맞춘다
                            uc = {r[0]: v for r, v in zip(rows, kb["u"])}
                            prior = [uc[r[0]] for r in rows if r[0] != view["day"]][-4:]
                            if len(prior) == 4:
                                view["ma5"] = (sum(prior) + view["px"]) / 5
                                view["above_ma5"] = view["px"] > view["ma5"]
                            view["reg_closes"] = [[d, round(v, 2)] for d, v in uc.items() if d != view["day"]]
                            view["ma5_basis"] = it["ma5_basis"]
                            kbase = {r[0]: v for r, v in zip(rows, kb["k"])}.get(view.get("base_day"))
                            if kbase:
                                view.update(base=kbase, change=round(view["px"] - kbase, 4), chg=round((view["px"] / kbase - 1) * 100, 2))
                        if view and g["cc"] == "us" and view.get("session") == "애프터마켓":
                            # 11/28 운영자: 미국 정규장 마감 뒤 카드 주 등락 = 정규장(조기 마감 포함) 종가 등락, 애프터마켓은 보조 줄.
                            # 거래가 뜸한 종목(ARM·STX·KLAC 등)의 오래된 애프터 1분봉이 '자료 확인 중'으로 카드를 덮던 문제도 함께 막는다.
                            it["after"] = {"px": view["px"], "chg": view["chg"], "base": view.get("base"),
                                           "at": view.get("source_at"), "live": bool(view.get("live"))}
                            # 12/12 운영자 "KORU 등 미국 주식 시간외까지 차트 흐름 다시, 레버리지·인버스·다른 종목도":
                            # 애프터마켓·장 마감 뒤에도 차트 봉은 확장세션(프리+정규+애프터)으로 그린다. 카드 현재가·등락·판정은
                            # 11/28 규칙대로 정규장 종가 그대로 — 차트 봉만 넘긴다(display 로 넣으면 띠·판정이 애프터 값을 쓰게 된다).
                            it["ext_chart"] = {"rows": view["rows"], "reg_closes": view.get("reg_closes"), "day": view.get("day"),
                                               "px": view["px"], "session": view.get("session"), "at": view.get("source_at")}
                        elif view:
                            it["display"] = view
                    except (ValueError, TypeError, KeyError, IndexError):
                        session_errors.append(f"{code} 확장차트 계산 확인")
                if "display" not in it and "after" not in it:
                    it["session_note"] = "통합·확장세션 OHLC 미확인 — 정규장 차트 표시"
                if g["cc"] == "us" and not code.endswith("=F"):
                    on = ext_overnight(code, now, ext_cache) or (ext_overnight(code, now, on_extra) if on_extra else None)
                    if on:
                        try:
                            on = on_bar(code, on)
                        except Exception:  # noqa: BLE001 — 진행 봉 기록이 실패해도 시세 칸은 그대로
                            pass
                        it["overnight"] = on
            items.append(it)
            key = f"{code}"
            was = prev.get(key) or {}
            quiet = bool(g.get("display_only")) or code in monitor_new                   # 12/1 운영자 '추천대로': 표시용 그룹(^SOX)은 시그널·사건 기록 없음(판정·주문 재료 아님)
            stamp = f"{rows[-1][0]}"
            if not quiet and not index_stale and was.get("state") and was.get("state") != st:
                events.append({"ts": int(now.timestamp() * 1000), "code": code, "text": f"{name}: {was['state']} → {st} ({_fmt(fcc, px)}, 상단선 {_fmt(fcc, ch['up_now'])}, 5일선 {_fmt(fcc, ch['ma5'])})"})
            if not quiet and live and cd["kind"] in ("bigup", "bigdn", "hammer", "shoot", "doji") and was.get("shape") != f"{stamp}:{cd['kind']}":
                events.append({"ts": int(now.timestamp() * 1000), "code": code, "text": f"{name}: 오늘 캔들 {cd['name']} (시가 대비 {cd['vs_open']:+.2f}%, {_fmt(fcc, px)})"})
                was = {**was, "shape": f"{stamp}:{cd['kind']}"}
            # 11/17 운영자: 오늘 봉이 5일선을 위로 넘으면 시그널(어제 종가는 어제까지 5일선 아래였을 때). 하루 한 번
            closes = kb["u"] if kb else [r[4] for r in rows]
            ma5_prev = sum(closes[-6:-1]) / 5 if len(closes) >= 6 else None
            it["gap_low"] = round((ch["lo_now"] / px - 1) * 100, 2)             # 하락 추세 지속 시 다음 채널 지지선까지
            it["above_ma5"] = px > ch["ma5"]
            if not quiet and code != "NVDL" and live and ch["channel_valid"] and ma5_prev and pcu <= ma5_prev and px > ch["ma5"] and was.get("ma5sig") != stamp:
                sig = {"ts": int(now.timestamp() * 1000), "day": stamp, "code": code, "name": name, "cc": g["cc"], "contact_policy": contact_policy,
                       "text": _josa(f"📐 5일선 돌파 시그널 — {name} {_fmt(fcc, px)}가 5일선 {_fmt(fcc, ch['ma5'])} 위로 (어제 {_fmt(fcc, pcu)}는 5일선 아래) · 채널 상단선 {_fmt(fcc, ch['up_now'])}까지 {((ch['up_now'] / px - 1) * 100):+.1f}%")}
                signals.append(sig)
                events.append({"ts": sig["ts"], "code": code, "text": sig["text"]})
                was = {**was, "ma5sig": stamp}
            if not quiet and live and not it.get("stale") and breakout_watch(it, px) and was.get("watch_day") != stamp:
                gap = (it["up_now"] / px - 1) * 100
                watch_signals.append({"ts": int(now.timestamp() * 1000), "day": stamp, "code": code,
                                      "name": name, "cc": g["cc"], "contact_policy": contact_policy,
                                      "text": f"📐 돌파 관찰 — {name} 5일선 위 · 채널 상단까지 {gap:+.1f}% · 종가·지지 확인 필요"})
                was = {**was, "watch_day": stamp}
            # 11/18 운영자 전략 '5일선 저항 시 매도·돌파 시 매수' — 저항 = 어제 5일선 아래, 오늘 고가가 5일선에 닿은 뒤 현재가가 5일선 0.3% 넘게 아래.
            # 사실만 기록하고 주문용 signals 에는 넣지 않는다(자동 주문 경로와 분리). 하루 한 번
            if not quiet and live and ch["channel_valid"] and ma5_prev and pcu <= ma5_prev and h >= ch["ma5"] and px < ch["ma5"] * 0.997 and was.get("ma5res") != stamp:
                rs = {"ts": int(now.timestamp() * 1000), "day": stamp, "code": code, "name": name, "cc": g["cc"], "contact_policy": contact_policy, "kind": "resist",
                      "text": f"📐 5일선 저항 — {name} 장중 고가 {_ro(_fmt(fcc, h))} 5일선 {_fmt(fcc, ch['ma5'])} 터치 후 현재 {_fmt(fcc, px)} (5일선 대비 {((px / ch['ma5'] - 1) * 100):+.1f}%)"}
                resists.append(rs)
                events.append({"ts": rs["ts"], "code": code, "text": rs["text"]})
                was = {**was, "ma5res": stamp}
            if not index_stale:
                prev[key] = {**was, "state": st}
        if g["cc"] != "kr_index":
            items.sort(key=lambda x: -x["dd"])
        chan_items = [x for x in items if not x.get("ipo") and not x.get("history_pending")]
        for i, it in enumerate(items):
            it["rank"] = i + 1
            if not it.get("ipo") and not it.get("history_pending"):
                it["res_gap"] = round(res_gap(it, it["px"]), 2)
        if items:
            grp = {"cc": g["cc"], "country": g["country"], "sector": g["sector"], "items": items, **({"display_only": True} if g.get("display_only") else {})}
            if len(chan_items) > 1 and g["cc"] != "kr_index":
                grp["sector_view"] = sector_view(chan_items)
            groups.append(grp)
    attach_fut_ref(groups, now)
    try:
        attach_wk_res(groups)
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"주봉 저항 {type(x).__name__}")
    try:
        attach_eu_fut(groups, now)
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"유렉스 선물 {type(x).__name__}")
    attach_leveraged(groups, c.get("leveraged") or {}, {code for g in c["groups"] if g.get("inverse") for code, _ in g["items"]})
    try:                                                    # 12/1 운영자 'CIO 정한대로': 국내 장중 음봉 → 표시 단계 −1·그날 단계 매수 멈춤(intraday·stage_eff)
        import intraday_dn
        inv = {code for g in c["groups"] if g.get("inverse") for code, _ in g["items"]}
        for g in groups:
            g["inverse"] = any(it["code"] in inv for it in g["items"]) or None
        dn_path = keystore.state_dir() / "intraday_dn.json"
        intraday_dn.save(dn_path, intraday_dn.apply(groups, now, c, intraday_dn.load(dn_path)))
        for g in groups:
            if not g.get("inverse"):
                g.pop("inverse", None)
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"장중 음봉 판정 {type(x).__name__}")
    if events:
        hist = (hist + events)[-60:]
    import hashlib
    body = {"build": "chan-krx-overtime-kis-v3-global-sectors", "contact_policy": contact_policy, "rule": c["rule"], "stance": c.get("stance", ""), "global_sectors": c.get("global_sectors", []), "groups": groups, "log": hist[-20:][::-1], "signals": signals[::-1], "watch_signals": watch_signals[::-1], "resists": resists[::-1], "session_errs": session_errors[:20]}
    fp = hashlib.sha1(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    at = log.get("at") if log.get("fp") == fp and log.get("at") else int(now.timestamp() * 1000)   # 내용이 같으면 시각도 그대로(주말에 매분 올리지 않게)
    _save(LOG, {"contact_policy": contact_policy, "last": prev, "events": hist, "fp": fp, "at": at, "signals": signals, "watch_signals": watch_signals, "resists": resists})
    return {"at": at, **body, "errs": ERRS[:20]}


def attach_fut_ref(groups: list[dict], now: datetime) -> None:
    """12/7 운영자 "미국 추세 지수들 실시간 안 뜬다": S&P500·나스닥 지수는 정규장 밖 거래가 없어 직전 종가에 멈춰 보인다
    → 대응 CME 선물(23시간) 현재가를 표시용(fut_ref)으로 붙인다. 채널·5일선·state 판정에는 쓰지 않는다."""
    by_code = {it["code"]: it for g in groups for it in g["items"]}
    for idx, fut, fut_name in (("^GSPC", "ES=F", "S&P500 선물"), ("^IXIC", "NQ=F", "나스닥100 선물")):
        i, f = by_code.get(idx), by_code.get(fut)
        if i and f and (f.get("px") or 0) > 0 and isinstance(f.get("chg"), (int, float)) and f["chg"] > -100:
            i["fut_ref"] = {"code": fut, "name": fut_name, "px": f["px"], "chg": f["chg"],
                            "base": round(f["px"] / (1 + f["chg"] / 100), 2), "day": f.get("day"), "live": bool(f.get("live")),
                            "at": int(now.timestamp() * 1000) if f.get("live") else None, "reference_only": True}


EU_FUT = (("^GDAXI", "GX", "DAX 선물"), ("^STOXX50E", "VG", "유로스톡스50 선물"))   # CAC40 은 유로넥스트 상품이라 한투에 없음
EU_FUT_TTL = 55


def attach_eu_fut(groups: list[dict], now: datetime, fetch=None, path: Path | None = None) -> None:
    """12/7 운영자 "유럽 개장 전에도 방향을": 유렉스 지수 선물(한투 해외선물 현재가, 근월물 자동)을 DAX·유로스톡스50 카드에
    표시용 fut_ref 로 붙인다. 유렉스는 현지 01:10~22:00 거래(한국 오전 9시대~) — 채널·5일선·state 판정엔 쓰지 않는다."""
    by_code = {it["code"]: it for g in groups for it in g["items"]}
    want = [(idx, pre, nm) for idx, pre, nm in EU_FUT if idx in by_code]
    if not want:
        return
    path = path or keystore.state_dir() / "eu_fut.json"
    c = _load(path)
    if not (0 <= now.timestamp() - float(c.get("at") or 0) < EU_FUT_TTL and c.get("q")):
        if fetch is None:
            from kis import eurex_front, overseas_future
            fetch = lambda pre: overseas_future(eurex_front(pre, now.astimezone(KST).date()))   # noqa: E731
        q = {}
        for idx, pre, _ in want:
            try:
                r = fetch(pre)
            except Exception:  # noqa: BLE001 — 한투 실패가 카드 전체를 막지 않게
                r = None
            if r:
                q[idx] = r
        c = {"at": now.timestamp(), "q": q}
        _save(path, c)
    for idx, _, nm in want:
        r = (c.get("q") or {}).get(idx)
        if not r:
            continue
        live = bool(r.get("at")) and 0 <= now.timestamp() * 1000 - r["at"] <= 15 * 60_000
        by_code[idx]["fut_ref"] = {"code": r["code"], "name": nm, "px": r["px"], "chg": r["chg"], "base": r["prev"],
                                   "live": live, "at": r.get("at"), "src": "유렉스 · 한국투자증권", "reference_only": True}


def attach_leveraged(groups: list[dict], cfg: dict, inverse: set | None = None) -> None:
    """11/30 티켓: 레버리지·인버스 ETF 카드에 기초자산 채널(사이트에 있는 종목만)과 전저점·전고점 수평선(swing)을 함께 싣는다.
    채널 재설정 필요(쐐기·확산) 종목도 선 대신 볼 전저점·전고점(swing)을 싣는다.
    channels.json "leveraged" = {코드: 기초자산 코드 | {"code", "note", "also"} | null}. 표시용 — long_core 판정 경로(chan 매핑)는 그대로.
    12/1 운영자 '추천대로'(CIO 미국 숏 정비): 인버스 카드의 주 판정 = 기초 채널 거울(반대 방향). "also" = 함께 보여 줄 기초(SKDD 의 000660 종가)."""
    by = {it["code"]: (g, it) for g in groups for it in g["items"]}
    for g, it in by.values():
        if not it.get("ipo") and not it.get("history_pending") and it.get("rows") and (it["code"] in cfg or it.get("channel_reset")):
            it["swing"] = swing_levels(it["rows"], exclude_days=it.get("odd_days"))
    for code, spec in cfg.items():
        g, it = by.get(code) or (None, None)
        if code.startswith("_") or not it or it.get("ipo") or it.get("history_pending"):
            continue
        lev = {"inverse": code in (inverse or set())}
        ref = spec.get("code") if isinstance(spec, dict) else spec
        _, b = by.get(ref) or (None, None) if ref else (None, None)
        if b and not b.get("ipo"):
            lev["base"] = {k: b.get(k) for k in ("code", "name", "state", "px", "up_now", "lo_now", "channel_valid", "channel_reset",
                                                   "reset_why", "stage", "day")}
            if isinstance(spec, dict) and spec.get("note"):
                lev["base"]["note"] = spec["note"]
        also = spec.get("also") if isinstance(spec, dict) else None
        _, a = by.get(also) or (None, None) if also else (None, None)
        if a and not a.get("ipo"):
            lev["also"] = {k: a.get(k) for k in ("code", "name", "state", "px", "chg", "day", "live")}
        it["lev"] = lev


def jp_daily_stale(last_day: str, now: datetime) -> bool:
    """일본 일봉 마지막 날짜(MM/DD)가 기대하는 최근 거래일보다 앞이면 True. 평일 09:00(도쿄) 전은 전 평일까지 기대.
    공휴일은 따지지 않음(공휴일 다음 날 오전엔 하루 지난 값으로 보일 수 있음)."""
    tk = now.astimezone(ZoneInfo("Asia/Tokyo"))
    d = tk.date()
    if tk.weekday() >= 5 or tk.hour * 100 + tk.minute < 900:
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    try:
        last = datetime.strptime(f"{d.year}/{last_day}", "%Y/%m/%d").date()
    except (TypeError, ValueError):
        return True
    if last > d:                                            # 연말 넘김(12/30 봉을 1월에 볼 때)
        last = last.replace(year=last.year - 1)
    return last < d


IPO_STATE = keystore.state_dir() / "chan_ipo.json"


def ipo_daily(code: str) -> list[list]:
    """상장 뒤 일봉 [YYYY-MM-DD, 시가, 고가, 저가, 종가](Yahoo, 거래소 현지 날짜)."""
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(code)}?range=3mo&interval=1d"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=10).read())["chart"]["result"][0]
    q = r["indicators"]["quote"][0]; tz = timezone(timedelta(seconds=r["meta"].get("gmtoffset", 0)))
    return [[datetime.fromtimestamp(t, tz).strftime("%Y-%m-%d"), o, h, l, c]
            for t, o, h, l, c in zip(r.get("timestamp") or [], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def ipo_base(code: str, listed: str | None, today: str, daily=None, path: Path | None = None) -> dict:
    """첫 시가·상장 뒤 고점/저점을 상장일부터 계산해 저장(하루 한 번 일봉 갱신, 첫 시가는 한 번 정하면 그대로)."""
    path = path or IPO_STATE
    st = _load(path)
    e = dict(st.get(code) or {})
    if e.get("day") == today and e.get("open1"):
        return e
    rows = [r for r in (daily or ipo_daily)(code) if not listed or r[0] >= listed]
    if rows:
        if not e.get("open1"):
            e.update(open1=round(rows[0][1], 4), open1_day=rows[0][0])
        e["hi"] = round(max([r[2] for r in rows] + ([e["hi"]] if e.get("hi") else [])), 4)
        e["lo"] = round(min([r[3] for r in rows] + ([e["lo"]] if e.get("lo") else [])), 4)
        e["day"] = today
        st[code] = e
        _save(path, st)
    return e


def ipo_prev_close(meta: dict, regular: list[list], ny_tz: ZoneInfo, ipo_px: float) -> float:
    """전일 종가: Yahoo meta previousClose(5일 창 앞 종가 chartPreviousClose 아님) → 직전 거래일 마지막 정규장 봉 → 공모가."""
    for k in ("regularMarketPreviousClose", "previousClose"):
        if meta.get(k):
            return float(meta[k])
    if regular:
        last_day = datetime.fromtimestamp(regular[-1][0] / 1000, ny_tz).date()
        before = [b for b in regular if datetime.fromtimestamp(b[0] / 1000, ny_tz).date() < last_day]
        if before:
            return before[-1][4]
    return ipo_px


def ipo_broker_extended_bars(code: str, ny_tz: ZoneInfo) -> list[list]:
    """한투 해외주식 조회 전용 TR에서 실제 체결이 있는 시간외 5분봉만 사용한다."""
    import kis

    result = kis.get(
        "/uapi/overseas-price/v1/quotations/inquire-time-itemchartprice",
        "HHDFS76950200",
        {"AUTH": "", "EXCD": "NAS", "SYMB": code, "NMIN": "5", "PINC": "1",
         "NEXT": "", "NREC": "120", "FILL": "", "KEYB": ""},
    )
    bars = []
    for row in result.get("output2") or []:
        try:
            local = datetime.strptime(str(row["xymd"]) + str(row["xhms"]).zfill(6), "%Y%m%d%H%M%S").replace(tzinfo=ny_tz)
            minute = local.hour * 60 + local.minute
            if local.weekday() >= 5 or float(row["evol"]) <= 0:
                continue
            if 240 <= minute < 570:
                session = "pre"
            elif 960 <= minute < 1200:
                session = "post"
            else:
                continue
            o, h, l, c = (round(float(row[key]), 4) for key in ("open", "high", "low", "last"))
            if 0 < l <= min(o, c) <= max(o, c) <= h < float("inf"):
                timestamp = int(local.timestamp()) // 300 * 300_000
                bars.append([timestamp, o, h, l, c, session, "한국투자증권"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return bars


def ipo_stage(rows: list[list], ipo_px: float, px: float) -> dict:
    """운영자 11/30 "앤트로픽도 같은 매수 전략": 채널을 그릴 일봉(20개)이 모자란 상장 초기 종목의 3단계(stage 와 같은 원칙).
    1단계 = 종가 5일선 위 + 공모가 위(하락 멈춤) · 2단계 = 1단계 + (저점 적삼병 · 상장 후 평균 종가 위) 중 하나
    3단계 = 1단계 + 직전 고점(좌우 1봉보다 높은 고점, 없으면 상장 후 고점) 돌파 — 위에 더 높은 고점이 남으면 다음 저항."""
    out = {"stage": 0, "stage_why": []}
    n = len(rows)
    if n < 5 or not px:
        return out
    closes = [r[4] for r in rows]
    ma5 = sum(closes[-5:]) / 5
    out["ma5"] = round(ma5, 4)
    if not (px > ma5 and px > ipo_px):
        return out
    why2 = []
    l3 = rows[-3:]
    if all(r[4] > r[1] for r in l3) and l3[0][4] < l3[1][4] < l3[2][4] and min(r[3] for r in l3) <= min(r[3] for r in rows) * 1.05:
        why2.append("저점 적삼병")
    if px > sum(closes) / n:
        why2.append("상장 후 평균 종가 위")
    hi = next((i for i in range(n - 2, 0, -1) if rows[i][2] >= rows[i - 1][2] and rows[i][2] >= rows[i + 1][2]), None)
    if hi is None:
        hi = max(range(n - 1), key=lambda j: rows[j][2])
    lv = 3 if px > rows[hi][2] else 2 if why2 else 1
    why = ["5일선 위·공모가 위"] + why2 + ([f"직전 고점 {rows[hi][0]} {rows[hi][2]:,.2f} 돌파"] if lv == 3 else [])
    top = max(r[2] for r in rows)
    nxt = {"stage_next": round(top, 4)} if lv == 3 and top > px else {}
    return {**out, "stage": lv, "stage_why": why, **nxt}


def ipo_item(code: str, name: str, cfg: dict, now: datetime) -> dict | None:
    """상장 초기 종목 카드(채널을 그릴 일봉이 모자람). 기준선 = 공모가·첫날 시가·상장 뒤 고점/저점, 5분봉(프리마켓·정규장·애프터마켓).
    해석 없이 위치만: 현재가가 공모가·시가 위/아래인지."""
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(code)}?range=5d&interval=5m&includePrePost=true"
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())["chart"]["result"][0]
    m, q = r["meta"], r["indicators"]["quote"][0]
    ny_tz = ZoneInfo("America/New_York")
    bars5 = []
    for t, o, h, l, cl in zip(r.get("timestamp") or [], q["open"], q["high"], q["low"], q["close"]):
        if None not in (o, h, l, cl) and h > 0:
            local = datetime.fromtimestamp(t, ny_tz)
            minute = local.hour * 60 + local.minute
            if local.weekday() >= 5 or not 240 <= minute < 1200:
                continue
            session = "pre" if minute < 570 else "reg" if minute < 960 else "post"
            bars5.append([int(t) * 1000, round(o, 4), round(h, 4), round(l, 4), round(cl, 4), session])
    px = m.get("regularMarketPrice")
    regular = [bar for bar in bars5 if bar[5] == "reg"]
    if not px or not regular:
        return None
    ipo_px = float(cfg["ipo_px"])
    first = next((b for b in regular if b[1] != ipo_px or b[2] != ipo_px), regular[0])   # 상장 전 자리표시 봉(공모가 고정) 건너뜀
    live_bars = [b for b in bars5 if b[0] >= first[0]]
    regular = [bar for bar in regular if bar[0] >= first[0]]
    by_time = {bar[0]: [*bar, "Yahoo Finance"] for bar in live_bars}
    for bar in ipo_broker_extended_bars(code, ny_tz):
        if bar[0] >= first[0]:
            by_time[bar[0]] = bar
    live_bars = [by_time[t] for t in sorted(by_time)]
    hi = max(bar[2] for bar in regular)
    lo = min(bar[3] for bar in regular)
    open1, base = first[1], {}
    try:                                                    # 11/28: 첫 시가·고점/저점은 5일 창이 아니라 상장일부터
        base = ipo_base(code, cfg.get("listed"), now.astimezone(ny_tz).strftime("%Y-%m-%d"))
        if base.get("open1"):
            open1 = base["open1"]
            hi, lo = max(hi, base["hi"]), min(lo, base["lo"])
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"{code} 상장일 일봉 {type(x).__name__}")
    prev = ipo_prev_close(m, regular, ny_tz, ipo_px)
    stg = {"stage": 0, "stage_why": []}
    daily: list[list] = []
    try:                                                    # 11/30: 상장 초기 3단계(일봉 — 오늘 봉 종가는 현재가)
        daily = [r for r in _yahoo(code, "3mo", "1d") if not (r[1] == r[2] == r[3] == r[4] == ipo_px)]   # 상장 전 자리표시 봉 제외
        today = now.astimezone(ny_tz).strftime("%m/%d")
        if daily and daily[-1][0] == today:
            d, o, h, l, _ = daily[-1]
            daily[-1] = [d, o, max(h, px), min(l, px), px]
        stg = ipo_stage(daily, ipo_px, px)
    except Exception as x:  # noqa: BLE001
        ERRS.append(f"{code} 상장 초기 단계 {type(x).__name__}")
    pos = "공모가 위" if px > ipo_px else "공모가 아래"
    pos += " · 첫 시가 위" if px > open1 else " · 첫 시가 아래"
    age = now.timestamp() - (m.get("regularMarketTime") or 0)
    day = datetime.fromtimestamp(m.get("regularMarketTime") or regular[-1][0] / 1000, ny_tz).strftime("%m/%d")   # 11/28: 화면 휴장·대기 판정용 거래일
    return {"code": code, "name": name, "ipo": True, "day": day, "px": px, "chg": round((px / prev - 1) * 100, 2), "chg_basis": "전일 종가(상장일은 공모가)",
            "prev_close": round(prev, 4), "ipo_px": ipo_px, "open1": open1, "open1_day": base.get("open1_day"), "hi": hi, "lo": lo, "vs_ipo": round((px / ipo_px - 1) * 100, 2),
            "vs_open1": round((px / open1 - 1) * 100, 2), "from_hi": round((px / hi - 1) * 100, 2), "dd": round((px / hi - 1) * 100, 2),
            "listed": cfg.get("listed"), "note": cfg.get("note", ""), "state": pos, "live": age < 600, "bars": live_bars[-160:],
            "source": "Yahoo 5분봉 · 현재가", "source_at": int((m.get("regularMarketTime") or 0) * 1000), **stg,
            # 11/30 22시 운영자 "앤트로픽도 일봉상 볼 수 있게": 상장일부터 일봉 전부 + 채널 기준(일봉 CHAN_MIN_ROWS개) 대비 개수
            "rows": [[r[0]] + [round(x, 2) for x in r[1:5]] for r in daily], "daily_n": len(daily), "chan_min": CHAN_MIN_ROWS}


def sector_view(items: list[dict]) -> dict:
    """운영자 11/19: 대장만 갈 수 없다 — 섹터 돌파는 가장 약한 종목까지 돌파해야 인정.
    가장 약한 종목 = 채널 상단(+1%)·수평 저항 중 높은 쪽까지 거리가 가장 먼 종목."""
    def need(it):                                          # 돌파까지 남은 거리(%)
        lines = [it["up_now"] * 1.01] + ([it["res_h"]] if it.get("res_h") else [])
        return (max(lines) / it["px"] - 1) * 100
    lag = max(items, key=need)
    ok = sum(1 for it in items if it["state"] in ("돌파 확인", "돌파 시도(장중)"))
    if ok == len(items):
        st = "섹터 돌파 확인" if all(it["state"] == "돌파 확인" for it in items) else "섹터 돌파 시도(장중)"
    else:
        st = "섹터 돌파 아님"
    return {"state": st, "broke": ok, "total": len(items), "laggard": lag["name"], "laggard_code": lag["code"],
            "laggard_need": round(need(lag), 2)}


def _fmt(cc: str, v: float) -> str:
    if cc in ("hk", "cn"):
        return f"HK${v:,.2f}" if cc == "hk" else f"{v:,.2f}위안"
    if cc == "tw":
        return f"NT${v:,.2f}"
    if cc in ("kr_index", "vix"):
        return f"{v:,.2f}pt"
    if cc == "crypto":
        return f"${v:,.0f}"
    return f"${v:,.2f}" if cc == "us" else (f"{v:,.0f}엔" if cc == "jp" else f"{v:,.0f}원")


def _ro(s: str) -> str:
    """조사 '(으)로': 원·엔은 받침이 있어 '으로'(11/19 '6,710엔로' 오타)."""
    return s + ("으로" if s.endswith(("원", "엔")) else "로")


def _josa(t: str) -> str:
    """'712,000원가'·'716,000원는' → '원이'·'원은'(받침 있는 원·엔 뒤 조사)."""
    import re as _re
    return _re.sub(r"(\d)(원|엔)(가|는|를|로)(?=[\s,·(])", lambda m: m.group(1) + m.group(2) + {"가": "이", "는": "은", "를": "을", "로": "으로"}[m.group(3)], t)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = build()
    for g in r["groups"]:
        print(f"\n[{g['country']} · {g['sector']}]")
        for it in g["items"]:
            if "day" not in it:                           # 상장 초기 카드(ANT 등)는 채널 값이 없다(11/20 KeyError)
                print(f"  {it.get('name')} · {it.get('state', '')} {it.get('px', '')}")
                continue
            change = f"{it['chg']:+.2f}%" if it["chg"] is not None else "확인 중"
            print(f"  {it['rank']}. {it['name']} {it['day']} {it['px']:,.2f} ({change}) · {it['state']} · 상단 {it['up_now']:,.2f} 5일선 {it['ma5']:,.2f} · 다음 상단까지 {it['gap_next']:+.1f}% · 캔들 {it['candle']['name']}{' (진행 중)' if it['live'] else ''}")
    print("\n기록:", *[e["text"] for e in r["log"][:5]], sep="\n  ")
