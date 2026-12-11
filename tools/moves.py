"""변곡점(평소보다 크게 움직이기 시작한 구간) 감지 + 직전 뉴스 연결.

- 1분봉 24시간: 하이퍼리퀴드(나스닥100·코스피200·WTI·브렌트·금), 야후(미 10년물 금리 ^TNX, 달러인덱스 DXY)
- 미 10년물: 야후 ^TNX는 미국 정규장 시간만 있어 아시아 시간 금리 변화를 놓쳤다(11/20) → live_news가 매분 받는 CNBC 10년물 값을
  저장소 밖 us10y_1m.json 에 쌓아(record_us10y) 24시간을 채운다. 같은 분은 야후 값을 쓴다.
- 한국 정규장 실제 지수: 키움 REST 업종 1분봉(코스피·코스닥, 2026-11-15). 키움 키·IP 없는 PC(Oracle 등)는 네이버 지수 1분봉으로(11/20).
  정규장 시간에는 코스피200 24시간 지수 대신 실제 코스피 변곡점을 쓴다(같은 움직임이 두 번 나오지 않게).
- 5·10·30분 변화가 평소 변화폭(중앙값)의 4배와 자산별 최소 기준을 동시에 넘으면 급변으로 본다.
- WTI는 60·180분 순변화 ±1%, 브렌트는 60분 1.5%·180분 2.5% 누적 움직임도 찾는다.
- 이어지는 급변 분을 하나의 구간으로 묶고, 그 직전 저점(상승)·고점(하락)을 변곡점으로 잡는다.
- 시작 15분 전부터 급변 구간(최대 30분), 누적 움직임은 구간 끝까지 관련 뉴스 후보를 최대 3건 연결한다.
인과관계를 단정하지 않는다 — 화면에는 '시각이 겹친 뉴스'로만 표시한다.
"""

from __future__ import annotations

import json
import re
import statistics
import urllib.request
from datetime import datetime, timezone

# (코드, 이름, 출처, 심볼, 단위, 10분 최소 기준, 관련 태그)
ASSETS = [
    ("NQ", "나스닥100", "hl", "xyz:XYZ100", "pct", 0.50, ("AI·빅테크", "반도체", "지수", "연준·금리", "사이버보안", "원전")),
    ("SP", "S&P500", "hl", "xyz:SP500", "pct", 0.40, ("AI·빅테크", "반도체", "지수", "연준·금리", "원전", "중동·유가")),
    ("K200", "코스피200", "hl", "xyz:KR200", "pct", 0.60, ("한국", "반도체", "지수", "원전", "방산", "2차전지", "조선",
                                                          "연준·금리", "AI·빅테크")),   # 11/14: 해외 금리·AI 재료도 한국장을 움직임
    ("KOSPI", "코스피", "kw", "001", "pct", 0.50, ("한국", "반도체", "지수", "원전", "방산", "2차전지", "조선", "환율",
                                                 "연준·금리", "AI·빅테크")),
    ("KOSDAQ", "코스닥", "kw", "101", "pct", 0.60, ("한국", "반도체", "지수", "2차전지", "바이오", "원전", "방산", "환율",
                                                   "연준·금리", "AI·빅테크")),
    ("WTI", "WTI", "hl", "xyz:CL", "pct", 1.00, ("중동·유가", "러·우")),
    ("BRENT", "브렌트", "hl", "xyz:BRENTOIL", "pct", 0.80, ("중동·유가", "러·우")),
    ("GOLD", "금", "hl", "xyz:GOLD", "pct", 0.45, ("연준·금리", "중동·유가", "금")),
    # 11/20 운영자 "금리·달러 영향 더 잘": 24시간 실측(10분 최대 DXY 0.098%·10년물 2.3bp)보다 기준이 커서 하루 0건이던 문제 → 분포 상위 1% 수준으로
    ("US10Y", "미 10년물 금리", "yf", "^TNX", "bp", 2.5, ("연준·금리", "중동·유가")),
    ("DXY", "달러인덱스", "yf", "DX-Y.NYB", "pct", 0.08, ("연준·금리", "환율", "중동·유가")),
    # 11/30 운영자 "속보 지수에서 VIX·비트코인·코스닥150 시세 뉴스": 카드 시계열만 → 변곡점 감지·속보 연결까지
    ("VIX", "VIX", "yf", "^VIX", "pct", 3.0, ("지수", "연준·금리", "중동·유가", "러·우", "AI·빅테크")),
    ("BTC", "비트코인", "hl", "BTC", "pct", 0.60, ("코인",)),
    ("KQ150", "코스닥150", "kw", "150", "pct", 0.60, ("한국", "반도체", "지수", "2차전지", "바이오", "AI·빅테크")),
]
# 11/28 운영자 "추천대로": 화면 카드용 시계열만(변곡점 감지·속보 연결 안 함) — 원/달러(하이퍼리퀴드 xyz:KRW 는 봉 없음)·엔비디아·SK하이닉스 24시간
SERIES_ONLY = [
    ("USDKRW", "원/달러", "yf", "KRW=X", "pct", 0, ()),
    ("HSI", "항셍지수", "yf", "^HSI", "pct", 0, ()),          # 11/28 운영자: 중국·홍콩 지수 뉴스 반응
    ("CSI300", "CSI300", "yf", "000300.SS", "pct", 0, ()),
]
WIN = 10            # 분
TREND_1H = {"WTI": 1.0, "BRENT": 1.0}   # 60분 변화가 이 % 이상이면 평소 폭과 상관없이 변곡점(운영자 기준: 유가는 1%만 변해도)
US_A, KR_A = {"NQ", "SP", "VIX"}, {"K200", "KOSPI", "KOSDAQ", "KQ150"}
# 네이버가 지수를 주지 않는 경우(코스닥150) 지수를 따라가는 ETF 1분봉으로 대신한다 — 키움 IP 미등록 서버용
NAVER_PROXY = {"KQ150": "item/229200"}            # KODEX 코스닥150
LAST_SESSION = {"VIX"}                            # 미국장이 닫힌 주말·한국 낮에는 직전 거래일 시계열을 카드에 그대로 둔다
KR_GLOBAL_TAGS = {"반도체", "연준·금리", "AI·빅테크"}   # 코스피200에 붙여도 되는 미국 뉴스 분야(한국 뉴스보다 낮은 순위)
US_RX = re.compile(r"미국|나스닥|S&P|다우|뉴욕|월가|연준|파월|엔비디아|브로드컴|인텔|AMD|마이크론|테슬라|애플|오클로|뉴스케일|"
                   r"\$[A-Z]{1,5}\b|Nasdaq|Wall Street|\bFed\b|NYSE")
