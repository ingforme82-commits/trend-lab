"""실시간 속보 → 사이트 '주요 시황' 띠 · '실시간 속보·지수 반응' 칸 (1분마다 예약 실행)

  python tools/live_news.py          # 수집 → news.json → GitHub live 브랜치에 올리기
  python tools/live_news.py --dry    # 올리지 않고 화면에만 출력

소스
- 텔레그램: 등록된 채널 전체 1분마다(PDF는 뒤로 미뤄 이어받기), 웹 소스는 10분마다(tg_research/fast_news.py)
  → 📡 텔레그램 통합 정리(tools/tg_digest.py)도 1분마다
- 뉴스 사이트 RSS(5분마다): Seeking Alpha, CNBC, MarketWatch, Investing(영문·한국어), 연합뉴스 경제, 한국경제 증권

원칙
- 헤드라인 한 줄(140자)과 출처 이름만 싣는다. 사이트 방문자를 외부로 보내지 않도록 원문 링크는 넣지 않는다.
- 증권사 리포트·목표주가·종목 추천·광고 글은 뺀다(유사투자자문 방지).
- 지수 변화(속보 이후 나스닥100·코스피200·WTI)는 사이트에서 하이퍼리퀴드 분봉으로 계산한다.
"""

from __future__ import annotations

import base64
import email.utils
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TGR = Path(os.environ.get("TRL_TG_DIR", r"C:\projects\market-site\tg_research" if os.name == "nt" else str(ROOT.parent / "market-site" / "tg_research")))   # 텔레 수집기(메인 PC 전용)
TGR_PY = Path(os.environ.get("TRL_TG_PYTHON", str(TGR / ".venv" / "Scripts" / "python.exe") if os.name == "nt" else sys.executable))
DB = TGR / "data" / "tgr.sqlite3"
REPO = "ingforme82-commits/trend-lab"
BRANCH = "live"
LOG = ROOT / "tools" / "live_news.log"
RSS_CACHE = ROOT / "tools" / "rss_cache.json"
KST = timezone(timedelta(hours=9))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0     # 예약 실행 때 검은 창이 뜨지 않게

KEEP_H = 30
KEEP_H_STRAT = 48          # 증권사 시황·분석 글은 아침·마감에 몰려 있어 더 길게
KEEP_H_TG = 72             # 12/6 운영자 "텔레그램 내용도 매우 중요 — 모든 글을": 김치터미널 밖 채널은 72시간(금요일 글이 주말에 빠지지 않게)
MAX_STRAT = 160            # 12/6: 80건 한도가 꽉 차 새 글이 밀려나던 것
MAX_ITEMS = 500
PER_SOURCE = {"김치터미널": 250}         # 출처별 최대 건수(나머지 출처는 PER_DEFAULT) — 2026-10-28 모든 채널 새 글 싣기로 늘림
PER_DEFAULT = 80
KIMCHI_MIN_IMP = 35       # 12/5 운영자: 김치터미널은 비중 있는 것(중요도 '중' 이상)·다른 출처와 겹친 것·변곡점 원인·속보성만


def keep_kimchi(it: dict) -> bool:
    return (it.get("src") != "김치터미널" or (it.get("imp") or 0) >= KIMCHI_MIN_IMP or (it.get("nsrc") or 1) >= 2
            or bool(it.get("pivot")) or bool(it.get("hot")))

# 텔레그램 채널 → 사이트에 보일 출처 이름
CHANNELS = {
    "KimchiTerminal": "김치터미널", "cahier_de_market": "카이에 드 마켓", "realtime_stock_news": "실시간 주식뉴스",
    "YeouidoStory2": "여의도스토리", "Badonions": "나쁜양파", "one_going": "요약하는 고잉", "YoungTiger_stock": "영리한타이거",
    "corevalue": "가치투자클럽", "tRadarnewsdesk": "유안타 뉴스라운지", "yuantais": "유안타 투자전략", "yuantaresearch": "유안타 리서치",
    "YSKoreaSemi": "유안타 반도체", "kiwoom_semibat": "키움 반도체·2차전지", "anna7673": "유안타 2차전지", "growthbio": "그로쓰리서치",
    "huhpharm": "허혜민 제약바이오", "KB_EPC_MJ": "KB 건설", "HanaResearchTelecom": "하나 통신", "china_kis": "메리츠 중국",
    # 증권사 시황·전략·매크로 (2026-10-27 추가)
    "hedgecat0301": "키움 한지영(전략)", "HANAStrategy": "하나 주식전략", "HANA_Macro": "하나 매크로", "Meritz_strategy": "메리츠 투자전략",
    "stephenlee_meritz": "메리츠 매크로", "shStrategy": "신한 주식전략", "daishinstrategy": "대신 전략·시황", "eqmirae": "미래에셋 전략",
    "hanwhastrategy": "한화 투자전략", "lim_econ": "한화 경제", "hmsecstrat": "현대차 투자전략", "kisthemacro": "한투 매크로",
    "huhjae": "유진 허재환(전략)", "SK_Research_Asset": "SK 자산전략", "KiwoomResearch": "키움 리서치",
}
FAST = ("KimchiTerminal", "cahier_de_market", "realtime_stock_news")
REFRESH: dict = {}
# 시황·전략 글(긴 분석) — 제목 + 요약 한 줄로 싣고 '시황·전략'으로 묶는다
BROKER_STRAT = {"hedgecat0301", "HANAStrategy", "HANA_Macro", "Meritz_strategy", "stephenlee_meritz", "shStrategy", "daishinstrategy",
                "eqmirae", "hanwhastrategy", "lim_econ", "hmsecstrat", "kisthemacro", "huhjae", "SK_Research_Asset", "KiwoomResearch",
                "yuantais", "tRadarnewsdesk"}
ANALYSIS = {"cahier_de_market", "Badonions", "corevalue"}
# 섹터 전담 애널리스트 채널(2026-11-21): 글마다 '[유안타증권 반도체 백길현]'·'Analyst'·전화번호 머리말이 붙어서
# 일반 채널용 BROKER 걸러내기에 전부 걸려 사이트에 한 건도 안 나왔다. 이 채널들은 BROKER 대신
# STOCKREC(목표가·투자의견 등 매매 판단 글)만 빼고, 머리말·연락처 줄은 clean_line 이 떼어 낸다.
SECTOR_ANALYST = {"YSKoreaSemi", "kiwoom_semibat", "anna7673", "growthbio", "huhpharm", "KB_EPC_MJ",
                  "HanaResearchTelecom", "china_kis", "yuantaresearch"}
TG_STATS: dict = {}   # 채널별 {읽음, 실림, 뺀 이유별 건수} — news.json health 에 실어 원인 확인용
# 개별 종목 매매 판단으로 읽힐 수 있는 글(모든 채널 공통으로 뺀다)
STOCKREC = re.compile(r"목표주가|목표가|TP\s|투자의견|BUY\b|매수\(유지\)|Outperform|Overweight|Underweight|비중\s?확대|비중\s?축소|"
                      r"상향 조정|하향 조정|커버리지 개시|Initiat", re.I)

