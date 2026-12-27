"""속보를 사건 단위로 묶고 검증 상태를 붙인다(live_news.py 에서 사용, 순수 함수라 테스트 가능).

- 같은 소식(헤드라인 글자쌍 유사도 0.5 이상, 6시간 안)은 한 사건으로 묶는다.
- 대표 항목은 '최초 보도'(가장 이른 시각). 뒤이은 출처는 also 에 [{src, ts}] 로 남긴다.
- 검증 상태(verify)
    official      : 공식 기관 출처(연준·EIA 등)
    multi         : 서로 다른 출처 2곳 이상
    single        : 한 곳에서만
    unconfirmed   : 익명 소식통·보도 인용·루머 표현(공식 출처가 아니면 출처 수와 관계없이), 커뮤니티가 원출처인 글
  속보(hot)는 official·multi 일 때만 — single 은 watch(감시 중)로 두고, 다른 매체가 같은 소식을 내면 다음 갱신 때 자동으로 속보가 된다
  (2026-11-14 운영자: "속보라도 출처에서 정확한것만 헤드라인에 … 중복해서 매체들에서 뉴스 발표하면 그 때 올리는게 맞겠지" — '헨슨 주앙' 밈 뒤).
  시세 데이터('섹터 시세')와 증권사 시황·분석 글은 검증 대상이 아니라 verify 를 넣지 않는다.
"""

from __future__ import annotations

import re

# 기업·인물 이름만 나온 기사와 번역 전 제목도 같은 반도체 분류를 사용한다.
SEMICONDUCTOR = re.compile(
    r"반도체|하이닉스|삼성전자|이오테크닉스|디아이티|제주반도체|코미코|하나마이크론|SK스퀘어|"
    r"엔비디아|\bNVIDIA\b|\bNVDA\b|젠슨\s*황|\bJensen\s+Huang\b|"
    r"\bAMD\b|브로드컴|\bBroadcom\b|\bAVGO\b|마이크론|\bMicron\b|\bTSMC\b|"
    r"\bHBM\d*\b|메모리|D램|\bDRAM\b|낸드|\bNAND\b|\bSOX\b|램리서치|\bASML\b|\bchips?\b|\bsemiconductors?\b",
    re.I,
)
EXAM_SOCIAL = re.compile(
    r"세무사\s*(?:시험|수석|합격)|수습세무사|국가자격시험.*(?:부정|AI\s*안경)|"
    r"(?:tax\s+accountant|certification)\s+exam.*(?:cheat|smart\s*glasses)|"
    r"(?:AI|스마트)\s*안경.*(?:시험|부정행위)", re.I,
)
MARKET_LINK = re.compile(r"실적|매출|영업이익|공급\s*계약|수주|공시|주가|주식|상장사|earnings|revenue|shares|contract", re.I)
COMPANY_LINK = re.compile(r"삼성전자|하이닉스|엔비디아|Nvidia|Meta\b|메타|Apple\b|애플|Google\b|구글|[가-힣A-Za-z]+\s*\([A-Z]{2,5}\)|\b(?:NVDA|META|AAPL|GOOGL)\b", re.I)

# 경기 기사에서는 선수 계약·승률·이적 시장도 흔하다. 기업·산업 관련 단서를 별도로 본다.
SPORTS = re.compile(
    r"스포츠|야구|축구|농구|배구|골프|태권도|올림픽|월드컵|K리그|"
    r"\b(?:WKBL|KBL|KBO|APBC|V리그|NBA|WNBA|MLB|NFL|NHL|FIFA|UEFA|UFC)\b|"
    r"홈런|투수|마운드|리바운드|데뷔전|국가대표|"
    # 12/27 운영자 "농구 등 스포츠 기사 제외" — 종목 이름 없이 경기 말투만 있는 제목('골밑 장악 … 꺾고 단독 선두 등극')
    r"골\s?밑|덩크\s?슛|3점\s?슛|트리플\s?더블|챔피언\s?결정전|플레이오프|꺾고\s*\d+\s*연승|"
    r"\[AI(?:상보|그래픽)\].*(?:꺾|완승|대승|제압|연승|연패|단독\s*선두)|"
    r"\d+\s*점\s*(?:차|을)?\s*(?:완승|대승|승리|패배)|"
    r"\b(?:sports?|baseball|football|soccer|basketball|volleyball|golf|olympics?|world cup|scored \d+ points)\b",
    re.I,
)
SPORTS_ECONOMY = re.compile(
    r"주가|증시|시가총액|상장사|영업이익|순이익|매출|중계권|"
    r"분기\s*실적|실적\s*(?:발표|전망)|기업\s*공시|스폰서십|후원\s*계약|경제\s*효과|"
    r"\b(?:stock price|shares (?:rise|fall|jump|drop)|market cap|quarterly earnings|"
    r"revenue|operating profit|broadcast(?:ing)? rights|media rights|sponsorship|economic impact)\b",
    re.I,
)