KR_RX = re.compile(r"코스피|코스닥|한국|국내|삼성|하이닉스|한은|원/달러|원화|KOSPI|KOSDAQ|Korea|외국인|기관|국민성장")


KEY_RX = re.compile(r"트럼프|Trump|파월|Powell|OPEC|오펙|사우디|빈 살만|이란|하메네이|네타냐후|푸틴|시진핑|백악관|재무장관|베선트|연준|Fed\b")


def region(it: dict) -> str:
    """뉴스 지역: 'US' / 'KR' / ''(둘 다 또는 판단 불가). 섹터 시세는 섹터 이름으로."""
    t = it.get("text", "")
    if it.get("kind") == "섹터 시세":
        return "US" if "미국" in t[:12] else "KR"
    us, kr = bool(US_RX.search(t)), bool(KR_RX.search(t))
    return "US" if us and not kr else "KR" if kr and not us else ""


def session_of(code: str, ts: int) -> str:
    """그 시각의 거래 시간대(한국 시각 기준, 미국은 서머타임 자동)."""
    from zoneinfo import ZoneInfo
    k = datetime.fromtimestamp(ts / 1000, ZoneInfo("Asia/Seoul"))
    km = k.hour * 60 + k.minute
    if code == "K200":
        if k.weekday() < 5 and 9 * 60 <= km < 15 * 60 + 30:
            return "정규장"
        if (k.weekday() < 5 and km >= 18 * 60) or (k.weekday() in (1, 2, 3, 4, 5) and km < 5 * 60):
            return "야간선물 시간"
        return "장외(24시간 지수)"
    if code in ("KOSPI", "KOSDAQ", "KQ150"):
        return "정규장"
    if code in US_A:
        n = datetime.fromtimestamp(ts / 1000, ZoneInfo("America/New_York"))
        nm = n.hour * 60 + n.minute
        if n.weekday() < 5 and 9 * 60 + 30 <= nm < 16 * 60:
            return "미국 정규장"
        if n.weekday() < 5 and 4 * 60 <= nm < 9 * 60 + 30:
            return "프리마켓"
        if n.weekday() < 5 and 16 * 60 <= nm < 20 * 60:
            return "애프터마켓"
        return "선물 야간(24시간)"
    return "24시간" if code in ("WTI", "BRENT", "GOLD", "BTC") else ""


def us_open_gap(ts: int) -> int | None:
    """미국 정규장 개장(09:30 ET) 뒤 0~15분이면 그 분, 아니면 None."""
    from zoneinfo import ZoneInfo
    n = datetime.fromtimestamp(ts / 1000, ZoneInfo("America/New_York"))
    d = n.hour * 60 + n.minute - (9 * 60 + 30)
    return d if n.weekday() < 5 and 0 <= d <= 15 else None