# (출처 이름, 주소, 언어)
FEEDS = [
    ("Seeking Alpha", "https://seekingalpha.com/market_currents.xml", "en"),
    ("Seeking Alpha", "https://seekingalpha.com/feed.xml", "en"),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "en"),
    ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "en"),
    ("Investing.com", "https://www.investing.com/rss/news_25.rss", "en"),
    ("인베스팅", "https://kr.investing.com/rss/news.rss", "ko"),
    ("연합뉴스", "https://www.yna.co.kr/rss/economy.xml", "ko"),
    ("한국경제", "https://www.hankyung.com/feed/finance", "ko"),
    # 국내 매체 전체 파악 (운영자 11/13 지시 — 국내외 모든 뉴스 채널 통합)
    ("연합뉴스", "https://www.yna.co.kr/rss/market.xml", "ko"),
    ("연합인포맥스", "https://news.einfomax.co.kr/rss/allArticle.xml", "ko"),
    ("이데일리", "http://rss.edaily.co.kr/edaily_news.xml", "ko"),
    ("서울경제", "https://www.sedaily.com/rss/finance", "ko"),
    ("파이낸셜뉴스", "https://www.fnnews.com/rss/r20/fn_realnews_stock.xml", "ko"),
    ("조선비즈", "https://biz.chosun.com/arc/outboundfeeds/rss/?outputType=xml", "ko"),
    ("아시아경제", "https://www.asiae.co.kr/rss/stock.htm", "ko"),
    ("전자신문", "https://rss.etnews.com/Section902.xml", "ko"),
    ("뉴시스", "https://www.newsis.com/RSS/economy.xml", "ko"),
    # 해외 원출처 직접 번역 (2026-10-27 추가)
    ("FT", "https://www.ft.com/markets?format=rss", "en"),
    ("FT", "https://www.ft.com/world?format=rss", "en"),
    # FT 최신 속보·분야별 (운영자 11/9 지시)
    ("FT", "https://www.ft.com/news-feed?format=rss", "en"),
    ("FT", "https://www.ft.com/companies?format=rss", "en"),
    ("FT", "https://www.ft.com/technology?format=rss", "en"),
    ("FT", "https://www.ft.com/global-economy?format=rss", "en"),
    ("FT", "https://www.ft.com/asia-pacific?format=rss", "en"),
    ("FT", "https://www.ft.com/commodities?format=rss", "en"),
    ("BBC", "https://feeds.bbci.co.uk/news/business/rss.xml", "en"),
    ("NYT", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", "en"),
    ("가디언", "https://www.theguardian.com/business/rss", "en"),
    ("SCMP", "https://www.scmp.com/rss/92/feed", "en"),
    ("알자지라", "https://www.aljazeera.com/xml/rss/all.xml", "en"),
    ("CNBC", "https://www.cnbc.com/id/100727362/device/rss/rss.html", "en"),
    # CNBC 분야별 (운영자 11/9 지시): 투자·기술·에너지·실적·경제·정치·금융
    ("CNBC", "https://www.cnbc.com/id/15839069/device/rss/rss.html", "en"),
    ("CNBC", "https://www.cnbc.com/id/19854910/device/rss/rss.html", "en"),
    ("CNBC", "https://www.cnbc.com/id/19836768/device/rss/rss.html", "en"),
    ("CNBC", "https://www.cnbc.com/id/15839135/device/rss/rss.html", "en"),
    ("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "en"),
    ("CNBC", "https://www.cnbc.com/id/10000113/device/rss/rss.html", "en"),
    ("CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html", "en"),
    ("Oilprice", "https://oilprice.com/rss/main", "en"),
    # 월스트리트저널 무료 RSS (운영자 11/9 지시): 시장·세계·미국 기업·기술·경제
    ("WSJ", "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain", "en"),
    ("WSJ", "https://feeds.content.dowjones.io/public/rss/RSSWorldNews", "en"),
    ("WSJ", "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness", "en"),
    ("WSJ", "https://feeds.content.dowjones.io/public/rss/RSSWSJD", "en"),
    ("WSJ", "https://feeds.content.dowjones.io/public/rss/socialeconomyfeed", "en"),
    # 블룸버그 무료 RSS (운영자 11/9 지시)
    ("블룸버그", "https://www.bloomberg.com/feeds/markets/news.rss", "en"),
    ("블룸버그", "https://www.bloomberg.com/feeds/politics/news.rss", "en"),
    ("블룸버그", "https://www.bloomberg.com/feeds/technology/news.rss", "en"),
    ("블룸버그", "https://www.bloomberg.com/feeds/economics/news.rss", "en"),
    # 로이터는 공개 RSS가 없어 구글 뉴스 검색 RSS(reuters.com 기사만, 최근 2시간)로 받는다 (운영자 11/9 지시)
    ("로이터", "https://news.google.com/rss/search?q=site:reuters.com+when:2h&hl=en-US&gl=US&ceid=US:en", "en"),
    ("미 연준", "https://www.federalreserve.gov/feeds/press_all.xml", "en"),
    ("미 EIA", "https://www.eia.gov/rss/todayinenergy.xml", "en"),
    # 공식 기관 원문(11/15 운영자: X 유료 대신 무료 먼저 — X 속보 계정이 옮기는 원출처를 직접 받는다)
    ("미 연준", "https://www.federalreserve.gov/feeds/speeches.xml", "en"),
    ("백악관", "https://www.whitehouse.gov/news/feed/", "en"),
    ("백악관", "https://www.whitehouse.gov/presidential-actions/feed/", "en"),
    ("미 상무부 BEA", "https://apps.bea.gov/rss/rss.xml", "en"),
    ("일본은행", "https://www.boj.or.jp/en/rss/whatsnew.xml", "en"),
    ("영란은행", "https://www.bankofengland.co.uk/rss/news", "en"),
    ("한국은행", "https://www.bok.or.kr/portal/bbs/B0000501/news.rss?menuNo=201264", "ko"),
    ("기획재정부", "https://www.moef.go.kr/com/detailRssTagService.do?bbsId=MOSFBBS_000000000028", "ko"),
]

BROKER = re.compile(r"목표주가|목표가|TP\s|투자의견|BUY|매수\(유지\)|Preview|프리뷰|리서치센터|Analyst|\(02-\d|투자포인트|"
                    r"\[[^\]\n]*증권|상향 조정|하향 조정|비중\s?확대|비중\s?축소|Overweight|Underweight|Outperform|등급|"
                    r"price target|upgrade|downgrade|initiates|reiterate|Buy rating|Sell rating|top pick|stocks? to buy|"
                    r"should you buy|buy now|best stocks|stock to watch|stock picks?|stocks with|how to invest|dividend stocks|undervalued", re.I)
JUNK = re.compile(r"광고|이벤트|구독|무료\s?리딩|수익\s?보장|가입|추천주|급등주|리딩방|쿠폰|할인|sponsored|podcast|webinar|at close of trade|stocks (?:higher|lower) at close"
                  # 자기 홍보 말투(2026-10-28): 채널 오픈 안내 · "저희가/저희 채널" · 관심·참여 부탁 · 입장 링크
                  r"|채널\s*(?:을|를)?\s*(?:새로\s*)?오픈|오픈했습니다|저희\s?(?:채널|팀)|저희가\s*이번에|관심\s*부탁|많관부|입장\s*(?:하기|링크|방법)|문의\s*주세요", re.I)
# 국내 종합 피드(이데일리·조선비즈·뉴시스 등)의 시장 밖 기사 — 스포츠·연예·사건사고 (2026-11-13)
NONMKT = re.compile(r"야구|축구|농구|배구|골프|KBO|APBC|K리그|프로야구|올림픽|월드컵|감독|투수|타자|홈런|마운드|국가대표|"
                    r"e스포츠|연예|드라마|배우|가수|아이돌|예능|콘서트|결혼|열애|사망|숨진|살인|화재|교통사고|날씨|미세먼지|"
                    r"화보|미모|공주|컴백|뮤직\s?비디오|뮤비|걸그룹|보이그룹|팬미팅|팬사인회|월드\s?투어|레드\s?카펫|비주얼|패션\s?위크|시사회|"
                    # 12/19 운영자 "연예인 관련 페이크 내용 걸러줘" — 외모·근황·가십 말투('허니제이 맞아? 확바뀐 얼굴에 AI 의혹까지')
                    r"얼굴(?!\s?인식)|성형|민낯|몸매|셀카|근황|누구세요|못\s?알아|확\s?바뀐|깜짝\s?변신|댄서|래퍼|방송인|이혼|파경|불륜")
# 연예 기사 단서(11/22, 그룹명은 넣지 않음) — 텔레 글은 NONMKT 로 빼지 않고 주제 분류만 하지 않는다('블랙핑크 지수' → '지수' 아님)
ENTERTAIN = re.compile(r"화보|미모|공주|컴백|뮤직\s?비디오|뮤비|걸그룹|보이그룹|팬미팅|팬사인회|월드\s?투어|레드\s?카펫|비주얼|패션\s?위크|시사회|"
                       r"아이돌|예능|드라마|열애")
KR_MKT = re.compile(r"코스피|코스닥|증시|주가|주식|환율|원/달러|원화|금리|국채|외국인|기관|공매도|상장|실적|수출|한은|금통위|무역|반도체")
# 지수 이름(뒤에 숫자·'지수'·'선물'이 붙을 때 지수로 본다) — 경제지표 낱말(신뢰·물가·환경·경기…)은 넣지 않는다
IDX_NAMES = (r"코스피|코스닥|KOSPI|KOSDAQ|니케이|닛케이|항셍(?:\s?테크)?|H\s?지수|DAX|CAC|FTSE|STOXX|유로\s?스톡스|CSI|SSE|"
             r"상하이(?:\s?종합)?|선전(?:\s?성분)?|가권|대만|벤치마크|대표|주요|공포(?:\s?탐욕)?|탐욕|변동성|주가|"
             r"(?<!경기)(?<!경기 )종합|반도체|달러|증시|필라델피아|러셀|나스닥|S&P|다우|니프티|센섹스|[가-힣A-Z]{1,6}\s?200")
# '지수 상승' 같은 꼴은 바로 앞이 경제지표 낱말이면 지수로 보지 않는다(소비자 신뢰지수 상승 등)
NOT_ECON = "".join(f"(?<!{w})(?<!{w} )" for w in ("신뢰", "물가", "심리", "경기", "환경", "체감", "선행", "동행", "후행", "제조업",
                                                  "서비스업", "PMI", "BSI", "생산자물가", "소비자물가", "가격", "주택가격", "임금"))
TAGS = [
    ("중동·유가", r"이란|이스라엘|호르무즈|후티|사우디|카타르|레바논|헤즈볼라|유가(?!족|증권)|원유|WTI|브렌트|OPEC|오펙|천연가스|LNG|정유|핵무기|핵 활동|NPT|우라늄|"
                r"\bIran|Israel|Hormuz|Houthi|Saudi|\boil\b|crude|Brent|OPEC|natural gas"),
    # 12/7 CTO: '4만달러'·'$1천 달러' 같은 가격 단위 달러는 금리·달러 뉴스로 보지 않는다(비트코인 급락 기사에 연준·금리가 붙던 것)
    ("연준·금리", r"연준|Fed\b|FOMC|파월|금리|국채|채권|CPI|PCE|물가|고용지표|비농업|실업|재무부|바이백|(?<![\d,.만천억조$])(?<![\d,.만천억조] )달러|Treasury|yield|inflation|payroll|Powell|rate cut|rate hike"),
    ("AI·빅테크", r"앤스로픽|앤트로픽|Anthropic|OpenAI|오픈AI|엔비디아|NVIDIA|Nvidia|마이크로소프트|Microsoft|MSFT|알파벳|Alphabet|구글|Google|메타\s?플랫폼|Meta\b|"
                 r"아마존|Amazon|애플|Apple|테슬라|Tesla|스페이스X|SpaceX|xAI|\bAI\b|데이터센터|data center|GPU"),
    # ↑ 11/22: 단독 '메타'(메타버스 등)·'상장'·'IPO' 제거 — 빅테크 상장 소식은 회사 이름(OpenAI·스페이스X 등)으로 이미 잡힌다
    ("반도체", r"반도체|하이닉스|삼성전자|이오테크닉스|디아이티|제주반도체|코미코|하나마이크론|SK스퀘어|마이크론|Micron|TSMC|HBM|메모리|D램|DRAM|낸드|NAND|SOX|램리서치|ASML|chip|semiconductor"),
    # 사이버보안(11/22): 단독 '사이버'('사이버 객장')·'보안'·'유출'(자금 유출)·'security' 제외, 결합형만
    ("사이버보안", r"해킹|해커|(?:개인|고객|회원)\s?정보[^.\n]{0,20}유출|정보\s?유출|데이터\s?유출|사이버\s?(?:공격|보안|테러|위협|범죄|전쟁|안보|취약점)|"
                 r"(?:정보|네트워크|클라우드|데이터|엔드포인트)\s?보안|보안\s?(?:업체|기업|취약점|사고|침해|위협|솔루션)|랜섬|"
                 r"hack|breach|cyber\s?attack|cyber\s?security|cybersecurity|ransomware|시스코|Cisco|크라우드스트라이크|CrowdStrike|"
                 r"팔로알토|Palo Alto|지스케일러|Zscaler|옥타|Okta|클라우드플레어|Cloudflare|포티넷|Fortinet|데이터도그|Datadog|센티넬원|SentinelOne|"
                 r"루브릭|Rubrik|세일포인트|SailPoint"),
    ("금", r"금값|금\s*(?:선물|현물|가격|시세)|국제\s*금|\b(?:gold|XAUUSD)\b"),
    # 12/7 CTO: 영문 대문자(Bitcoin·Crypto)도 잡고, crypto 는 cryptography(암호학)와, ether 는 whether·together 와 구분
    ("코인", r"비트코인|이더리움|코인|암호화폐|가상자산|Coinbase|코인베이스|월렛|(?i:\bbitcoin|\bBTC\b|\bcrypto(?!graph)|\bether(?:eum)?\b|stablecoin)"),
    ("러·우", r"러시아|우크라|푸틴|젤렌스키|크렘린|스타링크|Russia|Ukrain|Putin|Kremlin"),
    ("한국", r"코스피|코스닥|한국|원/달러|원화|한은|KOSPI|Korea"),
    ("환율", r"환율|원/달러|달러/원|원화|엔화|엔/달러|달러/엔|위안화|달러인덱스|DXY|외환|yen|currency|forex"),
    ("원전", r"원전|원자력|SMR|소형모듈원자로|두산에너빌리티|한전기술|우라늄|nuclear|Oklo|오클로|NuScale|뉴스케일|Constellation|Cameco"),
    ("방산", r"방산|방위산업|K9|K2 전차|레드백|천무|한화에어로|LIG넥스원|LIG\s*디펜스(?:앤|\s*&\s*)에어로스페이스|LIG\s*D&A|현대로템|한국항공우주|KAI|Lockheed|록히드|Raytheon|defense contractor"),
    ("조선", r"조선|선박|LNG선|컨테이너선|수주|HD현대중공업|한화오션|삼성중공업|HD한국조선|케이프|한국카본|동성화인텍|세진중공업|성광벤드|보냉재|기자재|선박엔진|shipbuild|MASGA|마스가"),
    ("2차전지", r"2차전지|이차전지|배터리|양극재|음극재|리튬|ESS|LG에너지|삼성SDI|에코프로|포스코퓨처엠|POSCO홀딩스|포스코홀딩스|엔켐|코스모신소재|대주전자재료|천보|battery|lithium"),
    ("바이오", r"바이오|제약|신약|임상|FDA|비만|GLP-1|위고비|마운자로|치매|알츠하이머|ADC|알테오젠|한미약품|biotech|pharma|obesity|Alzheimer"),
    # 지수(11/22, CTO 보완): 단독 '지수'(블랙핑크 지수)·'선물'(선물 세트)·경제지표('신뢰지수·물가지수·기업 환경 지수') 제외,
    # '지수 이름(+숫자) + 지수/선물' 결합형과 이름만으로 지수인 것(DAX·FTSE·STOXX·니케이 225·CSI 300·항셍)만
    ("지수", r"나스닥|S&P|다우|VIX|Nasdaq|Dow\b|S&P 500|futures|stocks|Wall Street|\bDAX\b|\bFTSE\b|STOXX|"
           r"니케이\s?225|닛케이\s?225|\bCSI\s?300|항셍|KOSPI\s?200|코스피\s?200|KOSDAQ\s?150|코스닥\s?150|"
           rf"(?:{IDX_NAMES})\s?\d{{0,4}}\s?지수|[가-힣A-Z]{{2,6}}\s?\d{{2,4}}\s?지수|{NOT_ECON}지수\s?\d|"
           rf"(?:{IDX_NAMES}|야간|미니|미\s?증시|주가\s?지수)\s?\d{{0,4}}\s?선물|"
           rf"{NOT_ECON}지수\s?(?:선물|옵션|상승|하락|급등|급락|반등|마감|사상)|선물\s?(?:지수|시장|만기|옵션)"),
]
HOT = re.compile(r"속보|긴급|Breaking|사상 최고|사상최고|급등|급락|폭락|폭등|공격|미사일|공습|휴전|합의|핵무기|해킹|IPO|파산|"
                 r"금리 (?:인상|인하)|서킷|사이드카|최고치|최저치|record high|plunge|soar|surge|tumble|ceasefire|missile|attack|"
                 r"bankrupt|hack|rate cut|rate hike|all-time high", re.I)


def log(msg: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(KST):%m-%d %H:%M} {msg}\n")


# 🛡 newsgroup(중복 묶기·분류) 안전 장치(11/29): 이 모듈이 깨져도 속보 갱신 전체가 멈추지 않게 한다.
# 11/29 02:55 커밋에서 한글이 '??'로 깨진 정규식이 들어가 import 오류 → 14시간 넘게 갱신이 멈췄던 사고 재발 방지.
_NG = None
_NG_ERR = ""


def ng():
    """newsgroup 모듈(실패하면 None, 오류는 한 번만 기록)."""
    global _NG, _NG_ERR
    if _NG is None and not _NG_ERR:
        try:
            import newsgroup as m
            _NG = m
        except Exception as e:  # noqa: BLE001
            _NG_ERR = f"{type(e).__name__}: {e}"
            log(f"⚠ newsgroup 불러오기 실패 — 묶기·분류 없이 계속: {_NG_ERR}")
    return _NG


def ng_group(items: list[dict]) -> list[dict]:
    m = ng()
    if m is not None:
        try:
            return m.group(items)
        except Exception as e:  # noqa: BLE001
            log(f"⚠ 같은 사건 묶기 건너뜀: {type(e).__name__}: {e}")
    return sorted((dict(x) for x in items if x.get("ts")), key=lambda x: -x["ts"])


def _alert(kind: str, key: str, text: str) -> None:
    """🔔 텔레그램 이슈 알림(tools/tg_alert.py). 꺼져 있으면 미리 보기 기록만, 실패해도 수집은 계속."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from tg_alert import alert
        alert(kind, key, text)
    except Exception:  # noqa: BLE001
        pass


ALL_STAMP = ROOT / "tools" / ".tg_all_at"      # 전체 채널 수집이 마지막으로 끝난 시각(저장소 밖으로 안 나감)
ALL_EVERY = 9 * 60


def refresh() -> None:
    """텔레 받기: 1분마다 속보 채널 3개, 마지막 전체 수집 뒤 9분이 지났으면 전체 채널.

    2026-11-21 수정: 예전에는 '실행 시각의 분이 0으로 끝날 때'만 전체를 받았다. 예약 작업은 1분마다지만
    한 번 실행이 1분을 넘기면 다음 실행을 건너뛰므로(MultipleInstances IgnoreNew) :00·:10… 차례가 자주 빠졌고,
    그만큼 김치터미널·카이에·실시간 주식뉴스 외 채널은 몇십 분씩 안 들어왔다. 이제는 경과 시간으로 판단하고,
    실패·시간 초과면 시각을 남기지 않아 다음 실행에서 바로 다시 시도한다."""
    if not TGR_PY.exists():
        return
    try:
        last = float(ALL_STAMP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        last = 0.0
    full = datetime.now(timezone.utc).timestamp() - last >= ALL_EVERY
    args = [str(TGR_PY), "fast_news.py"] + (["--all"] if full else [])
    done = subprocess.run(args, cwd=TGR, capture_output=True, timeout=55,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, creationflags=NO_WINDOW)
    REFRESH["full"] = full
    if full and done.returncode == 0:
        now = datetime.now(timezone.utc).timestamp()
        ALL_STAMP.write_text(str(now), encoding="utf-8")
        REFRESH["all_at"] = int(now * 1000)
    elif full:
        log(f"텔레 전체 채널 수집 실패(종료코드 {done.returncode}) — 다음 실행에서 다시 시도")
    if "all_at" not in REFRESH and last:
        REFRESH["all_at"] = int(last * 1000)


BYLINE = re.compile(r"☎|☏|T\.\s?\d|\d{2,3}-\d{3,4}-\d{4}|@\w|애널리스트|Analyst|자료\s?링크|링크\s?[:▶]|^[-=_]{3,}$|"
                    r"^\W*\[[^\]]{0,40}(증권|리서치|전략|매크로|퀀트|Research)[^\]]*\]\W*$|^\W*(안녕하세요|안녕하십니까)|"
                    r"^\W*[가-힣A-Za-z]{1,8}\s?(증권\s?)?리서치\s?센터(\s?[가-힣]{2,8}팀)?(\s?채널)?\W*$|투자\s?판단의\s?(최종\s?)?참고|^\W*link\s*:", re.I)


def _lines(text: str) -> list[str]:
    t = re.sub(r"https?://\S+", "", text or "")
    t = re.sub(r"[*_`#>]+", "", t)
    out = []
    for ln in t.splitlines():
        s = re.sub(r"\s+", " ", ln).strip(" -—:•▶►▷◆◇■□※·")
        if len(s) < 6 or BYLINE.search(s):
            continue
        out.append(s)
    return out


def clean_line(text: str, with_sub: bool = False) -> tuple[str, str, str]:
    """(제목, 요약 한 줄). 작성자·연락처·인사말 줄은 건너뛴다."""
    lines = _lines(text)
    while lines and re.fullmatch(r"\[[^\]]{1,40}\]", lines[0]):
        lines.pop(0)
    if not lines:
        return "", "", ""
    h, rest = lines[0], lines[1:]
    if len(h) < 25 and rest:                      # '$TSLA -' 같은 머리말만 있으면 다음 줄 이어 붙임
        h, rest = f"{h} {rest[0]}", rest[1:]
    # 맨 앞 '📮[메리츠증권 퀀트/ETF 이상현]' 같은 작성자 표기 떼기(남는 글이 충분할 때만)
    h2 = re.sub(r"^\W*\[[^\]]{1,40}\]\s*", "", h)
    h = h2 if len(h2) >= 12 else h
    orig = ""
    mo = re.search(r"\s*[—–]\s*([A-Za-z][\w .&']{1,30}|[가-힣][가-힣A-Za-z ]{1,14})$", h) or re.search(r":\s*([A-Z]{2,8})$", h)
    if mo:                                         # 끝의 '— Fox News', ': ISNA' 같은 원출처 꼬리 → 따로 보관
        orig, h = mo.group(1).strip(), h[:mo.start()]
    if not orig:
        mo = re.search(r"\s+-\s+(블룸버그|Bloomberg|로이터|Reuters|CNBC|연합뉴스)$", h, re.I)
        if mo:
            orig, h = mo.group(1), h[:mo.start()]
    h = h.strip(" -—:")
    sub = ""
    if with_sub:
        for r in rest:
            if len(r) >= 15 and r not in h:
                sub = r[:120] + ("…" if len(r) > 120 else "")
                break
    if with_sub and len(h) > 140 and not sub:
        sub = h[140:260].strip() + ("…" if len(h) > 260 else "")
    return h[:140] + ("…" if len(h) > 140 else ""), sub, orig


def tags_of(text: str) -> list[str]:
    m = ng()
    if ENTERTAIN.search(text[:500]) and not KR_MKT.search(text[:500]):
        return []                                  # 연예 기사('블랙핑크 지수 … 미모')는 시장 주제로 묶지 않는다(11/22)
    tags = [n for n, pat in TAGS if re.search(pat, text[:500])]
    if m is None:
        return tags[:2]
    if m.SEMICONDUCTOR.search(text[:500]):
        tags.append("반도체")
    return m.select_tags(tags)


URL_ONLY = re.compile(r"^\s*(https?://\S+)\s*$")


def link_title(url: str):
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from linktitle import title_for
        return title_for(url)
    except Exception:  # noqa: BLE001
        return None


URL_ANY = re.compile(r"https?://\S+")
DOMAIN_ONLY = re.compile(r"[\w.\-]+\.(?:com|co\.kr|kr|net|io)", re.I)
# 2단계(11/22 운영자 A안): 사진 글자(무료 Tesseract)는 '요약하는 고잉'·시황 채널, PDF 는 시황·전략 채널만(증권사 리포트 채널 제외)
OCR_CHANNELS = {"one_going"} | BROKER_STRAT | ANALYSIS
# 12/6 운영자 "사진·PDF·링크도 분석 — 텔레그램 내용 매우 중요": 속보 채널(김치터미널·실시간 주식뉴스) 밖 모든 채널의 사진·PDF 를 읽는다.
# 목표가·투자의견이 첨부 글자에 있으면 STOCKREC 로 그대로 뺀다(리포트 전문은 싣지 않고 제목 + 한 줄만).
PDF_CHANNELS = set(BROKER_STRAT)
MEDIA_SKIP = {"KimchiTerminal", "realtime_stock_news"}   # 하루 수백 건 속보 — 수집기도 글자만 받는다
OCR_CHANNELS = set(CHANNELS) - MEDIA_SKIP
PDF_CHANNELS = set(CHANNELS) - MEDIA_SKIP
MEDIA_STATS: dict = {}
RUN_T0 = time.monotonic()        # 이번 1분 회차 시작(사진·PDF 처리 시간 예산 계산용)
RUN_LIMIT_S = 45                 # 회차 시작 뒤 이만큼 지났으면 사진·PDF 처리는 다음 회차로(1분 갱신이 55초를 넘지 않게)


def media_kind(ch: str, mtype: str | None) -> str | None:
    """이 글의 첨부에서 글자를 꺼낼 대상인가 → 'ocr' | 'pdf' | None"""
    if mtype == "photo" and ch in OCR_CHANNELS:
        return "ocr"
    if mtype in ("pdf", "pdf_text_only") and ch in PDF_CHANNELS:
        return "pdf"
    return None


def _thin(text: str) -> bool:
    """본문만으로는 제목·요약 한 줄이 안 나오는 글(본문 없음·짧음·요약 줄 없음) → 첨부 글자를 쓴다"""
    if not text:
        return True
    h, sub, _ = clean_line(text, with_sub=True)
    return len(h) < 12 or not sub


def _tg_rows(con: sqlite3.Connection, since: str) -> list[tuple]:
    cols = {r[1] for r in con.execute("pragma table_info(messages)")}
    media = "media_type, media_path" if {"media_type", "media_path"} <= cols else "null, null"
    q = (f"select channel_username, posted_at, text, collected_at, {media} from messages "
         f"where posted_at >= ? and channel_username in ({','.join('?' * len(CHANNELS))}) order by posted_at desc")
    return con.execute(q, (since, *CHANNELS)).fetchall()


def prep_media() -> None:
    """이미 받아 둔 사진·PDF 중 글자가 필요한 것만 회차 한도 안에서 처리(결과는 media_text 캐시). 실패해도 속보는 그대로."""
    MEDIA_STATS.clear()
    if not DB.exists():
        return
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import media_text
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        try:
            rows = _tg_rows(con, (datetime.now(timezone.utc) - timedelta(hours=KEEP_H_STRAT)).isoformat())
        finally:
            con.close()
        if os.environ.get("TRL_NET_OFF"):                 # Oracle: 글자 꺼내기는 tools/tg_enrich.py 가 앞 단계에서 한다(12/6)
            MEDIA_STATS.update({"skip": "앞 단계(tg_enrich)에서 처리"})
            return
        cands = []
        for ch, _, text, _, mtype, path in rows:          # 최신 글 먼저
            k = media_kind(ch, mtype) if path else None
            if k and _thin(text or ""):
                cands.append((k, path))
        left = RUN_LIMIT_S - (time.monotonic() - RUN_T0)
        if left <= 1:
            MEDIA_STATS.update({"skip": "회차 시간 부족", "cands": len(cands)})
            return
        MEDIA_STATS.update(media_text.process(cands, left), cands=len(cands))
    except Exception as e:  # noqa: BLE001
        MEDIA_STATS["error"] = type(e).__name__
        log(f"사진·PDF 글자 건너뜀: {type(e).__name__}: {e}")


def _media_texts(rows: list[tuple]) -> dict[str, str]:
    """캐시에 있는 첨부 글자 {media_path: 글자}(읽기만)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from media_text import lookup
        paths = [r[5] for r in rows if r[5] and media_kind(r[0], r[4])]
        return {p: v["text"] for p, v in lookup(paths).items() if v["ok"]}
    except Exception:  # noqa: BLE001
        return {}


def from_telegram() -> list[dict]:
    if not DB.exists():
        return []
    con = sqlite3.connect(str(DB))
    try:
        rows = _tg_rows(con, (datetime.now(timezone.utc) - timedelta(hours=KEEP_H_TG)).isoformat())
    finally:
        con.close()                                    # 닫지 않으면 Windows 에서 DB 파일이 잠긴 채 남는다
    cut = datetime.now(timezone.utc) - timedelta(hours=KEEP_H)
    mtexts = _media_texts(rows)
    out = []
    TG_STATS.clear()

    def drop(ch: str, why: str) -> None:
        s = TG_STATS.setdefault(CHANNELS[ch], {"read": 0, "kept": 0})
        s[why] = s.get(why, 0) + 1

    for ch, posted, text, collected, mtype, mpath in sorted(rows, key=lambda r: r[1]):
        if ch == "KimchiTerminal" and datetime.fromisoformat(posted) < cut:
            continue                                   # 김치터미널(하루 500건 넘음)만 30시간, 나머지 채널은 72시간(12/6)
        TG_STATS.setdefault(CHANNELS[ch], {"read": 0, "kept": 0})["read"] += 1
        text = text or ""
        mk = media_kind(ch, mtype) if mpath else None
        mt = mtexts.get(mpath, "") if mk and _thin(text) else ""
        if not text and not mt:
            drop(ch, "media_wait" if mk else "empty")  # 사진·PDF만 있는 글(글자 꺼내기 대상이면 처리 대기·미설치)
            continue
        if STOCKREC.search(text) or (mt and STOCKREC.search(mt)):
            drop(ch, "stockrec")                       # 첨부 글자에 목표가·투자의견이 있어도 뺀다(리포트)
            continue
        if text and JUNK.search(text):
            drop(ch, "junk")
            continue
        strat, analysis = ch in BROKER_STRAT, ch in ANALYSIS
        if not (strat or analysis):
            # 일반 채널: 증권사 리포트 머리말·링크 모음·보고서 모음 글은 뺀다(섹터 애널리스트 채널은 머리말 검사 제외)
            # 첨부 글자(요약하는 고잉 사진)에 리포트 머리말이 있어도 뺀다(증권사 리포트 당분간 제외, 11/21)
            if ch not in SECTOR_ANALYST and (BROKER.search(text) or (mt and BROKER.search(mt))):
                drop(ch, "broker")
                continue
            # 링크 모음 글은 뺀다. 섹터 애널리스트 채널의 '데일리 섹터 News & Comments'는 기사마다 link 줄이 붙어
            # 3개를 넘기 일쑤라(11/20 유안타 리서치 5건 모두) 제외 — 링크는 clean_line 이 떼어 낸다(2026-11-21)
            if (ch not in SECTOR_ANALYST and len(URL_ANY.findall(text)) >= 3) or text.lstrip().startswith("<"):
                drop(ch, "links")
                continue
        sector = ch in SECTOR_ANALYST
        h, sub, orig = clean_line(text, with_sub=strat or analysis or sector)
        via, linked = "", False
        short = len(h) < 12 or bool(DOMAIN_ONLY.fullmatch(h))
        lm = URL_ONLY.match(text)
        if lm:                                          # 링크만 올린 글 → 기사 제목·언론사(링크는 싣지 않음)
            got_t = link_title(lm.group(1))
            if not got_t:
                drop(ch, "link_only")
                continue
            h, orig, linked = got_t[0], got_t[1], True
        elif short and URL_ANY.search(text):            # '속보 https://…' 처럼 링크 + 짧은 말 → 첫 링크의 기사 제목(11/22)
            got_t = link_title(URL_ANY.search(text).group(0))
            if not got_t:
                drop(ch, "link_fail")                   # 제목 못 받음(다음 회차 재시도 — linktitle 캐시 규칙)
                continue
            h, orig, linked = got_t[0], got_t[1], True
            rest = re.sub(r"\s+", " ", URL_ANY.sub(" ", text)).strip(" -—:•▶►·|")
            if rest and rest not in h:
                sub = rest[:120]                        # 남은 짧은 말은 요약 칸으로
        elif mt:
            import media_text
            mh, msub = media_text.headline(mt)
            if short and mh:                            # 본문이 없거나 짧음 → 사진·PDF 글자의 제목·한 줄
                h, sub, via = mh, msub, mk
            elif not short and not sub:                 # 본문 제목은 있고 요약 줄이 없음 → 첨부 글자 한 줄을 요약으로
                cand = mh if mh and mh not in h else msub
                if cand:
                    sub, via = cand[:120], mk
        if len(h) < 12 or DOMAIN_ONLY.fullmatch(h):     # 너무 짧은 글 · 사이트 주소만 있는 글
            drop(ch, "short")
            continue
        if via and (STOCKREC.search(f"{h} {sub}") or JUNK.search(f"{h} {sub}")):
            drop(ch, "stockrec" if STOCKREC.search(f"{h} {sub}") else "junk")
            continue
        TG_STATS[CHANNELS[ch]]["kept"] += 1
        if via:
            TG_STATS[CHANNELS[ch]]["media_" + via] = TG_STATS[CHANNELS[ch]].get("media_" + via, 0) + 1
        # 링크 제목·첨부 글자를 쓴 글은 그 제목+요약으로 주제를 판정(본문은 URL 문자열뿐이라 '기타'로 가던 것, 11/22 CTO 보완)
        tg = tags_of(f"{h} {sub}" if via or linked else URL_ANY.sub(" ", text) or f"{h} {sub}")
        # 시장 키워드가 없는 글도 싣는다('기타', 중요도 낮게) — 2026-10-28 운영자 요청
        ts = datetime.fromisoformat(posted).astimezone(timezone.utc)
        try:
            got = int(datetime.fromisoformat(collected).astimezone(timezone.utc).timestamp() * 1000)
        except Exception:  # noqa: BLE001
            got = None
        it = {"ts": int(ts.timestamp() * 1000), "got": got, "src": CHANNELS[ch],
              "kind": "증권사 시황" if strat else "시황 분석" if analysis else "텔레그램",
              "text": h, "tags": tg or (["시황"] if strat or analysis else ["기타"]), "hot": bool(HOT.search(h))}
        if sub:
            it["sub"] = sub
        if orig:
            it["osrc"] = orig                          # 원출처(예: Fox News) — 화면에 '○○ · 김치터미널 경유'로 표시
        if via:
            it["via"] = via                            # 'ocr'(사진 글자) · 'pdf'(PDF 앞쪽) — 제목·한 줄만, 본문 전문은 싣지 않음
        out.append(it)
    return out


# 공식 기관 피드: 제목에 시장 단어가 없어도 들어오게 기본 분야를 붙인다(백악관은 시장 단어가 있을 때만)
OFFICIAL_TAGS = {"미 연준": ["연준·금리"], "미 상무부 BEA": ["연준·금리"], "일본은행": ["연준·금리"], "영란은행": ["연준·금리"],
                 "한국은행": ["한국", "연준·금리"], "기획재정부": ["한국"], "백악관": []}
OFFICIAL_SKIP = re.compile(r"Nominations? Sent|Appointment|Vacanc|채용|인사|간담회 개최 안내|행사|기념식|봉사|시상|Recruit|Career|Webinar|"
                           r"Accounts \(|Basic Figures|Held by the Bank|Time-Series|Statistics on|Fails|Monthly Report on|Bank of England Act", re.I)
KR_GOV = re.compile(r"경제동향|고용|물가|수출|무역|세수|국채|환율|외환|예산|성장률|금리|부동산|시장|투자|반도체|관세|재정|국가채무|경제정책")   # 기재부: 지표·정책만
# 백악관은 정책·시장 단어가 있을 때만(기념 메시지·영부인 행사 등 제외)
WH_MKT = re.compile(r"tariff|trade|executive order|econom|China|Chinese|sanction|energy|oil|chip|semiconductor|tax|budget|Federal Reserve|"
                    r"interest rate|deal|agreement|investment|AI|artificial intelligence|nuclear|defense|Korea|Japan|Iran|Russia|Ukraine|"
                    r"price|inflation|jobs|manufactur|steel|shipbuild|export|import|crypto|bitcoin|stock|market", re.I)


def fetch_rss() -> list[dict]:
    """RSS는 5분마다만 새로 받고, 그 사이에는 저장해 둔 것을 쓴다."""
    try:
        cache = json.loads(RSS_CACHE.read_text(encoding="utf-8"))
        if datetime.now(timezone.utc).timestamp() - cache["at"] < 280:
            RSS_HEALTH.update(cache.get("health", {}))
            return cache["items"]
    except Exception:  # noqa: BLE001
        cache = {"items": []}
    ok, fail = [], []
    items, cutoff = [], datetime.now(timezone.utc) - timedelta(hours=KEEP_H)
    def _get(url: str):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (TrendResearchLab news reader)"})
            return ET.fromstring(urllib.request.urlopen(req, timeout=12).read())
        except Exception as e:  # noqa: BLE001
            return e
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=12) as ex:      # 11/13: 51곳을 하나씩 받던 13초 → 동시에(가장 느린 한 곳 시간)
        roots = list(ex.map(_get, [u for _, u, _ in FEEDS]))
    for (name, url, lang), root in zip(FEEDS, roots):
        if isinstance(root, Exception):
            log(f"RSS 실패 {name}: {type(root).__name__}")
            fail.append(name)
            continue
        ok.append(name)
        for it in root.iter("item"):
            title = unescape(re.sub(r"<[^>]+>", "", (it.findtext("title") or "")).strip())
            if name == "로이터":
                title = re.sub(r"\s+-\s+Reuters$", "", title)       # 구글 뉴스가 붙이는 ' - Reuters' 떼기
            pub = it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
            try:
                dt = email.utils.parsedate_to_datetime(pub) if "," in pub else datetime.fromisoformat(pub.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=KST if lang == "ko" else timezone.utc)
            except Exception:  # noqa: BLE001
                continue
            if dt < cutoff or len(title) < 12 or BROKER.search(title) or JUNK.search(title):
                continue
            tg = tags_of(title) or OFFICIAL_TAGS.get(name, [])
            if not tg:                                  # 시장과 관계없는 일반 기사는 뺀다
                continue
            if name in OFFICIAL_TAGS and (OFFICIAL_SKIP.search(title) or (name == "백악관" and not WH_MKT.search(title))
                                          or (name == "기획재정부" and not KR_GOV.search(title))):
                continue                                # 공식 기관의 인사·행사·정기 통계 공지, 백악관 비정책 글
            if lang == "ko" and name not in OFFICIAL_TAGS and (NONMKT.search(title) or (tg == ["한국"] and not KR_MKT.search(title))):
                continue                                # 국내 종합 피드의 스포츠·연예('한국 야구' 등) — 11/13 변곡점에 잘못 붙던 문제
            h = re.sub(r"\s+", " ", title)
            items.append({"ts": int(dt.timestamp() * 1000), "src": name, "kind": "해외 뉴스" if lang == "en" else "뉴스",
                          "lang": lang, "text": h[:140] + ("…" if len(h) > 140 else ""), "tags": tg, "hot": bool(HOT.search(h))})
    health = {"at": int(datetime.now(timezone.utc).timestamp() * 1000), "ok": len(ok), "fail": fail, "total": len(FEEDS)}
    RSS_HEALTH.update(health)
    if items:
        RSS_CACHE.write_text(json.dumps({"at": datetime.now(timezone.utc).timestamp(), "items": items, "health": health}, ensure_ascii=False), encoding="utf-8")
        return items
    return cache["items"]