# 시장 밖 기사(연예·날씨·문화)는 시장 단서가 없을 때 뺀다.
NON_MARKET = re.compile(
    r"연예|아이돌|예능|드라마|콘서트|팬미팅|열애|결혼식|무형유산|"
    r"작사.*작곡|날씨|기온|미세먼지|폭설|한파 특보|"
    r"\bcelebrity\b|\bactor\b|\bactress\b|\bsinger\b|"
    r"\bconcert\b|\bmovie\b|\bdrama\b|\bweather\b",
    re.I,
)
LOCAL_CRIME = re.compile(
    r"살해|살인|흉기|강도\s*(?:혐의|사건)|성폭행|보이스피싱|\b(?:murder|homicide)\b", re.I
)
ECONOMIC_CRIME_CONTEXT = re.compile(
    r"\b(?:shares|earnings|revenue|disclosure)\b|공시|상장사|주가|매출|영업이익|수주|"
    r"금융당국|금감원|피해액\s*집계|보상\s*제도|보험금|보험\s*특약", re.I
)
MARKET_CONTEXT = re.compile(
    r"주가|주식|증시|실적|매출|영업이익|상장사|공시|수주|공급\s?계약|"
    r"코스피|코스닥|시가총액|선물|금리|환율|유가(?!족|증권)|수출|반도체|중계권|"
    r"\bstock price\b|\bstocks?\b|\bshares?\b|\bearnings\b|\brevenue\b|"
    r"\bmarket\b|\bindex\b|\bfutures?\b|\bcontract\b|\bexport\b|"
    r"\byield\b|\brate\b|\bcurrency\b|\boil\b|\bsemiconductor\b",
    re.I,
)


def select_tags(tags: list[str]) -> list[str]:
    """두 분야 표시 제한에서도 확인된 반도체 분류를 버리지 않는다."""
    unique = list(dict.fromkeys(t for t in tags if t != "기타"))
    if "반도체" in unique and "반도체" not in unique[:2]:
        return unique[:1] + ["반도체"]
    return unique[:2]


def market_item(item: dict) -> dict | None:
    """RSS·증권사·텔레그램·캐시 공통 정리. 입력과 시각·출처·가격은 바꾸지 않는다."""
    text = item.get("text", "")[:500] + " " + item.get("orig", "")[:500]
    if EXAM_SOCIAL.search(text) and not (COMPANY_LINK.search(text) and MARKET_LINK.search(text)):
        return None
    if LOCAL_CRIME.search(text) and not ECONOMIC_CRIME_CONTEXT.search(text):
        return None
    if SPORTS.search(text) and not SPORTS_ECONOMY.search(text):
        return None
    if NON_MARKET.search(text) and not MARKET_CONTEXT.search(text):
        return None
    tags = list(item.get("tags", []))
    if SEMICONDUCTOR.search(text):
        tags.append("반도체")
    return dict(item, tags=select_tags(tags))

OFFICIAL = {"미 연준", "미 EIA", "백악관", "미 상무부 BEA", "일본은행", "영란은행", "한국은행", "기획재정부"}   # 공식 기관 원문(11/15 추가)
NOT_NEWS = {"섹터 시세", "증권사 시황", "시황 분석"}
RUMOR = re.compile(r"루머|소문|찌라시|\b설\b|[가-힣]설$|미확인|소식통|관계자에 따르면|관계자들?에 따르면|익명|보도에 따르면|것으로 알려|전해졌|"
                   r"복귀\s*(?:논의|검토|타진)|discuss(?:es|ing)?\s+(?:a\s+)?comeback|"
                   r"rumou?r|unconfirmed|reportedly|people familiar|sources? (?:say|said)|according to (?:people|sources|a report)|is said to", re.I)
# 커뮤니티 원출처(osrc)·본문 표기 — 다른 채널이 옮겨도 독립 출처로 세지 않는다
COMMUNITY = re.compile(r"루리웹|디시|DC\s*인사이드|더쿠|에펨|fmkorea|클리앙|뽐뿌|인벤|보배드림|네이트\s*판|블라인드|커뮤니티|"
                       r"reddit|레딧|4chan", re.I)
WINDOW_MS = 6 * 3600_000
SIM = 0.5


def bigrams(s: str) -> set[str]:
    s = re.sub(r"[^0-9A-Za-z가-힣]", "", s.lower())
    return {s[i:i + 2] for i in range(len(s) - 1)}


def similar(a: set[str], b: set[str]) -> bool:
    """자카드 유사도 ≥ SIM. 크기 차이가 커서 넘을 수 없는 쌍은 교집합 계산 전에 거른다(11/13 속도, 결과 같음)."""
    if not a or not b:
        return False
    la, lb = len(a), len(b)
    if min(la, lb) < SIM * max(la, lb):
        return False
    i = len(a & b)
    return i / (la + lb - i) >= SIM