def group_moments(moves: list[dict], gap_min: int = 6) -> None:
    """시작 시각이 gap_min 분 안인 변곡점끼리 같은 '순간'(grp)으로 묶는다(제자리 수정)."""
    for m in sorted(moves, key=lambda m: m["start"]):
        m.pop("grp", None)
    cur, anchor = None, None
    for m in sorted(moves, key=lambda m: m["start"]):
        if anchor is None or m["start"] - anchor > gap_min * 60_000:
            cur, anchor = m["id"], m["start"]
        m["grp"] = cur
SIGMA = 4.0
BEFORE, AFTER = 15, 3   # 변곡점 기준 뉴스 찾는 범위(분) — 움직임이 이어지는 동안(최대 AFTER_MAX분)도 본다
AFTER_MAX = 45   # 11/14: 길게 이어진 하락 중간의 원인 뉴스(11/13 말레이시아 발표 33분 뒤)도 보이게
# 12/5 운영자 "분석 글은 변곡점에 더 많이 남게": 시황 분석·증권사 시황은 원인 뉴스 칸과 따로, 변곡점 1시간 전 ~ 4시간 뒤 글 중
# 같은 분야 2편을 m['analysis'] 로 붙이고 pivot 표시(중요도 +35)를 단다. 분석은 보통 움직임 뒤에 나오므로 뒤쪽 범위를 길게.
ANALYSIS_BEFORE, ANALYSIS_AFTER, ANALYSIS_N = 60, 240, 2
# 주요 가격대(이 단위의 배수를 3분 넘게 넘어서 유지하면 '가격대 돌파'로 기록)
LEVEL_STEP = {"WTI": 5, "BRENT": 5, "GOLD": 100, "NQ": 1000, "SP": 100, "K200": 50, "US10Y": 0.1, "DXY": 1}
LEVEL_HOLD = 3          # 분
LEVEL_BUF = 0.1         # % — 기준선을 이만큼 넘어야 돌파로 인정(기준선 근처 오르내림 거르기)
LEVEL_GAP = 60          # 분 — 같은 가격대를 이 시간 안에 다시 넘으면 가장 최근 돌파만 남긴다


WTI_LEVEL = 80   # WTI 관전 기준선(12/11 운영자: 85 → 80달러)


def level_cross(code: str, name: str, unit: str, rows: list[tuple[int, float]], hold: int = LEVEL_HOLD) -> list[dict]:
    """주요 가격대(LEVEL_STEP 배수) 돌파: 기준선을 넘은 뒤 hold분 동안 다시 돌아오지 않으면 기록."""
    step = LEVEL_STEP.get(code)
    if not step:
        return []
    # WTI 기준선(WTI_LEVEL) 하향 이탈은 변동률·유지 시간과 무관하게 관측 즉시 기록한다.
    out = []
    if code == "WTI":
        for (_, a), (t, b) in zip(rows, rows[1:]):
            if a >= WTI_LEVEL > b:
                out.append({"asset": code, "name": name, "unit": unit, "kind": "level", "level": WTI_LEVEL,
                            "start": t, "end": t, "from": a, "to": b,
                            "move": round(_chg(a, b, unit), 2), "ratio": 0.0})
    i = 1
    while i < len(rows) - hold:
        a, b = rows[i - 1][1], rows[i][1]
        if code == "WTI" and a >= WTI_LEVEL > b:
            i += 1
            continue
        lo, hi = min(a, b), max(a, b)
        k = int(hi // step) * step if hi % step else hi
        if lo < k <= hi and k > 0:                       # a→b 사이에 기준선 k 가 있다
            up = b >= k > a
            win = [c for _, c in rows[i:i + hold + 1]]
            buf = k * LEVEL_BUF / 100 if unit != "bp" else 0.01
            beyond = max(win) >= k + buf if up else min(win) <= k - buf
            if all((c >= k) == up for c in win) and beyond:
                lv = round(k, 4)
                out = [o for o in out if not (o["level"] == lv and rows[i][0] - o["start"] < LEVEL_GAP * 60_000)]   # 같은 가격대를 다시 넘으면 최근 것만
                out.append({"asset": code, "name": name, "unit": unit, "kind": "level", "level": lv, "start": rows[i][0],
                            "end": rows[i + hold][0], "from": a, "to": rows[i + hold][1],
                            "move": round(_chg(a, rows[i + hold][1], unit), 2), "ratio": 0.0})
                i += hold
        i += 1
    return out


def _post(body: dict):
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=15).read())


