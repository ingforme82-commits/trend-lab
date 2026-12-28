"""CMO 블로그 시황 글 자동 원고 — 네이버 블로그에 그대로 복사·붙여넣기 하는 HTML (12/14 운영자).

오라클이 cmo_board.py 와 함께 10분마다 만들어 비공개 market-site 저장소 ops-stats/cmo-post.html 에 올린다.
PC를 켜면 scripts/cmo_board_open.ps1 이 받아서 브라우저로 연다 → 전체 선택·복사 → 네이버 글쓰기에 붙여넣기.

네이버 붙여넣기 규칙: 바탕색·font-size 지정 없음, 크기는 h2/h3 로만, 본문 검정, 상승 빨강·하락 파랑, 줄간격 210%.
내용 규칙: 사실·수치·기준 시각만. 매수·매도 권유·목표가·'저는' 없음. 판단이 필요한 말은 맨 끝 「메모」(게시 전 삭제)로.
CTA 는 tools/study_cta.py로 매번 생성한다. 원고는 공개 사이트에 올리지 않는다.

  python3 tools/cmo_post.py                # ~/.local/state/trendlab/cmo-post.html
  python3 tools/cmo_post.py --push         # + market-site ops-stats/cmo-post.html
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

KST = dt.timezone(dt.timedelta(hours=9))
REPO, BRANCH = "ingforme82-commits/market-site", "ops-stats"
RED, BLUE, NAVY, AMBER = "#D11A2A", "#1559C0", "#0B162C", "#B7791F"
P = '<p style="color:#000000; line-height:210%;">'
SP = P + '&nbsp;</p>'
TH = '<th style="border:1px solid #999999; padding:6px; color:#000000;">'
H2 = f'<h2 style="color:{NAVY};">'
H3 = f'<h3 style="color:{NAVY};">'
E = lambda s: html.escape(str(s))
WD = "월화수목금토일"


def col(v):
    return RED if (v or 0) > 0 else (BLUE if (v or 0) < 0 else "#000000")


def pct(v, d=2):
    return "—" if v is None else f"{'+' if v > 0 else ''}{v:.{d}f}%"


def num(v, d=2):
    return "—" if v is None else f"{v:,.{d}f}"


def cpct(v, d=2):
    return f'<b style="color:{col(v)};">{pct(v, d)}</b>'


def td(x, c=None):
    return f'<td style="border:1px solid #999999; padding:6px;{" color:" + c + ";" if c else ""}">{x}</td>'


def table(head, rows):
    h = "<tr>" + "".join(f"{TH}{E(x)}</th>" for x in head) + "</tr>"
    return '<table style="border-collapse:collapse; width:100%; border:1px solid #999999;">' + h + "".join(rows) + "</table>" + SP


def ts(ms):
    t = dt.datetime.fromtimestamp(ms / 1000, KST)
    return f"{t.month}/{t.day}({WD[t.weekday()]}) {t:%H:%M}"


def gh(path: str) -> str | None:
    try:
        r = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{path}?ref={BRANCH}", "--jq", ".content"],
                           capture_output=True, text=True, timeout=30)
        return base64.b64decode(r.stdout.replace("\n", "")).decode("utf-8") if r.returncode == 0 and r.stdout.strip() else None
    except Exception:  # noqa: BLE001
        return None


def cta(today: str | None = None) -> str:
    """매 원고마다 공통 일정 원본을 읽는다. 이전 cta.html은 재사용하지 않는다."""
    import study_cta

    intro = (f'<div style="border-top:2px solid {NAVY}; border-bottom:2px solid {NAVY}; '
             'padding:24px 8px; text-align:center; line-height:210%; color:#000000;">'
             f'{H2}조영근 추세추종 리서치 랩 | Trend Research Lab</h2>'
             f'{H3}시황 분석 · 시장 대응 스터디 멤버 모집</h3>'
             f'{P}시장은 예측하는 곳이 아니라 대응하는 곳입니다. '
             'When·What보다 How, 하락장 리스크 관리와 상승장 추세추종을 공부합니다.</p>'
             f'{P}온라인 선물·금리·유가·환율·해외 프록시 시황 분석, '
             '월 1회 정기 스터디와 성장주 발굴 독서 토론을 함께합니다.</p>')
    try:
        lines = study_cta.build(today).splitlines()[1:]  # 제목은 이미 출력
        if study_cta.stale_dates("\n".join(lines), today):
            raise ValueError("지난 스터디 일정")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"⚠ CMO CTA 최신 일정 확인 실패: {exc}", file=sys.stderr)
        lines = ["📅 다가오는 그룹 스터디",
                 "다음 일정은 TRL 사이트와 카카오톡 단톡방에서 확인해 주세요.",
                 "https://invite.kakao.com/tc/p7OX5rMjd0",
                 "🌐 TRL 사이트: https://trlab.net/?from=blog"]
    out = [intro]
    for line in lines:
        if line.startswith("https://"):
            out.append(f'{P}<a href="{E(line)}" style="color:{NAVY};">{E(line)}</a></p>')
        elif line.startswith("🌐 TRL 사이트: https://"):
            url = line.split(": ", 1)[1]
            out.append(f'{P}🌐 TRL 사이트: <a href="{E(url)}" style="color:{NAVY};">{E(url)}</a></p>')
        elif line == "📅 다가오는 그룹 스터디":
            out.append(f"{H3}{E(line)}</h3>")
        else:
            out.append(f"{P}{E(line)}</p>")
    out.append(f"{P}본 스터디는 교육 목적이며, 특정 종목을 추천하지 않고 수익을 보장하지 않습니다.</p></div>")
    return "".join(out)


def kospi_trade_date(d: dict) -> dt.date | None:
    """코스피 원천 시각이 없으면 동일 지수값의 S7 거래일로만 확인한다."""
    ko = (d.get("kr") or {}).get("KOSPI") or {}
    at = ko.get("at")
    if isinstance(at, (int, float)) and at > 0:
        return dt.datetime.fromtimestamp(at / 1000, KST).date()
    s7 = d.get("s7") or {}
    sk = s7.get("kospi") or {}
    px, sp = ko.get("px"), sk.get("px")
    if not (isinstance(px, (int, float)) and isinstance(sp, (int, float))
            and px > 0 and abs(px - sp) < 0.011):
        return None
    try:
        return dt.date.fromisoformat(s7.get("day") or "")
    except (ValueError, TypeError):
        return None


def no_closing(now: dt.datetime) -> tuple[str, str, str]:
    """12/28 운영자: 지수·수급 숫자를 늘어놓는 마감 시황은 쓰지 않는다(직접 보며 확인). 마감 뒤에는 원고 대신 최신 CTA 만 둔다."""
    body = (f'<div style="line-height:210%; color:#000000;">{P}마감 시황 자동 원고는 만들지 않습니다(2026-12-28 운영자 지시). '
            f"아래는 다른 글에 붙일 수 있는 최신 스터디 안내입니다.</p>{SP}{cta(now.date().isoformat())}</div>")
    return "마감 시황 원고 없음 — 스터디 안내만", body, ""


def render(d: dict, now: dt.datetime, phase: str | None = None) -> tuple[str, str, str]:
    b = d.get("brief", {})
    kr, reg, s7 = d.get("kr", {}), d.get("reg", {}), d.get("s7", {})
    fut = {f["name"]: f for f in b.get("futures", [])}
    ko, kq, k2 = kr.get("KOSPI", {}), kr.get("KOSDAQ", {}), kr.get("KR200", {})
    kday = kospi_trade_date(d)
    if kday is None or kday > now.date():
        raise ValueError("코스피 거래일 미확인: 시황 원고 생성 보류")
    kd = f"{kday.month}/{kday.day}({WD[kday.weekday()]})"
    nf = fut.get("코스피200 야간선물", {})
    sx = next((x for x in d.get("lev", {}).get("items", []) if x["sym"] == "SOXL"), {})
    us_sem = next((s for s in b.get("sectors", []) if s["name"] == "미국 반도체"), None)
    kr_sem = next((s for s in b.get("sectors", []) if s["name"] == "한국 반도체"), None)
    upd = ts(d.get("updated", 0))
    k = s7.get("kospi", {})
    # 국면: 오늘 국내장이 열렸고 15:30 전이면 장중(12:30 전은 오전장), 15:30 뒤면 마감, 아니면 장전
    today = kday == now.date()
    if phase is None:
        if today and now.time() < dt.time(15, 30):
            phase = "오전장" if now.time() < dt.time(12, 30) else "장중"
        elif today:
            phase = "마감"
        else:
            phase = "장전"
    if phase == "마감":
        return no_closing(now)
    live = phase in ("오전장", "장중")
    fs = f"외국인 {k.get('frgn', 0):+,.0f}억"
    us = f"나스닥100 {pct(reg.get('XYZ100', {}).get('chg'))}" + (f" · 미국 반도체 {pct(us_sem['avg'])}" if us_sem else "")
    if live:
        title = f"{now.month}월 {now.day}일 {phase} 시황 | 코스피 {num(ko.get('px'))}({pct(ko.get('chg'))}) · 코스닥 {pct(kq.get('chg'))} · {fs} · {us}"
    else:
        title = f"{now.month}월 {now.day}일 장전 시황 | 코스피 {num(ko.get('px'))}({pct(ko.get('chg'))}) 마감 뒤 코스피200 야간선물 {pct(nf.get('chg'))} · {us}"

    o = []
    base = f"국내 수치는 {now:%H:%M} 현재 장중 값" if live else f"국내 수치는 {kd} 정규장 마감"
    o.append(f'{P}<b>{now.year}년 {now.month}월 {now.day}일({WD[now.weekday()]}) {now:%H:%M} 기준</b> · '
             f'{base}, 해외·선물은 각 행의 기준 시각입니다.</p>{SP}')

    # 요약
    fb = f"<b style=\"color:{col(k.get('frgn'))};\">{k.get('frgn', 0):+,.0f}억</b>"
    pb = f"<b style=\"color:{col(k.get('prog'))};\">{k.get('prog', 0):+,.0f}억</b>"
    if live:
        o.append(f"{H2}한 줄 요약: {phase} 코스피 {num(ko.get('px'))} {pct(ko.get('chg'))}, 외국인 {k.get('frgn', 0):+,.0f}억</h2>")
        lead = (f"{now:%H:%M} 현재 코스피는 {num(ko.get('px'))}({cpct(ko.get('chg'))}), 코스닥은 {num(kq.get('px'))}({cpct(kq.get('chg'))})입니다. "
                f"코스피에서 외국인은 {fb}, 프로그램은 {pb}입니다. "
                f"밤사이 미국은 나스닥100 {cpct(reg.get('XYZ100', {}).get('chg'))}, S&amp;P500 {cpct(reg.get('SP500', {}).get('chg'))}로 마감했습니다.")
    else:
        o.append(f"{H2}한 줄 요약: 코스피 {num(ko.get('px'))} {pct(ko.get('chg'))} 마감" + f", 야간선물 {pct(nf.get('chg'))}</h2>")
        lead = (f"{kd} 코스피는 {cpct(ko.get('chg'))}, 코스닥은 {cpct(kq.get('chg'))}로 마감했습니다. "
                f"외국인은 코스피에서 {fb}, 프로그램은 {pb}을 기록했습니다. ")
        lead += (f"이후 코스피200 야간선물은 {num(nf.get('px'))}({cpct(nf.get('chg'))}, 주간 종가 {num(nf.get('ref'))} 대비)입니다. "
                 f"미국은 나스닥100 {cpct(reg.get('XYZ100', {}).get('chg'))}, S&amp;P500 {cpct(reg.get('SP500', {}).get('chg'))}로 마감했습니다.")
    o.append(f"{P}{lead}</p>{SP}")

    # 1. 국내
    o.append(f"{H2}1. {kd} 코스피·코스닥 " + (f"{phase} 흐름" if live else "마감") + "과 수급은?</h2>")
    o.append(table(["지수", "현재가" if live else "종가", "등락률"], [
        "<tr>" + td(n) + td(num(x.get("px"))) + td(pct(x.get("chg")), col(x.get("chg"))) + "</tr>"
        for n, x in (("코스피", ko), ("코스닥", kq), ("코스피200", k2)) if x]))
    o.append(f"{P}• 코스피 수급: 외국인 <b style=\"color:{col(k.get('frgn'))};\">{k.get('frgn', 0):+,.0f}억</b> · "
             f"기관 <b style=\"color:{col(k.get('org'))};\">{k.get('org', 0):+,.0f}억</b> · "
             f"개인 <b style=\"color:{col(k.get('ind'))};\">{k.get('ind', 0):+,.0f}억</b><br>"
             f"• 프로그램: 차익 {k.get('arb', 0):+,.0f}억 · 비차익 {k.get('nonarb', 0):+,.0f}억<br>"
             f"• 오른 종목 {k.get('up', 0):.0f} / 내린 종목 {k.get('dn', 0):.0f}</p>")
    main = next((x for x in d.get("auto_issues", []) if x.get("main")), None)
    if main:
        pts = [p for p in main.get("points", []) if "변곡점" in p or "고가" in p]
        if pts:
            o.append(P + "<br>".join("• " + E(p) for p in pts[:4]) + "</p>")
    o.append(SP)

    # 2. 섹터 내 자금 순환
    o.append(f"{H2}2. 섹터 내 자금 순환: 반도체 안에서 돈은 어떻게 움직였나?</h2>")
    ss = s7.get("s7", {})
    if ss:
        o.append(f"{H3}시가총액 상위 7종목이 지수 변화에 {ss.get('pts', 0):+.1f}p 기여했고, 이를 뺀 코스피는 {pct(ss.get('ex_chg'))}였습니다.</h3>")
    rows = ["<tr>" + td(E(r["name"])) + td(num(r.get("px"), 0)) + td(pct(r.get("chg")), col(r.get("chg")))
            + td(f"{(r.get('val_krx') or r.get('val') or 0) / 1e8:,.0f}억") + "</tr>" for r in s7.get("rows", [])]
    if rows:
        o.append(table(["종목", "종가", "등락률", "거래대금"], rows))
        o.append(f"{P}거래대금은 한국거래소(KRX) 정규장 체결 기준입니다. 넥스트레이드(NXT)를 합친 통합 기준과는 다르니 같은 기준끼리 비교해야 합니다.</p>")
    frow = []
    for g in d.get("flows", {}).get("groups", []):
        fr = sum((r.get("inv") or {}).get("frgn", 0) or 0 for r in g["rows"]) / 1e8
        og = sum((r.get("inv") or {}).get("org", 0) or 0 for r in g["rows"]) / 1e8
        frow.append("<tr>" + td(E(g["name"])) + td(f"{g['up']}/{g['n']}") + td(f"{fr:+,.0f}억", col(fr)) + td(f"{og:+,.0f}억", col(og)) + "</tr>")
    if frow:
        o.append(f"{H3}섹터별 외국인·기관 순매수 ({kd})</h3>")
        o.append(table(["섹터", "오른 종목/전체", "외국인", "기관"], frow))
    if us_sem and kr_sem:
        o.append(f"{P}같은 날 미국 반도체 섹터 평균은 {cpct(us_sem['avg'])}(가장 강한 종목 {E(us_sem['best']['name'])} {cpct(us_sem['best']['chg'])}), "
                 f"한국 반도체 섹터 평균은 {cpct(kr_sem['avg'])}였습니다.</p>")
    o.append(SP)

    # 3. 선물
    o.append(f"{H2}3. 휴장 중에도 움직이는 가격: 선물·24시간 시세</h2>")
    o.append(table(["상품", "가격", "등락률", "비교 기준"], [
        "<tr>" + td(E(f["name"])) + td(num(f.get("px")) + (" " + E(f["u"]) if f.get("u") else "")) + td(pct(f.get("chg")), col(f.get("chg"))) + td(E(f.get("base", ""))) + "</tr>"
        for f in b.get("futures", [])]))
    o.append(f"{P}코스피200 야간선물은 직전 야간 세션 값입니다. 나머지 24시간 시세는 「24시간 전」 대비라 정규장 등락률과 기준이 다릅니다.</p>{SP}")

    # 4. 국가별 지수
    o.append(f"{H2}4. 국가별 증시는 어떻게 끝났나?</h2>")
    wr = [("미국", "S&P500", reg.get("SP500", {})), ("미국", "나스닥100", reg.get("XYZ100", {})), ("미국", "다우", d.get("dow", {}).get("idx", {}))]
    wr += [(w["region"], w["name"], w) for w in d.get("world", []) if w.get("region") != "원자재"]
    o.append(table(["국가", "지수", "종가", "등락률"], [
        "<tr>" + td(E(a)) + td(E(n)) + td(num(x.get("px"))) + td(pct(x.get("chg")), col(x.get("chg"))) + "</tr>" for a, n, x in wr if x]))

    # 5. 금리·환율·유가
    o.append(f"{H2}5. 금리·환율·유가 체크</h2>")
    u, off = d.get("ust", {}), d.get("official", {})
    rr = []
    for n in ("2Y", "10Y", "30Y"):
        x = u.get(n)
        if x:
            rr.append("<tr>" + td(f"미 국채 {n.replace('Y', '년')}") + td(f"{x['px']:.3f}%") + td(f"{x['bp']:+.1f}bp", col(x["bp"])) + "</tr>")
    fed = off.get("fed")
    if fed:
        rr.append("<tr>" + td("미 연준 기준금리") + td(f"{fed['lo']:.2f}~{fed['hi']:.2f}%") + td(f"{fed['changed'][5:].replace('-', '/')} 변경 · 다음 FOMC {E(fed.get('next_fomc', '')[:10])}") + "</tr>")
    bok = off.get("bok", {})
    if bok.get("base"):
        rr.append("<tr>" + td("한국 기준금리") + td(f"{bok['base']['v']:.2f}%") + td(f"{bok['base']['chg']:+.2f}%p", col(bok['base']['chg'])) + "</tr>")
    if bok.get("ktb3y"):
        rr.append("<tr>" + td("국고채 3년") + td(f"{bok['ktb3y']['v']:.3f}%") + td(f"{bok['ktb3y']['chg'] * 100:+.1f}bp", col(bok['ktb3y']['chg'])) + "</tr>")
    for n in ("원/달러", "엔/달러", "달러인덱스", "WTI", "브렌트", "금"):
        f = fut.get(n)
        if f:
            rr.append("<tr>" + td(n) + td(num(f.get("px")) + (" " + E(f["u"]) if f.get("u") else "")) + td(pct(f.get("chg")), col(f.get("chg"))) + "</tr>")
    o.append(table(["지표", "수치", "변화"], rr))
    o.append(f"{P}미 국채 금리는 주말·휴장 중이면 마지막 시세입니다.</p>{SP}")

    # 6. 레버리지·인버스
    lv = [x for x in d.get("lev", {}).get("items", []) if x["sym"] in ("SOXL", "SOXS", "KORU", "DRAM")]
    if lv:
        o.append(f"{H2}6. 레버리지·인버스 ETF 흐름 (직전 미국 정규장)</h2>")
        o.append(table(["ETF", "종가", "등락률", "5일선", "20일선 대비"], [
            "<tr>" + td(f"<b>{E(x['sym'])}</b> {E(x['name'])}") + td(num(x.get("px"))) + td(pct(x.get("chg")), col(x.get("chg")))
            + td("위" if x.get("over_ma5") else "아래", RED if x.get("over_ma5") else BLUE) + td(pct(x.get("vs_ma20"), 1), col(x.get("vs_ma20"))) + "</tr>" for x in lv]))
        o.append(f"{P}레버리지·인버스 ETF는 하루 수익률을 배수로 따라가므로 기간이 길어지면 기초지수와 수익률이 달라질 수 있습니다.</p>{SP}")

    # 7. 이슈
    o.append(f"{H2}7. 최근 나온 주요 이슈</h2>")
    for x in d.get("auto_issues", []):
        if x.get("main"):
            continue
        o.append(f"{H3}{E(x['title'])}</h3>")
        o.append(P + "<br>".join("• " + E(p) for p in x.get("points", [])[:5]) + f"<br><i>{E(x.get('when', ''))} · 뉴스는 시각이 겹친 것이며 인과를 단정하지 않습니다.</i></p>")
    news = sorted([x for x in d.get("items", []) if x.get("imp", 0) >= 55], key=lambda x: -x["ts"])[:6]
    if news:
        o.append(P + "<br>".join(f"• {ts(x['ts'])} {E(x['text'])} ({E(x['src'])})" for x in news) + f"</p>")
    o.append(SP)

    # 8. 함께 볼 지표
    o.append(f"{H2}8. " + ("오후장에서" if live else "다음 장에서") + " 함께 볼 지표</h2>")
    when = "현재" if live else "직전 거래일"
    chk = ([] if live else [f"• <b>코스피200 야간선물</b>: {num(nf.get('px'))} — 주간 종가({num(nf.get('ref'))}) 대비 차이가 시초가에 얼마나 반영되는지"]) + [
           f"• <b>외국인 코스피 수급</b>: {when} {k.get('frgn', 0):+,.0f}억 — 같은 방향이 이어지는지",
           f"• <b>프로그램 비차익</b>: {when} {k.get('nonarb', 0):+,.0f}억",
           f"• <b>원/달러</b>: {num(fut.get('원/달러', {}).get('px'))}원",
           f"• <b>미 10년물</b>: {u.get('10Y', {}).get('px', 0):.3f}%",
           f"• <b>WTI</b>: {num(fut.get('WTI', {}).get('px'))}달러 — 80달러 기준선과의 거리"]
    if sx:
        chk.append(f"• <b>SOXL</b>: 직전 종가 {num(sx.get('px'))}달러, 20일선 대비 {pct(sx.get('vs_ma20'), 1)}")
    o.append(P + "<br>".join(chk) + f"</p>{SP}")

    # FAQ
    o.append(f"{H2}자주 묻는 질문</h2>")
    o.append(f"{H3}Q. 코스피200 야간선물은 다음 날 시초가와 같나요?</h3>")
    o.append(f"{P}A. 같지 않습니다. 야간선물은 전날 주간장이 끝난 뒤 다음 날 새벽까지 거래된 선물 가격입니다. 해외 증시 흐름을 먼저 반영하지만, 다음 날 시초가는 장전 동시호가 주문으로 따로 정해집니다.</p>")
    o.append(f"{H3}Q. 프로그램 비차익 매매는 무엇인가요?</h3>")
    o.append(f"{P}A. 선물과 현물의 가격 차이를 이용하지 않고 여러 종목을 한꺼번에 사고파는 바스켓 매매입니다. 외국인 대형주 매매가 이 형태로 나오는 경우가 많아 지수 방향과 함께 봅니다.</p>{SP}")

    o.append(f"{P}※ 본문에 언급된 종목·수치는 특정 시점의 시장 데이터이며 투자 판단의 근거로 사용될 수 없습니다. "
             f"투자 권유가 아닌 시장 정보 제공 목적의 글입니다. 실시간 뉴스: <a href=\"https://trlab.net/#news\" style=\"color:{NAVY};\">trlab.net</a> (자동 집계 {upd})</p>{SP}{SP}")

    c = cta(now.astimezone(KST).date().isoformat())
    o.append(c)
    o.append(SP + SP)

    # 메모
    import study_cta  # 12/20 운영자: CTA 에 지난 날짜가 남으면 게시 전에 알 수 있게
    old = study_cta.stale_dates(c, now.date().isoformat())
    memo = [f"자동 원고 · 시황 데이터 {upd} · 생성 {now:%m/%d %H:%M}",
            "제목·요약 수치는 자동으로 뽑은 것입니다. 게시 전 HTS 수치와 등락 방향(▲▼·색상)을 한 번 더 대조하세요.",
            "운영자 판단(국면·대응 원칙)은 자동 원고에 들어 있지 않습니다. 필요하면 요약 아래에 직접 덧붙이세요."]
    if not ss:
        memo.append("S7·섹터 수급 데이터가 비어 있어 2번 섹션이 짧습니다.")
    if old:
        memo.append(f"⚠ 스터디 CTA에 지난 날짜가 있습니다({', '.join(old)}) — 게시하지 말고 원본 일정을 확인하세요. "
                    "짧은 안내 문구는 study-cta.txt(자동 갱신)를 쓰면 됩니다.")
    o.append(f'<div style="border:2px dashed #999999; padding:16px; line-height:210%;">{P}<b>메모 — 내부 참고용 · 블로그 게시 전 이 블록은 삭제</b></p>'
             + P + "<br>".join("• " + E(m) for m in memo) + "</p></div>")

    tags = ["#코스피", "#시황", f"#{now.month}월{now.day}일시황", f"#{phase}시황", "#야간선물", "#외국인수급", "#프로그램매매", "#반도체",
            "#나스닥", "#필라델피아반도체", "#SOXL", "#미국채금리", "#원달러환율", "#WTI", "#추세추종", "#TrendResearchLab", "#trlab"]
    body = '<div style="line-height:210%; color:#000000;">' + "".join(o) + "</div>"
    return title, body, " ".join(tags)


def page(title: str, body: str, tags: str) -> str:
    return ("<!DOCTYPE html><html lang=\"ko\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{E(title)}</title></head><body style=\"max-width:760px; margin:24px auto; padding:0 16px;\">"
            f"<p style=\"color:#000000;\"><b>제목</b><br>{E(title)}</p><hr>"
            f"<p style=\"color:#000000; line-height:210%;\">{E(tags)}</p>{body}</body></html>")


def push(text: str, name: str, at: str) -> str:
    import cmo_board
    return cmo_board.push(text, at, name)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    import cmo_board
    now = dt.datetime.now(KST)
    t, b, tags = render(cmo_board.load_news(), now)
    html_ = page(t, b, tags)
    import keystore
    out = keystore.state_dir() / "cmo-post.html"
    out.write_text(html_, encoding="utf-8")
    msg = push(html_, "cmo-post.html", now.strftime("%Y-%m-%d %H:%M")) if "--push" in sys.argv else "로컬만"
    print(f"{now:%Y-%m-%d %H:%M} cmo-post: {out} · {msg}")
    try:  # 12/20 운영자: 📅 다가오는 그룹 스터디 짧은 CTA 도 함께 갱신(지난 회차 자동 제외)
        import study_cta
        print("study-cta:", study_cta.save_push(study_cta.build(), "--push" in sys.argv))
    except Exception as e:  # noqa: BLE001 — 원고 생성은 계속
        print("⚠ study-cta 실패:", e)


if __name__ == "__main__":
    main()
