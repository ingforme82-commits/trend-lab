"""🧠 분석 채널 요약(AI 요약) — 텔레그램 시황 분석·증권사 전략 채널 글을 주제별 2~3문장으로 요약해 data/ai_digest.json 에 둔다.

운영자 12/19 20:19 "텔레그램 분석 채널 글들을 요약해서 올리면 어떨까" · 20:22 "3번(Claude 예약 요약)부터 해보고 2번(오라클 AI 자동 요약)도".

  python tools/ai_digest.py collect [--hours 8]          # 요약 재료(최근 글) JSON 을 화면에 — Claude 예약 작업·API 공통 입력
  python tools/ai_digest.py check data/ai_digest.json    # 형식·금지 표현 검사(통과해야 올림)
  python tools/ai_digest.py api [--hours 8] [--push] [--slack]   # 오라클: ANTHROPIC_API_KEY 로 요약 → 검사 → 저장(→ push·슬랙)

규칙(사이트 AGENTS 2·7번): 사실·수치·발언은 그대로, 채널 의견은 「○○는 ~로 봄」처럼 출처를 붙인다. 매수·매도 권유·목표가·수익 보장 없음.
원문 문장을 길게 옮기지 않는다(요약만). 출처는 채널 이름만(링크 없음). 여러 채널이 같은 얘기를 한 주제를 위에.
키 값은 출력하지 않는다. 키 위치: 환경변수 ANTHROPIC_API_KEY → ~/.config/trendlab/keys.env.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "ai_digest.json"
NEWS = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json"
KEYS = Path(os.environ.get("TRL_KEYS_FILE", str(Path.home() / ".config/trendlab/keys.env")))
KST = ZoneInfo("Asia/Seoul")
KINDS = {"시황 분석", "증권사 시황", "텔레그램"}
MODEL = os.environ.get("AI_DIGEST_MODEL", "claude-haiku-5-5")
# 금지: 매수·매도 권유·목표가·수익 보장·외부 링크(AGENTS 2·7번)
BAN = re.compile(r"매수\s?(?:하세요|추천|권유|하라|해라|기회입니다)|매도\s?(?:하세요|추천|권유|하라|해라)|사세요|파세요|사라\b|팔아라|"
                 r"목표\s?(?:주)?가|타깃\s?가|수익\s?보장|무조건\s?(?:오른|상승)|https?://|t\.me/|www\.", re.I)
TOPICS = ["반도체", "AI·빅테크", "연준·금리", "중동·유가", "지수", "환율", "코인", "국내 수급", "기타"]

PROMPT = """너는 한국 투자 정보 사이트의 편집자다. 아래는 최근 {hours}시간 동안 텔레그램 시황 분석·증권사 전략 채널에 올라온 글(시각·채널·제목·본문 앞부분)이다.
주제별로 묶어 요약해라. 규칙:
- 시장에 영향이 큰 글(지수·수급·금리·유가·반도체·정책·이익 전망)만 고른다. 스포츠·연예·인사말·앱 알림·개인 실험담은 뺀다.
- 주제는 최대 5개. 여러 채널이 같은 얘기를 한 주제를 앞에. 주제 이름은 {topics} 중에서 고른다.
- 주제마다 bullets 2~3개, 각 70자 안팎의 한국어 한 문장. 원문 문장을 그대로 옮기지 말고 네 말로 요약.
- 수치·발언·일정 같은 사실은 그대로 쓴다. 채널의 해석·전망은 "○○(채널 이름)는 ~로 봄"처럼 출처를 붙인다.
- 매수·매도 권유, 목표가, 수익 보장, 종목 추천 표현은 절대 쓰지 않는다. 링크·URL 없음.
- 각 주제의 srcs 에는 그 요약에 쓴 채널 이름만(입력에 있는 이름 그대로).
- views: 채널·증권사가 시장 방향(지수·반도체 등 큰 흐름)에 대해 밝힌 시각을 채널별로 최대 6개. side 는 "상승"·"하락"·"중립" 중 하나,
  view 는 "~로 봄" 형태 60자 안팎(근거 한 가지 포함). 개별 종목 매수·매도 의견·목표가는 넣지 않는다.
  한쪽 시각만 고르지 말고 입력에 있는 상승·하락·중립 시각을 고르게 담는다. 방향을 밝힌 글이 없으면 빈 목록.
JSON 만 출력: {{"topics":[{{"name":"","bullets":[""],"srcs":[""]}}],"views":[{{"src":"","side":"","view":""}}]}}