def fetch(asset, *, sources: dict | None = None) -> list[tuple[int, float]]:
    """최근 24시간 1분봉. LAST_SESSION 자산은 24시간 안에 값이 없으면 마지막 체결 기준 24시간(카드 표시용,
    오래된 구간의 변곡점은 analyze 에서 버린다)."""
    code, _, src, sym, *_ = asset
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    if src == "kw":
        try:
            from kiwoom import index_minutes
            rows = index_minutes(sym, hours=24)
        except (OSError, RuntimeError, ValueError):
            rows = []
        if rows:
            return rows
        rows = naver_index_minutes(code)
        if rows and sources is not None and code in NAVER_PROXY:
            sources[code] = "KODEX 코스닥150 ETF"
        return rows
    try:
        if src == "hl":
            d = _post({"type": "candleSnapshot", "req": {"coin": sym, "interval": "1m", "startTime": now - 24 * 3600_000, "endTime": now}})
            return [(int(c["t"]), float(c["c"])) for c in d]
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=2d&interval=1m"
        j = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read())
        r = j["chart"]["result"][0]
        rows = [(t * 1000, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]
        if code == "US10Y":
            rows = _merge_hist(rows, _load_yield_history())
        recent = [x for x in rows if x[0] >= now - 24 * 3600_000]
        if not recent and code in LAST_SESSION and rows:
            return [x for x in rows if x[0] >= rows[-1][0] - 24 * 3600_000]
        return recent
    except Exception:  # noqa: BLE001
        return []


def naver_index_minutes(code: str) -> list[tuple[int, float]]:
    """네이버 업종 1분봉(KOSPI·KOSDAQ, 최근 이틀 → 24시간). 실패하면 빈 목록."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    now = datetime.now(kst)
    path = NAVER_PROXY.get(code, f"index/{code}")
    u = (f"https://api.stock.naver.com/chart/domestic/{path}/minute?startDateTime={(now - timedelta(days=4)):%Y%m%d}0800"
         f"&endDateTime={now:%Y%m%d%H%M}")
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read())
        rows = [(int(datetime.strptime(x["localDateTime"], "%Y%m%d%H%M%S").replace(tzinfo=kst).timestamp() * 1000), float(x["currentPrice"]))
                for x in d if x.get("currentPrice")]
    except Exception:  # noqa: BLE001
        return []
    cut = int(now.timestamp() * 1000) - 24 * 3600_000
    return sorted(x for x in rows if x[0] >= cut)


def _hist_path(code: str = "US10Y"):
    import keystore
    return keystore.state_dir() / f"{code.lower()}_1m.json"


def _load_yield_history(code: str = "US10Y") -> list[tuple[int, float]]:
    try:
        return [tuple(x) for x in json.loads(_hist_path(code).read_text(encoding="utf-8"))]
    except Exception:  # noqa: BLE001
        return []


def record_us10y(px: float | None, at: int | None) -> None:
    record_yield("US10Y", px, at)


def record_yield(code: str, px: float | None, at: int | None) -> None:
    """금리 시세를 원본 관측 시각 기준으로 분 단위 보관한다."""

    if not px or not at:
        return
    try:
        t = int(at) // 60_000 * 60_000
        rows = dict(_load_yield_history(code))
        rows[t] = float(px)
        cut = t - 26 * 3600_000
        p = _hist_path(code)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(sorted([k, v] for k, v in rows.items() if k >= cut)), encoding="utf-8")
        tmp.replace(p)
    except Exception:  # noqa: BLE001
        pass


def yield_series(code: str, now_ms: int) -> list[list[int | float]]:
    return [[t, px] for t, px in _load_yield_history(code) if now_ms - 24 * 3600_000 <= t <= now_ms]


def _merge_hist(yahoo: list[tuple[int, float]], hist: list[tuple[int, float]]) -> list[tuple[int, float]]:
    """같은 분은 야후 값, 야후가 없는 시간(아시아·유럽 시간)은 CNBC 기록으로 채운다."""
    have = {t // 60_000 for t, _ in yahoo}
    return sorted(yahoo + [(t, c) for t, c in hist if t // 60_000 not in have])


def _chg(a: float, b: float, unit: str) -> float:
    return (b - a) * 100 if unit == "bp" else (b / a - 1) * 100


def _returns(rows, win: int) -> list[float]:
    out = []
    for i in range(len(rows)):
        j = i - win
        # 1분봉이 비어 있는 구간(장 마감 등)은 시간으로 맞춘다
        while j > 0 and rows[i][0] - rows[j][0] > win * 60_000 * 1.5:
            j += 1
        out.append(rows[j] if 0 <= j < i else None)
    return out


def detect(asset, rows: list[tuple[int, float]]) -> list[dict]:
    """10분(갑자기 튐)과 30분(계단식으로 밀어 올림) 두 기준으로 급변 분을 찾는다."""
    code, name, _, _, unit, floor, _ = asset
    if len(rows) < 60:
        return []
    flags: dict[int, tuple[bool, int, float]] = {}       # i → (상승?, 기준창, 평소폭)
    wins = [(5, 0.6), (WIN, 1.0), (30, 1.6)] + ([(60, None)] if code in TREND_1H else [])   # 5분·10분·30분(+유가 60분)
    for win, mult in wins:
        base = _returns(rows, win)
        rets = [_chg(b[1], rows[i][1], unit) if b else 0.0 for i, b in enumerate(base)]
        absr = [abs(x) for x in rets if x]
        if not absr:
            continue
        mad = statistics.median(absr) or 1e-9
        thr = TREND_1H[code] if mult is None else max(SIGMA * mad, floor * mult)
        for i, r in enumerate(rets):
            if abs(r) >= thr and i not in flags:
                flags[i] = (r > 0, win, mad)
    flagged = sorted(flags)
    eps, cur = [], []
    for i in flagged:
        if cur and (rows[i][0] - rows[cur[-1]][0] > 8 * 60_000 or flags[i][0] != flags[cur[0]][0]):
            eps.append(cur)                               # 8분 넘게 쉬거나 방향이 바뀌면 다른 구간
            cur = []
        cur.append(i)
    if cur:
        eps.append(cur)
    out = []
    for ep in eps:
        f, l = ep[0], ep[-1]
        up, win, mad = flags[f]
        lo = max(0, f - win)
        seg = rows[lo:f + 1]
        s_i = lo + (min(range(len(seg)), key=lambda k: seg[k][1]) if up else max(range(len(seg)), key=lambda k: seg[k][1]))
        seg2 = rows[f:l + 1]
        e_i = f + (max(range(len(seg2)), key=lambda k: seg2[k][1]) if up else min(range(len(seg2)), key=lambda k: seg2[k][1]))
        mv = _chg(rows[s_i][1], rows[e_i][1], unit)
        if abs(mv) < floor:
            continue
        out.append({"asset": code, "name": name, "unit": unit, "start": rows[s_i][0], "end": rows[e_i][0],
                    "from": rows[s_i][1], "to": rows[e_i][1], "move": round(mv, 2), "ratio": round(abs(mv) / mad, 1)})
    return out


# 유가 누적 움직임은 평소폭 배수 대신 절대 변화율과 방향성을 확인한다.
OIL_TREND_WINDOWS = ((60, 1.5), (180, 2.5))
WTI_TREND_WINDOWS = ((60, 1.0), (180, 1.0))
# 지수도 1·3시간 누적(11/12: 나스닥이 몇 시간 꾸준히 +3% 오르는 동안 10분 급변 기준만 있어 변곡점이 안 잡힌 문제)
IDX_TREND_WINDOWS = {"NQ": ((60, 0.8), (180, 1.5)), "SP": ((60, 0.6), (180, 1.0)), "K200": ((60, 1.0), (180, 2.0)),
                     "KOSPI": ((60, 0.8), (180, 1.5)), "KOSDAQ": ((60, 1.0), (180, 1.8))}
KW_CODES = {"KOSPI", "KOSDAQ"}
# 금리·달러 누적(11/20): 24시간 실측 60분 변화 상위 1% ≈ DXY 0.17%·10년물 3.5bp
MACRO_TREND_WINDOWS = {"DXY": ((60, 0.15), (180, 0.25)), "US10Y": ((60, 3.5), (180, 5.0))}
IDX_MAX_GAP = {"K200": 10, "KOSPI": 11, "KOSDAQ": 11, "US10Y": 5, "DXY": 5}   # 키움 지수는 15:20~15:30 동시호가 10분 빈칸               # 코스피200 24시간 선물은 밤에 체결이 드물어 1분봉 빈칸 허용(분)


def merge_moves(events: list[dict]) -> list[dict]:
    """같은 방향의 겹친 신호를 통합하고 시작·끝 가격에 맞게 변화율을 계산한다."""
    out = []
    for m in sorted(events, key=lambda x: (x["start"], x["end"])):
        p = out[-1] if out else None
        if p and (m["move"] > 0) == (p["move"] > 0) and m["start"] <= p["end"] + 2 * 60_000:
            last = p if p["end"] >= m["end"] else m
            out[-1] = {**p, "end": last["end"], "to": last["to"],
                       "move": round(_chg(p["from"], last["to"], m["unit"]), 2),
                       "ratio": max(p["ratio"], m["ratio"])}
            if p.get("kind") == "cumulative" or m.get("kind") == "cumulative":
                out[-1]["kind"] = "cumulative"
        else:
            out.append(dict(m))
    return out


def cumulative_moves(asset, rows: list[tuple[int, float]]) -> list[dict]:
    """유가·지수 1·3시간 누적 등락. 데이터 공백과 방향성 없는 왕복 등락은 제외한다."""
    code, name, _, _, unit, _, _ = asset
    if code not in ("WTI", "BRENT") and code not in IDX_TREND_WINDOWS and code not in MACRO_TREND_WINDOWS:
        return []
    wins = (WTI_TREND_WINDOWS if code == "WTI" else OIL_TREND_WINDOWS if code == "BRENT"
            else MACRO_TREND_WINDOWS[code] if code in MACRO_TREND_WINDOWS else IDX_TREND_WINDOWS[code])
    gap = IDX_MAX_GAP.get(code, 2) * 60_000
    ts = [r[0] for r in rows]
    import bisect
    out = []
    for i in range(1, len(rows)):
        for minutes, threshold in wins:
            j = bisect.bisect_left(ts, rows[i][0] - minutes * 60_000)    # 시각 기준(빈칸 있는 1분봉도 정확히)
            if j >= i or rows[j][0] > rows[i][0] - (minutes - 1) * 60_000:
                continue
            segment = rows[j:i + 1]
            elapsed = (segment[-1][0] - segment[0][0]) / 60_000
            if not minutes - (IDX_MAX_GAP.get(code, 0.5)) <= elapsed <= minutes + 1:   # 빈칸 없는 자료는 정확히 그 구간만
                continue
            if any(b[0] - a[0] > gap or b[0] <= a[0] or a[1] <= 0 or b[1] <= 0
                   for a, b in zip(segment, segment[1:])):
                continue
            change = _chg(segment[0][1], segment[-1][1], unit)
            # 실제 지수(키움)는 1분마다 잔 등락이 많아 5분 간격으로 방향성을 본다(11/13 코스피 12~13시 -1.9%가 효율 0.36으로 빠지던 문제)
            pts = segment[::5] + ([segment[-1]] if (len(segment) - 1) % 5 else []) if code in KW_CODES else segment
            path = sum(abs(b[1] - a[1]) for a, b in zip(pts, pts[1:]))
            efficiency = abs(segment[-1][1] - segment[0][1]) / path if path else 0
            # WTI는 순변화 1% 자체를 신호로 삼는다(중간 흔들림으로 누락시키지 않음).
            min_eff = 0.0 if code == "WTI" else 0.45 if code in IDX_TREND_WINDOWS or code in MACRO_TREND_WINDOWS else 0.6   # 지수는 흔들리며 오르는 경우가 많아 0.45
            if abs(change) + 1e-9 < threshold or efficiency < min_eff:
                continue
            event = {"asset": code, "name": name, "unit": unit, "kind": "cumulative",
                     "start": segment[0][0], "end": segment[-1][0],
                     "from": segment[0][1], "to": segment[-1][1],
                     "move": round(change, 2), "ratio": 0.0}
            if out and event["start"] <= out[-1]["end"]:
                previous = out[-1]
                if (change > 0) == (previous["move"] > 0) and event["end"] - previous["start"] <= 180 * 60_000:
                    out[-1] = {**previous, "end": event["end"], "to": event["to"],
                               "move": round(_chg(previous["from"], event["to"], unit), 2)}
                continue
            out.append(event)
    return out


def drop_k200_dup(moves: list[dict]) -> list[dict]:
    """한국 정규장에 실제 코스피 변곡점이 있으면, 같은 방향으로 시간이 겹치는 코스피200 24시간 지수 변곡점은 뺀다."""
    ks = [m for m in moves if m["asset"] == "KOSPI"]
    if not ks:
        return moves
    def dup(m: dict) -> bool:
        return (m["asset"] == "K200" and session_of("K200", m["start"]) == "정규장"
                and any((k["move"] > 0) == (m["move"] > 0) and k["start"] <= m["end"] + 5 * 60_000 and m["start"] <= k["end"] + 5 * 60_000
                        for k in ks))
    return [m for m in moves if not dup(m)]


def _move_between(rows, t0, t1, unit):
    if not rows or rows[-1][0] < t0 - 30 * 60_000:      # 그 구간에 시세가 없던 자산(휴장 중인 VIX 등)은 0%로 보이지 않게 뺀다
        return None
    a = next((c for t, c in reversed(rows) if t <= t0), None)
    b = next((c for t, c in reversed(rows) if t <= t1), None)
    return round(_chg(a, b, unit), 2) if a and b else None


# 환율 등 넓은 매크로 태그만으로 금·비트코인 기사를 연결하지 않는다.
DIRECT_ASSET_NEWS = {
    "BTC": re.compile(r"비트코인|가상자산|암호화폐|\b(?:bitcoin|BTC|crypto)\b", re.I),
    "GOLD": re.compile(r"금값|금\s*(?:선물|현물|가격|시세)|국제\s*금|\b(?:gold|XAUUSD)\b", re.I),
}


def asset_news_relevant(asset: str, item: dict) -> bool:
    pattern = DIRECT_ASSET_NEWS.get(asset)
    return pattern is None or any(pattern.search(item.get(key) or "") for key in ("text", "orig", "sub"))


def analyze(items: list[dict], *, sources: dict | None = None) -> tuple[list[dict], dict]:
    """변곡점 목록을 만들고, 직전 뉴스 후보에 pivot 표시를 단다. 반환: (moves, 5분 간격 시계열(금리·달러))"""
    data = {a[0]: fetch(a, sources=sources) if sources is not None and a[0] == "KQ150" else fetch(a)
            for a in ASSETS}
    moves = []
    for a in ASSETS:
        rows = data[a[0]]
        moves += merge_moves(detect(a, rows) + cumulative_moves(a, rows))
        moves += level_cross(a[0], a[1], a[4], data[a[0]])   # 주요 가격대 돌파(예: WTI 기준선)
    fresh = int(datetime.now(timezone.utc).timestamp() * 1000) - 24 * 3600_000
    moves = [m for m in drop_k200_dup(moves) if m["asset"] not in LAST_SESSION or m["end"] >= fresh]     # 직전 거래일 시계열(VIX 휴장)로 만든 지난 변곡점 제외
    moves.sort(key=lambda m: -m["start"])
    for k, m in enumerate(moves):
        m["id"] = f'{m["asset"]}-{"L" if m.get("kind") == "level" else "C" if m.get("kind") == "cumulative" else ""}{m["start"] // 60000}'
        m["session"] = session_of(m["asset"], m["start"])
        if m["asset"] not in US_A and us_open_gap(m["start"]) is not None:
            m["session"] += " · 미국 개장 직후"
        a = next(x for x in ASSETS if x[0] == m["asset"])
        rel = a[6]
        # 같은 구간 다른 자산의 변화(시장 전체가 움직였는지 보기)
        m["others"] = {x[1]: v for x in ASSETS if x[0] != m["asset"]
                       for v in [_move_between(data[x[0]], m["start"], m["end"], x[4])] if v is not None}
        # 11/20 운영자 "WTI·10년물·달러·미국/한국 선물 영향 더 잘": 같은 구간 반응을 자산별 평소 기준(10분 최소 기준) 대비 크기로 정렬.
        # 1 이상 = 그 자산도 평소 급변 수준으로 같이 움직임. 짧은 구간(10분 미만)은 10분으로 늘려 본다.
        t1 = max(m["end"], m["start"] + 10 * 60_000)
        rx = []
        for x in ASSETS:
            if x[0] == m["asset"]:
                continue
            v = _move_between(data[x[0]], m["start"], t1, x[4])
            if v is not None and x[5]:
                rx.append([x[1], v, round(abs(v) / x[5], 2)])
        m["rx"] = sorted([r for r in rx if r[2] >= 0.5], key=lambda r: -r[2])[:5]
        # 이후 30분: 같은 방향으로 이어졌는지(+), 되돌렸는지(-) — 변곡점 자산 기준, 아직 30분이 안 지났으면 없음
        own = data[m["asset"]]
        if own and own[-1][0] >= m["end"] + 30 * 60_000:
            v = _move_between(own, m["end"], m["end"] + 30 * 60_000, m["unit"])
            if v is not None:
                m["after30"] = v
        cands = []
        after = ((m["end"] - m["start"]) / 60000 if m.get("kind") == "cumulative"
                 else max(AFTER, min(AFTER_MAX, (m["end"] - m["start"]) / 60000 + 3)))   # 움직이는 동안 나온 뉴스도
        for it in items:
            dt = (it["ts"] - m["start"]) / 60000
            if it.get("kind") in ("시황 분석", "증권사 시황", "관전 포인트", "섹터 시세", "주도 섹터", "추세 시그널"):   # 긴 분석 글·가격에서 만든 자동 집계(11/20: 주도 섹터·추세 시그널 추가)는 뺀다
                continue
            rg = region(it)
            if m["asset"] in US_A and rg == "KR":
                continue                                  # 미국 지수엔 한국 뉴스 제외
            if m["asset"] in KR_A and rg == "US" and not KR_GLOBAL_TAGS & set(it.get("tags", [])):
                continue                                  # 코스피200: 미국 뉴스는 반도체·금리·AI 분야만(11/13 메가스피드·PPI 때 0건이던 문제)
            match = sum(t in rel for t in it.get("tags", []))
            if -BEFORE <= dt <= after and match and asset_news_relevant(m["asset"], it):          # 그 자산과 관련된 분야의 뉴스만 후보
                score = 3 * match + (1 if it.get("hot") else 0) + (1 - abs(dt) / max(30, after)) + (1 if KEY_RX.search(it["text"]) else 0)
                score += min(it.get("imp") or 0, 60) / 30          # 중요도 높은 뉴스 먼저(약한 기업 기사보다)
                if m["asset"] in KR_A:
                    score += {"KR": 1.5, "": 0.5}.get(rg, 0)      # 한국 뉴스 > 지역 불명 > 미국 뉴스
                if it.get("kind") in ("증권사 시황", "시황 분석"):
                    score -= 2                          # 긴 분석 글보다 속보가 직접 원인일 가능성이 높다
                cands.append((score, it))
        cands.sort(key=lambda x: -x[0])
        picked, seen_txt = [], set()
        for sc, it in cands:
            if sc > 0.5 and it["text"] not in seen_txt:
                picked.append(it)
                seen_txt.add(it["text"])
            if len(picked) >= 3:
                break
        m["news"] = [it["ts"] for it in picked]
        m["items"] = [{**{k: it[k] for k in ("ts", "text", "src", "lang", "osrc", "orig", "sub") if k in it},
                       "lag": round((it["ts"] - m["start"]) / 60000)} for it in picked]   # lag: 움직임 시작 대비 분(음수 = 뉴스가 먼저)
        acands = []
        for it in items:
            if it.get("kind") not in ("시황 분석", "증권사 시황"):
                continue
            dt = (it["ts"] - m["start"]) / 60000
            if not -ANALYSIS_BEFORE <= dt <= ANALYSIS_AFTER or (m["asset"] in US_A and region(it) == "KR"):
                continue
            match = sum(t in rel for t in it.get("tags", []))
            if match and asset_news_relevant(m["asset"], it):
                sc = 2 * match + (2 if it.get("kind") == "시황 분석" else 0) + (1 - abs(dt) / ANALYSIS_AFTER) + min(it.get("imp") or 0, 60) / 30
                acands.append((sc, it))
        acands.sort(key=lambda x: -x[0])
        apicked = [it for _, it in acands[:ANALYSIS_N]]
        m["analysis"] = [{**{k: it[k] for k in ("ts", "text", "src", "lang", "orig", "sub", "kind") if k in it},
                          "lag": round((it["ts"] - m["start"]) / 60000)} for it in apicked]
        picked = picked + apicked
        for it in picked:
            it["pivot"] = True
            unit = "bp" if m["unit"] == "bp" else "%"
            tag = (f'WTI ${m["level"]:g} 하향 이탈' if m["asset"] == "WTI" and m.get("kind") == "level" and m.get("level") and m["to"] < m["level"]
                   else f'{m["name"]} {"+" if m["move"] > 0 else ""}{m["move"]}{unit}')
            it.setdefault("pv", [])
            if tag not in it["pv"]:
                it["pv"].append(tag)
    group_moments(moves)
    # 화면용 5분 간격 시계열. 브라우저에서 직접 시세를 가져오지 못해도 표시한다.
    series = {}
    for a in SERIES_ONLY:
        data.setdefault(a[0], fetch(a))
    for code in ("NQ", "SP", "K200", "WTI", "BRENT", "GOLD", "US10Y", "DXY", "KOSPI", "KOSDAQ", "USDKRW", "VIX", "BTC", "KQ150", "HSI", "CSI300"):
        rows = data.get(code) or []
        series[code] = [[t, round(c, 4)] for t, c in rows if (t // 60000) % 5 == 0]
    # 11/20: 금·지수가 40칸을 채워 WTI·금리·달러 변곡점이 잘리던 문제 → 최신 40개 + 자산마다 최신 3개는 항상 남긴다
    keep = moves[:40] + [m for a in ASSETS for m in [x for x in moves if x["asset"] == a[0]][:3]]
    seen_id = set()
    keep = [m for m in sorted(keep, key=lambda m: -m["start"]) if not (m["id"] in seen_id or seen_id.add(m["id"]))]
    return keep, series
