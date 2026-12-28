"""TRL CMO 보드 — 오라클에서 10분마다 만들어 비공개 market-site 저장소 ops-stats/cmo-board.html 에 올린다 (12/14 운영자).

PC(LG·삼성)가 꺼져 있어도 오라클이 계속 만들고, PC를 켜면 최신본을 받아 연다.
담는 것: 공개 news.json 시황(자동 이슈·24시간 선물·국가별 지수·금리·레버리지/인버스·섹터·속보) + 방문 집계 숫자 + 다음 스터디.
IP·브라우저 번호·검색어 원문·참가자 이름은 넣지 않는다. 공개 trend-lab 저장소에는 올리지 않는다.

  python3 tools/cmo_board.py                 # ~/.local/state/trendlab/cmo-board.html 만 만든다
  python3 tools/cmo_board.py --push          # 만들고 market-site ops-stats/cmo-board.html 갱신
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import keystore  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NEWS_URL = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json"
REPO, BRANCH, FILE = "ingforme82-commits/market-site", "ops-stats", "cmo-board.html"
TPL = ROOT / "tools" / "cmo_board_tpl.html"


def load_news() -> dict:
    try:
        req = urllib.request.Request(NEWS_URL, headers={"User-Agent": "trl-cmo", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001  live 를 못 읽으면 서버의 마지막 사본
        return json.loads((ROOT / "news.json").read_text(encoding="utf-8"))


def visits() -> dict:
    try:
        import ops_snapshot
        return ops_snapshot.snapshot()
    except Exception as e:  # noqa: BLE001
        return {"error": type(e).__name__}


def studies(now: dt.datetime) -> list[dict]:
    try:
        rows = json.loads((ROOT / "data" / "studies.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    # Same eligibility and expiry rules as the public site and CMO CTA.
    import study_cta
    now = now.astimezone(KST)
    return study_cta.upcoming(rows, now.date().isoformat(), now.strftime("%H:%M"))


def study_rows(st: list[dict], now: dt.datetime) -> str:
    """Render only upcoming sessions; preserve tentative dates and time notes."""
    now = now.astimezone(KST)
    out = []
    for s in st:
        d = dt.date.fromisoformat(s["date"])
        kind = "독서 토론" if s.get("series") == "book" else "정기 스터디"
        no = f" {s['no']}회" if s.get("no") else ""
        note = s.get("date_note") or ""
        time = s.get("time") or s.get("time_note") or ""
        title = s.get("title", "")
        if note and not s.get("time"):
            when = "날짜 확정 전"
        else:
            dd = (d - now.date()).days
            when = f"D-{dd} · {d.month}/{d.day}" + (f" {time}" if time else "")
        line = f"{kind}{no} · {when} — {title}"
        if note:
            line += f" · {note}"
        out.append(f"<li>{html.escape(line)}</li>")
    return "".join(out) or "<li>다음 일정은 TRL 사이트에서 확인</li>"


def render(d: dict, vis: dict, st: list[dict], now: dt.datetime) -> str:
    T=lambda ms: dt.datetime.fromtimestamp(ms/1000,KST).strftime('%m/%d %H:%M') if ms else ''
    E=lambda s: html.escape(str(s))
    def c(v):
        if v is None: return ''
        return 'up' if v>0 else ('dn' if v<0 else '')
    def pct(v,dig=2):
        if v is None: return '—'
        return f'{"+" if v>0 else ""}{v:.{dig}f}%'
    def num(v,dig=2):
        if v is None: return '—'
        return f'{v:,.{dig}f}'
    b=d['brief']; upd=T(d['updated'])
    class _F(dict):
        def __missing__(self,k): return {'name':k,'px':None,'chg':None,'src':'—','u':'','base':'없음'}
    fut=_F({f['name']:f for f in b.get('futures',[])})
    kr=d['kr']
    # --- header figures
    hero=[('코스피 (12/11 마감)',kr['KOSPI']['px'],kr['KOSPI']['chg'],0),
          ('코스피200 야간선물',fut['코스피200 야간선물']['px'],fut['코스피200 야간선물']['chg'],2),
          ('나스닥100 선물',fut['나스닥100 선물(CME)']['px'],fut['나스닥100 선물(CME)']['chg'],0),
          ('미 10년물',d['ust']['10Y']['px'],None,3)]
    def card(lbl,v,ch,dig,extra=''):
        s=f'<div class="k"><span>{E(lbl)}</span><b>{num(v,dig)}{extra}</b>'
        s+= f'<i class="{c(ch)}">{pct(ch)}</i>' if ch is not None else ''
        return s+'</div>'
    heroh=''.join(card(*h) for h in hero[:3])+f'<div class="k"><span>미 10년물</span><b>{d["ust"]["10Y"]["px"]:.3f}%</b><i class="{c(d["ust"]["10Y"]["bp"])}">{d["ust"]["10Y"]["bp"]:+.1f}bp</i></div>'
    # --- auto issues
    ai=''.join(f'<article class="iss"><h3>{E(x["tag"])}</h3><p class="t">{E(x["title"])}</p><ul>'+''.join(f'<li>{E(p)}</li>' for p in x['points'])+f'</ul><p class="src">{E(x["when"])} · {E(x.get("source",""))}</p></article>' for x in d['auto_issues'])
    # --- 24h futures table
    def row(cells): return '<tr>'+''.join(f'<td class="{cl}">{v}</td>' for v,cl in cells)+'</tr>'
    fr=''.join(row([(E(f['name']),''),(num(f['px'],2)+(' '+E(f['u']) if f.get('u') else ''),'n'),(pct(f['chg']),'n '+c(f['chg'])),(E(f.get('base','')),''),(E(f.get('src','')),'s')]) for f in b['futures'])
    # --- country indices
    reg=d['reg']; dow=d['dow']
    crow=[('한국','코스피',kr['KOSPI']['px'],kr['KOSPI']['chg']),('한국','코스닥',kr['KOSDAQ']['px'],kr['KOSDAQ']['chg']),('한국','코스피200',kr['KR200']['px'],kr['KR200']['chg']),
          ('미국','S&P500',reg['SP500']['px'],reg['SP500']['chg']),('미국','나스닥100',reg['XYZ100']['px'],reg['XYZ100']['chg']),('미국','다우',dow['idx']['px'],dow['idx']['chg'])]
    crow+=[(w['region'],w['name'],w['px'],w['chg']) for w in d['world']]
    order=['한국','미국','일본','대만','중국','홍콩','독일','프랑스','유럽','원자재']
    crow.sort(key=lambda r:order.index(r[0]) if r[0] in order else 99)
    cr=''.join(row([(E(r[0]),'s'),(E(r[1]),''),(num(r[2],2),'n'),(pct(r[3]),'n '+c(r[3]))]) for r in crow)
    # bars
    mx=max(abs(r[3]) for r in crow)
    bars=''.join(f'<div class="br"><span>{E(r[1])}</span><div class="bt"><i class="{c(r[3])}" style="width:{abs(r[3])/mx*100:.0f}%"></i></div><em class="{c(r[3])}">{pct(r[3])}</em></div>' for r in sorted(crow,key=lambda r:r[3]))
    # --- rates & policy
    o=d['official']; u=d['ust']
    rt=[('미 2년물 (CNBC)',f"{u['2Y']['px']:.3f}%",f"{u['2Y']['bp']:+.1f}bp",u['2Y']['bp']),
        ('미 10년물 (CNBC)',f"{u['10Y']['px']:.3f}%",f"{u['10Y']['bp']:+.1f}bp",u['10Y']['bp']),
        ('미 30년물 (CNBC)',f"{u['30Y']['px']:.3f}%",f"{u['30Y']['bp']:+.1f}bp",u['30Y']['bp']),
        ('미 재무부 10-2년 차',f"{o['ust']['s10_2']}bp",'12/11',None),
        ('미 재무부 10년-3개월 차',f"{o['ust']['s10_3m']}bp",'12/11',None),
        ('TIPS 10년 실질금리',f"{o['real']['r10']}%",f"{o['real']['bp']:+}bp",o['real']['bp']),
        ('연준 기준금리',f"{o['fed']['lo']:.2f}~{o['fed']['hi']:.2f}%",f"+{o['fed']['bp']}bp 인상 ({o['fed']['changed'][5:].replace('-','/')})",1),
        ('다음 FOMC (KST)',E(o['fed']['next_fomc']),'',None),
        ('한국 기준금리',f"{o['bok']['base']['v']:.2f}%",f"+{o['bok']['base']['chg']:.2f}%p (11월)",1),
        ('국고채 3년 (한은)',f"{o['bok']['ktb3y']['v']:.3f}%",f"{o['bok']['ktb3y']['chg']*100:+.1f}bp",o['bok']['ktb3y']['chg']),
        ('원/달러 (한은 12/11)',f"{o['bok']['usdkrw']['v']:,.1f}원",f"{o['bok']['usdkrw']['chg']:+.1f}원",o['bok']['usdkrw']['chg'])]
    for n in ['원/달러','엔/달러','달러인덱스','WTI','브렌트','금']:
        f=fut[n]; rt.append((n+' ('+f['src']+')',num(f['px'],2)+(' '+f['u'] if f.get('u') else ''),pct(f['chg']),f['chg']))
    rr=''.join(row([(E(a),''),(E(v),'n'),(E(ch),'n '+c(cv))]) for a,v,ch,cv in rt)
    # --- leverage / inverse
    lv=''
    for x in d['lev']['items']:
        ext=(x.get('ext') or {}).get('px')
        tag='인버스' if '인버스' in x['name'] else ('3배' if '3배' in x['name'] else '추적')
        lv+=row([(f"<b>{E(x['sym'])}</b> <small>{E(x['name'])}</small>",''),(E(tag),'s'),(num(x['px'],2),'n'),(pct(x['chg']),'n '+c(x['chg'])),
                 ('위' if x['over_ma5'] else '아래','n '+('up' if x['over_ma5'] else 'dn')),(pct(x['vs_ma20'],1),'n '+c(x['vs_ma20'])),(pct(x['from_hi20'],1),'n dn'),(num(ext,2) if ext else '—','n')])
    # --- overnight
    ex=''.join(row([(f"<b>{E(r['sym'])}</b> <small>{E(r['name'])}</small>",''),(num(r['px'],2),'n'),(pct(r['chg']),'n '+c(r['chg'])),(num(r['regular_close'],2),'n s')]) for r in d['ext']['rows'])
    # --- sectors
    mom={m['name']:m for m in d['momentum']['sectors']}
    sec=''
    for s in b['sectors']:
        m=mom.get(s['name'])
        sec+=row([(E(s['name']),''),(pct(s['avg']),'n '+c(s['avg'])),(f"{E(s['best']['name'])} <span class='{c(s['best']['chg'])}'>{pct(s['best']['chg'])}</span>",''),(f"{E(s['worst']['name'])} <span class='{c(s['worst']['chg'])}'>{pct(s['worst']['chg'])}</span>",''),(f"{m['rank']}위 · {m['momentum']}" if m else '—','n')])
    fl=''
    for g in d['flows']['groups']:
        fr_=sum((r.get('inv') or {}).get('frgn',0) or 0 for r in g['rows'])/1e8; og=sum((r.get('inv') or {}).get('org',0) or 0 for r in g['rows'])/1e8
        fl+=row([(E(g['name']),''),(f"{g['up']}/{g['n']}",'n'),(f"{g['val']/1e8:,.0f}억",'n'),(f"{fr_:+,.0f}억",'n '+c(fr_)),(f"{og:+,.0f}억",'n '+c(og))])
    s7=d['s7']; k=s7['kospi']
    s7r=''.join(row([(E(r['name']),''),(num(r['px'],0),'n'),(pct(r['chg']),'n '+c(r['chg'])),(f"{r.get('val',0)/1e8:,.0f}억",'n'),(f"{r.get('pts',0):+.1f}p" if r.get('pts') else '—','n '+c(r.get('pts')))]) for r in s7['rows'])
    sp=''.join(f"<div class='spot'><h4>{E(s['name'])} <small>{E(s['market'])}</small></h4><p>"+' · '.join(f"{E(m['name'])} <span class='{c(m['chg'])}'>{pct(m['chg'])}</span>" for m in s['members'])+f"</p><p class='src'>{E(s['reason'][:120])}</p></div>" for s in d['spot'])
    # --- news
    it=sorted([x for x in d['items'] if x.get('imp',0)>=55],key=lambda x:-x['ts'])[:16]
    nw=''.join(f"<li><time>{T(x['ts'])}</time><b class='lv{E(x.get('lv',''))}'>{E(x.get('lv',''))}</b><span>{E(x['text'])}</span><small>{E(x['src'])} · {E(', '.join(x['tags']))}</small></li>" for x in it)
    tr=' · '.join(f"{E(t['name'])} {t['n']}" for t in d['trending'])
    tg=''.join(f"<li><b>{E(t['name'])}</b> {t['n']}건/{t['ch']}채널 — {E(t['lines'][0]['text'][:80])}</li>" for t in d['tgsum']['topics'][:7])
    mv=''.join(f"<li><b>{E(m['name'])}</b> <span class='{c(m['move'])}'>{pct(m['move'])}</span> {T(m['start'])}~{T(m['end'])[6:]} {('— '+E(m['news'][0][:70])) if m['news'] else ''}</li>" for m in b['moves'])
    # --- CMO
    sti=study_rows(st, now)
    vi='';srcs={}
    days=(vis.get('channels') or {}).get('days') or [] if isinstance(vis.get('channels'),dict) else []
    for x in days[-7:]:
        vi+=f"<li>{E(x['day'][5:])} 사람 창 {x.get('human_windows',0)} · 새 {x.get('new',0)} · 재방문 {x.get('returning',0)}</li>"
        for sk,sv in (x.get('sources') or {}).items(): srcs[sk]=srcs.get(sk,0)+(sv or 0)
    cnt=(vis.get('counter') or {}).get('days') or [] if isinstance(vis.get('counter'),dict) else []
    kakao=sum((x.get('kakao') or 0) for x in cnt[-7:]) if cnt else None
    if kakao is not None: vi+=f"<li>오픈채팅 클릭 7일 합계 <b>{kakao}</b></li>"
    vi=vi or f"<li>방문 집계를 읽지 못함 ({E(vis.get('error','기록 없음'))})</li>"
    sr=''.join(f"<li>{E(sk)} {sv}</li>" for sk,sv in sorted(srcs.items(),key=lambda kv:-kv[1])[:8]) or '<li>기록 없음</li>'
    tp=''.join(f"<li>{E(x['title'])}</li>" for x in d.get('auto_issues',[])) or '<li>자동 이슈 없음</li>'
    k0=kr['KOSPI']; n2=fut.get('코스피200 야간선물',{})
    head=f"코스피 {num(k0['px'],2)}({pct(k0['chg'])}) · 코스피200 야간선물 {pct(n2.get('chg'))}"
    tpl=TPL.read_text(encoding='utf-8')
    rep=dict(UPD=upd,VAT=E(vis.get('at','—')),SESSION=E(b.get('session','')),HEADLINE=E(head),HERO=heroh,AI=ai,FUT=fr,CR=cr,BARS=bars,RT=rr,LV=lv,EX=ex,SEC=sec,FL=fl,S7=s7r,SP=sp,NW=nw,TR=tr,TG=tg,MV=mv,
      S7SUM=f"S7 지수 기여 {s7['s7']['pts']:+.1f}p · S7 제외 코스피 {pct(s7['s7']['ex_chg'])} · 외국인 {k['frgn']:+,.0f}억 · 기관 {k['org']:+,.0f}억 · 개인 {k['ind']:+,.0f}억 · 프로그램 {k['prog']:+,.0f}억 · 상승 {k['up']:.0f} / 하락 {k['dn']:.0f}",
      KOSPI=num(kr['KOSPI']['px'],2),N200=num(n2.get('px'),2),N200C=pct(n2.get('chg')),STUDY=sti,VISIT=vi,SRC=sr,TOPIC=tp)
    for key,val in rep.items(): tpl=tpl.replace('{{'+key+'}}',val)
    return tpl


def _api(method: str, url: str, token: str, body: dict | None = None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "trl-cmo"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def push(page: str, at: str, name: str | None = None) -> str:
    name = name or FILE
    token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20).stdout.strip()
    if not token:
        return "gh 로그인 토큰 없음"
    base = f"https://api.github.com/repos/{REPO}"
    try:
        _api("GET", f"{base}/git/ref/heads/{BRANCH}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        head = _api("GET", base, token)["default_branch"]
        sha = _api("GET", f"{base}/git/ref/heads/{head}", token)["object"]["sha"]
        _api("POST", f"{base}/git/refs", token, {"ref": f"refs/heads/{BRANCH}", "sha": sha})
    sha = None
    try:
        sha = _api("GET", f"{base}/contents/{name}?ref={BRANCH}", token)["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    body = {"message": f"{name} {at}", "branch": BRANCH, "content": base64.b64encode(page.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    _api("PUT", f"{base}/contents/{name}", token, body)
    return "올림"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    now = dt.datetime.now(KST)
    page = render(load_news(), visits(), studies(now), now)
    out = keystore.state_dir() / "cmo-board.html"
    out.write_text(page, encoding="utf-8")
    at = now.strftime("%Y-%m-%d %H:%M")
    msg = push(page, at) if "--push" in sys.argv else "로컬만"
    print(f"{at} cmo-board: {out} · {msg}")
    # 블로그 복붙용 시황 글(12/14 운영자 "블로그에 복붙할 수 있는 시황 분석 글, CTA 포함")
    try:
        import cmo_post
        news = load_news()
        t, b, tags = cmo_post.render(news, now)
        post = cmo_post.page(t, b, tags)
        pout = keystore.state_dir() / "cmo-post.html"
        pout.write_text(post, encoding="utf-8")
        pm = push(post, at, "cmo-post.html") if "--push" in sys.argv else "로컬만"
        print(f"{at} cmo-post: {pout} · {pm}")
        if "--push" in sys.argv:
            slot_posts(news, now, at)
    except Exception as e:  # noqa: BLE001  글이 실패해도 보드는 남긴다
        print(f"{at} cmo-post 실패: {type(e).__name__}: {e}")
    # 운영 cron은 cmo_board.py를 직접 호출하므로 짧은 CTA도 여기서 독립 갱신.
    try:
        import study_cta
        print(f"{at} study-cta: {study_cta.save_push(study_cta.build(), '--push' in sys.argv)}")
    except Exception as e:  # noqa: BLE001
        print(f"{at} study-cta 실패: {type(e).__name__}: {e}")


# 정해진 시각 원고 보관(12/14 운영자 "12시쯤 오전장 시황부터 — 늦게 열어도 그때 만든 걸 볼 수 있게").
# 국내장이 열린 날, 시각을 지난 첫 실행에서 한 번만 만들어 cmo-posts/YYYYMMDD-HHMM.html 로 남긴다.
# 오라클이 그 시각에 멈춰 있었으면 창(끝 시각) 안에서 다시 돌 때 만들고, 창이 지나면 만들지 않는다(마감 수치를 오전장으로 붙이지 않게).
# 1540 마감 원고는 12/28 운영자 지시로 없앴다(숫자를 늘어놓는 마감 시황 금지).
SLOTS = (("1200", "오전장", dt.time(12, 0), dt.time(15, 20)),)


def slot_posts(news: dict, now: dt.datetime, at: str) -> None:
    import cmo_post
    ko = (news.get("kr") or {}).get("KOSPI") or {}
    if cmo_post.kospi_trade_date(news) != now.date():
        return  # 오늘 국내장 데이터가 아니면(주말·휴장) 만들지 않음
    mark = keystore.state_dir() / "cmo-slots"
    mark.mkdir(exist_ok=True)
    for hhmm, phase, start, end in SLOTS:
        key = f"{now:%Y%m%d}-{hhmm}"
        if not (start <= now.time() <= end) or (mark / key).exists():
            continue
        if (phase == "오전장" and ko.get("open") is False) or (phase == "마감" and ko.get("open") is True):
            continue  # 장중/마감 데이터가 슬롯과 일치할 때만 보관
        t, b, tags = cmo_post.render(news, now, phase)
        r = push(cmo_post.page(t, b, tags), at, f"cmo-posts/{key}.html")
        (mark / key).write_text(at, encoding="utf-8")
        print(f"{at} cmo-posts/{key}.html ({phase}) · {r}")


if __name__ == "__main__":
    main()