KIS_RATE = re.compile(r"금리|연준|연은|Fed|FOMC|국채|물가|인플레|CPI|PPI|PCE|고용|실업|파월|통화정책|기준금리|환율|달러인덱스")


def fetch_kis() -> list[dict]:
    """한국투자증권 '종합 시황/공시' 뉴스 제목(조회 전용, 11/15). 출처는 실제 언론사(dorg) — 여러 언론사가 같은 소식을 내면
    newsgroup 이 '복수 출처'로 확인한다. 시장과 관계없는 기사는 RSS 와 같은 기준으로 뺀다. 키 없는 PC는 빈 목록."""
    try:
        from kis import news_titles
        raw = news_titles()
    except Exception as e:  # noqa: BLE001
        log(f"한투 뉴스 건너뜀: {type(e).__name__}: {e}")
        return []
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=KEEP_H)).timestamp() * 1000
    out = []
    for n in raw:
        title = n["text"]
        if n["ts"] < cutoff or len(title) < 12 or BROKER.search(title) or JUNK.search(title):
            continue
        tg = tags_of(title)
        if not tg or NONMKT.search(title) or (tg == ["한국"] and not KR_MKT.search(title)):
            continue
        if tg == ["연준·금리"] and not KIS_RATE.search(title):
            continue                                    # '달러' 한 단어로 금리 분야가 붙는 미국 소형주 공시(배당·순손실·공모가) 제외
        out.append({"ts": n["ts"], "src": n["src"], "kind": "뉴스", "lang": "ko", "via": "한투",
                    "text": title[:140] + ("…" if len(title) > 140 else ""), "tags": tg, "hot": bool(HOT.search(title)),
                    **({"codes": n["codes"][:5]} if n.get("codes") else {})})
    return out