def _community(m: dict) -> bool:
    return bool(COMMUNITY.search(m.get("osrc") or "") or COMMUNITY.search(m.get("orig") or ""))


def independent(members: list[dict]) -> int:
    """독립 출처 수 = 채널·언론사(같은 채널 재게시는 1곳). 커뮤니티 원출처 글은 빼고, 같은 원출처를 여러 채널이 옮긴 건 1곳."""
    keep = [m for m in members if not _community(m)]
    srcs = {m["src"] for m in keep}
    by_o: dict[str, set] = {}
    for m in keep:
        if m.get("osrc"):
            by_o.setdefault(m["osrc"], set()).add(m["src"])
    return max(0, len(srcs) - sum(len(v) - 1 for v in by_o.values()))


def verify_of(members: list[dict]) -> str:
    srcs = {m["src"] for m in members}
    if srcs & OFFICIAL or any(m.get("osrc") in OFFICIAL for m in members):
        return "official"
    if any(RUMOR.search(m["text"] + " " + m.get("orig", "")) for m in members):
        return "unconfirmed"
    n = independent(members)
    if n == 0:                                            # 커뮤니티발만 있음(예: 루리웹 → 텔레그램 '속보')
        return "unconfirmed"
    return "multi" if n >= 2 else "single"


def group(items: list[dict]) -> list[dict]:
    """items(순서 무관) → 사건 대표 항목 목록(최신 최초보도 순). 원본 dict 는 바꾸지 않는다."""
    groups: list[dict] = []                     # {"g": bigrams, "m": [items]}
    cleaned = [out for item in items if (out := market_item(item)) is not None]
    for it in sorted(cleaned, key=lambda x: x["ts"]):       # 이른 것부터 → 첫 항목이 최초 보도
        if it.get("kind") in NOT_NEWS:
            groups.append({"g": set(), "m": [it]})
            continue
        g = bigrams(it["text"])
        hit = None
        for gr in reversed(groups):
            first = gr["m"][0]
            if it["ts"] - first["ts"] > WINDOW_MS:
                break
            if first.get("kind") not in NOT_NEWS and similar(g, gr["g"]):
                hit = gr
                break
        if hit:
            hit["m"].append(it)
        else:
            groups.append({"g": g, "m": [it]})
    out = []
    for gr in groups:
        first = dict(gr["m"][0])
        if first.get("kind") not in NOT_NEWS:
            seen, also = {first["src"]}, []
            for m in gr["m"][1:]:
                if m["src"] not in seen:
                    seen.add(m["src"])
                    also.append({"src": m["src"], "ts": m["ts"]} | ({"osrc": m["osrc"]} if m.get("osrc") else {}))
            if also:
                first["also"] = also[:6]
            first["nsrc"] = len(seen)
            first["verify"] = verify_of(gr["m"])
            first["hot"] = any(m.get("hot") for m in gr["m"]) and first["verify"] in ("official", "multi")
            if first["verify"] == "single" and any(m.get("hot") for m in gr["m"]):
                first["watch"] = True                     # 속보 문구지만 한 곳뿐 → 감시 중(교차 보도되면 hot)
            tags = [t for t in dict.fromkeys(t for m in gr["m"] for t in m.get("tags", [])) if t != "기타"]
            first["tags"] = select_tags(tags) or first.get("tags", [])
        out.append(first)
    return sorted(out, key=lambda x: -x["ts"])


# ── 발언·발표 연속 묶기(2026-10-29): 한 기자회견·발표에서 줄줄이 나오는 '발언자: 내용' 속보를 한 줄로 ──
# 문장이 서로 달라 위 group()으로는 안 묶이는 경우(예: 맥클럼 총재 기자회견 30여 줄, 영국 예산 발언 40여 줄)
SERIES_WINDOW_MS = 2 * 3600_000
ALIAS = [
    (r"맥클럼|매클럼|맥컬럼|BoC|캐나다\s*(?:중앙\s*)?은행|로저스\s*(?:선임|수석)?\s*부총재", "캐나다은행(BoC)"),
    (r"파월|연준\s*의장|\bFOMC\b|\bFed\b|연방준비제도", "연준(Fed)"),
    (r"라가르드|\bECB\b|유럽중앙은행", "유럽중앙은행(ECB)"),
    (r"우에다|\bBOJ\b|\bBoJ\b|일본은행", "일본은행(BOJ)"),
    (r"베일리|\bBOE\b|\bBoE\b|영란은행", "영란은행(BOE)"),
    (r"불록|\bRBA\b|호주\s*중앙은행", "호주중앙은행(RBA)"),
    (r"브레먼|\bRBNZ\b|뉴질랜드\s*중앙은행", "뉴질랜드중앙은행(RBNZ)"),
    (r"헤일리|힐리|리브스|영국\s*(?:재무장관|재무부|예산)|\bOBR\b|예산책임청", "영국 재무장관·예산"),
    (r"트럼프", "트럼프"),
    (r"베선트|미\s*재무장관", "미 재무장관"),
    (r"세계은행", "세계은행"),
    (r"\bOPEC\b|오펙", "OPEC"),
    (r"젤렌스키", "젤렌스키"),
]
_ALIAS = [(re.compile(p, re.I), k) for p, k in ALIAS]
_GENERIC = {"속보", "단독", "특징주", "시황", "뉴스", "마감", "개장", "오전", "오후", "업데이트", "종합", "분석"}