입력:
{posts}"""


def news() -> dict:
    with urllib.request.urlopen(f"{NEWS}?t={int(time.time() // 60)}", timeout=20) as r:
        return json.load(r)


def collect(hours: float = 8.0, d: dict | None = None) -> list[dict]:
    d = d or news()
    cut = (d.get("updated") or time.time() * 1000) - hours * 3600e3
    seen, out = set(), []
    for it in sorted(d.get("items") or [], key=lambda x: x.get("ts", 0)):
        if it.get("kind") not in KINDS or it.get("ts", 0) < cut or (it.get("lv") == "하" and it.get("kind") == "텔레그램"):
            continue
        key = re.sub(r"\W", "", it.get("text", ""))[:40]
        if key in seen:
            continue
        seen.add(key)
        out.append({"t": datetime.fromtimestamp(it["ts"] / 1000, KST).strftime("%m/%d %H:%M"), "src": it.get("src", ""),
                    "kind": it.get("kind"), "text": it.get("text", "")[:160], "sub": (it.get("sub") or "")[:220]})
    return out[-120:]


def check(doc: dict, srcs_in: set[str] | None = None) -> list[str]:
    """문제 목록(비어 있으면 통과)."""
    errs = []
    tps = doc.get("topics")
    if not isinstance(tps, list) or not tps:
        return ["topics 없음"]
    if len(tps) > 6:
        errs.append("주제 6개 초과")
    for tp in tps:
        if not tp.get("name") or not isinstance(tp.get("bullets"), list) or not tp["bullets"]:
            errs.append(f"주제 형식 오류: {tp.get('name')}")
            continue
        for b in tp["bullets"]:
            if BAN.search(b):
                errs.append(f"금지 표현: {tp['name']} — {b[:40]}")
            if len(b) > 160:
                errs.append(f"문장 너무 김(원문 옮김 의심): {tp['name']}")
        if not tp.get("srcs"):
            errs.append(f"출처 없음: {tp['name']}")
        elif srcs_in is not None and not set(tp["srcs"]) <= srcs_in:
            errs.append(f"입력에 없는 출처: {tp['name']} — {set(tp['srcs']) - srcs_in}")
    for v in doc.get("views") or []:
        if v.get("side") not in ("상승", "하락", "중립") or not v.get("view") or not v.get("src"):
            errs.append(f"시각 형식 오류: {v}")
            continue
        if BAN.search(v["view"]):
            errs.append(f"금지 표현(시각): {v['src']} — {v['view'][:40]}")
        if len(v["view"]) > 120:
            errs.append(f"시각 문장 너무 김: {v['src']}")
        if srcs_in is not None and v["src"] not in srcs_in:
            errs.append(f"입력에 없는 출처(시각): {v['src']}")
    if len(doc.get("views") or []) > 8:
        errs.append("시각 8개 초과")
    return errs


def finalize(doc: dict, posts: list[dict], by: str, hours: float) -> dict:
    now = datetime.now(KST)
    for tp in doc["topics"]:
        tp["n"] = len(set(tp.get("srcs") or []))
    doc["topics"].sort(key=lambda tp: -tp["n"])
    return {"at": now.isoformat(timespec="minutes"), "by": by, "hours": hours, "n_posts": len(posts),
            "n_ch": len({p["src"] for p in posts}), "topics": doc["topics"],
            "views": sorted(doc.get("views") or [], key=lambda v: ("상승", "중립", "하락").index(v["side"]))}


def api_key() -> str:
    k = os.environ.get("ANTHROPIC_API_KEY", "")
    if not k and KEYS.exists():
        for line in KEYS.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                k = line.split("=", 1)[1].strip()
    return k


def ask(posts: list[dict], hours: float) -> dict:
    body = {"model": MODEL, "max_tokens": 1500, "messages": [{"role": "user", "content": PROMPT.format(
        hours=int(hours), topics=", ".join(TOPICS), posts=json.dumps(posts, ensure_ascii=False))}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": api_key(), "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        txt = "".join(c.get("text", "") for c in json.load(r).get("content", []))
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else {}


def push(msg: str) -> None:
    subprocess.run(["git", "-C", str(ROOT), "pull", "-q", "--rebase"], check=False)
    subprocess.run(["git", "-C", str(ROOT), "add", str(OUT)], check=True)
    if subprocess.run(["git", "-C", str(ROOT), "diff", "--cached", "--quiet"]).returncode:
        subprocess.run(["git", "-C", str(ROOT), "commit", "-q", "-m", msg], check=True)
        subprocess.run(["git", "-C", str(ROOT), "push", "-q"], check=True)


def slack(doc: dict) -> None:
    w = os.environ.get("SLACK_WEBHOOK_URL", "")
    if not w and KEYS.exists():
        for line in KEYS.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("SLACK_WEBHOOK_URL="):
                w = line.split("=", 1)[1].strip()
    if not w.startswith("https://hooks.slack.com/services/"):
        return
    lines = [f"🧠 *분석 채널 요약* · {doc['at'][5:16].replace('T', ' ')} KST · 최근 {int(doc['hours'])}시간 · 채널 {doc['n_ch']}곳 · AI 요약"]
    if doc.get("views"):
        lines += ["", "*🧭 채널별 시장 시각*"] + [f"• [{v['side']}] {v['src']}: {v['view']}" for v in doc["views"]]
    for tp in doc["topics"]:
        lines += ["", f"*{tp['name']}* ({', '.join(tp['srcs'])})"] + [f"• {b}" for b in tp["bullets"]]
    req = urllib.request.Request(w, data=json.dumps({"text": "\n".join(lines)}).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=15).read()


def main() -> None:
    a = sys.argv[1:] or ["collect"]
    hours = float(a[a.index("--hours") + 1]) if "--hours" in a else 8.0
    if a[0] == "collect":
        print(json.dumps(collect(hours), ensure_ascii=False, indent=1))
    elif a[0] == "check":
        doc = json.loads(Path(a[1]).read_text(encoding="utf-8"))
        errs = check(doc)
        print("통과" if not errs else "\n".join("❌ " + e for e in errs))
        sys.exit(1 if errs else 0)
    elif a[0] == "api":
        if not api_key():
            sys.exit("ANTHROPIC_API_KEY 없음 — 요약 안 함")
        posts = collect(hours)
        if len(posts) < 5:
            sys.exit(f"재료 {len(posts)}건 — 요약 안 함")
        doc = ask(posts, hours)
        errs = check(doc, {p["src"] for p in posts})
        if errs:
            sys.exit("검사 실패 — 올리지 않음:\n" + "\n".join(errs))
        out = finalize(doc, posts, "AI 자동 요약", hours)
        OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"저장: 주제 {len(out['topics'])}개 · 글 {out['n_posts']}건 · 채널 {out['n_ch']}곳")
        if "--push" in a:
            push(f"분석 채널 요약(AI) {out['at'][5:16]}")
        if "--slack" in a:
            slack(out)


if __name__ == "__main__":
    main()