TR_CACHE = ROOT / "tools" / "translate_cache.json"
SEEN_CACHE = ROOT / "tools" / "seen_cache.json"         # RSS 기사 첫 수집 시각(보도 시각과 구분)
RSS_HEALTH: dict = {}


def _claude_translate(titles: list[str]) -> dict[str, str]:
    """Claude(크레딧이 있을 때만). 실패하면 빈 dict — 키 값은 tg_research/.env에서 읽고 출력하지 않는다."""
    env = TGR / ".env"
    key = ""
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        return {}
    body = {"model": "claude-haiku-5-5", "max_tokens": 4000, "messages": [{"role": "user", "content":
            "다음 영문 금융 뉴스 헤드라인을 자연스러운 한국어 뉴스 제목으로 번역해. 회사명·티커는 원문 유지, 과장 없이. "
            "입력과 같은 순서의 JSON 문자열 배열만 출력해.\n" + json.dumps(titles, ensure_ascii=False)}]}
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                     headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        out = json.loads(urllib.request.urlopen(req, timeout=40).read())["content"][0]["text"]
        arr = json.loads(out[out.index("["): out.rindex("]") + 1])
        return {t: k for t, k in zip(titles, arr) if isinstance(k, str) and k.strip()}
    except Exception:  # noqa: BLE001  (크레딧 없음 등)
        return {}


