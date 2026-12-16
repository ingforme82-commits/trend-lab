"""📐 추세 판단 주봉(1단계, 2026-12-13 운영자 "정규장 5주 20주 우선 가보자").

  python tools/chan_weekly.py      # 지금 계산 결과 요약(확인용)

- 무엇: 추세 판단 카드의 「일봉 | 주봉」 전환용 주봉. 보기 전용이다 — 상태·시그널·자동매매 판정은 지금처럼 일봉(chan.py)만 쓴다.
- 봉 기준: 정규장 주봉(월~금, 그 주 첫 거래일 시가 → 마지막 거래일 종가). 미국도 시간외를 섞지 않는다(일봉 차트의 확장세션 봉과 다름).
- 날짜: 그 주 월요일 'YYYY-MM-DD'(연도 포함 — 연말·연초를 넘어가도 순서가 꼬이지 않게).
- 출처(코드에만): 한국 종목·ETF = 한투 기간별 시세(주봉 W), 실패하면 야후 .KS/.KQ. 그 밖(지수·미국·일본·대만·중국·유럽·VIX·BTC) = 야후 1wk(배당 조정).
- 갱신: 종목마다 3시간에 한 번 + 새 주가 시작되면(카드의 거래일이 저장된 마지막 주보다 뒤) 바로. 한 번 실행에 최대 MAX_FETCH 종목만
  받아 live_news(1분 주기)를 느리게 하지 않는다. 이번 주 봉의 고가·저가·종가는 사이트가 카드 현재가(정규장)로 덧그린다.
- 결과: live 브랜치 weekly.json(live_news.publish_weekly 가 바뀐 때만 올림). 이동평균(5주·20주)은 사이트에서 계산.
사실과 숫자만 계산한다. 매수·매도 권유가 아니다. 키·토큰은 출력하지 않는다.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402

KST = timezone(timedelta(hours=9))
CACHE = keystore.state_dir() / "chan_weekly.json"
WEEKS_KEEP = 72            # 화면 52주 + 20주선 계산용 20주
REFRESH_SEC = 3 * 3600
MAX_FETCH = 12
UA = {"User-Agent": "Mozilla/5.0"}
YAHOO_ALIAS = {"KOSPI": "^KS11", "KOSDAQ": "^KQ11", "TAIEX": "^TWII"}
# 12/14 운영자 '대만·일본 주봉 안 맞음': 아시아 대표 지수 카드(asia-quotes)는 channels.json 밖이라 주봉이 없었다 → 함께 받는다
EXTRA = [("jp", "^N225"), ("tw", "TAIEX"), ("jp", "998405.T")]
SKIP = {"YM=F"}


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def merge_weeks(days: list[tuple]) -> list[list]:
    """[(date, o, h, l, c), …](날짜 순서 상관없음) → 주별 [월요일 ISO, 시가, 고가, 저가, 종가]. 같은 주는 첫 시가·최고·최저·마지막 종가."""
    weeks: dict[str, list] = {}
    for d, o, h, l, c in sorted(days, key=lambda x: x[0]):
        if not all(isinstance(v, (int, float)) and v > 0 for v in (o, h, l, c)):
            continue
        k = monday(d).isoformat()
        w = weeks.get(k)
        weeks[k] = [k, o, h, l, c] if not w else [k, w[1], max(w[2], h), min(w[3], l), c]
    return [weeks[k] for k in sorted(weeks)][-WEEKS_KEEP:]


def parse_yahoo(j: dict, adjust: bool = True) -> list[list]:
    """12/14 운영자 '주봉 저가가 일봉보다 높게 나옴' 정정: ① 주봉 시각은 거래소 현지 월요일 0시인데, 지금(겨울) 시차로 바꾸면
    서머타임 기간 봉이 일요일 23시가 되어 한 주 앞으로 밀렸다 → 12시간 더한 날짜로 주를 정한다. ② 한국 종목은 일봉(배당 미조정)과
    맞추려고 배당 조정을 하지 않는다(adjust=False)."""
    r = j["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    tz = timezone(timedelta(seconds=r["meta"].get("gmtoffset", 0)))
    ts = r.get("timestamp") or []
    adj = ((r["indicators"].get("adjclose") or [{}])[0].get("adjclose")) or [None] * len(ts)
    days = []
    for t, o, h, l, c, a in zip(ts, q["open"], q["high"], q["low"], q["close"], adj):
        if None in (o, h, l, c):
            continue
        k = a / c if adjust and a and c else 1.0        # 배당·분배 조정(chan.adjust_div 와 같은 방식) — 한국은 안 함
        days.append((datetime.fromtimestamp(t + 12 * 3600, tz).date(), o * k, h * k, l * k, c * k))
    return merge_weeks(days)


def parse_kis(d: dict) -> list[list]:
    days = []
    for r in d.get("output2") or []:
        try:
            dt = datetime.strptime(str(r.get("stck_bsop_date") or ""), "%Y%m%d").date()
            days.append((dt, *(float(str(r[k]).replace(",", "")) for k in ("stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr"))))
        except (KeyError, ValueError):
            continue
    return merge_weeks(days)


def _yahoo(sym: str) -> list[list]:
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(sym)}?range=2y&interval=1wk"
    adjust = not sym.endswith((".KS", ".KQ")) and not sym.startswith("^K")
    return parse_yahoo(json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=12).read()), adjust)


def parse_topix_weekly(html: str) -> list[list]:
    rows = []
    for label, cells in re.findall(
        r'<th scope="row"[^>]*>(\d{4}/\d+/\d+)</th>(.*?)</tr>', html, re.S
    ):
        values = re.findall(r'>([\d,]+\.\d+)</span>', cells)
        if len(values) != 4:
            continue
        opening, high, low, close = (float(value.replace(",", "")) for value in values)
        if 0 < low <= min(opening, close) <= max(opening, close) <= high:
            day = datetime.strptime(label, "%Y/%m/%d").date()
            rows.append([monday(day).isoformat(), opening, high, low, close])
    return rows


def _topix_weekly() -> list[list]:
    def page(number: int) -> list[list]:
        url = f"https://finance.yahoo.co.jp/quote/998405.T/history?timeFrame=w&page={number}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=8) as response:
            return parse_topix_weekly(response.read().decode("utf-8"))

    with ThreadPoolExecutor(max_workers=3) as pool:
        pages = list(pool.map(page, (1, 2, 3)))
    weeks = {row[0]: row for rows in reversed(pages) for row in rows}
    # Preserve the last full history if a source page is unavailable or pagination repeats.
    return [weeks[key] for key in sorted(weeks)] if len(weeks) >= 50 else []


def _kis(code: str, now: datetime) -> list[list]:
    import kis
    d = kis.get("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100",
                {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": (now - timedelta(days=WEEKS_KEEP * 7 + 7)).strftime("%Y%m%d"),
                 "FID_INPUT_DATE_2": now.strftime("%Y%m%d"), "FID_PERIOD_DIV_CODE": "W", "FID_ORG_ADJ_PRC": "0"})
    return parse_kis(d)


def fetch(cc: str, code: str, now: datetime) -> list[list]:
    if cc == "kr":
        try:
            rows = _kis(code, now)
        except Exception:  # noqa: BLE001
            rows = []
        for sfx in (".KS", ".KQ"):
            if rows:
                break
            try:
                rows = _yahoo(code + sfx)
            except Exception:  # noqa: BLE001
                rows = []
        return rows
    if code == "998405.T":
        return _topix_weekly()
    return _yahoo(YAHOO_ALIAS.get(code, code))


def md_date(md: str, now: datetime) -> date | None:
    """카드 거래일 'MM/DD' → 날짜. 오늘보다 뒤면 작년(연초에 12월 날짜가 오는 경우)."""
    try:
        m, d = (int(x) for x in str(md).split("/")[:2])
        x = date(now.year, m, d)
    except (ValueError, TypeError):
        return None
    return date(now.year - 1, m, d) if x > now.date() + timedelta(days=1) else x


def targets(chan_out: dict | None) -> list[tuple[str, str, str]]:
    """(cc, code, 카드 거래일) — 화면에 나오는 추세 판단 종목."""
    out, seen = [], set()
    for g in (chan_out or {}).get("groups") or []:
        for it in g.get("items") or []:
            code = it.get("code")
            if code and code not in seen and code not in SKIP:
                seen.add(code)
                out.append((g.get("cc") or "", code, it.get("day") or ""))
    return out


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def build(chan_out: dict | None, now: datetime | None = None, fetcher=fetch, path: Path = CACHE, max_fetch: int = MAX_FETCH, extra_targets=()) -> dict:
    now = now or datetime.now(KST)
    cache = _load(path)
    items = cache.get("items") or {}
    errs: list[str] = []
    want = targets(chan_out)
    present = {code for _, code, _ in want}
    want.extend((cc, code, "") for cc, code in extra_targets if code not in present)

    def due(cc, code, day):
        e = items.get(code)
        stale = now.timestamp() - (e or {}).get("at", 0) / 1000 >= REFRESH_SEC
        if not e or not e.get("rows"):
            return 0 if (not e or stale) else None          # 처음 → 가장 먼저(받아도 없던 종목은 3시간 뒤 다시)
        d = md_date(day, now)
        if d and monday(d).isoformat() > e["rows"][-1][0] and now.timestamp() - e.get("at", 0) / 1000 >= 600:
            return 1                                        # 새 주 시작(아직 안 나왔으면 10분 간격으로 다시)
        return 2 if stale else None

    queue = sorted(((p, items.get(code, {}).get("at", 0), cc, code) for cc, code, day in want if (p := due(cc, code, day)) is not None))
    for _, _, cc, code in queue[:max_fetch]:
        try:
            rows = fetcher(cc, code, now)
        except Exception as x:  # noqa: BLE001
            rows = []
            errs.append(f"{code} 주봉 {type(x).__name__}")
        e = items.get(code) or {}
        if rows:
            items[code] = {"rows": rows, "at": int(now.timestamp() * 1000)}
        else:
            e["at"] = int(now.timestamp() * 1000)           # 실패해도 다음 시도는 3시간 뒤(빈 응답 반복 호출 방지) — 처음이면 rows 없이
            items[code] = e
            if not errs or not errs[-1].startswith(code):
                errs.append(f"{code} 주봉 없음")
    keep = {c for _, c, _ in want}
    items = {c: e for c, e in items.items() if c in keep}
    out = {"at": int(now.timestamp() * 1000), "basis": "정규장", "weeks": WEEKS_KEEP, "items": items, "errs": errs}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return out


def payload(out: dict) -> dict:
    """사이트에 올리는 모양 — 받은 시각(at)은 지문에서 뺀다(내용이 같으면 다시 올리지 않게)."""
    return {"basis": out.get("basis"), "items": {c: {"rows": e["rows"], "at": e.get("at")} for c, e in (out.get("items") or {}).items() if e.get("rows")}}


def config_targets(path: Path | None = None) -> dict:
    """data/channels.json(화면의 추세 판단 종목) → build()가 받는 chan 모양. GitHub Actions 처럼 시세 키가 없는 곳에서 쓴다."""
    cfg = json.loads((path or Path(__file__).resolve().parents[1] / "data" / "channels.json").read_text(encoding="utf-8"))
    groups = [{"cc": g.get("cc") or "", "items": [{"code": (i[0] if isinstance(i, list) else i.get("code")), "day": ""} for i in g.get("items") or []]}
              for g in cfg.get("groups") or []]
    return {"groups": groups + [{"cc": cc, "items": [{"code": code, "day": ""}]} for cc, code in EXTRA]}


def fetch_public(cc: str, code: str, now: datetime) -> list[list]:
    """키 없이(야후만) — 한국 종목은 .KS → .KQ."""
    if cc == "kr":
        for sfx in (".KS", ".KQ"):
            try:
                rows = _yahoo(code + sfx)
            except Exception:  # noqa: BLE001
                rows = []
            if rows:
                return rows
        return []
    if code == "998405.T":
        return _topix_weekly()
    return _yahoo(YAHOO_ALIAS.get(code, code))


def write_file(out_path: Path) -> int:
    """GitHub Actions(.github/workflows/weekly-bars.yml): 전 종목을 새로 받아 data/weekly.json — 바뀐 종목이 없으면 파일을 건드리지 않는다.
    한 종목이 실패하면 지난 파일의 그 종목 값을 그대로 둔다."""
    import tempfile
    try:
        old = json.loads(out_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        old = {}
    tmp = Path(tempfile.mkdtemp()) / "wk.json"
    o = build(config_targets(), fetcher=fetch_public, path=tmp, max_fetch=10_000)
    items = dict(old.get("items") or {})
    got = payload(o)["items"]
    items.update(got)
    keep = {c for _, c, _ in targets(config_targets())}
    items = {c: e for c, e in items.items() if c in keep}
    if {c: e["rows"] for c, e in items.items()} == {c: e["rows"] for c, e in (old.get("items") or {}).items()}:
        print(f"변경 없음 · 받은 {len(got)}/{len(keep)}종목")
        return len(got)
    out_path.write_text(json.dumps({"at": o["at"], "basis": "정규장", "items": items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"저장 · 받은 {len(got)}/{len(keep)}종목 · 오류 {o['errs'][:8]}")
    return len(got)


if __name__ == "__main__":
    if "--write" in sys.argv:
        n = write_file(Path(sys.argv[sys.argv.index("--write") + 1]))
        sys.exit(0 if n else 1)
    from chan import build as chan_build
    t = time.time()
    o = build(chan_build(), max_fetch=200)
    for c, e in o["items"].items():
        r = e.get("rows") or []
        print(f"{c:12s} 주봉 {len(r):3d}개  마지막 {r[-1] if r else '-'}")
    print("오류:", o["errs"] or "없음", f"· {time.time() - t:.1f}초")
