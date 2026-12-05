"""화면에 남는 한국어 찾기 — 고정 번역표(i18n-ui.js)에 없는 문구를 실제 화면에서 모은다 (12/5 운영자 "한글 남은 부분 다 찾아서").

  python tools/i18n/scan_missing.py                       # live 브랜치 news.json 으로 (PC: 인터넷 필요)
  python tools/i18n/scan_missing.py --news news.json      # 받아 둔 news.json 으로
  python tools/i18n/scan_missing.py --out missing.tsv     # 번역 채울 표(한국어 키 · 나온 곳 · 예시)

하는 일: 사이트를 로컬에서 띄워 영어 화면으로 열고(구글 자동번역은 막는다), 접힌 칸을 펼친 뒤
보이는 글·placeholder·aria-label·title 중 한글이 남은 것을 localize.js 와 같은 규칙({0}·{w})으로 키를 만들어
번역표에 없는 것만 출력한다. 속보·텔레그램·운영자 이슈 본문은 '기사'라 자동번역 대상으로 따로 센다.
필요: pip install playwright && playwright install chromium (또는 크롬 경로 CHROME=...).
"""

from __future__ import annotations

import asyncio
import functools
import http.server
import json
import os
import re
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
HANGUL = re.compile(r"[가-힣]")
# 기사·외부 글(매번 바뀜) — 고정 번역 대상이 아니라 구글 자동번역 대상
ARTICLE = "#newsList, #ticker, .ticker, #hlList, #tgSum, #moveList, #moveReact, #newsCharts, #trendBox, .brief-news, [data-article]"
PAGES = ["index.html", "study.html?id=growth"]


def keys_for(text: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    n = iter(range(99))
    tpl = NUMBER.sub(lambda m: "{%d}" % next(n), t)
    return re.sub(r"\((월|화|수|목|금|토|일)\)", "({w})", tpl)


def load_ui() -> dict:
    src = (ROOT / "i18n-ui.js").read_text(encoding="utf-8")
    return json.loads(src.split("window.TRL_UI = ", 1)[1].split(";\nwindow.TRL_WEEK", 1)[0])


def study_pages() -> list[str]:
    try:
        rows = json.loads((ROOT / "data" / "studies.json").read_text(encoding="utf-8"))
        rows = rows if isinstance(rows, list) else rows.get("studies", [])
        done = [r for r in rows if r.get("photos") or r.get("notes")]
        pick = {r.get("series"): r for r in done}
        return [f"study.html?id={r['id']}" for r in pick.values() if r.get("id")]
    except Exception:  # noqa: BLE001
        return []


JS = """(article) => { const out = []; const seen = new Set();
  const push = (t, el, kind) => { t = (t || '').replace(/\\s+/g, ' ').trim(); if (!t || !/[가-힣]/.test(t)) return;
    const sec = el.closest('section[id], [id]'); const where = sec ? '#' + sec.id : 'body';
    const k = kind + '|' + t; if (seen.has(k)) return; seen.add(k);
    out.push({t, where, art: !!el.closest(article), kind}); };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const el = n.parentElement; if (!el || el.closest('script,style,noscript,[translate=no],.notranslate,#trlLanguage')) continue; push(n.data, el, 'text'); }
  for (const el of document.querySelectorAll('[placeholder],[aria-label],[title],[alt]')) {
    if (el.closest('[translate=no],.notranslate,#trlLanguage')) continue;
    for (const a of ['placeholder','aria-label','title','alt']) push(el.getAttribute(a), el, a); }
  return out; }"""


async def scan(news: bytes, port: int) -> list[dict]:
    from playwright.async_api import async_playwright
    exe = os.environ.get("CHROME") or next((p for p in ("/usr/bin/google-chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe") if Path(p).exists()), None)
    found: list[dict] = []
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": exe} if exe else {}), args=["--no-sandbox"])
        for page in PAGES + study_pages():
            for vw in (390, 1280):
                pg = await b.new_page(viewport={"width": vw, "height": 1000})

                async def route(r):
                    u = r.request.url
                    if "news.json" in u:
                        await r.fulfill(body=news, content_type="application/json")
                    elif "localhost" in u or "127.0.0.1" in u:
                        await r.continue_()
                    else:
                        await r.abort()                                  # 구글 번역 등 외부는 막고 고정 번역만 본다
                await pg.route("**/*", route)
                sep = "&" if "?" in page else "?"
                await pg.goto(f"http://127.0.0.1:{port}/{page}{sep}lang=en&me=1", wait_until="domcontentloaded")
                await pg.wait_for_timeout(5000)
                await pg.evaluate("""() => { for (const b of document.querySelectorAll('button, summary')) {
                    const t = b.textContent || ''; if (/더 보기|펼쳐|Show more|More|Expand/.test(t)) try { b.click(); } catch (e) {} }
                    for (const d of document.querySelectorAll('details')) d.open = true; }""")
                await pg.wait_for_timeout(1500)
                for r in await pg.evaluate(JS, ARTICLE):
                    r["page"] = page
                    found.append(r)
                await pg.close()
        await b.close()
    return found


def main() -> None:
    args = sys.argv[1:]
    news_path = args[args.index("--news") + 1] if "--news" in args else None
    out = args[args.index("--out") + 1] if "--out" in args else None
    news = Path(news_path).read_bytes() if news_path else urllib.request.urlopen(
        "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json", timeout=30).read()
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):  # noqa: D401 — 접속 로그는 숨긴다
            pass
    handler = functools.partial(Quiet, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        rows = asyncio.run(scan(news, srv.server_address[1]))
    finally:
        srv.shutdown()
    ui = load_ui()
    # 속보·텔레그램·브리핑의 기사 문장은 매분 바뀌므로 고정 번역표에 넣지 않는다(화면 자동번역 몫)
    texts: list[str] = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("text", "title", "t", "head", "gist") and isinstance(v, str):
                    texts.append(re.sub(r"\s+", " ", v).strip())
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    try:
        walk(json.loads(news))
    except ValueError:
        pass
    blob = "\n".join(texts)
    for r in rows:
        t = re.sub(r"\s+", " ", r["t"]).strip()
        core = t.strip("…. ").split(" · ")[0]           # 화면에서 줄인 제목(…)·'제목 · 출처' 형태도 기사로 본다
        if not r["art"] and len(core) >= 12 and core in blob:
            r["art"] = True
    miss: dict[str, dict] = {}
    article = 0
    for r in rows:
        if r["art"]:
            article += 1
            continue
        k = keys_for(r["t"])
        if r["t"].strip() in ui or k in ui:
            continue
        m = miss.setdefault(k, {"key": k, "where": set(), "sample": re.sub(r"\s+", " ", r["t"]).strip()[:120]})
        m["where"].add(f"{r['page'].split('?')[0]}{r['where']}")
    rows_out = sorted(miss.values(), key=lambda m: (sorted(m["where"])[0], m["key"]))
    print(f"번역표에 없는 한국어 {len(rows_out)}개 (기사·속보 본문 {article}개는 자동번역 대상이라 제외)")
    for m in rows_out:
        print(f"- {m['key'][:100]}   ← {', '.join(sorted(m['where']))[:60]}")
    if out:
        Path(out).write_text("\n".join(f"{m['key']}\t{', '.join(sorted(m['where']))}\t{m['sample']}" for m in rows_out) + "\n", encoding="utf-8")
    sys.exit(1 if rows_out else 0)


if __name__ == "__main__":
    main()