def _google_translate(title: str) -> str:
    from news_translate import translate_one
    return translate_one(title)


# 무료 번역이 자주 틀리는 고유명사: (영문, 잘못된 번역들, 바른 표기)
GLOSSARY = [("Anthropic", ("인류학적", "인류애적", "인류학", "인류의", "인류"), "앤트로픽"), ("Apple", ("사과",), "애플"),
            ("Shell", ("껍데기", "쉘"), "셸"), ("Target", ("표적", "목표"), "타깃"), ("Snap", ("스냅",), "스냅"),
            ("Fed", ("먹이를 주었다", "먹인"), "연준"), ("Brent", ("브렌트",), "브렌트")]


# 11/19 운영자 "번역 안 되는 헤드라인": 번역 뒤에도 영문으로 남는 회사·인물 이름을 한글 표기로(티커·약어는 그대로)
KO_NAMES = [("Palo Alto Networks", "팔로알토 네트웍스"), ("Palo Alto", "팔로알토"), ("Jensen Huang", "젠슨 황"), ("Colette Kress", "콜레트 크레스"),
            ("Deutsche Telekom", "도이치텔레콤"), ("Mistral AI", "미스트랄 AI"), ("SK Hynix", "SK하이닉스"), ("Goldman Sachs", "골드만삭스"),
            ("Morgan Stanley", "모건스탠리"), ("JPMorgan", "JP모건"), ("Bank of America", "뱅크오브아메리카"), ("Blue Owl", "블루아울"),
            ("Johnson Matthey", "존슨매티"), ("Nvidia", "엔비디아"), ("NVIDIA", "엔비디아"), ("Anthropic", "앤트로픽"), ("OpenAI", "오픈AI"),
            ("Microsoft", "마이크로소프트"), ("Alphabet", "알파벳"), ("Google", "구글"), ("Amazon", "아마존"), ("Tesla", "테슬라"),
            ("Broadcom", "브로드컴"), ("Micron", "마이크론"), ("Sandisk", "샌디스크"), ("SanDisk", "샌디스크"), ("Intel", "인텔"),
            ("Samsung", "삼성"), ("Oracle", "오라클"), ("Netflix", "넷플릭스"), ("CrowdStrike", "크라우드스트라이크"), ("Okta", "옥타"),
            ("Rubrik", "루브릭"), ("Barclays", "바클레이스"), ("Citigroup", "씨티그룹"), ("Walmart", "월마트"), ("Boeing", "보잉"),
            ("Trump", "트럼프"), ("Powell", "파월"), ("Kioxia", "키옥시아"), ("Murata", "무라타")]