def speaker_key(it: dict) -> str | None:
    """'발언자: 내용' / '발언자, 내용' 앞부분(30자 안)에서 발언자·기관 열쇠를 찾는다. 못 찾으면 None(묶지 않음)."""
    t = re.sub(r"^\s*(\[[^\]]{1,14}\]|[^\w\s]+)\s*", "", it.get("text", ""))
    if it.get("kind") == "섹터 시세":
        m = re.match(r"^\W*([^:：]{2,20})[:：]", it.get("text", ""))
        return "섹터:" + re.sub(r"\W", "", m.group(1)) if m else None
    m = re.match(r"^([^:：,，\"“]{2,30})([:：,，])", t)
    if not m:
        return None
    pre, sep = m.group(1), m.group(2)
    for rx, k in _ALIAS:                                   # 알려진 발언자·기관: '이름: …' 과 '이름, …' 모두
        if rx.search(pre):
            return k
    if sep not in ":：":                                   # 그 밖에는 '발언자: 내용' 꼴만 — '삼성전자, …' 같은 헤드라인은 묶지 않음
        return None
    w = re.sub(r"[^0-9A-Za-z가-힣]", "", pre)              # 앞부분 전체가 같아야 같은 발언자(예: '영국 국채관리청(DMO)')
    return w if len(w) >= 3 and w not in _GENERIC and not w.isdigit() and not re.fullmatch(r"(미국|영국|중국|일본|한국|유럽|이란|러시아|독일|프랑스)", w) else None


def series(items: list[dict]) -> list[dict]:
    """같은 발언자·기관(speaker_key)의 속보가 2시간 안에 이어지면 한 줄로: 중요도(imp) 가장 높은 것(같으면 최신)이 대표,
    나머지는 series=[{ts,text}](최신순 12개), series_n=총 건수, series_key=묶음 이름. 시세 감시·자동 집계 외 일반 속보와 섹터 시세만."""
    by: dict[str, list[list[dict]]] = {}
    out_other = []
    for it in sorted(items, key=lambda x: -x["ts"]):
        k = None if it.get("kind") in ("증권사 시황", "시황 분석", "관전 포인트", "주도 섹터") else speaker_key(it)
        if not k:
            out_other.append(it)
            continue
        runs = by.setdefault(k, [])
        if runs and runs[-1][-1]["ts"] - it["ts"] <= SERIES_WINDOW_MS:
            runs[-1].append(it)
        else:
            runs.append([it])
    out = out_other
    for k, runs in by.items():
        for run in runs:
            if len(run) == 1:
                out.append(run[0])
                continue
            rep = max(run, key=lambda x: (x.get("imp") or 0, x["ts"]))
            rest = sorted((x for x in run if x is not rep), key=lambda x: -x["ts"])
            r = dict(rep, series_key=k.replace("섹터:", ""), series_n=len(run),
                     series=[{"ts": x["ts"], "text": x["text"][:140]} for x in rest[:12]])
            r["hot"] = any(x.get("hot") for x in run)
            out.append(r)
    return sorted(out, key=lambda x: -x["ts"])


def dup_report(items: list[dict], now_ms: int, hours: float = 1.0, min_n: int = 3) -> list[tuple[str, int]]:
    """묶은 뒤에도 최근 hours 시간 안에 같은 앞머리('○○: …' / '○○, …')가 min_n 건 넘게 남은 것 — 묶음 목록(ALIAS) 보강 후보."""
    cnt: dict[str, int] = {}
    for it in items:
        if now_ms - it["ts"] > hours * 3600_000 or it.get("series_n") or it.get("kind") in ("섹터 시세", "관전 포인트", "주도 섹터"):
            continue
        m = re.match(r"^\W*([^:：,，\"“]{2,20})[:：,，]", it.get("text", ""))
        if m:
            k = re.sub(r"[^0-9A-Za-z가-힣]", "", m.group(1).split()[0])
            if len(k) >= 2:
                cnt[k] = cnt.get(k, 0) + 1
    return sorted(((k, n) for k, n in cnt.items() if n >= min_n), key=lambda x: -x[1])
