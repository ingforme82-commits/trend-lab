"""⭐ 내 종목 전 종목 검색표 data/symbols.json 만들기(12/5 운영자 "테슬라가 안 보임").

GitHub Actions symbols-sync 가 매일 새벽 실행한다(사이트 저장소 main 에 커밋). 공개 상장 목록만 쓴다.
- 국내: 거래소 KIND 상장법인 목록(코스피·코스닥) + 네이버 ETF 목록.
- 미국: NASDAQ·NYSE·AMEX 상장 목록(공개 GitHub 사본 rreichel3/US-Stock-Symbols) 중 시가총액 10억 달러 이상 + 자주 찾는 ETF.
- 한글 이름: 자주 찾는 미국 종목은 KO_US 표에서(테슬라·애플…). 검색은 mine.js 가 이름·티커·초성으로 한다.
- 한 곳이 실패하면 그 부분은 지난 파일 값을 그대로 둔다(빈 목록으로 덮어쓰지 않음). 둘 다 비면 저장하지 않는다.

  python3 tools/build_symbols.py            # data/symbols.json 갱신
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "symbols.json"
UA = {"User-Agent": "Mozilla/5.0 (trlab.net symbols)"}
US_SRC = "https://raw.githubusercontent.com/rreichel3/US-Stock-Symbols/main/{ex}/{ex}_full_tickers.json"
KIND = "https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&searchType=13&marketType={m}"
NAVER_ETF = "https://finance.naver.com/api/sise/etfItemList.nhn"
US_MIN_CAP = 1e9

KO_US = {
    "TSLA": "테슬라", "AAPL": "애플", "MSFT": "마이크로소프트", "NVDA": "엔비디아", "AMZN": "아마존", "GOOGL": "알파벳(구글) A", "GOOG": "알파벳(구글) C",
    "META": "메타", "NFLX": "넷플릭스", "AMD": "AMD", "INTC": "인텔", "AVGO": "브로드컴", "QCOM": "퀄컴", "MU": "마이크론", "TSM": "TSMC",
    "ASML": "ASML", "ARM": "ARM 홀딩스", "MRVL": "마벨 테크놀로지", "SMCI": "슈퍼마이크로", "PLTR": "팔란티어", "ORCL": "오라클", "CRM": "세일즈포스",
    "ADBE": "어도비", "IBM": "IBM", "CSCO": "시스코", "TXN": "텍사스 인스트루먼트", "LRCX": "램리서치", "KLAC": "KLA", "AMAT": "어플라이드 머티리얼즈",
    "ON": "온세미", "NXPI": "NXP", "ADI": "아날로그 디바이스", "WDC": "웨스턴디지털", "STX": "씨게이트", "SNDK": "샌디스크", "DELL": "델", "HPE": "HPE",
    "ANET": "아리스타 네트웍스", "VRT": "버티브", "COIN": "코인베이스", "MSTR": "스트래티지(마이크로스트래티지)", "HOOD": "로빈후드", "PYPL": "페이팔",
    "SQ": "블록", "XYZ": "블록", "SHOP": "쇼피파이", "UBER": "우버", "ABNB": "에어비앤비", "DIS": "디즈니", "NKE": "나이키", "SBUX": "스타벅스",
    "KO": "코카콜라", "PEP": "펩시코", "MCD": "맥도날드", "WMT": "월마트", "COST": "코스트코", "HD": "홈디포", "JPM": "JP모건", "BAC": "뱅크오브아메리카",
    "GS": "골드만삭스", "MS": "모건스탠리", "V": "비자", "MA": "마스터카드", "BRK-B": "버크셔 해서웨이 B", "JNJ": "존슨앤드존슨", "PFE": "화이자",
    "LLY": "일라이 릴리", "NVO": "노보 노디스크", "MRK": "머크", "ABBV": "애브비", "UNH": "유나이티드헬스", "XOM": "엑슨모빌", "CVX": "셰브론",
    "BA": "보잉", "LMT": "록히드마틴", "RTX": "RTX(레이시온)", "NOC": "노스롭 그루먼", "GE": "GE 에어로스페이스", "CAT": "캐터필러", "F": "포드",
    "GM": "GM", "RIVN": "리비안", "LCID": "루시드", "NIO": "니오", "BABA": "알리바바", "PDD": "PDD(테무)", "JD": "징둥", "BIDU": "바이두",
    "CEG": "컨스텔레이션 에너지", "VST": "비스트라", "OKLO": "오클로", "SMR": "뉴스케일 파워", "CCJ": "카메코", "NNE": "나노 뉴클리어",
    "IONQ": "아이온큐", "RGTI": "리게티", "QBTS": "디웨이브", "SOUN": "사운드하운드", "AI": "C3.ai", "CRWD": "크라우드스트라이크",
    "PANW": "팔로알토 네트웍스", "FTNT": "포티넷", "ZS": "지스케일러", "NET": "클라우드플레어", "SNOW": "스노우플레이크", "DDOG": "데이터독",
    "RKLB": "로켓랩", "ASTS": "AST 스페이스모바일", "CRCL": "서클", "CPNG": "쿠팡", "SPOT": "스포티파이", "RDDT": "레딧", "APP": "앱러빈",
    "TEM": "템퍼스 AI", "HIMS": "힘스앤허스", "UNP": "유니온퍼시픽", "T": "AT&T", "VZ": "버라이즌", "TMUS": "T모바일",
    # 12/7 운영자 "모덱서스·스페이스X 도 검색되나" — 목록에는 있었지만 영문명뿐이라 한글로는 안 잡혔다.
    "SPCX": "스페이스X", "MOD": "모덱서스",
}
# 이름·코드 말고도 함께 찾히게 할 말(검색표 alt 칸에 덧붙인다). mine.js 는 이름·코드·alt·초성을 부분일치로 찾으므로,
# 공식 상장명이 사람들이 쓰는 이름과 다른 종목(Space Exploration Technologies ↔ SpaceX)은 여기에 적어 둔다.
ALT_US = {
    "SPCX": "SpaceX 스페이스엑스",
    "MOD": "Modexus 모덱서스솔루션",
}
ETF_US = {
    "SPY": "S&P500 ETF", "VOO": "S&P500 ETF(뱅가드)", "IVV": "S&P500 ETF(아이셰어즈)", "QQQ": "나스닥100 ETF", "QQQM": "나스닥100 ETF(M)",
    "DIA": "다우존스 ETF", "IWM": "러셀2000 ETF", "VTI": "미국 전체 주식 ETF", "SCHD": "미국 배당 ETF(SCHD)", "JEPI": "커버드콜 ETF(JEPI)",
    "JEPQ": "나스닥 커버드콜 ETF(JEPQ)", "TQQQ": "나스닥100 3배", "SQQQ": "나스닥100 -3배", "QLD": "나스닥100 2배", "UPRO": "S&P500 3배",
    "SPXL": "S&P500 3배(SPXL)", "SPXS": "S&P500 -3배", "SOXL": "반도체 3배", "SOXS": "반도체 -3배", "SOXX": "반도체 ETF(SOXX)", "SMH": "반도체 ETF(SMH)",
    "USD": "반도체 2배(USD)", "NVDL": "엔비디아 2배", "NVDQ": "엔비디아 -2배", "NVDX": "엔비디아 2배(NVDX)", "TSLL": "테슬라 2배", "TSLQ": "테슬라 -2배",
    "TSLZ": "테슬라 -2배(TSLZ)", "CONL": "코인베이스 2배", "MSTU": "스트래티지 2배", "KORU": "한국 3배(KORU)", "EWY": "한국 ETF(EWY)",
    "FNGU": "빅테크 3배", "TECL": "기술주 3배", "LABU": "바이오 3배", "TNA": "러셀2000 3배", "TMF": "미 장기채 3배", "TLT": "미 장기채 ETF(TLT)",
    "TMV": "미 장기채 -3배", "IEF": "미 중기채 ETF", "SHY": "미 단기채 ETF", "SGOV": "초단기 국채 ETF", "BIL": "초단기 국채 ETF(BIL)",
    "GLD": "금 ETF(GLD)", "IAU": "금 ETF(IAU)", "SLV": "은 ETF", "USO": "원유 ETF", "UNG": "천연가스 ETF", "URA": "우라늄 ETF", "URNM": "우라늄 광산 ETF",
    "NLR": "원자력 ETF", "XLE": "에너지 ETF", "XLF": "금융 ETF", "XLK": "기술 ETF", "XLV": "헬스케어 ETF", "XLI": "산업재 ETF", "XLU": "유틸리티 ETF",
    "ARKK": "아크 혁신 ETF", "IBIT": "비트코인 현물 ETF(IBIT)", "ETHA": "이더리움 현물 ETF", "BITO": "비트코인 선물 ETF", "HACK": "사이버보안 ETF(HACK)",
    "CIBR": "사이버보안 ETF(CIBR)", "BUG": "사이버보안 ETF(BUG)", "ITA": "방산 ETF", "VNQ": "리츠 ETF", "EEM": "신흥국 ETF", "EWJ": "일본 ETF",
    "EWT": "대만 ETF", "FXI": "중국 대형주 ETF", "KWEB": "중국 인터넷 ETF", "INDA": "인도 ETF", "VEA": "선진국 ETF", "UVXY": "VIX 1.5배", "VXX": "VIX 단기선물",
}


def _get(url: str, timeout: int = 30) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def clean_us(name: str) -> str:
    n = re.sub(r"\s+(Class [A-C] )?(Common Stock|Ordinary Shares?|Common Shares?|American Depositary Shares?|ADS|Depositary Shares?).*$", "", name, flags=re.I)
    n = re.sub(r"\s+(Inc\.?|Corp\.?|Corporation|Incorporated|Ltd\.?|Limited|plc|N\.V\.|S\.A\.|Co\.?|Holdings?)(,?\s.*)?$", "", n, flags=re.I)
    return n.strip(" ,.") or name.strip()


def us_rows(raw_by_ex: dict[str, list[dict]]) -> list[list]:
    out, seen = [], set()
    for ex, rows in raw_by_ex.items():
        for r in rows:
            sym = str(r.get("symbol", "")).strip().upper().replace("/", "-").replace("^", "-")
            if not re.fullmatch(r"[A-Z][A-Z0-9]{0,5}(-[A-Z]{1,2})?", sym) or sym in seen:
                continue
            try:
                cap = float(r.get("marketCap") or 0)
            except ValueError:
                cap = 0
            if cap < US_MIN_CAP and sym not in KO_US:
                continue
            seen.add(sym)
            en = clean_us(str(r.get("name", "")))
            ko = KO_US.get(sym)
            alt = " ".join(x for x in ((en if ko else ""), ALT_US.get(sym, "")) if x)
            out.append([sym, ko or en, "us", alt])
    for sym, ko in ETF_US.items():
        if sym not in seen:
            seen.add(sym)
            out.append([sym, ko, "us", "ETF"])
    return out


def kind_rows(html: str, mkt: str) -> list[list]:
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", html, re.S | re.I):
        tds = [unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        if len(tds) < 3:
            continue
        name = tds[0]
        code = next((t for t in tds[1:4] if re.fullmatch(r"[0-9A-Z]{6}", t)), None)
        if name and code:
            out.append([code, name, mkt, ""])
    return out


def naver_etf_rows(raw: dict) -> list[list]:
    items = ((raw.get("result") or {}).get("etfItemList")) or []
    return [[str(i["itemcode"]), str(i["itemname"]).strip(), "etf", ""] for i in items if re.fullmatch(r"[0-9A-Z]{6}", str(i.get("itemcode", "")))]


def fetch_kr() -> list[list]:
    rows: list[list] = []
    for m, tag in (("stockMkt", "ks"), ("kosdaqMkt", "kq")):
        rows += kind_rows(_get(KIND.format(m=m)).decode("euc-kr", "replace"), tag)
    try:
        rows += naver_etf_rows(json.loads(_get(NAVER_ETF).decode("euc-kr", "replace")))
    except Exception as e:  # ETF 목록만 실패해도 주식은 살린다
        print("⚠ 네이버 ETF 목록 실패:", type(e).__name__, file=sys.stderr)
    seen, out = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            out.append(r)
    return out


def fetch_us() -> list[list]:
    return us_rows({ex: json.loads(_get(US_SRC.format(ex=ex))) for ex in ("nasdaq", "nyse", "amex")})


def build(old: dict, kr: list[list] | None, us: list[list] | None) -> dict | None:
    prev = old.get("s") or []
    kr = kr if kr and len(kr) > 1500 else [r for r in prev if r[2] in ("ks", "kq", "etf")]
    us = us if us and len(us) > 500 else [r for r in prev if r[2] == "us"]
    if not kr and not us:
        return None
    now = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    return {"updated": now, "n": {"kr": len(kr), "us": len(us)}, "cols": ["code", "name", "mkt", "alt"], "s": kr + us}


def main() -> int:
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    kr = us = None
    try:
        kr = fetch_kr()
    except Exception as e:
        print("⚠ 국내 목록 실패 — 지난 값 유지:", type(e).__name__, file=sys.stderr)
    try:
        us = fetch_us()
    except Exception as e:
        print("⚠ 미국 목록 실패 — 지난 값 유지:", type(e).__name__, file=sys.stderr)
    d = build(old, kr, us)
    if not d:
        print("목록을 하나도 받지 못해 저장하지 않음", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"symbols.json: 국내 {d['n']['kr']} · 미국 {d['n']['us']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