def fix_terms(en: str, ko: str) -> str:
    for word, wrongs, right in GLOSSARY:
        if re.search(r"\b" + word + r"\b", en) and right not in ko:
            for w in wrongs:
                if w in ko:
                    ko = ko.replace(w, right, 1)
                    break
    for word, right in KO_NAMES:
        if word != right:
            ko = re.sub(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", right, ko)
    return ko


TRANSLATION_HEALTH: dict = {}


def translate(items: list[dict]) -> None:
    """RSS뿐 아니라 영문 텔레·증권사 제목도 원문 보존·예산 내 자동 재시도."""
    from news_translate import run
    import keystore
    global TRANSLATION_HEALTH
    TRANSLATION_HEALTH = run(items, path=keystore.state_dir() / "news_translation.json",
                             legacy_path=TR_CACHE, terms=fix_terms)


def mark_seen(items: list[dict]) -> None:
    """RSS 기사는 수집 시각이 없으므로 이 컴퓨터가 처음 본 시각을 기록해 got 으로 붙인다(3일 보관)."""
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    try:
        seen = json.loads(SEEN_CACHE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        seen = {"_boot": now}                            # 첫 실행: 이미 있던 기사는 수집 시각을 알 수 없음(0)
    boot = seen.get("_boot", 0)
    for it in items:
        k = f"{it['src']}|{it['ts']}|{it.get('orig') or it['text']}"[:200]
        if k not in seen:
            seen[k] = 0 if now - boot < 120_000 else now
        it["got"] = max(seen[k], it["ts"]) if seen[k] else None
    seen = {k: v for k, v in seen.items() if k == "_boot" or (v and now - v < 3 * 86400_000) or (not v and now - boot < 3 * 86400_000)}
    SEEN_CACHE.write_text(json.dumps(seen, ensure_ascii=False), encoding="utf-8")


def bigrams(s: str) -> set[str]:
    s = re.sub(r"[^0-9A-Za-z가-힣]", "", s.lower())
    return {s[i:i + 2] for i in range(len(s) - 1)}


def build() -> dict:
    rss = fetch_rss()
    sector_items, sector_cards = [], []
    try:                                                  # 섹터 시세 감시(가격 변화를 뉴스처럼)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from sector_watch import run as sector_run
        sector_items, sector_cards = sector_run()
    except Exception as e:  # noqa: BLE001
        log(f"섹터 감시 건너뜀: {type(e).__name__}: {e}")
    leaders = None
    try:                                                  # 🏁 오늘의 주도 섹터(자동, 한국 업종·테마 / 미국 업종)
        from leaders import build as leaders_build, changes as leaders_changes
        leaders = leaders_build()
        umap = (leaders.get("us") or {}).pop("map", {}) or {}
        (leaders.get("us") or {}).pop("all", None)
        try:                                              # ⏱ 시간대별 강세 종목·섹터(한국·미국 매시)
            from hourly import build as hourly_build
            leaders["hourly"] = hourly_build()
        except Exception as e:  # noqa: BLE001
            log(f"시간대별 강세 건너뜀: {type(e).__name__}: {e}")
        for c in sector_cards:                            # 미국 종목에도 시가총액·거래대금(네이버) → 화면 정렬
            for r in c.get("rows", []):
                m = umap.get(r.get("sym"))
                if m and r.get("cur") != "KRW":
                    r.setdefault("mcap", m["mcap"]); r.setdefault("val", m["val"])
        t_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        for ch in leaders_changes(leaders):
            sector_items.append({"ts": t_ms, "got": t_ms, "src": "트렌드랩 자동 집계", "kind": "주도 섹터", "text": ch["text"],
                                 "tags": ["한국" if ch["mkt"] == "kr" else "미국"], "hot": True})
            _alert("주도 섹터", ch["text"], ch["text"])
    except Exception as e:  # noqa: BLE001
        log(f"주도 섹터 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 🔥 오늘 주도 섹터(자동, 11/17 운영자) — 평균 +5% 이상 업종·테마만
        from hot_sectors import update as hot_update
        t_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        for h in hot_update():                            # 속보 목록에는 아래(추세 판단 다음)에서 오늘 포착분을 매번 넣는다
            log(h["text"][:100])
    except Exception as e:  # noqa: BLE001
        log(f"오늘 주도 섹터 건너뜀: {type(e).__name__}: {e}")
    prep_media()                                          # 🖼 사진·PDF 글자(회차 한도 안에서만, 11/22)
    tg_items = from_telegram()
    kis_items = fetch_kis()
    translate(rss + tg_items + kis_items)
    mark_seen(rss + kis_items)
    allitems = ng_group(tg_items + rss + kis_items + sector_items)          # 같은 사건은 하나로(최초 보도 기준, 후속 출처는 also)
    items, per = [], {}
    n_strat = n_other = 0
    for it in allitems:
        strat = it.get("kind") in ("증권사 시황", "시황 분석")
        if (strat and n_strat >= MAX_STRAT) or (not strat and n_other >= MAX_ITEMS):
            continue
        if per.get(it["src"], 0) >= PER_SOURCE.get(it["src"], PER_DEFAULT):   # 한 출처가 목록을 다 차지하지 않게
            continue
        items.append(it)
        per[it["src"]] = per.get(it["src"], 0) + 1
        if strat:
            n_strat += 1
        else:
            n_other += 1
    try:                                                  # 📊 중요도(0~100, 상·중·하) — 변곡점·교차 확인 결과까지 반영되도록 아래에서 한 번 더
        from importance import apply as importance
        importance(items)
    except Exception as e:  # noqa: BLE001
        log(f"중요도 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 🌐 김치터미널 속보 ↔ 해외 언론 원문 헤드라인 교차 확인
        from xcheck import run as xcheck
        xcheck(items, rss, lambda en: fix_terms(en, _google_translate(en)))
    except Exception as e:  # noqa: BLE001
        log(f"외신 교차 확인 건너뜀: {type(e).__name__}: {e}")
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    tg_last = max((i["ts"] for i in tg_items if i["src"] in {CHANNELS[c] for c in FAST if c in CHANNELS}), default=0)
    tg_got = max((i.get("got") or 0 for i in tg_items), default=0)
    en = [i for i in items if i.get("tr") in ("auto", "fail")]
    out = {"updated": now_ms, "items": items, "moves": [], "series": {}, "sectors": sector_cards, "leaders": leaders,
           "health": {"tg": {"last": tg_last, "got": tg_got, "refresh": REFRESH.get("ok"), "n": len(tg_items),
                             "all_at": REFRESH.get("all_at"), "by_src": dict(TG_STATS),
                             "media": dict(MEDIA_STATS)},
                      "rss": dict(RSS_HEALTH), "tr": {"auto": sum(1 for i in en if i.get("tr") == "auto"), "fail": sum(1 for i in en if i.get("tr") == "fail"), "details": dict(TRANSLATION_HEALTH)},
                      "groups": sum(1 for i in items if i.get("also"))}}
    try:                                                  # 변곡점 감지 + 직전 뉴스 연결(실패해도 속보는 그대로)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from moves import analyze
        out["series_sources"] = {}
        out["moves"], out["series"] = analyze(items, sources=out["series_sources"])
        keep_move_news(out["moves"])                     # 뉴스 목록에서 밀려나도 한 번 붙은 뉴스는 유지
        now_a = datetime.now(timezone.utc).timestamp() * 1000
        for m in out["moves"][:6]:                        # 🔔 새 변곡점(끝난 지 15분 안) → 텔레그램 이슈 알림
            if now_a - m["end"] < 15 * 60_000:
                nw = next((n["text"] for n in items if n["ts"] in (m.get("news") or [])), "")
                _alert("변곡점", m.get("grp") or m.get("id") or f"{m['asset']}-{m['start']}",
                       f"{m['name']} {'▲' if m['move'] > 0 else '▼'}{abs(m['move'])}{'bp' if m['unit'] == 'bp' else '%'} "
                       f"({datetime.fromtimestamp(m['start'] / 1000):%H:%M}~{datetime.fromtimestamp(m['end'] / 1000):%H:%M})"
                       + (f"\n같은 시각 뉴스: {nw[:120]}" if nw else ""))
    except Exception as e:  # noqa: BLE001
        log(f"변곡점 감지 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 해외 지수·화제 종목·많이 나온 종목
        from market_extra import dow, kr_now, reg_quotes, trending, us10y, ust, world_and_spot
        out["world"], out["spot"] = world_and_spot()
        out["dow"] = dow()
        out["us10y"] = us10y()
        out["ust"] = ust()
        try:
            from market_extra import treasury_spread
            out["ust"] = {**out["ust"], "spread_10y": treasury_spread()}
        except Exception as e:  # noqa: BLE001
            log(f"미국 국채 금리차 건너뜀: {type(e).__name__}: {e}")
        try:                                              # 12/5: 금리차 차트의 나스닥·S&P500 도 매일 이어 붙이기(장기 파일은 12/2 고정)
            from market_extra import equity_recent
            out["ust"] = {**out["ust"], "equity_10y": equity_recent()}
        except Exception as e:  # noqa: BLE001
            log(f"금리차 차트 지수 건너뜀: {type(e).__name__}: {e}")
        try:                                              # 12/11 운영자: 금리차 차트에 코스피도
            from market_extra import kospi_recent
            out["ust"] = {**out["ust"], "kospi_10y": kospi_recent()}
        except Exception as e:  # noqa: BLE001
            log(f"금리차 차트 코스피 건너뜀: {type(e).__name__}: {e}")
        try:                                              # 국채 금리 분 단위 기록
            from moves import record_us10y, record_yield, yield_series
            t10 = (out["ust"] or {}).get("10Y") or out["us10y"] or {}
            if not t10.get("stale"):
                record_us10y(t10.get("px"), t10.get("at"))
            quote_now = int(datetime.now(timezone.utc).timestamp() * 1000)
            for maturity in ("2Y", "30Y"):
                code = f"US{maturity}"
                quote = (out["ust"] or {}).get(maturity) or {}
                if not quote.get("stale"):
                    record_yield(code, quote.get("px"), quote.get("at"))
                out["series"][code] = yield_series(code, quote_now)
        except Exception as e:  # noqa: BLE001
            log(f"국채 금리 기록 건너뜀: {type(e).__name__}: {e}")
        try:
            from official import build as official
            out["official"] = official()
        except Exception as e:  # noqa: BLE001
            log(f"공식 데이터 건너뜀: {type(e).__name__}: {e}")
        out["kr"] = kr_now()
        try:                                              # 🔥 종목군 매분 정리: 중복 합치기·오래된/관련 낮은 카드 빼기·순서(11/15 운영자)
            from spot_rank import renew
            out["spot"] = renew(out["spot"], items, out["kr"], out["world"])
        except Exception as e:  # noqa: BLE001
            log(f"종목군 정리 건너뜀: {type(e).__name__}: {e}")
        out["reg"] = reg_quotes()
        try:                                              # 🌙 미국 시간외 시세판 + ±5%·±10% 첫 돌파 속보
            from ext_board import build as ext_board
            out["ext"] = ext_board(out.get("spot"))
            # 시간외 속보는 ext_board 상태가 원본 — 상태에서 지운(잘못된 체결) 항목은 목록에서도 빠지게 매번 다시 채운다
            out["items"] = [i for i in out["items"] if i.get("kind") != "시간외 시세"] + out["ext"].pop("items", [])
            out["items"].sort(key=lambda i: -i["ts"])
        except Exception as e:  # noqa: BLE001
            log(f"미국 시간외 건너뜀: {type(e).__name__}: {e}")
        try:
            from leadership import public as momentum
            out["momentum"] = momentum(sector_cards)
        except Exception as e:  # noqa: BLE001
            log(f"섹터 모멘텀 건너뜀: {type(e).__name__}: {e}")
        try:
            from levetf import build as lev
            out["lev"] = lev()
        except Exception as e:  # noqa: BLE001
            log(f"SOXL·KORU 점검 건너뜀: {type(e).__name__}: {e}")
        try:
            from watch import build as watch
            out["watch"] = watch()
            for e in (out["watch"] or {}).get("events", [])[:12]:          # 관전 포인트 조건 전환 → 속보 목록에도
                out["items"].append({"ts": e["ts"], "got": e["ts"], "src": "트렌드랩 자동 집계", "kind": "관전 포인트",
                                     "text": "👀 " + e["text"] + (f" · 오늘 {e['n']}번째 전환" if e.get("n", 1) > 1 else ""), "tags": ["반도체" if e["sym"] == "SOXL" else "한국", "지수"], "hot": True})
                if e.get("k") == "level" and datetime.now(timezone.utc).timestamp() * 1000 - e["ts"] < 15 * 60_000:   # 🔔 운영자 가격대 도달·이탈
                    _alert("운영자 가격대", f"{e['sym']}-{e['ts']}", "👀 " + e["text"])
            out["items"].sort(key=lambda i: -i["ts"])
        except Exception as e:  # noqa: BLE001
            log(f"관전 포인트 건너뜀: {type(e).__name__}: {e}")
        try:
            from flows import build as flows
            out["flows"] = flows()
        except Exception as e:  # noqa: BLE001
            log(f"주도주 수급 건너뜀: {type(e).__name__}: {e}")
        try:
            from s7 import build as s7
            out["s7"] = s7()
        except Exception as e:  # noqa: BLE001
            log(f"S7 건너뜀: {type(e).__name__}: {e}")
        try:                                              # 📐 추세 판단(운영자 11/17): 하락 채널·5일선·실시간 캔들 — 사이트 맨 위 칸
            from chan import build as chan
            out["chan"] = chan()
            for s in (out["chan"] or {}).get("watch_signals", [])[:8]:
                out["items"].append({"ts": s["ts"], "got": s["ts"], "src": "트렌드랩 추세 판단", "kind": "추세 시그널",
                                     "text": s["text"], "tags": ["한국" if s.get("cc") == "kr" else "반도체", "추세"], "hot": True})
            out["items"].sort(key=lambda i: -i["ts"])
        except Exception as e:  # noqa: BLE001
            log(f"추세 판단 건너뜀: {type(e).__name__}: {e}")
        try:                                              # 🔥 오늘 주도 섹터 포착(11/17 운영자) → 속보 목록
            from hot_sectors import events as hot_events
            for h in hot_events():
                out["items"].append({"ts": h["ts"], "got": h["ts"], "src": "트렌드랩 자동 집계", "kind": "주도 섹터",
                                     "text": h["text"], "tags": ["한국", "주도 섹터"], "hot": True})
            out["items"].sort(key=lambda i: -i["ts"])
        except Exception as e:  # noqa: BLE001
            log(f"주도 섹터 속보 건너뜀: {type(e).__name__}: {e}")
        out["trending"] = trending(items)
    except Exception as e:  # noqa: BLE001
        log(f"해외 지수·종목 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 📊 중요도 최종(변곡점 pivot·관전 포인트 반영)
        from importance import apply as importance
        importance(out["items"])
        from newsgroup import series                      # 🧹 같은 발언자·기관 연속 속보는 한 줄로(맥클럼 기자회견 등)
        out["items"] = series(out["items"])
        out["items"] = [it for it in out["items"] if keep_kimchi(it)]
        try:                                              # 🔎 묶이지 않고 남은 연속 앞머리 → tools/dupcheck.log (시간당 같은 열쇠는 한 번)
            from newsgroup import dup_report
            dl = Path(__file__).resolve().parent / "dupcheck.log"
            hr = datetime.now().strftime("%m-%d %H")
            old = dl.read_text(encoding="utf-8") if dl.exists() else ""
            new = [f"{hr}시 {k} {n}건" for k, n in dup_report(out["items"], int(datetime.now(timezone.utc).timestamp() * 1000)) if f"{hr}시 {k} " not in old]
            if new:
                dl.write_text("\n".join((old.splitlines() + new)[-300:]) + "\n", encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        log(f"중요도 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 📡 텔레그램 통합 정리(리서치·시황 방 주제별 묶음, 11/13 운영자)
        from tg_digest import build as tg_digest
        out["tgsum"] = tg_digest(out["items"], now_ms, DB, CHANNELS, REFRESH.get("at"))
    except Exception as e:  # noqa: BLE001
        log(f"텔레 통합 정리 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 📋 시장 브리핑(사이트 표시용 요약)
        from brief import make as make_brief
        out["brief"] = make_brief(out)
        from tg_market import build as tg_market
        out["brief"]["telegram_market"] = tg_market(out, now_ms, tg_items)
    except Exception as e:  # noqa: BLE001
        log(f"브리핑 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 🔴 실시간 경로(11/16 운영자): Oracle 웹소켓 값을 사이트가 직접 받는 주소
        from rt_serve import url as rt_url
        out["rt_url"] = rt_url()
        from srcscore import summary as src_summary          # 📊 출처 점수판(사이트 표시)
        out["srcscore"] = src_summary()
    except Exception as e:  # noqa: BLE001
        log(f"실시간 주소 건너뜀: {type(e).__name__}")
    try:                                                  # ⚡ 지수 선물 급변 → 이유 정리해 주요 이슈 자동 갱신(11/12 운영자)
        from move_issue import update as move_issue
        t = move_issue(out)
        if t:
            log(f"주요 이슈 자동 갱신: {t[:80]}")
    except Exception as e:  # noqa: BLE001
        log(f"지수 급변 정리 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 📈 금리·유가 변화 감지 → 이유 정리해 주요 이슈 자동 갱신(11/13 운영자)
        from macro_issue import update as macro_issue
        t = macro_issue(out)
        if t:
            log(f"주요 이슈 자동 갱신(금리·유가): {t[:80]}")
    except Exception as e:  # noqa: BLE001
        log(f"금리·유가 정리 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 📊 오늘 시황(자동) — 한국장 30분마다·마감 한 번(11/15 운영자 승인)
        from market_card import update as market_card
        t = market_card(out)
        if t:
            log(f"오늘 시황 자동 갱신: {t[:80]}")
    except Exception as e:  # noqa: BLE001
        log(f"오늘 시황 건너뜀: {type(e).__name__}: {e}")
    try:                                                  # 자동 카드 → 화면 '주요 이슈' 맨 위(1분마다, Pages 빌드 없음)
        from macro_issue import current as macro_cur
        from move_issue import current as move_cur
        from market_card import current as market_cur
        from hot_sectors import current as hot_cur
        out["auto_issues"] = [x for x in (market_cur(), hot_cur(), macro_cur(), move_cur()) if x]
    except Exception as e:  # noqa: BLE001
        log(f"자동 카드 건너뜀: {type(e).__name__}: {e}")
    return out


def gh(*args: str, input_: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, input=input_, encoding="utf-8", creationflags=NO_WINDOW)


def ensure_branch() -> None:
    if gh("api", f"repos/{REPO}/branches/{BRANCH}").returncode == 0:
        return
    sha = json.loads(gh("api", f"repos/{REPO}/git/ref/heads/main").stdout)["object"]["sha"]
    gh("api", "-X", "POST", f"repos/{REPO}/git/refs", "-f", f"ref=refs/heads/{BRANCH}", "-f", f"sha={sha}")


def upload(data: dict) -> bool:
    try:
        return _upload(data)
    except RuntimeError as e:
        if "409" in str(e) or "does not match" in str(e):   # 다른 실행과 겹침 → 최신 파일 기준으로 한 번 더
            return _upload(data)
        raise


CMP_KEYS = ("items", "moves", "series", "series_sources", "world", "spot", "trending", "sectors", "dow", "us10y", "ust", "kr", "momentum", "flows", "s7",
            "leaders", "watch", "lev", "official", "rt_url", "srcscore", "chan")   # 11/16: 실시간 주소·출처 점수판이 바뀌어도 올림
UP_STATE = ROOT / "tools" / "upload_state.json"     # 마지막으로 올린 파일 sha·내용 지문(이 PC 기준)


def _fp(data: dict) -> str:
    import hashlib
    return hashlib.sha1(json.dumps([data.get(k) for k in CMP_KEYS], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _upload(data: dict) -> bool:
    """11/13: 매번 400KB 를 받아(GET) 비교하던 것을 이 PC 의 마지막 올린 기록(sha·지문)으로 대신한다.
    sha 가 안 맞으면(다른 PC 가 올렸거나 처음) 예전처럼 받아서 비교하고 올린다."""
    fp = _fp(data)
    try:
        st = json.loads(UP_STATE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        st = {}
    if st.get("fp") == fp:
        return False                                   # 바뀐 글 없음 → 받지도 올리지도 않음
    if st.get("sha"):
        body = {"message": f"속보 갱신 {datetime.now(KST):%m-%d %H:%M}", "branch": BRANCH, "sha": st["sha"],
                "content": base64.b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode()}
        r = gh("api", "-X", "PUT", f"repos/{REPO}/contents/news.json", "--input", "-", input_=json.dumps(body))
        if r.returncode == 0:
            try:
                UP_STATE.write_text(json.dumps({"sha": json.loads(r.stdout)["content"]["sha"], "fp": fp}), encoding="utf-8")
            except Exception:  # noqa: BLE001
                UP_STATE.unlink(missing_ok=True)
            return True
    ok = _upload_full(data)
    return ok


WK_STATE = ROOT / "tools" / "weekly_upload_state.json"   # 마지막으로 올린 weekly.json sha·지문(이 PC 기준)


def publish_weekly(out: dict) -> bool:
    """live 브랜치 weekly.json — 주봉 내용이 바뀐 때만 올린다(받은 시각만 바뀐 건 안 올림)."""
    import hashlib
    from chan_weekly import payload
    body_json = payload(out)
    if not body_json["items"]:
        return False
    fp = hashlib.sha1(json.dumps([{c: e["rows"] for c, e in body_json["items"].items()}], sort_keys=True).encode("utf-8")).hexdigest()
    try:
        st = json.loads(WK_STATE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        st = {}
    if st.get("fp") == fp:
        return False
    body_json["at"] = out.get("at")
    content = base64.b64encode(json.dumps(body_json, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode()
    for attempt in (0, 1):
        sha = st.get("sha") if attempt == 0 else None
        if not sha:
            ensure_branch()
            cur = gh("api", f"repos/{REPO}/contents/weekly.json?ref={BRANCH}")
            sha = json.loads(cur.stdout).get("sha") if cur.returncode == 0 else None
        body = {"message": f"주봉 갱신 {datetime.now(KST):%m-%d %H:%M}", "branch": BRANCH, "content": content}
        if sha:
            body["sha"] = sha
        r = gh("api", "-X", "PUT", f"repos/{REPO}/contents/weekly.json", "--input", "-", input_=json.dumps(body))
        if r.returncode == 0:
            try:
                WK_STATE.write_text(json.dumps({"sha": json.loads(r.stdout)["content"]["sha"], "fp": fp}), encoding="utf-8")
            except Exception:  # noqa: BLE001
                WK_STATE.unlink(missing_ok=True)
            return True
    raise RuntimeError(r.stderr.strip()[:200])


def _upload_full(data: dict) -> bool:
    ensure_branch()
    cur = gh("api", f"repos/{REPO}/contents/news.json?ref={BRANCH}")
    sha, old = None, None
    if cur.returncode == 0:
        j = json.loads(cur.stdout)
        sha = j["sha"]
        try:
            old = json.loads(base64.b64decode(j["content"]).decode("utf-8"))
        except Exception:  # noqa: BLE001
            old = None
    if old and all(old.get(k) == data.get(k) for k in CMP_KEYS):
        UP_STATE.write_text(json.dumps({"sha": sha, "fp": _fp(data)}), encoding="utf-8")
        return False                                   # 바뀐 글 없음 → 커밋 안 함
    body = {"message": f"속보 갱신 {datetime.now(KST):%m-%d %H:%M}", "branch": BRANCH,
            "content": base64.b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    r = gh("api", "-X", "PUT", f"repos/{REPO}/contents/news.json", "--input", "-", input_=json.dumps(body))
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    try:
        UP_STATE.write_text(json.dumps({"sha": json.loads(r.stdout)["content"]["sha"], "fp": _fp(data)}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return True


MOVE_NEWS = ROOT / "tools" / "move_news.json"     # 변곡점별로 붙었던 뉴스(이 PC 기준, 3일 보관)


def keep_move_news(moves: list[dict]) -> None:
    """11/14: 변곡점 뉴스는 매 회차 현재 목록(최대 500건)으로 다시 찾기 때문에, 바쁜 밤을 지나면 낮 변곡점의 뉴스가
    목록에서 밀려나 0건이 됐다(11/13 코스피200 11:33 −2.5%). 처음 붙었던 뉴스를 변곡점 id 로 저장해 두고 합친다."""
    try:
        cache = json.loads(MOVE_NEWS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        cache = {}
    from moves import asset_news_relevant
    policy = ng()
    for m in moves:
        old = cache.get(m.get("id")) or {}
        an, seen_a = [], set()                         # 12/5: 변곡점에 붙은 분석 글도 같은 방식으로 유지(최대 2편)
        for it in (old.get("analysis") or []) + (m.get("analysis") or []):
            if it["text"] not in seen_a and asset_news_relevant(m["asset"], it):
                seen_a.add(it["text"])
                an.append(it)
        m["analysis"] = an[:2]
        prev = old.get("items") or []
        prev = [it for it in prev if (policy is None or policy.market_item(it) is not None)
                and asset_news_relevant(m["asset"], it)]
        if not prev:
            if m.get("items") or m["analysis"]:
                cache[m["id"]] = {"items": m.get("items") or [], "analysis": m["analysis"], "end": m["end"]}
            else:
                cache.pop(m["id"], None)
            continue
        seen, merged = set(), []
        for it in prev + (m.get("items") or []):
            if it["text"] not in seen:
                seen.add(it["text"])
                merged.append(it)
        m["items"] = merged[:3]
        m["news"] = [it["ts"] for it in m["items"]]
        cache[m["id"]] = {"items": m["items"], "analysis": m["analysis"], "end": m["end"]}
    cut = (datetime.now(timezone.utc).timestamp() - 3 * 86400) * 1000
    cache = {k: v for k, v in cache.items() if v.get("end", 0) >= cut}
    try:
        MOVE_NEWS.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    dry = "--dry" in sys.argv
    if not dry:
        try:
            refresh()
            REFRESH["ok"] = True
            REFRESH["at"] = int(datetime.now(timezone.utc).timestamp() * 1000)
        except Exception as e:  # noqa: BLE001  (텔레 수집이 늦어도 저장된 글과 RSS로 계속 진행)
            REFRESH["ok"] = False
            log(f"텔레 수집 건너뜀: {type(e).__name__}")
    data = build()
    if dry:
        from collections import Counter
        for it in data["items"][:40]:
            t = datetime.fromtimestamp(it["ts"] / 1000, KST)
            print(f"{t:%m/%d %H:%M} [{it['src']}][{'/'.join(it['tags'])}]{' 🔴' if it['hot'] else ''} {it['text']}")
        print(f"총 {len(data['items'])}건", Counter(i["src"] for i in data["items"]).most_common())
        return
    try:
        changed = upload(data)
        log(f"{len(data['items'])}건 {'올림' if changed else '변화 없음'}")
        try:                                              # 📐 추세 판단 주봉(12/13 운영자 "정규장 5주 20주") — 보기 전용, 바뀐 때만 weekly.json
            if data.get("chan"):
                from chan_weekly import build as wk_build
                wk = wk_build(data["chan"], extra_targets=[("jp", "998405.T")])
                if publish_weekly(wk):
                    log(f"주봉 {len(wk['items'])}종목 올림{' · ' + ', '.join(wk['errs'][:3]) if wk['errs'] else ''}")
        except Exception as exc:  # noqa: BLE001
            log(f"주봉 건너뜀: {type(exc).__name__}: {exc}")
        try:  # 정시 작업 때 대기 PC였다가 역할을 넘겨받은 경우의 누락 보완
            from brief_slot import catch_up
            catch_up()
        except Exception as exc:  # noqa: BLE001
            log(f"정시 브리핑 누락 점검 실패: {type(exc).__name__}")
    except Exception as e:  # noqa: BLE001
        log(f"실패: {e}")


if __name__ == "__main__":
    main()
