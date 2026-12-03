"""당일 텔레그램 이슈를 관련 보도와 시세로 보강한다."""

import re
from datetime import datetime, timedelta, timezone

from newsgroup import market_item

KST = timezone(timedelta(hours=9))
# 양쪽 조건을 충족하는 기사만 같은 주제에 넣는다.
TOPICS = (
    ("AI 컴퓨팅 비용·수요", r"GPU|AI\s*칩|컴퓨팅|Silicon Data|실리콘\s*데이터",
     r"임대|렌털|rental|lease|가격|비용|가동률|capacity", ("NVDA", "AMD")),
    ("AI 반도체 수출 규제", r"엔비디아|Nvidia|NVDA|AI\s*칩|반도체|GPU",
     r"수출.?규제|수출.?통제|밀수|export controls?|smuggl", ("NVDA", "AMD")),
    ("메모리 가격·공급", r"HBM|DRAM|D램|낸드|NAND|SSD|메모리",
     r"가격|공급|수요|증설|계약|현물|고정가|price|supply|demand", ("MU", "SNDK", "SKHX", "SMSN")),
    ("AI 인프라 투자", r"데이터\s*센터|data\s*cent(?:er|re)|AI\s*인프라",
     r"투자|증설|전력|수주|계약|investment|capacity|contract", ()),
    ("미국 통화정책", r"연준|\bFed\b|FOMC|미국.{0,15}(?:국채|물가|고용)",
     r"금리|물가|인플레|고용|CPI|PCE|rate|inflation|payroll", ()),
    ("원유 공급", r"원유|유가(?!족|증권)|WTI|브렌트|crude|Brent",
     r"감산|증산|공급|재고|호르무즈|봉쇄|제재|OPEC|supply|inventor", ()),
    ("한국 외환·수급", r"코스피|코스닥|원[·/]달러|달러[·/]원|원화",
     r"환율|외국인|순매수|순매도|개입|자금", ("KOSPI", "KOSDAQ")),
)
EVENTS = re.compile(r"실적|매출|수주|신규\s*계약|공급\s*계약|증설|공시|허가|인수|상장|"
                    r"earnings|revenue|contract|acquisit|approval", re.I)
NEWS_KINDS = {"뉴스", "해외 뉴스", "속보", "공식 발표"}
TG_KINDS = {"텔레그램", "시황 분석", "증권사 시황"}


def original_source(item):
    if item.get("osrc"):
        return item["osrc"]
    title = item["text"]
    attribution = re.search(r"\s-\s(블룸버그|로이터|Bloomberg|Reuters)$", title, re.I)
    if attribution:
        return attribution[1]
    if re.match(r"Silicon Data\s*[“\"]", title, re.I):
        return "Silicon Data"
    return ""


def summary(item):
    result = {k: item[k] for k in ("ts", "text", "sub", "src") if item.get(k)}
    if origin := original_source(item):
        result["osrc"] = origin
    return result


def source(item):
    return re.sub(r"[\W_]+", "", original_source(item) or item.get("src", "")).casefold().replace("블룸버그", "bloomberg").replace("로이터", "reuters")


def quotes(out):
    found = {row["sym"]: row for sector in out.get("sectors", []) for row in sector.get("rows", [])
             if row.get("sym") and row.get("at")}
    for code, name in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥"), ("SKHX", "SK하이닉스"), ("SMSN", "삼성전자")):
        row = (out.get("kr") or {}).get(code)
        if row and row.get("at"):
            found[code] = dict(row, name=name)
    return found


def build(out, now, telegram=None):
    midnight = datetime.fromtimestamp(now / 1000, KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000
    today = [i for i in out.get("items", []) if midnight <= i["ts"] <= now]
    seeds = [i for i in (today if telegram is None else telegram)
             if midnight <= i["ts"] <= now and i.get("kind") in TG_KINDS and market_item(i) is not None]
    reports = [i for i in today if i.get("kind") in NEWS_KINDS]
    market = quotes(out)
    topics = [(name, re.compile(entity, re.I), re.compile(event, re.I), codes) for name, entity, event, codes in TOPICS]
    for code, row in market.items():
        name = row.get("name")
        if not name or len(name) < 3 or code in ("KOSPI", "KOSDAQ"):
            continue
        ticker = rf"|\b{re.escape(code)}\b" if code.isalpha() and len(code) >= 3 else ""
        topics.append((name, re.compile(re.escape(name) + ticker, re.I), EVENTS, (code,)))

    def matches(item, entity, event):
        text = " ".join(item.get(k) or "" for k in ("text", "sub", "orig"))
        return entity.search(text) and event.search(text)

    ranked = []
    for name, entity, event, codes in topics:
        posts = [i for i in seeds if matches(i, entity, event)]
        if not posts:
            continue
        coverage = [i for i in reports if matches(i, entity, event)]
        score = lambda i: (bool(original_source(i)), i.get("imp") or 0, bool(i.get("hot")), i["ts"])
        lead = max(posts, key=score)
        used = {source(lead)}
        related = []
        for item in sorted(coverage, key=score, reverse=True) + sorted(posts, key=score, reverse=True):
            origin = source(item)
            if origin and origin not in used and item is not lead:
                related.append(item)
                used.add(origin)
            if len(related) == 3:
                break
        prices = [{k: market[c][k] for k in ("name", "px", "chg", "at", "stale", "open", "cur", "src") if k in market[c]}
                  for c in codes if c in market and market[c].get("chg") is not None and market[c].get("px") is not None][:3]
        matched = {(i["ts"], i["text"]) for i in related + [lead]}
        moves = [m for m in out.get("moves", []) if midnight <= m["start"] <= now
                 and any((i["ts"], i["text"]) in matched for i in m.get("items", []))]
        move = max(moves, key=lambda m: m["start"], default=None)
        if not (related or move or prices):
            continue
        weight = 30 * bool(coverage) + 10 * len(related) + 10 * bool(move) + 8 * bool(prices)
        weight += (lead.get("imp") or 0) / 5 + 10 * bool(original_source(lead))
        if prices and sum(bool(original_source(i)) for i in related + [lead]) >= 2:
            weight += 25
        card = {"name": name, "lead": summary(lead), "related": [summary(i) for i in related], "quotes": prices}
        if move:
            card["move"] = {k: move[k] for k in ("name", "move", "unit", "start", "end")}
        ranked.append((weight, lead["ts"], card))
    cards, used_leads = [], set()
    for _, _, card in sorted(ranked, key=lambda item: item[:2], reverse=True):
        key = (card["lead"]["src"], card["lead"]["ts"], card["lead"]["text"])
        if key not in used_leads:
            cards.append(card)
            used_leads.add(key)
        if len(cards) == 4:
            break
    return cards
