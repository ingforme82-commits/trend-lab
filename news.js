/* 실시간 속보 · 변곡점 — 뉴스(live 브랜치 news.json)와 가격 변화를 시각으로 연결
   - 빨간 점(🔴)은 '변곡점 구간 관련 뉴스'에만 붙는다.
   - 해석은 사람이 쓴 '💡 해석' 노트(data/notes.json)로만 싣는다(블로그 글 연결은 2026-10-28 뺌). */
"use strict";
(() => {
  const NEWS_URL = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/news.json";
  const API_URL = "https://api.github.com/repos/ingforme82-commits/trend-lab/contents/news.json?ref=live";
  // 작은 차트 카드: 하이퍼리퀴드 5분봉(xyz:) 또는 서버가 넣어 준 시계열(srv: 금리·달러)
  // 11/28 운영자 "추천대로": 엔비디아·SK하이닉스(24시간)·원/달러 추가, 달러인덱스는 '더 보기' 안으로
  const CARDS = [
    { code: "NQ", k: "xyz:XYZ100", n: "나스닥100", d: 0 },
    { code: "SP", k: "xyz:SP500", n: "S&P500", d: 1 },
    { code: "WTI", k: "xyz:CL", n: "WTI 무기한", d: 2, u: "$" },
    { code: "VIX", k: "srv:VIX", n: "VIX 공포지수", d: 2 },
    { code: "USDKRW", k: "srv:USDKRW", n: "원/달러", d: 1 },
    { code: "KOSPI", k: "srv:KOSPI", n: "코스피", d: 2 },
    { code: "K200", k: "xyz:KR200", n: "코스피200", d: 2 },
    { code: "KOSDAQ", k: "srv:KOSDAQ", n: "코스닥", d: 2 },
    // 12/7 운영자: 금리·달러 묶음은 끝에 나란히 — 2년·10년·30년·달러인덱스·연준 기준금리
    { code: "US2Y", k: "srv:US2Y", n: "미 2년물 금리", d: 3, suf: "%", bp: true, rate: "2Y" },
    { code: "US10Y", k: "srv:US10Y", n: "미 10년물 금리", d: 3, suf: "%", bp: true },
    { code: "US30Y", k: "srv:US30Y", n: "미 30년물 금리", d: 3, suf: "%", bp: true, rate: "30Y" },
    { code: "REAL10Y", n: "미 10년물 실질금리", real: true },   // 12/7 CIO: 재무부 TIPS 실질수익률 + 10년 기대인플레(명목−실질)
    { code: "DXY", k: "srv:DXY", n: "달러인덱스", d: 2 },
    { code: "FED", n: "미 연준 기준금리", fed: true },
    { code: "BOK", n: "한국은행 기준금리", bok: true },
    { code: "M2", n: "미국 M2 통화량", m2: true },   // 12/14 운영자: 연준 H.6 월간(official.m2 또는 data/m2.json 중 최신 달)   // 12/7 운영자 "연준 다음에 같이": ECOS 공식 확정치(official.bok.base, 월별)   // 12/7 운영자: 뉴욕 연준 EFFR·목표 범위(official.fed) — FOMC 때만 바뀌는 계단 값이라 차트 없음
  ];
  const MORE_CARDS = [
    { code: "GOLD", k: "xyz:GOLD", n: "금 무기한", d: 1, u: "$" },
    { code: "BTC", k: "BTC", n: "비트코인", d: 0, u: "$" },
    { code: "HSI", k: "srv:HSI", n: "항셍지수", d: 0 },
    { code: "CSI300", k: "srv:CSI300", n: "CSI300", d: 0 },
    { code: "HY_OAS", n: "미국 하이일드 신용 스프레드", link: "https://fred.stlouisfed.org/series/BAMLH0A0HYM2", source: "FRED에서 최신 일별 종가 보기" },
  ];
  const COIN = { NQ: "xyz:XYZ100", SP: "xyz:SP500", K200: "xyz:KR200", WTI: "xyz:CL", BRENT: "xyz:BRENTOIL", GOLD: "xyz:GOLD", US10Y: "srv:US10Y", DXY: "srv:DXY", VIX: "srv:VIX", BTC: "BTC", HSI: "srv:HSI", CSI300: "srv:CSI300", KOSPI: "srv:KOSPI", KOSDAQ: "srv:KOSDAQ", NVDA: "xyz:NVDA", SKHX: "xyz:SKHX", USDKRW: "srv:USDKRW" };
  const CARD = Object.fromEntries([...CARDS, ...MORE_CARDS].map((s) => [s.code, s]));
  const REACT = ["NQ", "SP", "K200", "WTI"].map((c) => CARD[c]);   // 브라우저가 직접 받는 '이후' 변화(하이퍼리퀴드)
  const H = 24;
  const q = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function renderMarketCredit(data) {
    const box = document.getElementById("marketCreditData");
    if (!box) return;
    const credit = data?.credit || {}, unpaid = data?.unpaid || {}, forced = data?.forced || {}, deposit = data?.deposit || {};
    const fmt = (n, digits) => n.toLocaleString("ko-KR", { maximumFractionDigits: digits });
    const won = (n) => !Number.isFinite(n) ? "—" : n >= 1000000
      ? `${fmt(n / 1000000, 2)}조 원` : `${fmt(n / 100, 2)}억 원`;
    const row = (label, value, stat, key, detail = "", mark = "") => {
      const change = stat.change?.[key];
      const delta = Number.isFinite(change)
        ? ` · 전 거래일 대비 ${change > 0 ? "+" : change < 0 ? "−" : ""}${won(Math.abs(change))}` : "";
      return `<tr><th scope="row">${label}</th><td><strong>${won(value)}</strong>${mark}
        <small class="fl-basis">${esc(stat.date || "기준일 미확인")}${delta}${detail}</small></td></tr>`;
    };
    if (!Number.isFinite(credit.total) && !Number.isFinite(unpaid.amount) && !Number.isFinite(forced.amount)) {
      box.innerHTML = '<p class="fine">신용·미수 통계를 불러오지 못했습니다.</p>';
      return;
    }
    // Amount fields are in million KRW. The reported ratio is already in percentage points.
    const levels = ["안정", "보통", "주의", "경계", "위험", "극단적 청산"];
    const colors = [["#d8f6e7","#085638"],["#e1eeff","#174688"],["#fff2be","#684900"],["#ffe4cd","#873600"],["#ffe0e3","#9c1729"],["#f0ddff","#63148b"]];
    const limits = [[8000,10000,12000,15000],[50,150,300,500,1000],[0.5,1.5,3,5,10]];
    const badge = (value, column, date) => {
      const valid = Number.isFinite(value) && value >= 0 && /^\d{4}-\d{2}-\d{2}$/.test(date || "") && Number.isFinite(Date.parse(date));
      const idx = valid ? limits[column].filter(t => value >= t).length : -1;
      const [bg,fg] = colors[idx] || ["#eceef1","#404753"];
      return `<span style="display:inline-block;margin:2px 0 2px 6px;padding:2px 8px;border-radius:10px;white-space:nowrap;font-size:12px;font-weight:700;background:${bg};color:${fg}">${levels[idx] || "판단 보류"}</span>`;
    };
    const inEok = value => Number.isFinite(value) && value >= 0 ? value/100 : null;
    const ratio = Number.isFinite(forced.ratio) && forced.ratio >= 0 ? fmt(forced.ratio, 4)+"%" : "—";
    const guide = limits.map((cuts,i) => {
      const first = i===0 ? "미수금" : i===1 ? "반대매매액" : "반대매매 비중";
      const unit = i===2 ? "%" : "억";
      return `<p style="margin:6px 0"><b>${first}</b><br>안정 ${fmt(cuts[0],1)}${unit} 미만 · ${cuts.map((cut,n)=>levels[n+1]+" "+fmt(cut,1)+unit+" 이상").join(" · ")}</p>`;
    }).join("");

    // 12/12 운영자: 대기 자금(투자자예탁금)을 신용·미수와 한 표에 — 예탁금 대비 신용 비율로 빚 비중을 함께 본다
    const lev = Number.isFinite(credit.total) && deposit.amount > 0 && credit.date === deposit.date
      ? ` · 예탁금 대비 신용 ${fmt(100 * credit.total / deposit.amount, 1)}%` : "";
    box.innerHTML = `<table class="fl-t credit-table"><tbody>
      ${Number.isFinite(deposit.amount) ? row("투자자예탁금(증시 대기 자금)", deposit.amount, deposit, "amount") : ""}
      ${row("신용융자 잔고", credit.total, credit, "total", lev)}
      ${row("코스피 신용융자", credit.kospi, credit, "kospi")}
      ${row("코스닥 신용융자", credit.kosdaq, credit, "kosdaq")}
      ${row("위탁매매 미수금", unpaid.amount, unpaid, "amount", "", badge(inEok(unpaid.amount),0,unpaid.date))}
      ${row("미수금 반대매매", forced.amount, forced, "amount", "", badge(inEok(forced.amount),1,forced.date))}
      <tr><th scope="row">전일 미수금 대비 반대매매 비중</th><td><strong>${ratio}</strong>${badge(forced.ratio,2,forced.date)}<small class="fl-basis">${esc(forced.date || "기준일 미확인")}</small></td></tr>
    </tbody></table><p class="fine">표시일 기준 · TRLAB 자체 등급 · 신용융자·스탁론 강제매도 제외</p><details class="fine" style="white-space:normal;line-height:1.7"><summary style="cursor:pointer;padding:6px 0">위험 단계별 기준 보기</summary>각 지표에서 도달한 가장 높은 단계를 표시합니다. 미수금은 결제 부족액이며 전액이 강제매도되지는 않습니다. 비중은 당일 반대매매액을 전 거래일 미수금과 비교한 공표값입니다. ${guide}이 등급만으로 다음 거래일 매도 규모나 시장 바닥을 판단할 수 없습니다.</details>`;   // 12/12: 공급처 이름·외부 링크 빼기(AGENTS 7·9번)
  }
  const kst = (ms) => new Date(ms + (new Date().getTimezoneOffset() + 540) * 60000);
  const marketLocale = document.documentElement.dataset.marketLocale || "ko-KR";
  const hm = (ms) => { const d = kst(ms); return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
  // 12/1 dev-20261201-1300: 미국 세션 라벨 — 거래소 오버나이트(12/7 11:00 KST~)와 증권사 주간거래(블루오션 계열)를 나눠 적는다. 등락은 늘 정규장 종가 대비.
  const US_SESS = { pre: "프리마켓", post: "애프터마켓", day: "주간거래", overnight: "오버나이트", PRE: "프리마켓", AFTER: "애프터마켓", OVERNIGHT: "오버나이트", REGULAR: "정규장", MAINTENANCE: "점검·휴지", CLOSED: "휴장" };
  const US_SHORT = { "프리마켓": "프리", "애프터마켓": "애프터", "주간거래": "주간", "오버나이트": "오버나이트" };
  const usSess = (e, short) => {
    if (!e) return "시간외";
    const s = e.venue === "BROKER_DAY" || e.sess === "day" ? "주간거래" : US_SESS[e.sess] || US_SESS[e.market_session] || "시간외";
    const v = e.venue === "BROKER_DAY" ? "증권사" : s === "오버나이트" && e.venue_name && e.venue !== "EXCHANGE" ? e.venue_name : "";
    return (short ? US_SHORT[s] || s : s) + (v && !short ? `(${v})` : "");
  };
  const usClock = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23"
  });
  function usPremarket(now) {
    const parts = Object.fromEntries(usClock.formatToParts(now).map(({type, value}) => [type, value]));
    const minute = +parts.hour * 60 + +parts.minute;
    return parts.weekday !== "Sat" && parts.weekday !== "Sun" && minute >= 240 && minute < 570;
  }
  function usPremarketLive(checkedAt, now) {
    const age = now - checkedAt;
    return Number.isFinite(checkedAt) && age >= -60000 && age < 3 * 60000 && usPremarket(now);
  }
  const opticalPremarketSymbols = new Set(["COHR", "LITE"]);
  const usTradeDay = new Intl.DateTimeFormat("sv-SE", {timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"});
  let usExtendedBoard = null;
  function opticalPremarketQuote(code, board, now) {
    if (!opticalPremarketSymbols.has(code) || !usPremarket(now)) return null;
    const day = usTradeDay.format(now);
    if (board?.us?.market_session !== "PRE" || board.us.trade_date !== day) return null;
    const quote = board.rows?.find((row) => row.sym === code);
    if (!quote || quote.sess !== "pre" || quote.trade_date !== day || !quote.live || quote.stale ||
        !Number.isFinite(quote.at) || quote.at > now || now - quote.at > 15 * 60000 ||
        !usPremarket(quote.at) || usTradeDay.format(quote.at) !== day ||
        !usPremarketLive(quote.checked_at, now) || !Number.isFinite(quote.px) || quote.px <= 0 ||
        !Number.isFinite(quote.base) || quote.base <= 0 || !Number.isFinite(quote.chg)) return null;
    return quote;
  }
  function usExtendedLive(e, regularAt, now = Date.now()) {
    if (!e?.live || e.stale) return false;
    if (usSess(e) === "프리마켓") return usPremarketLive(e.checked_at || e.at, now);
    if (e.board || e.source === "NH투자증권") {
      const age = now - e.checked_at;
      return age >= -60000 && age < (e.board ? 5 : 3) * 60000;
    }
    const age = now - e.at;
    return age >= -60000 && age < 15 * 60000 && e.at >= regularAt;
  }
  const usVol = (e) => e && (e.sess === "overnight" || e.sess === "day") ? (e.session_volume > 0 ? ` · 세션 거래량 ${Math.round(e.session_volume).toLocaleString("ko-KR")}주` : e.session_volume === 0 ? " · 세션 거래량 0(유동성 낮음)" : "") : "";
  const ago = (ms) => { const m = Math.round((Date.now() - ms) / 60000); return m < 1 ? "방금" : m < 60 ? `${m}분 전` : m < 1440 ? `${Math.floor(m / 60)}시간 전` : `${Math.floor(m / 1440)}일 전`; };
  const setText = (s, t) => { const e = q(s); if (e) e.textContent = t; };
  const fmtMove = (m) => `${m.move > 0 ? "+" : ""}${m.move}${m.unit === "bp" ? "bp" : "%"}`;
  const eok = (v) => v >= 1e12 ? `${(v / 1e12).toFixed(1)}조` : `${Math.round(v / 1e8).toLocaleString("ko-KR")}억`;
  const cls = (v) => (v > 0.005 ? "c-up" : v < -0.005 ? "c-dn" : "c-fl");
  const pct = (v) => v == null ? "-" : `<b class="${cls(v)}">${v > 0 ? "+" : ""}${v.toFixed(2)}%</b>`;

  const englishNews = new URLSearchParams(location.search).get("lang")?.toLowerCase() === "en";
  const sourceName = (item) => String(item.osrc || "").trim() || String(item.src || "").trim();
  const ANALYSIS_CHANNELS = new Set(["카이에 드 마켓", "나쁜양파", "가치투자클럽"]);
  function featuredAnalysis(item) {
    if (item.kind !== "시황 분석" || !ANALYSIS_CHANNELS.has(String(item.src || "").trim()) || /공시/.test(String(item.text || "")) ||   // 12/11: 수주·실적 공시 알림은 해석 글 아님
        !(item.tags || []).some((tag) => tag !== "기타" && tag !== "시황")) return false;
    const title = String(item.text || "").trim(), context = String(item.sub || "").trim();
    const evidence = /실적|가이던스|수급|정책|수요|공급|스프레드|메모리|프라이싱|집계|발표|보고서|데이터|레터|전망|[0-9][\d,.]*\s*(?:%|bp|억|조|건)|\b(?:CPI|EPS|CAPEX|FOMC)\b/i;
    const interpretation = /강세|약세|상승|하락|급락|급등|반등|회복|격차|증가|감소|배경|영향|위협|평가|기대|전환|유지|반영|이익|확보|우려|위험|주도|변화/;
    return title.length >= 20 && evidence.test(title + " " + context) &&
      (interpretation.test(title + " " + context) || context.length >= 24);
  }
  const MIN_LEADER_GAIN = 5;
  const leaderGainInText = (text) => Number(String(text || "").match(/([+-]\d+(?:\.\d+)?)%/)?.[1]);
  function publicAutoIssues(issues) {
    return issues.flatMap((issue) => {
      if (issue.tag === "🔥 오늘 주도 섹터(자동)") {
        const points = (issue.points || []).filter((line) => /^(업종|테마) /.test(line) && leaderGainInText(line) >= MIN_LEADER_GAIN);
        if (!points.length || !(leaderGainInText(issue.title) >= MIN_LEADER_GAIN)) return [];
        const title = issue.title.replace(/ 외 \d+곳$/, "") + (points.length > 1 ? ` 외 ${points.length - 1}곳` : "");
        return [{...issue, title, points}];
      }
      if (issue.tag !== "📊 오늘 시황(자동)") return [issue];
      const points = (issue.points || []).flatMap((line) => {
        const match = line.match(/^(주도 업종|주도 테마): (.+)$/);
        if (!match) return [line];
        const groups = match[2].split(" · ").filter((group) => leaderGainInText(group) >= MIN_LEADER_GAIN);
        return groups.length ? [`${match[1]}: ${groups.join(" · ")}`] : [];
      });
      return [{...issue, points}];
    });
  }
  function publicNews(snapshot) {
    const channels = new Set([
      ...Object.keys(snapshot.health?.tg?.by_src || {}),
      ...(snapshot.tgsum?.channels || []).map((entry) => entry.name),
    ].filter(Boolean).map((name) => String(name).trim().toLowerCase()));
    const channel = (name) => /^(telegram|텔레그램)$/i.test(name) || channels.has(name.toLowerCase());
    const visible = (item) => {
      const source = sourceName(item);
      if (item.kind === "주도 섹터" && item.src === "트렌드랩 자동 집계" &&
          !(leaderGainInText(item.text) >= MIN_LEADER_GAIN)) return false;
      if (featuredAnalysis(item)) return true;
      // 12/6 운영자 "텔레그램 내용들도 trlab에서 매우 중요" — 채널 글도 싣는다(서버가 목표가·투자의견·홍보·너무 짧은 글은 이미 뺌). 출처 옆에 '텔레그램' 표시.
      return Boolean(source || item.verify === "official");
    };
    const mark = (item) => ({ ...item, tgch: !String(item.osrc || "").trim() && channel(String(item.src || "").trim()) });
    const items = snapshot.items.filter(visible).map((item) => ({
      ...mark(item), also: item.also?.filter(visible).map(mark),
    }));
    const moves = (snapshot.moves || []).filter((move) => move.asset !== "KQ150").map((move) => ({
      ...move, items: move.items?.filter(visible),
    }));
    const topics = (snapshot.tgsum?.topics || []).map((topic) => ({
      ...topic,
      lines: (topic.lines || []).map((line) => ({
        ...line, srcs: (line.srcs || []).filter((name) => typeof name === "string" && name.trim()),
      })).filter((line) => line.srcs.length),
    })).filter((topic) => topic.lines.length);
    return { items, moves, topics };
  }
  const newsText = (item) => englishNews && item.lang === "en" && typeof item.orig === "string" && item.orig.trim()
    ? item.orig : item.text;
  let news = [], moves = [], series = {}, notes = [], candles = {}, candles1 = {}, sel = null, tag = "전체", shown = 10;
  // 속보 필터: 중요도·시간·검증·정렬(분류는 tag 칩)
  const flt = { imp: "piv", hrs: 0, ver: "all", sort: "new" };   // 12/20 운영자: 전체 속보 기본은 변곡점 뉴스(다른 태그에선 '중요'), 12/19: 중요 = 중 이상·여러 곳 보도
  // 시황 구분·검색(2026-11-21 UX): 분류는 태그·출처 종류·문장 속 단어로만 나눈다(새 중요도 계산 없음)
  let view = "all", query = "";
  let tgsum = null, world = [], spot = [], trend = [], sectors = [], brief = null, kwFilter = null, momentum = null, watch = null, lev = null, flows = null, flowOpen = null;   // kwFilter: {label, rx}

  /* ── 데이터 ── */
  // GitHub API 는 IP당 시간당 60번 — 1분마다 부르면 1시간 뒤 막혀 20분 동안 5분 늦은 사본을 봤다(11/13 점검).
  // → API 는 2분에 한 번(시간당 30번)만, 사이에는 raw(최대 5분 캐시)를 받고, 둘 중 더 새 것(updated)을 쓴다. 숨긴 탭은 쉰다.
  let apiBlockedUntil = 0, apiLastAt = 0, newest = null;
  const API_GAP = 115000;
  const hasTrendGroups = (data) => {
    const groups = data?.chan?.groups;
    return Array.isArray(groups) && ["kr", "us", "jp", "tw"].every((cc) =>
      groups.some((group) => group.cc === cc && Array.isArray(group.items) && group.items.length > 0));
  };
  const keep = (j) => {
    const complete = j && Number.isFinite(j.updated) && Array.isArray(j.items) && hasTrendGroups(j);
    if (complete && (!newest || j.updated >= (newest.updated || 0))) newest = j;
    return newest;
  };
  async function fetchNews() {
    const now = Date.now();
    if (newest && window.trlNewsHealth?.direct && now - window.trlNewsHealth.checked < 15000) return newest;
    if (now > apiBlockedUntil && now - apiLastAt >= API_GAP) {
      apiLastAt = now;
      try {
        const r = await fetch(API_URL, { headers: { Accept: "application/vnd.github.raw+json" }, cache: "no-cache" });
        if (r.ok) {
          const payload = await r.json();
          if (payload && Number.isFinite(payload.updated) && Array.isArray(payload.items) && hasTrendGroups(payload)) {
            return keep(payload);
          }
        }
        if (r.status === 403 || r.status === 429) apiBlockedUntil = now + 20 * 60000;
      } catch { /* raw로 */ }
    }
    try { return keep(await (await fetch(`${NEWS_URL}?t=${Math.floor(now / 60000)}`)).json()); } catch (e) { if (newest) return newest; throw e; }
  }
  let nhSnapshot = null;
  let fastBusy = false, auxAt = 0, fastTag = '';
  async function directNews() {
    const url = window.trlRtUrl;
    if (!/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(url || "")) return null;
    const started = performance.now();
    const response = await fetch(url + '/news?tag=' + encodeURIComponent(fastTag), {cache:'no-store', signal:AbortSignal.timeout(2500)});
    if (!response.ok) throw Error('Direct news unavailable');
    window.trlNewsHealth = {direct:true, checked:Date.now(), roundTripMs:performance.now()-started};
    if (response.status === 204) return newest;
    const data = await response.json();
    if (!Array.isArray(data.items) || !Number.isFinite(data.updated)) throw Error('Invalid direct news');
    fastTag = response.headers.get('ETag') || '';
    window.trlNewsHealth = {direct:true, checked:Date.now(), roundTripMs:performance.now()-started};
    return keep(data);
  }
  const isRecent = (ts, now, hours) => Number.isFinite(ts) && ts <= now && now - ts < hours * 3600e3;
  async function loadNews(preloaded = null) {
    try {
      const incoming = preloaded || await fetchNews();
      const full = hasTrendGroups(incoming)
        ? incoming
        : hasTrendGroups(newest) ? newest : await fetchNews();
      const j = incoming && full && incoming !== full
        ? {...full, ...incoming, chan: full.chan}
        : full;
      if (hasTrendGroups(j)) window.trlChan = j.chan; // 추세 데이터는 속보 시각 비교와 비동기 보조 조회보다 먼저 반영
      if (!preloaded && !window.trlNewsHealth?.direct) window.trlNewsHealth = {direct:false, checked:Date.now()};
      if (Date.now() - auxAt >= 55000) {
        auxAt = Date.now();
        try {
          const url = `https://raw.githubusercontent.com/ingforme82-commits/trend-lab/quotes/nh-quotes.json?t=${Math.floor(Date.now() / 60000)}`;
          const response = await fetch(url, { signal: AbortSignal.timeout(8000), cache: "no-store" });
          if (response.ok) nhSnapshot = await response.json();
        } catch { /* 최근 발행본을 유지하고 마지막 성공 시각을 표시 */ }
      }
      if (!j || !Array.isArray(j.items) || !Number.isFinite(j.updated) || j.updated < (window.trlUpdated || 0)) return;
      for (const row of (j.lev && j.lev.items) || []) {
        const quote = nhSnapshot?.items?.find((item) => item.sym === row.sym);
        if (!quote || !Number.isFinite(quote.px) || !Number.isFinite(quote.base) || quote.px <= 0 || quote.base <= 0) continue;
        const age = Date.now() - quote.checked_at;
        if (quote.sess === "reg") row.nhRegular = quote;
        else row.ext = { ...quote, stale: quote.stale || !Number.isFinite(age) || age > 3 * 60000 || age < -60000 };
      }
      const board = (j.brief && j.brief.ext) || j.ext;              // 시간외 시세판(NH 우선, 실패 시 야후) — 1분마다
      if (board && board.us) window.trlUsState = board.us;                  // 미국 23/5 세션 상태 — 검색·Market Pulse 공통
      for (const row of (j.lev && j.lev.items) || []) {
        const fresh = row.ext && !row.ext.stale && Date.now() - row.ext.checked_at < 3 * 60000;
        const r = board && (board.rows || []).find((x) => x.sym === row.sym);
        if (!fresh && r && r.px > 0 && r.base > 0) row.ext = { ...r, source: r.src === "NH" ? "NH투자증권" : "야후", board: true };
      }
      const commit = () => {
      if (j.updated < (window.trlUpdated || 0)) return;
      usExtendedBoard = board;
      const visible = publicNews(j);
      news = visible.items.sort((a, b) => b.ts - a.ts); moves = visible.moves; series = j.series || {};
      tgsum = { topics: visible.topics }; window.trlAuto = publicAutoIssues(j.auto_issues || []); world = j.world || []; spot = j.spot || []; trend = j.trending || []; sectors = j.sectors || []; brief = j.brief || null;

      window.trlRtUrl = /^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(j.rt_url || "") ? j.rt_url : null; window.trlDow = j.dow || {}; window.trlTnx = j.us10y || {}; window.trlUst = j.ust || {}; window.trlKr = j.kr || {}; window.trlReg = j.reg || {}; momentum = j.momentum || null; flows = j.flows || null; s7 = normalizeS7(j); leaders = j.leaders || null; watch = j.watch || null; lev = j.lev || null; window.trlBrief = brief || {}; window.trlFlows = flows || {}; window.trlS7 = s7 || {}; window.trlLev = lev || {}; window.trlUpdated = j.updated || Date.now(); if (typeof window.loadTicks === "function" && !window.__tickRefreshed) { window.__tickRefreshed = true; window.loadTicks(); } if (typeof window.loadBand === "function" && !window.__pinNotice) window.loadBand(); window.trlSectors = sectors; window.trlWorld = world; window.trlSpot = spot; window.trlTrend = trend; window.trlNotesReady = true; window.trlChan = j.chan || null;
      window.trlMoves = moves; window.trlSeries = series; window.trlNews = news;
      if (typeof window.renderHeadline === "function") window.renderHeadline();
      window.dispatchEvent(new Event('trl:news'));
      const status = q("#newsStamp"); if (status) status.hidden = true;
      drawTicker();
      };
      if(window.trlViewport)window.trlViewport.update(commit);else commit();
    } catch { const status = q("#newsStamp"); if (status && !window.trlUpdated) status.hidden = false; }
  }
  async function loadNotes() {
    try { notes = await (await fetch(`data/notes.json?t=${Math.floor(Date.now() / 600000)}`)).json(); window.trlNotes = notes; } catch { /* 없음 */ }
  }
  let sessionQuotes = null;
  async function loadSessionQuotes() {
    try {
      const r = await fetch(`data/session_quotes.json?t=${Math.floor(Date.now() / 60000)}`);
      if (r.ok) sessionQuotes = await r.json();
    } catch { /* 확인한 캡처 유지 */ }
  }
  function sessionQuotesHtml() {
    const s = sessionQuotes;
    if (!s || !s.until || Date.now() > Date.parse(s.until)) return "";
    const items = (s.items || []).filter((x) => Number.isFinite(x.px) && x.px > 0 && Number.isFinite(x.base) && x.base > 0 && Number.isFinite(Date.parse(x.at)));
    if (!items.length) return "";
    return `<div class="lvbox"><p class="mm-h">☀️ ${esc(s.session)} <small>수동 캡처</small></p><div class="lc-g">${items.map((x) => {
      const delta = x.px - x.base, chg = delta / x.base * 100, sign = delta > 0 ? "+" : delta < 0 ? "-" : "";
      return `<div class="lc"><p class="lc-h"><b>${esc(x.sym)}</b> <small>${esc(s.session)}</small></p><p class="lc-p"><span class="lc-quote"><b class="lc-px">$${x.px.toFixed(2)}</b> <b class="${cls(chg)}">${sign}${Math.abs(chg).toFixed(2)}%</b></span></p><p class="lc-f">정규장 종가 ${x.base.toFixed(2)} 대비</p><p class="lc-f">${md2(Date.parse(x.at))} ${hm(Date.parse(x.at))} KST 화면 확인</p></div>`;
    }).join("")}</div><p class="mm-f">${esc(s.source)}</p></div>`;
  }
  async function loadCandles() {
    const end = Date.now(), start = end - H * 3600e3;
    const fetchRows = async (s, interval, from) => {
      try {
        const r = await fetch("https://api.hyperliquid.xyz/info", { method: "POST", headers: { "Content-Type": "application/json" },
          signal: AbortSignal.timeout(8000),
          body: JSON.stringify({ type: "candleSnapshot", req: { coin: s.k, interval, startTime: from, endTime: end } }) });
        if (!r.ok) return;
        const rows = (await r.json()).map((c) => [c.t, +c.c]).filter(([t, v]) => Number.isFinite(t) && v > 0);
        if (rows.length < 2) return;
        if (interval === "5m") candles[s.k] = rows;
        else candles1[s.k] = rows;
      } catch { /* 이전 값 유지 */ }
    };
    await Promise.all(REACT.map((s) => fetchRows(s, "5m", start)));
    if (window.trlViewport) window.trlViewport.update(drawCharts); else drawCharts();
    await Promise.all(REACT.map((s) => fetchRows(s, "1m", start - 10 * 60000)));
  }
  // 시각 t 에 이미 마감된 마지막 1분봉 종가(없으면 null)
  const pxAt = (rows, t) => { let v = null; for (const [ot, c] of rows) { if (ot + 60000 <= t) v = c; else break; } return v; };
  const WIN = [5, 15, 30, 60];
  function windows(k, ts) {
    const rows = candles1[k] || (k.startsWith("srv:") ? rowsOf(k) : []);   // 금리·원/달러는 서버 5분 시계열
    if (rows.length < 2 || ts - 5 * 60000 < rows[0][0] + 60000) return null;      // 기준 가격(보도 5분 전)이 범위 밖
    const base = pxAt(rows, ts - 5 * 60000);
    if (!base) return null;
    const lastOpen = rows[rows.length - 1][0];                                    // 진행 중인 마지막 봉의 시작 시각
    return WIN.map((n) => { const t = ts + n * 60000; if (t > lastOpen) return { n, v: null }; const p = pxAt(rows, t); return { n, v: p ? (p / base - 1) * 100 : null }; });
  }
  window.trlWindows = windows;
  // 11/28 운영자 "추천대로": 뉴스 분야별 반응 지표 — 중동·유가→WTI, 연준·금리→미10년물, 환율→원/달러,
  // 반도체·AI(미국 시간·미국 기업)→나스닥100, 한국 메모리·HBM(또는 한국 시간)→코스피200, 그 밖 한국→코스피200, 나머지→S&P500 (11/28 운영자: 지수 기준)
  const US_CO_RX = /엔비디아|브로드컴|AMD|마이크론|인텔|TSMC|애플|마이크로소프트|알파벳|구글|메타|아마존|테슬라|오픈AI|OpenAI|앤트로픽|Anthropic|팔란티어|오라클|퀄컴|Nvidia|NVDA|미국|나스닥|\$[A-Z]{1,5}\b/;
  const CN_RX = /중국|홍콩|항셍|상하이|선전|위안화|시진핑|인민은행|SMIC|화웨이|CXMT|China|Chinese|Hong Kong|Hang Seng|PBOC|Beijing/;
  const KR_MEM_RX = /하이닉스|삼성전자|메모리|HBM|D램|DRAM|낸드|NAND/i;
  const US_INDEX_NEWS = {
    NQ: /나스닥|nasdaq|미국 기술주|미(?:국)?\s*기술주|\b(?:tech stocks|tech shares|qqq)\b/i,
    SP: /s\s*&\s*p\s*500|스탠더드앤드푸어스|\b(?:spy|spx)\b/i
  };
  const US_EQUITY_NEWS = /미국\s*(?:주가지수|증시|주식|선물)|뉴욕\s*증시|월가\s*(?:선물|증시|주식)|wall street\s+(?:futures|stocks|shares)|\bu\.?s\.?\s+(?:stock(?: index)? futures|futures|stocks|equities)\b/i;
  const US_POLICY_NEWS = /연준|fomc|\bfed\b|federal reserve/i;
  function usIndexNews(code, items, from, to) {
    const index = US_INDEX_NEWS[code];
    if (!index) return [];
    return items.filter((item) => {
      if (item.ts < from || item.ts > to || !Number.isFinite(item.ts)) return false;
      if (["섹터 시세", "주도 섹터", "추세 시그널", "관전 포인트"].includes(item.kind)) return false;
      const text = [item.text, item.orig, item.title].filter(Boolean).join(" ");
      return index.test(text) || US_EQUITY_NEWS.test(text) ||
        (item.tags?.includes("연준·금리") && US_POLICY_NEWS.test(text) &&
          !item.tags.some((tag) => ["중동·유가", "환율", "코인"].includes(tag)) &&
          !/금값|금 선물|\bgold\b|\b(?:boj|ecb|boc|tsx)\b/i.test(text));
    });
  }
  function reactKey(n) {
    const tags = n.tags || [], text = `${n.text || ""} ${n.title || ""}`, has = (t) => tags.includes(t);
    if (has("중동·유가")) return CARD.WTI;
    if (has("연준·금리")) return CARD.US10Y;
    if (has("환율")) return CARD.USDKRW;
    if (has("코인")) return CARD.BTC;   // 11/28: 코인 뉴스는 비트코인 반응
    if (CN_RX.test(`${n.text || ""} ${n.title || ""}`)) return CARD.HSI;   // 11/28 운영자: 중국·홍콩 뉴스 → 항셍
    if (has("반도체") || has("AI·빅테크")) {
      const h = (new Date(n.ts || Date.now()).getUTCHours() + 9) % 24, usHours = h >= 22 || h < 8;
      if (usHours && US_CO_RX.test(text) && !KR_MEM_RX.test(text.replace(/마이크론/g, ""))) return CARD.NQ;
      if (KR_MEM_RX.test(text) || !usHours) return CARD.K200;
      return CARD.NQ;
    }
    if (tags.some((t) => ["한국", "2차전지", "조선", "방산", "원전"].includes(t))) return CARD.K200;
    return CARD.SP;   // 11/28 운영자: 그 밖 시황·지수·정책 뉴스는 S&P500 반응
  }
  window.trlReactKey = reactKey;
  const rowsOf = (k) => {
    if (k.startsWith("srv:")) return series[k.slice(4)] || [];
    const direct = candles[k] || [];
    const published = series[Object.values(CARD).find((s) => s.k === k)?.code] || [];
    return published.length >= 2 && (published.at(-1)[0] > (direct.at(-1)?.[0] || 0) || direct.length < 2)
      ? published : direct;
  };

  // 노트: 같은 자산 + 시간이 겹치는 변곡점에 붙는다
  const noteFor = (m) => notes.find((n) => n.assets.includes(m.asset) && Date.parse(n.from) <= m.end + 5 * 60000 && Date.parse(n.to) >= m.start - 5 * 60000);
  const movesOfNews = (ts) => moves.filter((m) => (m.news || []).includes(ts));

  /* ── 맨 위 띠: 변곡점 뉴스 먼저, 그다음 최신 속보 ── */
  let tickerKey = "";
  // 중복 거르기: 같은 분(hh:mm)은 하나, 내용이 비슷하면(글자 2개씩 묶음 겹침 45% 이상) 하나 — 앞(중요한 것)이 남는다
  const bigr = (t) => { const x = String(t || "").replace(/^\s*(\[[^\]]{1,14}\]|[^\p{L}\p{N}]+)\s*/u, "").replace(/[^\p{L}\p{N}]/gu, "").toLowerCase(); const b = new Set(); for (let i = 0; i < x.length - 1; i++) b.add(x.slice(i, i + 2)); return b; };
  const simTxt = (a, b) => { if (!a.size || !b.size) return 0; let n = 0; for (const x of a) if (b.has(x)) n++; return n / Math.min(a.size, b.size); };
  function dedupe(list, sameMinute = true) {
    const out = [], mins = new Set();
    for (const n of list) {
      const m = hm(n.ts), g = bigr(n.text);
      if (sameMinute && mins.has(m)) continue;
      if (out.some((o) => simTxt(o._g, g) >= 0.45)) continue;
      mins.add(m); out.push(Object.assign(Object.create(null), n, { _g: g }));
    }
    return out;
  }
  // 📡 주요 시황: 끊김 없이 계속 흐른다. 목록은 한 번만 넣고(같은 소식이 한 화면에 두 번 안 보임), 새 소식은 한 바퀴가 끝날 때 바꿔 넣는다
  let tickPick = [], tickPending = null;
  const tickRow = (pick) => pick.map((n) => `<a class="tk-i${n.pivot ? " hot" : ""}" href="${q("#news") ? "#news" : "index.html#news"}" data-ts="${n.ts}"><b>${hm(n.ts)}</b>${n.pivot ? "🔴 " : ""}${n.lang === "en" ? "🌐 " : ""}${featuredAnalysis(n) ? "시황 해석 · " : ""}${esc(gist(newsText(n), 110))}${n.series_n > 1 ? ` <small>· 같은 발언 외 ${n.series_n - 1}건</small>` : ""}</a>`).join("");
  function tickShow(pick) {
    const box = q("#ticker"); if (!box) return;
    const tr = box.querySelector(".tk-track");
    if (!tr) return;
    tickPick = pick; pick.shownAt = Date.now();
    tr.innerHTML = tickRow(pick);
    tr.style.animationDuration = `${Math.max(30, pick.reduce((a, n) => a + Math.min(110, n.text.length), 0) * 0.28) / 1.5}s`;   // 글 길이에 맞춰 기존보다 1.5배 빠르게
  }
  function drawTicker() {
    const box = q("#ticker"); if (!box) return;
    // 최근 1시간 주요 뉴스를 우선 보여 주고, 뉴스가 적은 시간(주말·새벽)에는 범위를 넓혀 띠가 사라지지 않게 한다(11/29 운영자: "계속 상단에 나오게")
    const score = (n) => (n.pivot ? 8 : 0) + (n.hot ? 4 : 0) + (n.kind === "섹터 시세" ? 3 : 0)
      + ((n.tags || []).some((t) => ["중동·유가", "연준·금리", "반도체", "AI·빅테크", "한국", "지수"].includes(t)) ? 1 : 0)
      + (featuredAnalysis(n) ? 6 : n.kind === "증권사 시황" || n.kind === "시황 분석" ? -2 : 0) - (/입찰|낙찰|응찰|Bid-to-Cover|\$거시경제/.test(n.text) ? 2 : 0);
    const now = Date.now();
    let win = 1, recent = [];
    // 12/11 운영자 "주요 시황 텀 12시간은 길다, 1~2시간": 1→2시간 안에서 고르고, 2시간에 4건도 없는 새벽·주말만 넓힌다
    for (const h of [1, 2, 12, 48, 24 * 7]) { win = h; recent = news.filter((n) => isRecent(n.ts, now, h)); if (recent.length >= 4) break; }
    if (!recent.length) recent = news.filter((n) => Number.isFinite(n.ts) && n.ts <= now).sort((a, b) => b.ts - a.ts).slice(0, 12);
    const analyses = news.filter((n) => featuredAnalysis(n) && isRecent(n.ts, now, 2))   // 시황 해석도 2시간까지만(12/11, 이전 12시간)
      .sort((a, b) => impScore(b) - impScore(a) || b.ts - a.ts);
    const analysisPick = dedupe(analyses).slice(0, 3);
    const ranked = recent.slice().sort((a, b) => score(b) - score(a) || b.ts - a.ts);
    const pick = dedupe([...analysisPick, ...ranked]).slice(0, 12)
      .sort((a, b) => score(b) - score(a) || b.ts - a.ts);
    if (analysisPick.length) win = Math.max(win, 2);
    const key = win + "|" + pick.map((n) => n.ts + (n.pivot ? "p" : "")).join(",");
    if (!pick.length) { if (!box.querySelector(".tk-track")) box.hidden = true; return; }   // 새 목록이 없으면 이전 띠를 그대로 둔다
    if (key === tickerKey) return;
    tickerKey = key;
    const lab = `📡<span class="tk-lt"> 주요 시황</span> <small>${win < 24 ? `최근 ${win}시간` : win <= 48 ? `최근 ${win / 24}일` : "최근 소식"}<span class="tk-lt"> · ${pick.length}건 · 중복 없이</span></small>`;
    const tr = box.querySelector(".tk-track");
    if (!tr) {                                             // 처음: 바로 흘리기 시작
      box.innerHTML = `<span class="tk-label">${lab}</span><div class="tk-view"><div class="tk-track tk-flow"></div></div>`;
      box.hidden = false;
      tickShow(pick);
      const t2 = box.querySelector(".tk-track");
      if (t2) t2.addEventListener("animationiteration", () => {   // 한 바퀴 끝 → 기다리던 새 목록으로
        if (tickPending) { const p = tickPending; tickPending = null; tickShow(p); const l = box.querySelector(".tk-label"); if (l) l.innerHTML = p.lab; }
      });
    } else {
      pick.lab = lab;
      // 새 속보가 있거나 기존 항목이 만료되면 바로 반영한다.
      const stale = !tickPick.shownAt || now - tickPick.shownAt >= 60000 || document.hidden || pick[0]?.ts !== tickPick[0]?.ts || tickPick.some((n) => !isRecent(n.ts, now, win));
      if (stale) { tickPending = null; tickShow(pick); const l = box.querySelector(".tk-label"); if (l) l.innerHTML = lab; }
      else tickPending = pick;
    }
  }
  // 탭·폰 화면으로 돌아오면 기다리던 새 목록을 바로 넣는다
  document.addEventListener("visibilitychange", () => {
    if (document.hidden || !tickPending) return;
    const box = q("#ticker"); if (!box) return;
    const p = tickPending; tickPending = null; tickShow(p);
    const l = box.querySelector(".tk-label"); if (l) l.innerHTML = p.lab;
  });

  /* ── '이후' 변화(5분봉) ── */
  function reaction(k, ts) {
    const c = rowsOf(k); if (!c || c.length < 2 || ts < c[0][0]) return null;
    let i = c.findIndex((x) => x[0] > ts); i = i === -1 ? c.length - 1 : Math.max(0, i - 1);
    const p0 = c[i][1], p1 = c[c.length - 1][1];
    return p0 ? (p1 / p0 - 1) * 100 : null;
  }

  /* ── 작은 차트 카드: 변곡점 구간 색칠 + 그 직전 뉴스에만 빨간 점 ── */
  const CARD_HOURS = 12;
  const compactNewsCharts = window.matchMedia("(max-width: 760px)");
  function fedCardRate(effr, now = Date.now()) {
    // FOMC 발표 이후에는 EFFR 관측일이 따라오기 전에도 확정 목표 범위를 표시한다.
    // https://www.federalreserve.gov/newsevents/pressreleases/monetary20261209a1.htm
    if (now < Date.parse("2026-12-09T19:00:00Z") || (effr?.target_date || effr?.date) >= "2026-12-10") return effr;
    return {...effr, lo: 4, hi: 4.25, bp: 25, changed: "2026-12-10",
      next_fomc: "2027-01-28 04:00", target_date: "2026-12-10"};
  }
  // 💵 M2: live news.json(official.m2, 오라클)과 사이트 data/m2.json(GitHub Actions 3시간마다) 중 더 최근 달
  const m2State = {j: null, at: 0};
  function m2Load() {
    if (Date.now() - m2State.at < 30 * 60000) return;
    m2State.at = Date.now();
    fetch(`data/m2.json?t=${Math.floor(Date.now() / 1800000)}`).then((r) => r.ok ? r.json() : null)
      .then((j) => { if (j?.v > 0) { m2State.j = j; drawCharts(); } }).catch(() => {});
  }
  function m2Latest() {
    const a = brief?.official?.m2, b = m2State.j;
    if (!b) m2Load();
    return [a, b].filter((x) => x?.v > 0).sort((x, y) => String(y.date).localeCompare(String(x.date)))[0] || null;
  }
  // 12/20: 분 단위 시계열이 없을 때(주말·휴장) 카드에 쓸 마지막 값 — 다른 칸에 이미 받아 둔 값만 쓰고 추정하지 않는다
  function cardLast(s) {
    const at = (ms) => `${md2(ms)} ${hm(ms)} KST · <span>마지막 시세</span>`, ok = (x) => Number.isFinite(x?.px) && x.px > 0;
    if (s.code === "KOSPI" || s.code === "KOSDAQ") {
      const x = (window.trlKr || {})[s.code] || brief?.kr?.[s.code];
      return ok(x) ? {px: x.px, chg: Number.isFinite(x.chg) ? x.chg : null, when: x.at ? at(x.at) : "<span>직전 거래일 종가</span>"} : null;
    }
    if (s.code === "US10Y") {
      const x = (window.trlUst || {})["10Y"] || window.trlTnx;
      return ok(x) && x.at ? {px: x.px, bp: Number.isFinite(x.bp) ? x.bp : null, when: at(x.at)} : null;
    }
    if (s.code === "HSI" || s.code === "CSI300") {
      const x = (world || []).find((w) => s.code === "HSI" ? w.name === "항셍" : w.name === "CSI300");
      return ok(x) && x.at ? {px: x.px, chg: Number.isFinite(x.chg) ? x.chg : null, when: at(x.at)} : null;
    }
    if (s.code === "USDKRW") {
      const b = brief?.official?.bok?.usdkrw, d = String(b?.date || "");
      return b?.v > 0 && d.length === 8 ? {px: b.v, diff: Number.isFinite(b.chg) ? b.chg : null,
        when: `${+d.slice(4, 6)}/${+d.slice(6)} <span>공식 종가</span>`} : null;
    }
    return null;
  }
  function drawCharts() {
    const card = (s) => {
      if (s.link) return `<div class="nc"><p class="nc-n">${s.n}</p><p class="nc-f"><a href="${s.link}">${s.source}</a></p></div>`;
      if (s.real) {
        const r = brief?.official?.real, nom = brief?.official?.ust?.rates?.["10Y"], md = (d) => String(d || "").slice(5).replace("-", "/");
        if (!r || !Number.isFinite(r.r10)) return `<div class="nc"><p class="nc-n">${s.n}</p><p class="fine">미 재무부 공식 자료 대기</p></div>`;
        const be = Number.isFinite(nom?.v) && brief?.official?.ust?.date === r.date ? nom.v - r.r10 : null;
        return `<div class="nc"><div class="nc-h"><span class="nc-n">${s.n}</span><span class="nc-v">${r.r10.toFixed(2)}%</span>${Number.isFinite(r.bp) ? `<b class="${cls(r.bp)}">${r.bp > 0 ? "+" : ""}${r.bp}bp</b>` : ""}</div>
          <p class="fine">${md(r.date)} 공식 종가 · 5년 ${Number.isFinite(r.r5) ? r.r5.toFixed(2) : "—"}% · 30년 ${Number.isFinite(r.r30) ? r.r30.toFixed(2) : "—"}%</p>
          ${be != null ? `<p class="fine">10년 기대인플레(명목 ${nom.v.toFixed(2)}% − 실질) <b>${be.toFixed(2)}%</b></p>` : ""}
          <p class="nc-f">${esc(r.src || "미 재무부")}</p></div>`;
      }
      if (s.m2) {
        const m = m2Latest();
        if (!m) { m2Load(); return `<div class="nc"><p class="nc-n">💵 ${s.n}</p><p class="fine">미 연준 공식 자료 대기</p></div>`; }
        const ser = (m.series || []).filter((r) => r[1] > 0), W = 160, Hs = 34;
        let spark = "";
        if (ser.length > 2) {
          const lo = Math.min(...ser.map((r) => r[1])), hi = Math.max(...ser.map((r) => r[1])) || 1;
          const pts = ser.map((r, i) => `${(i / (ser.length - 1) * W).toFixed(1)},${(Hs - 2 - (r[1] - lo) / ((hi - lo) || 1) * (Hs - 4)).toFixed(1)}`).join(" ");
          spark = `<svg class="m2-spark" viewBox="0 0 ${W} ${Hs}" role="img" aria-label="최근 ${ser.length}개월"><polyline points="${pts}" fill="none" stroke="var(--navy)" stroke-width="1.6"/></svg>`;
        }
        const pct = (v) => Number.isFinite(v) ? `<b class="${cls(v)}">${v > 0 ? "+" : ""}${v.toFixed(2)}%</b>` : "—";
        return `<div class="nc"><div class="nc-h"><span class="nc-n">💵 ${s.n}</span><span class="nc-v">$${(m.v / 1000).toFixed(2)}조</span></div>
          <p class="fine"><span>${esc(m.date)} 기준</span> · <span>전월 대비</span> ${pct(m.mom)} · <span>전년 대비</span> ${pct(m.yoy)}</p>${spark}
          <p class="nc-f">미 연준 H.6 · 월간(다음 달 넷째 주 발표)</p></div>`;
      }
      if (s.bok) {
        const b = brief?.official?.bok?.base, ym = String(b?.date || "").replace(/^(\d{4})(\d{2})$/, "$1-$2");
        if (!b || !(b.v > 0)) return `<div class="nc"><p class="nc-n">🏛 ${s.n}</p><p class="fine">한국은행 공식 자료 대기</p></div>`;
        const bp = Math.round((b.chg || 0) * 100), move = bp > 0 ? `인상 +${bp}bp` : bp < 0 ? `인하 ${bp}bp` : "동결";
        const fed = fedCardRate(brief?.official?.fed), gap = fed?.hi > 0 ? Math.round((b.v - fed.hi) * 100) : null;
        return `<div class="nc"><div class="nc-h"><span class="nc-n">🏛 ${s.n}</span><span class="nc-v">${b.v.toFixed(2)}%</span></div>
          <p class="fine">${esc(ym)} 기준 · 전월 대비 <b class="${cls(bp)}">${move}</b></p>
          ${gap != null ? `<p class="fine">연준 목표 상단과 차이 ${gap > 0 ? "+" : ""}${gap}bp</p>` : ""}
          <p class="nc-f">한국은행 ECOS 공식 확정치</p></div>`;
      }
      if (s.fed) {
        const f = fedCardRate(brief?.official?.fed), md = (d) => String(d || "").slice(5).replace("-", "/");
        if (!f || !(f.hi > 0)) return `<div class="nc"><p class="nc-n">🏛 ${s.n}</p><p class="fine">연준 공식 자료 대기</p></div>`;
        const move = f.bp > 0 ? `인상 +${f.bp}bp` : f.bp < 0 ? `인하 ${f.bp}bp` : "";
        return `<div class="nc"><div class="nc-h"><span class="nc-n">🏛 ${s.n}</span><span class="nc-v">${f.lo.toFixed(2)}~${f.hi.toFixed(2)}%</span></div>
          ${Number.isFinite(f.effr) ? `<p class="fine">실효금리(EFFR) ${f.effr.toFixed(2)}% · ${md(f.date)} 기준</p>` : ""}
          ${f.changed ? `<p class="fine">마지막 변경 <b class="${cls(f.bp)}">${move}</b> · ${md(f.changed)} 적용</p>` : ""}
          ${f.next_fomc ? `<p class="fine">다음 FOMC 결정 ${md(f.next_fomc.slice(0, 10))} ${f.next_fomc.slice(11)} KST</p>` : ""}
          <p class="nc-f">${esc(f.src || "뉴욕 연준(EFFR)")} · <a href="https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm">연준 공식</a></p></div>`;
      }
      const rows = rowsOf(s.k);
      const latest = rows.at(-1)?.[0];
      const c = rows.filter(([at]) => at >= latest - CARD_HOURS * 3600e3);
      const title = s.n;
      const rate = s.rate ? window.trlUst?.[s.rate] : null;
      const validRate = Number.isFinite(rate?.px) && rate.px > 0;
      const rateValue = validRate ? `<span class="nc-v">${rate.px.toFixed(3)}%</span>` : "";
      const rateChange = validRate && Number.isFinite(rate.bp)
        ? `<b class="${cls(rate.bp)}">${rate.bp > 0 ? "+" : ""}${rate.bp.toFixed(1)}bp</b>` : "";
      const rateTime = rate?.at ? `${md2(rate.at)} ${hm(rate.at)} KST` : "시각 미확인";
      const rateSource = validRate ? `${rateTime}${rate.stale || !rate.at || Date.now() - rate.at > 30 * 60000 ? " · 마지막 시세" : ""} · ` : "";
      const cardStart = `<div class="nc" data-coin="${s.k}" role="button" tabindex="0">`;
      if (c.length < 2) {
        // 12/20 운영자: 주말·휴장에 「시세 대기」로 비우지 말고 마지막 값과 그 시각을 보여 준다(시점 표시 원칙)
        if (s.rate) return `${cardStart}<div class="nc-h"><span class="nc-n">${title}</span>${rateValue}${rateChange}</div><p class="nc-f">${validRate ? rateSource.replace(/ · $/, "") : "분 단위 자료 대기"}</p></div>`;
        const L = cardLast(s);
        if (L) {
          const v = L.px.toLocaleString("ko-KR", {minimumFractionDigits: s.d ?? 2, maximumFractionDigits: s.d ?? 2}) + (s.suf || "");
          const ch = L.bp != null ? `<b class="${cls(L.bp)}">${L.bp > 0 ? "+" : ""}${L.bp.toFixed(1)}bp</b>`
            : L.chg != null ? `<b class="${cls(L.chg)}">${L.chg > 0 ? "+" : ""}${L.chg.toFixed(2)}%</b>`
            : L.diff != null ? `<b class="${cls(L.diff)}">${L.diff > 0 ? "+" : ""}${L.diff.toFixed(1)}</b>` : "";
          return `${cardStart}<div class="nc-h"><span class="nc-n">${title}</span><span class="nc-v">${v}</span>${ch}</div><p class="nc-f">${L.when}</p></div>`;
        }
        return `${cardStart}<p class="nc-n">${title}</p><p class="fine">${["srv:HSI", "srv:CSI300"].includes(s.k) ? "중국·홍콩 장 시세 대기" : s.code === "KOSDAQ" ? "코스닥 시세 대기" : s.k.startsWith("srv:") ? "미국장 시세 대기" : "시세 연결 대기 · 눌러서 차트 열기"}</p></div>`;
      }
      const W = 300, Hh = 76, t0 = c[0][0], t1 = c[c.length - 1][0];
      const vs = c.map((x) => x[1]), lo = Math.min(...vs), hi = Math.max(...vs), rg = hi - lo || 1;
      const X = (t) => Math.max(0, Math.min(W, ((t - t0) / (t1 - t0 || 1)) * W)), Y = (v) => Hh - 6 - ((v - lo) / rg) * (Hh - 12);
      const path = c.map((x, i) => `${i ? "L" : "M"}${X(x[0]).toFixed(1)},${Y(x[1]).toFixed(1)}`).join("");
      const last = vs[vs.length - 1], chg = s.bp ? (last - vs[0]) * 100 : (last / vs[0] - 1) * 100;
      const my = moves.filter((m) => m.asset === s.code && m.end >= t0);
      const twoYear = (window.trlUst || {})["2Y"], tenYear = (window.trlUst || {})["10Y"] || window.trlTnx;
      const spread = s.code === "US10Y" && Number.isFinite(twoYear?.px) && Number.isFinite(tenYear?.px)
        && twoYear.at && tenYear.at && !twoYear.stale && !tenYear.stale
        && Math.abs(twoYear.at - tenYear.at) <= 5 * 60000 && Date.now() - Math.min(twoYear.at, tenYear.at) <= 30 * 60000
        ? ` · 10년−2년 ${Math.round((tenYear.px - twoYear.px) * 100)}bp` : "";
      const zones = my.map((m) => `<rect x="${X(m.start).toFixed(1)}" y="0" width="${Math.max(2, X(m.end) - X(m.start)).toFixed(1)}" height="${Hh}" class="nc-zone ${m.move > 0 ? "up" : "dn"}"/>`).join("");
      const pivotNews = new Set(my.flatMap((m) => m.news || []).filter((ts) => ts >= t0 && ts <= t1));
      const context = dedupe(usIndexNews(s.code, news, Math.max(t0, t1 - 90 * 60000), t1)).slice(0, 4);
      const latestContext = context[0];
      const markers = new Map(context.map((n) => [n.ts, n]));
      for (const ts of pivotNews) markers.set(ts, null);
      const dots = [...markers].map(([ts, item]) => {
        let i = c.findIndex((x) => x[0] > ts); i = i === -1 ? c.length - 1 : Math.max(0, i - 1);
        return `<circle cx="${X(ts).toFixed(1)}" cy="${Y(c[i][1]).toFixed(1)}" r="${item ? 2.6 : 3.2}" ${item ? 'fill="currentColor" opacity="0.65"' : 'class="nc-dot"'}>${item ? `<title>${esc(newsText(item))}</title>` : ""}</circle>`;
      }).join("");
      const line = sel && sel >= t0 && sel <= t1 ? `<line x1="${X(sel).toFixed(1)}" x2="${X(sel).toFixed(1)}" y1="0" y2="${Hh}" class="nc-sel"/>` : "";
      const val = (s.u || "") + last.toLocaleString("ko-KR", { maximumFractionDigits: s.d, minimumFractionDigits: s.d }) + (s.suf || "");
      const chTxt = s.bp ? `<b class="${cls(chg)}">${chg > 0 ? "+" : ""}${chg.toFixed(1)}bp</b>` : pct(chg);
      return `${cardStart.replace(" role=", latestContext ? ` data-context-ts="${latestContext.ts}" role=` : " role=")}<div class="nc-h"><span class="nc-n">${title}</span>${validRate ? rateValue + rateChange : `<span class="nc-v">${val}</span>${chTxt}`}</div>
        <svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" class="nc-svg">${zones}<path d="${path}" class="nc-line ${chg >= 0 ? "up" : "down"}"/>${dots}${line}</svg>
        <p class="nc-f">${my.length ? `변곡점 ${my.length}회 · ` : ""}${s.rate ? rateSource + "분 단위 차트 보기" : `${CARD_HOURS}시간 보기 · 마지막 ${md2(t1)} ${hm(t1)} KST${spread}`}</p></div>`;
    };
    const charts = q("#newsCharts");
    const more = charts.querySelector(".nc-more")?.open ? " open" : "";
    const extraCards = MORE_CARDS.map(card).join("");
    charts.innerHTML = CARDS.map(card).join("") + (compactNewsCharts.matches
      ? `<details class="nc-more" style="grid-column:1/-1"${more}><summary>더 보기 · 원자재·해외 지수·신용 및 금리 참고</summary><div class="nc-grid" style="margin:8px 0 0">${extraCards}</div></details>`
      : extraCards);
  }

  /* ── 📊 변곡점 지수 반응표: 변곡점 구간마다 다른 지수·유가·금·금리가 같은 구간에 얼마나 움직였는지(사실 집계) ── */
  const REACT_COLS = [["나스닥100", "나스닥100"], ["S&P500", "S&P500"], ["코스피200", "코스피200"], ["WTI", "WTI"], ["브렌트", "브렌트"], ["금", "금"], ["미 10년물 금리", "미 10년물"], ["달러인덱스", "달러"], ["VIX", "VIX"], ["비트코인", "비트코인"], ["코스닥", "코스닥"]];
  function drawMoveReact(recent) {
    const box = q("#moveReact"); if (!box) return;
    const seen = new Set(), rows = [];
    for (const m of [...recent].sort((a, b) => b.end - a.end)) {
      const k = m.grp || m.id; if (seen.has(k)) continue; seen.add(k);
      const g = recent.filter((x) => (x.grp || x.id) === k).sort((a, b) => b.ratio - a.ratio)[0];
      const n = (g.items || (g.news || []).map((ts) => news.find((y) => y.ts === ts)).filter(Boolean))[0];
      rows.push({ m: g, n });
      if (rows.length >= 3) break;
    }
    if (!rows.length) { box.hidden = true; return; }
    const cell = (m, name) => {
      const v = m.name === name ? m.move : (m.others || {})[name];
      if (v == null) return `<td class="dim">-</td>`;
      const u = name.includes("금리") ? "bp" : "%";
      const t = `<b class="${cls(v)}">${v > 0 ? "+" : ""}${v}${u}</b>`;
      return m.name === name ? `<td class="mvr-self">${t}</td>` : `<td>${t}</td>`;
    };
    box.hidden = false;
    box.innerHTML = `<p class="fl-gh">📊 변곡점 지수 반응표 <small>최근 1시간</small></p>
      <div class="fl-scroll"><table class="fl-t"><tr><th>구간</th>${REACT_COLS.map(([, h]) => `<th>${h}</th>`).join("")}<th style="text-align:left">같은 시각 뉴스</th></tr>
      ${rows.map(({ m, n }) => `<tr><td class="fl-n">${hm(m.start)}–${hm(m.end)} <small class="dim">${esc(m.name)}${m.kind === "cumulative" ? " 누적" : m.kind === "level" ? " 가격대" : ""}</small></td>${REACT_COLS.map(([k]) => cell(m, k)).join("")}<td class="mvr-n">${n ? `${hm(n.ts)} ${esc(newsText(n).slice(0, 60))}${newsText(n).length > 60 ? "…" : ""}` : `<span class="dim">연결된 뉴스 없음</span>`}</td></tr>`).join("")}
      </table></div>`;
  }

  /* ── 시장을 움직인 순간(변곡점 카드) — 12/20 운영자 "잘 맞지 않으니 통으로 빼자": 화면 칸(#moveList·#moveReact)을 index.html 에서 뺌.
     칸이 없으면 아래 그리기는 바로 끝난다. 변곡점 자료(차트 빨간 점·⚡ 지수 급변 자동 이슈)는 그대로 쓴다. ── */
  function drawMoves() {
    const box = q("#moveList"); if (!box) return;
    const now = Date.now();
    const recent = moves.filter((m) => isRecent(m.end, now, 1));
    drawMoveReact(recent);
    // 같은 순간(시작 6분 안)은 카드 하나로: 평소 대비 배수가 가장 큰 자산이 제목, 나머지는 '함께 움직임'
    const groups = [];
    for (const m of recent) {
      const g = groups.find((x) => x.grp && x.grp === m.grp);
      if (g) g.list.push(m); else groups.push({ grp: m.grp, list: [m] });
    }
    const list = groups.sort((a, b) => Math.max(...b.list.map((m) => m.end)) - Math.max(...a.list.map((m) => m.end))).slice(0, 3);
    if (!list.length) { box.innerHTML = `<p class="empty">최근 1시간 데이터에서 새 변곡점이 확인되지 않았습니다.</p>`; return; }
    const px = (m) => m.unit === "bp" ? `${(+m.from).toFixed(3)}% → ${(+m.to).toFixed(3)}%` : `${(+m.from).toLocaleString("ko-KR", { maximumFractionDigits: 2 })} → ${(+m.to).toLocaleString("ko-KR", { maximumFractionDigits: 2 })}`;
    box.innerHTML = list.map(({ list: ms }) => {
      ms.sort((a, b) => b.ratio - a.ratio);
      const m = ms[0], co = ms.slice(1);
      const nt = noteFor(m);
      const seenTs = new Set(), ns = [];
      for (const x of ms) for (const n of (x.items || (x.news || []).map((ts) => news.find((y) => y.ts === ts)).filter(Boolean))) {
        if (!seenTs.has(n.ts + n.text)) { seenTs.add(n.ts + n.text); ns.push({ ...n, _a: x.name }); }
      }
      ns.sort((a, b) => b.ts - a.ts);
      // 12/5 운영자: 분석 글(시황 분석·증권사 시황)은 원인 뉴스와 따로, 변곡점 1시간 전~4시간 뒤 같은 분야 글을 남긴다(moves.py analysis)
      const seenA = new Set(), as = [];
      for (const x of ms) for (const a of (x.analysis || [])) if (!seenA.has(a.ts + a.text)) { seenA.add(a.ts + a.text); as.push(a); }
      const inGrp = new Set(ms.map((x) => x.name));
      // 11/20 운영자: 같은 구간 반응은 자산별 평소 기준 대비 크기 순(m.rx) — 금리·달러·유가 반응이 묻히지 않게. 1배 이상이면 '동반'
      const rxList = m.rx ? m.rx.filter(([k]) => !inGrp.has(k)).slice(0, 4) : Object.entries(m.others || {}).filter(([k]) => !inGrp.has(k)).slice(0, 4);
      const others = rxList.map(([k, v, r]) => `${esc(k)} <b class="${cls(v)}">${v > 0 ? "+" : ""}${v}${k.includes("금리") ? "bp" : "%"}</b>${r >= 1 ? " <small>동반</small>" : ""}`).join(" · ");
      const a30 = m.after30 == null || m.kind === "level" ? "" : (() => { const v = m.after30, same = (v > 0) === (m.move > 0), big = Math.abs(v) >= Math.abs(m.move) * 0.5;
        return ` · 이후 30분 <b class="${cls(v)}">${v > 0 ? "+" : ""}${v}${m.unit === "bp" ? "bp" : "%"}</b> <small>(${Math.abs(v) < Math.abs(m.move) * 0.15 ? "멈춤" : same ? (big ? "크게 이어짐" : "이어짐") : (big ? "크게 되돌림" : "되돌림")})</small>`; })();
      return `<article class="mv" data-asset="${m.asset}" data-start="${m.start}">
        <div class="mv-h"><span class="mv-a ${m.move > 0 ? "pos" : "neg"}">${m.kind === "level" ? `🎯 ${esc(m.name)} ${m.unit === "bp" ? (+m.level).toFixed(2) + "%" : (m.asset === "WTI" || m.asset === "BRENT" || m.asset === "GOLD" ? "$" : "") + (+m.level).toLocaleString("ko-KR")} ${m.move > 0 ? "위로" : "아래로"}` : `${m.kind === "cumulative" ? "⏱ 누적 " : ""}${esc(m.name)} ${m.move > 0 ? "▲" : "▼"} ${fmtMove(m)}`}</span>
          <span class="mv-t">${hm(m.start)}–${hm(m.end)}${m.session ? ` · ${esc(m.session)}` : ""}</span></div>
        <p class="mv-o">${px(m)}${co.length ? ` · <b>함께 움직임</b> ${co.map((x) => `${x.kind === "level" ? "🎯 " : x.kind === "cumulative" ? "⏱ 누적 " : ""}${esc(x.name)}${x.kind === "level" ? ` ${(+x.level).toLocaleString("ko-KR")} ${x.move > 0 ? "위로" : "아래로"}` : ` <b class="${cls(x.move)}">${fmtMove(x)}</b>`} <small>(${hm(x.start)}–${hm(x.end)}${x.session ? ", " + esc(x.session) : ""})</small>`).join(" · ")}` : ""}</p>
        ${others || a30 ? `<p class="mv-o">${others ? `같은 구간 ${others}` : ""}${others ? a30 : a30.replace(/^ · /, "")}</p>` : ""}
        ${ns.length ? `<ul class="mv-n">${ns.slice(0, 4).map((n) => `<li class="mv-ni" data-ts="${n.ts}" role="button" tabindex="0"><span class="mv-dot"></span><b>${hm(n.ts)}</b> ${n.lang === "en" ? "🌐 " : ""}${esc(newsText(n))} <small>${esc(sourceName(n))}${co.length ? ` · ${esc(n._a)} 쪽` : ""}${n.lag != null ? ` · <b class="mv-lag">${n.lag < 0 ? `움직임 ${-n.lag}분 전` : n.lag === 0 ? "움직임과 같은 분" : `가격이 먼저 움직이고 ${n.lag}분 뒤`}</b>` : ""}</small></li>`).join("")}</ul>`
          : `<p class="mv-none">시작 전 15분부터 확인한 구간에 연결할 관련 뉴스가 없습니다. 원인은 확인되지 않았습니다.</p>`}
        ${as.length ? `<p class="mv-o"><b>📝 이 변곡점을 다룬 분석</b></p><ul class="mv-n">${as.slice(0, 3).map((n) => `<li class="mv-ni" data-ts="${n.ts}" role="button" tabindex="0"><span class="mv-dot"></span><b>${hm(n.ts)}</b> ${esc(newsText(n))} <small>${esc(sourceName(n))}${n.lag != null ? ` · <b class="mv-lag">${n.lag < 0 ? `움직임 ${-n.lag}분 전` : `움직임 ${n.lag}분 뒤`}</b>` : ""}</small></li>`).join("")}</ul>` : ""}
        ${nt ? `<div class="mv-note"><b>💡 ${esc(nt.title)}</b><p>${esc(nt.text)}</p></div>` : ""}
      </article>`;
    }).join("");
  }

  /* ── 해외 지수 ── */
  const asiaTrendIndices = new Set(["TAIEX", "^N225", "998405.T"]);
  const europeIndices = new Map([
    ["^GDAXI", ["독일", "DAX"]],
    ["^FCHI", ["프랑스", "CAC 40"]],
    ["^STOXX50E", ["유럽", "유로스톡스 50"]],
  ]);
  let asiaQuotes = [];
  async function loadMarketCredit() {
    try {
      const url = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/quotes/kr-credit.json";
      const response = await fetch(url + "?t=" + Math.floor(Date.now() / 60000), {
        cache: "no-store", signal: AbortSignal.timeout(8000)
      });
      if (response.ok) {
        renderMarketCredit(await response.json());
        return;
      }
    } catch { /* Keep a previously rendered snapshot. */ }
    if (!document.querySelector("#marketCreditData table")) renderMarketCredit(null);
  }
  async function loadAsiaQuotes() {
    try {
      const url = "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/quotes/asia-quotes.json";
      const response = await fetch(url + "?t=" + Math.floor(Date.now() / 60000), {
        cache: "no-store", signal: AbortSignal.timeout(8000)
      });
      if (!response.ok) return;
      const rows = await response.json();
      if (!Array.isArray(rows)) return;
      asiaQuotes = rows.filter((row) => (asiaTrendIndices.has(row?.sym) || /^(?:\d{4}|\d{3}[A-Z])\.T$/.test(row?.sym) || /^\d{4,6}[A-Z]?\.TW$/.test(row?.sym)) &&
        [row.px, row.chg, row.at].every(Number.isFinite) && row.px > 0);
      drawWorld();
      drawChan();
    } catch { /* Keep the last successful snapshot. */ }
  }
  // 12/15 운영자 "대만·일본·중국 한국장 보면서 바로": 서버 /asia(15초 저장)를 장중 15초마다 — 원천 체결 시각·지연을 그대로 표시
  let asiaRt = [];
  const ASIA_RT = new Set(["TAIEX", "^N225", "000001.SS", "000300.SS", "^HSI"]);
  async function loadAsiaRt(force) {
    const base = window.trlRtUrl;
    if (!base) return;
    const k = kst(Date.now()), hmK = k.getHours() * 100 + k.getMinutes();
    if (!force && (k.getDay() === 0 || k.getDay() === 6 || hmK < 855 || hmK >= 1710)) return;
    try {
      const r = await fetch(`${base}/asia`, { mode: "cors", signal: AbortSignal.timeout(8000) });
      if (!r.ok) return;
      const j = await r.json();
      asiaRt = (j.rows || []).filter((w) => ASIA_RT.has(w?.sym) && [w.px, w.chg, w.at].every(Number.isFinite) && w.px > 0);
      drawWorld();
    } catch { /* 다음 회차에 다시 */ }
  }
  function asiaRtStamp(w) {
    const t = hm(w.at) + " KST";
    const lagMin = Math.round((Date.now() - w.at) / 60000);
    if (w.session === "장중") return lagMin >= 3 ? `${t} 체결 · ${lagMin}분 지연` : `${t} 체결 · 장중`;
    if (w.session === "점심 휴장") return `${t} 체결 · 점심 휴장`;
    if (w.session === "장 마감") return `${t} 체결 · 장 마감`;
    return `${t} 마지막 체결 · ${w.session === "장 전" ? "장 전" : "휴장"}`;
  }
  function worldQuotes() {
    const rows = new Map(world.filter((w) => w.sym !== "GC=F").map((w) => [w.sym, w]));
    for (const row of asiaRt) {
      const prior = rows.get(row.sym);
      if (!prior || row.at >= prior.at) rows.set(row.sym, {...(prior || {}), ...row, trend: prior?.trend,
        rebound: row.low > 0 ? Math.round((row.px / row.low - 1) * 1e4) / 100 : prior?.rebound});
    }
    for (const row of asiaQuotes) {
      const prior = rows.get(row.sym);
      if (prior?.rt && prior.at >= row.at) { if (!prior.trend && row.trend) rows.set(row.sym, {...prior, trend: row.trend}); if (row.sym === "TAIEX") rows.delete("xyz:EWT"); continue; }
      if (!prior || row.at > prior.at) rows.set(row.sym, {...row, trend: row.trend || prior?.trend});
      else if (row.at === prior.at && !prior.trend) rows.set(row.sym, row);
      else if (!prior.trend && row.trend) rows.set(row.sym, {...prior, trend: row.trend});
      if (row.sym === "TAIEX") rows.delete("xyz:EWT");
    }
    return [...rows.values()];
  }
  function worldQuoteStamp(w) {
    if (w.live) return "24시간 거래";
    if (w.rt) return asiaRtStamp(w);
    const time = hm(w.at) + " KST";
    if (w.sym === "TAIEX" && w.day) {
      if (!w.intraday) return w.day + " 공식 종가 · TWSE";
      const current = taiwanIntradayCurrent(w.at);
      return w.day + " " + time + (current ? " 장중" : " 마지막 장중값") + " · TWSE";
    }
    const zone = {"^N225": "Asia/Tokyo", "000001.SS": "Asia/Shanghai", "000300.SS": "Asia/Shanghai",
      "^HSI": "Asia/Hong_Kong", "^GDAXI": "Europe/Berlin", "^FCHI": "Europe/Paris", "^STOXX50E": "Europe/Paris"}[w.sym];
    const day = new Intl.DateTimeFormat("sv-SE", {timeZone: zone || "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit"}).format(w.at);
    return day + " 현지 · " + time + " 기준" + (w.stale ? " · 마지막 수신" : "");
  }
  function taiwanIntradayCurrent(at, now = Date.now()) {
    if (!Number.isFinite(at) || now - at < 0 || now - at > 900000) return false;
    const local = new Date(at + 8 * 3600e3);
    const end = Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate(), 5, 30);
    return now < end;
  }
  function drawMarketFlows() {
    const box = q("#marketFlows");
    if (!box) return;
    const nh = s7?.frgn_turn;
    const cash = s7?.kospi;
    const cashDay = String(cash?.flow_day || "").replace(/^(\d{4})(\d{2})(\d{2})$/, "$1-$2-$3");
    const day = kstDay(Date.now());
    const dated = (value) => /^\d{4}-\d{2}-\d{2}$/.test(value || "");
    const line = (key, label, fallback) => {
      const intraday = nh?.day === day && nh[key]?.hour ? {...nh[key], day: nh.day} : null;
      const daily = nh?.daily?.[key];
      const data = (key === "naver" || key === "kosdaq") ? fallback : daily?.day === day ? daily : intraday || daily || fallback;
      const late = key === "kospi_nxt" || key === "kospi_all";      // 넥스트레이드는 20:00 마감 → 20:07경 확정
      const stamp = key === "kosdaq" ? (data?.day ? data.day + (data.hour ? " · " + data.hour + " KST 조회" : "") : "집계 대기")
        : data && data === daily ? (daily.day === day ? (late ? "20:07경 KST" : "16:07경 KST") : `${daily.day} 마감`)
        : data?.hour ? data.hour + " KST" : "—";
      const basis = dated(data?.day) ? data.day + (data === daily ? " 종가 기준 최종 집계" : data === intraday ? " 장중 잠정 집계" : key === "naver" ? " 네이버 장후 조회 · 거래소 범위 미확인" : "") : "집계 확인 중";
      const amount = (value) => dated(data?.day) && Number.isFinite(value)
        ? '<b class="' + cls(value) + '">' + (value > 0 ? "+" : "") + value.toLocaleString("ko-KR", {maximumFractionDigits: 2}) + '</b>'
        : '<span class="dim">—</span>';
      const contracts = (value) => key !== "fut" ? "" : '<br><small class="dim">' + (
        dated(data?.day) && Number.isSafeInteger(value)
          ? '<b class="' + cls(value) + '">' + (value > 0 ? "+" : "") + value.toLocaleString("ko-KR") + '계약</b>'
          : "수량 응답 대기") + '</small>';
      // 12/5 운영자: 증권사 앱 숫자와 다르다 → 집계 범위(KRX만·넥장 제외)와 단계(최종·잠정)를 숫자 옆에 바로 보이게
      const scope = key === "fut" ? "KRX 파생시장" : key === "kospi_nxt" ? "넥장(NXT)만" : key === "kospi_all" ? "KRX+NXT 통합 · 증권사 앱 기준"
        : key === "naver" || key === "kosdaq" || (data && data === fallback) ? "네이버 · 거래소 범위 미확인" : "KRX만 · 넥장(NXT) 제외";
      const phase = key === "kosdaq" && data ? (kdBefore ? "개장 전" : data.day < day ? "이전 거래일" : s7?.open && kdAt && Date.now() - kdAt > 300000 ? "갱신 지연" : s7?.open && kdAt ? "장중 잠정" : "") : data && data === daily ? "최종 집계" : data && data === intraday ? "장중 잠정" : "";
      const scopeTag = dated(data?.day) ? '<br><small class="fl-basis"><span>' + esc(scope) + '</span>' + (phase ? ' · <span>' + esc(phase) + '</span>' : '') + '</small>' : '';
      return '<tr><th scope="row">' + label + '<br><small class="dim" title="' + esc(basis) + '">' + esc(stamp) + '</small>' + scopeTag + '</th><td>' + amount(data?.val) + contracts(data?.frgn_qty) + '</td><td>' + amount(data?.org) + contracts(data?.org_qty) + '</td><td>' + amount(data?.ind) + '</td></tr>';   // 12/5 운영자: 외국인·기관·개인 순
    };
    const fallback = dated(cashDay) ? {day: cashDay, val: cash.frgn, org: cash.org, ind: cash.ind} : null;
    const afterNxt = (row) => {
      const observed = row?.flow_at, day = kstDay(Date.now());
      if (!Number.isFinite(observed) || kstDay(observed) !== day || hm(observed) < "20:00" ||
          String(row.flow_day).replace(/-/g, "") !== day.replace(/-/g, "") ||
          !Number.isFinite(row.frgn) || !Number.isFinite(row.org)) return null;
      return {day, hour: hm(observed), val: row.frgn, org: row.org, ind: row.ind};
    };
    const cashAfter = afterNxt(cash);
    const kd = s7?.kosdaq;
    const kdDay = String(kd?.flow_day || "").replace(/^(\d{4})(\d{2})(\d{2})$/, "$1-$2-$3");
    const kdAt = Number.isFinite(kd?.flow_at) && kd.flow_at > 0 && kd.flow_at <= Date.now() ? kd.flow_at : null;
    const kdFlow = dated(kdDay) && kdDay <= day ? {
      day: kdDay, hour: kdAt ? (kstDay(kdAt) === kdDay ? "" : kstDay(kdAt) + " ") + hm(kdAt) : "",
      val: kd.frgn, org: kd.org, ind: kd.ind
    } : null;
    // 12/30: 개장 전에는 오늘 날짜의 0·0·0 이 온다 → '0'이 아니라 '—'(개장 전)
    const kdBefore = kdFlow && kdFlow.day === day && !kdFlow.val && !kdFlow.org && !kdFlow.ind && typeof s7PreOpen === "function" && s7PreOpen(s7);
    if (kdBefore) { kdFlow.val = kdFlow.org = kdFlow.ind = null; }
    // 12/5: KRX 확정과 같은 거래일의 넥장·통합이 있을 때만 두 줄을 더한다(날짜 섞임 방지)
    const nxtRows = nh?.daily?.kospi_all && nh.daily.kospi_all.day === nh?.daily?.kospi?.day && nh.daily.kospi_nxt?.day === nh.daily.kospi.day;
    box.innerHTML = '<div class="fl-scroll"><table class="fl-t"><thead><tr><th scope="col">국내 수급 · 순매수(억 원)</th><th scope="col">외국인</th><th scope="col">기관</th><th scope="col">개인</th></tr></thead><tbody>'
      + line("kospi", "코스피 현물", fallback)
      + line("kosdaq", afterNxt(kd) ? "코스닥 현물 · 장후 재조회" : "코스닥 현물", kdFlow)
      + (nxtRows ? line("kospi_nxt", "코스피 현물 · 넥장", null) + line("kospi_all", "코스피 현물 · 통합", null) : "")
      + line("fut", "코스피200 선물", null)
      + (cashAfter ? line("naver", "코스피 현물 · 장후 재조회", cashAfter) : "")
      + '</tbody></table></div>'
      + '<p class="fl-note">' + (nxtRows ? '통합 = KRX + 넥스트레이드(NXT). 증권사 앱의 코스피 투자자별 숫자와 같은 기준입니다.' : 'KRX만 집계한 금액은 넥스트레이드(NXT)를 포함한 통합 수치와 다를 수 있습니다.') + '</p>'
     ;
  }

  function treasurySpreadTurns(rows) {
    const extreme = (start, end, direction) => rows.reduce((best, [day, value], index) =>
      day >= start && day <= end && (!best || direction * (value - best.value) > 0)
        ? {day, value, index} : best, null);
    const shallow = extreme("2019-08-01", "2019-09-30", -1);
    const steep = extreme("2020-04-01", "2021-12-31", 1);
    const deep = extreme("2022-06-01", "2024-07-31", -1);
    const exit = rows.findIndex(([day, value], i) => day >= "2024-08-01" && day <= "2024-10-31" &&
      value > 0 && rows[i - 1]?.[1] <= 0 && rows.slice(i, i + 10).length === 10 &&
      rows.slice(i, i + 10).every(([, next]) => next > 0));
    return [
      shallow?.value < 0 && {...shallow, title: "2019년 단기 역전", note: "2년물이 잠시 10년물을 웃돌았습니다. 0선 근처에서 시작된 역전이라 지속 여부가 중요했던 구간입니다."},
      steep && {...steep, title: "2020~2021년 금리차 확대", note: "팬데믹 이후 정책금리가 낮게 유지된 시기에 장단기 금리차가 넓어졌습니다."},
      deep?.value < 0 && {...deep, title: "2022~2024년 역전 심화", note: "연준의 금리 인상 국면에 2년물이 10년물을 크게 웃돌았습니다. 표시한 값은 이 구간의 최저점입니다."},
      exit >= 0 && {day: rows[exit][0], value: rows[exit][1], index: exit, title: "2024년 역전 해소", note: "금리차가 양수로 돌아선 뒤 10거래일 동안 양수를 유지한 시작점입니다. 같은 해 9월 연준은 기준금리를 인하했습니다."}
    ].filter(Boolean);
  }

  let treasurySpreadHistory = [], treasuryEquityHistory = [], treasuryKospiHistory = [];
  async function loadTreasurySpreadHistory() {
    try {
      const sources = ["data/treasury-spread-history.json", "data/treasury-equity-history.json", "data/treasury-kospi-history.json"];
      const [spread, equity, kospi] = await Promise.allSettled(sources.map(async (url) => {
        const response = await fetch(url, {signal: AbortSignal.timeout(8000)});
        if (!response.ok) throw Error("Historical observations unavailable");
        return response.json();
      }));
      if (Array.isArray(spread.value)) treasurySpreadHistory = spread.value;
      if (Array.isArray(equity.value)) treasuryEquityHistory = equity.value;
      if (Array.isArray(kospi.value)) treasuryKospiHistory = kospi.value;   // 12/11 운영자: 금리차에 코스피도
      drawTreasurySpread();
    } catch { /* The live feed remains available. */ }
  }

  function drawTreasurySpread() {
    const box = q("#treasurySpread");
    if (!box) return;
    const live = window.trlUst?.spread_10y || [];
    const observations = new Map([...treasurySpreadHistory, ...live].filter(([day, value]) =>
      /^\d{4}-\d{2}-\d{2}$/.test(day) && Number.isFinite(value)));
    const sorted = [...observations].sort(([a], [b]) => a.localeCompare(b));
    const cutoff = "2019-01-01";   // 12/14 운영자 "2019년경부터 — 1번(2019년 단기 역전)부터 잘 보이게"(기존: 최근 10년)
    const rows = sorted.filter(([day]) => day >= cutoff);
    const title = "미국 국채 10년−2년 금리차";
    if (!rows.length) {
      box.innerHTML = `<p class="tick-group">${title}</p><p class="fine">장기 일별 금리차 자료 확인 중</p>`;
      return;
    }
    const turns = treasurySpreadTurns(rows);
    const values = rows.map(([, value]) => value);
    const low = Math.min(0, ...values), high = Math.max(0, ...values);
    const pad = Math.max(5, (high - low) * 0.1);
    const firstAt = Date.parse(rows[0][0]), elapsed = Date.parse(rows.at(-1)[0]) - firstAt || 1;
    const xDate = (day) => 45 + 541 * (Date.parse(day) - firstAt) / elapsed;
    const x = (i) => xDate(rows[i][0]);
    const equityMap = new Map([...treasuryEquityHistory, ...(window.trlUst?.equity_10y || [])].map((r) => [r[0], r]));
    const equity = [...equityMap.values()].sort((a, b) => a[0].localeCompare(b[0])).filter(([day, nasdaq, sp]) =>
      day >= rows[0][0] && day <= rows.at(-1)[0] && nasdaq > 0 && sp > 0);
    const startEquity = equity[0];
    const equitySeries = startEquity ? [
      {name: "나스닥 종합", color: "#a14914", points: equity.map(([d, n]) => [d, n / startEquity[1] * 100])},
      {name: "S&P 500", color: "#087e79", points: equity.map(([d, , sp]) => [d, sp / startEquity[2] * 100])}
    ] : [];
    // 12/11 운영자 "금리차에 코스피도": 같은 시작일(첫 지수 종가) = 100 으로 맞춘 코스피 일별 종가(한국 거래일)
    const kospi = [...new Map([...treasuryKospiHistory, ...(window.trlUst?.kospi_10y || [])].map((r) => [r[0], r])).values()]
      .filter(([d, v]) => /^\d{4}-\d{2}-\d{2}$/.test(d) && v > 0 && d >= (startEquity ? startEquity[0] : rows[0][0]) && d <= rows.at(-1)[0])
      .sort((a, b) => a[0].localeCompare(b[0]));
    if (startEquity && kospi.length) equitySeries.push({name: "코스피", color: "#6d4bb3", width: 0.9, points: kospi.map(([d, v]) => [d, v / kospi[0][1] * 100])});
    const equityTop = Math.max(100, ...equitySeries.flatMap((line) => line.points.map(([, v]) => v)));
    const equityTick = Math.max(25, Math.ceil(equityTop / 400) * 25);
    const equityMax = Math.ceil(equityTop / equityTick) * equityTick;
    const yEquity = (v) => 160 - v / equityMax * 150;
    const legend = equitySeries.length ? `<p class="fine"><b>— 금리차</b> (왼쪽 bp)${equitySeries.map((line) =>
      ` · <b style="color:${line.color}">— ${line.name}</b>`).join("")} (오른쪽, ${startEquity[0]} 종가 = 100 · ${equity.at(-1)[0]} 종가까지)</p>` : "";
    const y = (value) => 10 + (high + pad - value) / (high - low + 2 * pad) * 150;
    const last = rows.length - 1, [day, value] = rows[last];
    const signed = (n) => (n > 0 ? "+" : "") + n.toLocaleString("ko-KR", {maximumFractionDigits: 1});
    const years = rows.map(([d], i) => [d.slice(0, 4), i]).filter(([yr, i]) =>
      i === 0 || (yr !== rows[i - 1][0].slice(0, 4) && x(i) - x(0) > 28));   // 2019년부터라 해마다 표시
    const markers = turns.map(({day, value, index, title}, i) =>
      `<g><title>${day} · ${title} · ${signed(value)}bp</title><circle cx="${x(index)}" cy="${y(value)}" r="5" fill="currentColor"/><text x="${x(index)}" y="${y(value) - 9}" fill="currentColor" font-size="12" text-anchor="middle">${i + 1}</text></g>`).join("");
    const notes = turns.length ? `<ol class="fine">${turns.map(({day, value, title, note}, i) =>
      `<li><b>${title} · ${signed(value)}bp</b> <small>(${day}${i ? ` · 직전 변곡점 대비 ${signed(value - turns[i - 1].value)}bp` : ""})</small> ${note}</li>`).join("")}</ol>` : "";
    box.innerHTML = `<p class="tick-group">${title} <strong>${signed(value)}bp</strong> <small>${day}</small></p>
      <svg viewBox="0 0 640 184" role="img" aria-label="미국 국채 10년−2년 금리차, 나스닥 종합, S&P 500, 코스피 장기 일별 비교" style="display:block;width:100%;max-width:820px;color:var(--navy)">
        <line x1="45" x2="586" y1="${y(0)}" y2="${y(0)}" stroke="currentColor" stroke-opacity=".4" stroke-dasharray="4 4"/>
        ${[...new Set([0, low, high])].map((v) => `<text x="3" y="${y(v) + 3}" fill="currentColor" font-size="10">${signed(v)}bp</text>`).join("")}
        <polyline points="${values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ")}" stroke="currentColor" stroke-width="2.1" fill="none"/>
        ${equitySeries.map((line) => `<polyline points="${line.points.map(([d, v]) => `${xDate(d).toFixed(1)},${yEquity(v).toFixed(1)}`).join(" ")}" stroke="${line.color}" stroke-width="${line.width || 1.35}" fill="none"/>`).join("")}
        ${equitySeries.length ? [0, equityMax / 2, equityMax].map((v) => `<text x="595" y="${yEquity(v) + 3}" font-size="10" fill="currentColor">${v}</text>`).join("") : ""}
        ${markers}<circle cx="${x(last)}" cy="${y(value)}" r="3" fill="currentColor"/>
        ${years.map(([year, i]) => `<text x="${x(i)}" y="177" fill="currentColor" font-size="10" text-anchor="middle">${year}</text>`).join("")}
      </svg>${legend}${notes}<p class="fine"><a href="https://fred.stlouisfed.org/series/T10Y2Y">금리차</a> · <a href="https://fred.stlouisfed.org/series/NASDAQCOM">나스닥 종합</a> · <a href="https://fred.stlouisfed.org/series/SP500">S&amp;P 500</a> · 코스피(야후 ^KS11 일별 종가) · <a href="https://www.federalreserve.gov/monetarypolicy/openmarket.htm">연준 기준금리 이력</a></p>`;
  }

  function drawWorld() {
    const box = q("#worldGrid"), europe = q("#europeGrid");
    if (!box || !europe) return;
    const rows = worldQuotes();
    const europeRows = new Map(rows.filter((w) => europeIndices.has(w.sym) && !w.live &&
      Number.isFinite(w.px) && w.px > 0 && Number.isFinite(w.chg) && Number.isFinite(w.at))
      .map((w) => [w.sym, w]));
    const card = (w) => {
      return `<div class="tick"><p class="t-name">${esc(w.region)} · ${esc(w.name)}</p><p class="t-px">${w.px.toLocaleString("ko-KR", { maximumFractionDigits: 2 })}</p>
        <p class="t-ch ${cls(w.chg)}">${w.chg > 0 ? "▲" : w.chg < 0 ? "▼" : ""} ${w.chg > 0 ? "+" : ""}${w.chg.toFixed(2)}%</p>
        ${w.low != null && w.rebound != null ? `<p class="fine">장중 저점 ${w.low.toLocaleString("ko-KR")} · 저점 대비 +${w.rebound.toFixed(2)}%</p>` : ""}
        <p class="fine" style="margin:2px 0 0">${esc(worldQuoteStamp(w))}</p></div>`;
    };
    europe.innerHTML = [...europeIndices].map(([sym, [region, name]]) => {
      const row = europeRows.get(sym);
      return row ? card({...row, region, name}) :
        `<div class="tick"><p class="t-name">${region} · ${name}</p><p class="fine">시세 수신 대기</p></div>`;
    }).join("");
    box.innerHTML = rows.filter((w) => !europeIndices.has(w.sym) &&
      !asiaTrendIndices.has(w.sym) && !/\.(T|TW)$/.test(w.sym)).map(card).join("");
  }

  /* ── 🔥 화제 종목(종목군): 한 칸에서 번갈아 보이기 ── */
  let spotIdx = 0, spotActive = null, memOpen = null;   // memOpen: "종목군id:심볼"
  // 하이퍼리퀴드에서 1분봉을 볼 수 있는 종목(그 외는 차트 버튼 대신 정규장 수치만)
  const HL_SYMS = new Set(["LITE", "CRWV", "NBIS", "IREN", "AAOI", "GLW", "INTC", "NVDA", "AMD", "MU", "TSM", "TSLA", "SPCX", "META", "MSFT", "GOOGL", "AMZN", "AAPL", "ORCL", "PLTR", "AVGO", "ARM", "MRVL", "QCOM", "LRCX", "AMAT", "ASML", "SMH", "SOXL", "COIN", "HOOD", "NFLX", "NET", "CRWD", "DELL", "IBM", "WDC", "SNDK", "GEV", "BE", "MAGS", "URNM", "XLE", "LLY", "RKLB", "MSTR", "CRCL", "BMNR", "RIVN", "HIMS", "MRNA", "CVX", "NOW", "SKHX", "SMSN"]);
  function spotCard(s) {
    let rx; try { rx = new RegExp(s.kw || s.name, "i"); } catch { rx = /$^/; }
    const rel = news.filter((n) => rx.test(n.text + " " + (n.orig || "") + " " + (n.sub || "")));
    const today = rel.filter((n) => Date.now() - n.ts < 24 * 3600e3).length;
    const mem = s.members || [];
    const head = s.avg ? `<span class="spot-px">평균</span><b class="${cls(s.chg)}">${s.chg > 0 ? "+" : ""}${(+s.chg).toFixed(2)}%</b>`
      : s.px ? `<span class="spot-px">$${(+s.px).toLocaleString("ko-KR", { maximumFractionDigits: 2 })}</span><b class="${cls(s.chg)}">${s.chg > 0 ? "+" : ""}${(+s.chg).toFixed(2)}%</b>` : "";
    return `<article class="spot">
      <div class="spot-top">${s.kind ? `<span class="spot-k">${esc(s.kind)}</span>` : ""}<b class="spot-n">${esc(s.name)}</b><span class="spot-m">${esc(s.market || "")} · ${esc(s.since || "")}부터</span>${head}</div>
      ${s.reason ? `<p class="spot-r">${esc(s.reason)}</p>` : ""}
      ${mem.length ? memBlock(s, mem) : ""}
      <p class="spot-c">최근 24시간 관련 속보 <b>${today}건</b></p>
      ${rel.length ? `<ul class="spot-news">${rel.slice(0, 3).map((n) => `<li><b>${hm(n.ts)}</b> ${n.pivot ? "🔴 " : ""}${esc(newsText(n))}</li>`).join("")}</ul>` : ""}
      <div class="spot-btns">${s.hl ? `<button class="btn btn-gold btn-sm" data-spot-chart="${esc(s.hl)}" data-spot-name="${esc(mem.length ? mem.find((m) => "xyz:" + m.sym === s.hl)?.name || s.name : s.name)}">1분봉 차트</button>` : ""}
        <button class="btn btn-ghost-dark btn-sm" data-spot-kw="${esc(s.kw || s.name)}" data-spot-name="${esc(s.name)}">관련 속보 보기</button></div>
    </article>`;
  }
  // 통화별 가격 표시(지수는 숫자만)
  const money = (m) => {
    const v = (+m.px).toLocaleString("ko-KR", { maximumFractionDigits: m.cur === "KRW" ? 0 : 2 });
    if ((m.sym || "").startsWith("^")) return v;
    return m.cur === "KRW" ? v + "원" : m.cur === "JPY" ? "¥" + v : "$" + v;
  };
  // 종목군 구성 종목: 이름 버튼만 → 누르면 그 종목 상세
  function memBlock(s, mem) {
    const key = (m) => `${s.id}:${m.sym}`;
    const open = mem.find((m) => memOpen === key(m));
    const btns = mem.map((m) => `<button class="mem-b${open === m ? " on" : ""}" data-mem="${esc(key(m))}">${esc(m.name)}</button>`).join("");
    let detail = "";
    if (open) {
      let rx; try { rx = new RegExp(`${open.name}|\\b${open.sym}\\b`, "i"); } catch { rx = /$^/; }
      const rel = news.filter((n) => rx.test(n.text + " " + (n.orig || "") + " " + (n.sub || ""))).slice(0, 4);
      detail = `<div class="mem-d">
        <div class="mem-h"><b>${esc(open.name)}</b> <small>${esc(open.sym)}</small>
          <span class="mem-px">${money(open)}</span>
          <b class="${cls(open.chg)}">${open.chg > 0 ? "+" : ""}${open.chg.toFixed(2)}%</b>${open.stale ? `<em class="stale">전일 종가 기준</em>` : ""}
          ${open.to3m != null ? `<span class="dim">3개월 고점 대비 ${open.to3m > 0 ? "+" : ""}${open.to3m}%</span>` : ""}</div>
        ${rel.length ? `<ul class="spot-news">${rel.map((n) => `<li><b>${hm(n.ts)}</b> ${n.pivot ? "🔴 " : ""}${esc(newsText(n))} <small class="dim">${esc(sourceName(n))}</small></li>`).join("")}</ul>` : `<p class="dim" style="margin:4px 0">최근 관련 속보가 없습니다.</p>`}
        <div class="spot-btns">${HL_SYMS.has(open.sym) ? `<button class="btn btn-gold btn-sm" data-spot-chart="xyz:${esc(open.sym)}" data-spot-name="${esc(open.name)}">${esc(open.name)} 1분봉</button>` : ""}
          <button class="btn btn-ghost-dark btn-sm" data-mem="${esc(key(open))}">접기</button></div>
      </div>`;
    }
    return `<div class="mem-bar"><span class="mem-l">구성 종목</span>${btns}</div>${detail}`;
  }

  function drawSpot() { /* 종목군은 주도 섹터에 통합한다. */ }

  /* ── 섹터: 처음엔 '섹터 이름 + 평균'만 한 줄로, 누르면 그 섹터 종목 등락이 펼쳐진다 ── */
  let openSector = null;
  // 📈 섹터 모멘텀(국내): 4개 지표 순위 기반, 수급 미반영 — 섹터 단위만 공개
  function momHtml(m, compact) {
    const list = (m && m.sectors) || [];
    if (!list.length) return "";
    const bar = (v) => `<span class="mm-bar"><i style="width:${Math.max(2, Math.min(100, v))}%"></i></span>`;
    // 12/20 운영자: 1위가 맨 위(점수 순) · 순위가 바뀌면 직전 순위 대비 ▲▼(다음 변동까지 유지)
    const mv = (s) => !("prev_rank" in s) ? "" : s.prev_rank == null ? ` <small class="mm-mv">NEW</small>`
      : s.prev_rank > s.rank ? ` <small class="mm-mv up">▲${s.prev_rank - s.rank}</small>` : s.prev_rank < s.rank ? ` <small class="mm-mv down">▼${s.rank - s.prev_rank}</small>` : "";
    const rows = list.slice().sort((a, b) => (a.rank || 99) - (b.rank || 99)).map((s, i) => `<li><b class="mm-rk" title="점수 순위">${s.rank ? s.rank + "위" : i + 1}${mv(s)}</b><span class="mm-n">${s.name === "trlab AI" ? "🤖 " : s.us ? "🇺🇸 " : ""}${esc(s.name)}${s.name === "trlab AI" ? ` <small class="dim">자체 구성</small>` : ""}</span>${bar(s.momentum)}<b class="mm-v">${s.momentum.toFixed(0)}</b>
      </li>`).join("");   // 12/20 운영자: 섹터 줄 아래 세부 수치(중앙값·확산도·상승%·거래대금 가속도·상대강도) 설명은 그리지 않는다 — 점수 막대만
    const st = m.at ? `${hm(m.at)} 기준${m.open ? "" : " · 장 마감·개장 전(전일 값 포함)"}${m.late ? ` · <b class="h-warn">지연 ${m.late}/${m.n}종목</b>` : ""}` : "";
    const usd = m.us_day ? ` · 🇺🇸 미국 ${+m.us_day.slice(5, 7)}/${+m.us_day.slice(8, 10)} 정규장` : "";
    return `<div class="mm"><p class="mm-h">📈 섹터 모멘텀 <small>${st}${usd}</small></p><ol class="mm-l">${rows}</ol>
      ${list.some((s) => s.name === "trlab AI") && !compact ? `<p class="fine">🤖 trlab AI는 이 사이트가 직접 묶은 섹터이며 ETF가 아닙니다.</p>` : ""}
      ${compact ? "" : `${methodNote("momentum", "점수 기준 보기", "거래대금 가속도·상대강도·5일선·신고가 근접을 비교합니다. 수급은 점수에 포함되지 않습니다.")}`}</div>`;
  }
  // 🔬 SOXL · KORU 한눈에: 가격 한 줄 + 상태 배지(5일선·20일선·연속 양봉·운영자 가격대) + 20일 범위 막대 + 기초지수 한 줄
  const md2 = (ms) => { const d = kst(ms); return `${d.getMonth() + 1}/${d.getDate()}`; };
  function levCard(x, level, checkedAt) {
    const $$ = (v) => v == null ? "-" : "$" + (+v).toFixed(2);
    const pc = (v) => v == null ? "-" : `${v > 0 ? "+" : ""}${(+v).toFixed(1)}%`;
    if (!x || x.err || x.px == null) return `<div class="lc"><b>${esc((x && x.sym) || "")}</b> <span class="dim">시세를 받지 못함</span></div>`;
    const e = x.ext;
    const active = usExtendedLive(e, x.at);
    const price = active ? e.px : x.px, change = active ? e.chg : x.chg;
    const queried = e && (e.checked_at || checkedAt);
    const nhRegular = x.nhRegular;
    const sourceTime = (quote) => {
      const time = String(quote?.source_time || "");
      const date = String(quote?.source_date || "");
      return /^\d{8}$/.test(date) && /^\d{6}$/.test(time)
        ? `${date.slice(4,6)}/${date.slice(6)} ${time.slice(0,2)}:${time.slice(2,4)}:${time.slice(4)} (증권사 원천)`
        : "원천 시각 확인 불가";
    };
    const regularLine = nhRegular ? `<p class="lc-f">NH 정규장 ${$$(nhRegular.px)} · ${sourceTime(nhRegular)}</p>` : "";
    const queryLabel = queried ? `${new Date(queried).toLocaleString(marketLocale, { timeZone: "Asia/Seoul" })} 한국 시간 조회` : "조회 시각 확인 불가";
    const label = active ? `${usSess(e)}${e.at ? ` · ${hm(e.at)} KST` : ""}` : `${+x.day.slice(5, 7)}/${+x.day.slice(8, 10)} ${x.open ? "장중" : "마감"}`;
    const chip = (ok, t) => `<span class="lc-c ${ok ? "on" : "off"}">${ok ? "▲" : "▼"} ${t}</span>`;
    const C = [chip(x.over_ma5, `5일선 ${x.over_ma5 ? "위" : "아래"} ${pc(x.vs_ma5)}`)];
    if (x.ma20 != null) C.push(chip(x.over_ma20, `20일선 ${x.over_ma20 ? "위" : "아래"} ${pc(x.vs_ma20)}`));
    C.push(`<span class="lc-c ${x.three ? "on" : "mid"}">${x.three ? "적삼병 조건" + (x.open ? " 진행 중" : " 충족") : `연속 양봉 ${x.bull ? x.streak : 0}일`}</span>`);
    if (level) { const d = (x.px / level - 1) * 100; C.push(`<span class="lc-c ${Math.abs(d) < 0.15 ? "mid" : d > 0 ? "on" : "off"}">가격대 $${level} ${Math.abs(d) < 0.15 ? "부근" : d > 0 ? "위" : "아래"}</span>`); }
    let bar = "";
    if (x.hi20 != null && x.lo20 != null && x.hi20 > x.lo20) {
      const pos = Math.max(0, Math.min(100, (x.px - x.lo20) / (x.hi20 - x.lo20) * 100));
      bar = `<div class="lc-r"><small>20일 저가 ${$$(x.lo20)}</small><span class="lc-b"><i style="left:${pos.toFixed(0)}%"></i></span><small>고가 ${$$(x.hi20)}</small></div>`;
    }
    const ext = e ? `<p class="lc-f">${active ? `${e.base > 0 ? `정규장 종가 ${$$(e.base)} 대비${usVol(e)}` : "기준가 확인 중"}` : `${usSess(e)} 마지막 체결 ${$$(e.px)} ${pc(e.chg)} · ${e.at ? md2(e.at) + " " + hm(e.at) : ""}`} <small>${active ? `· ${e.source_time ? sourceTime(e) : queryLabel}` : ""}</small></p>` : `<p class="lc-f">${x.open ? "정규장 거래 중 — 위 가격이 실시간" : "시간외 거래 없는 시간(정규장 종가 표시)"}</p>`;
    const base = x.base_chg != null ? `기초 ${esc(String(x.base).replace(/\(.*\)/, ""))} <b class="${cls(x.base_chg)}">${pc(x.base_chg)}</b>` : "";
    const mem = x.members ? ` · 구성 대형주 ${x.members.n_up}/${x.members.n} 상승` : "";
    return `<div class="lc"><p class="lc-h"><b>${esc(x.sym)}</b> <small class="dim">${esc(x.name)}</small></p>
      <p class="lc-p"><span class="lc-quote"><b class="lc-px">${$$(price)}</b> <b class="${cls(change)}">${pc(change)}</b></span> <small class="dim">${label}</small></p>${regularLine}${ext}
      <div class="lc-cs">${C.join("")}</div>${bar}${base || mem ? `<p class="lc-f">${base}${mem}</p>` : ""}</div>`;
  }
  function levHtml(L) {
    // 11/18 운영자: SOXL → KORU → (나머지) → SOXS 순. 서버 데이터 순서와 상관없이 화면에서 맞춘다
    const ORD = ["SOXL", "KORU", "DRAM", "SKHY", "MU", "SOXS"], rk = (s) => { const i = ORD.indexOf(s); return i < 0 ? ORD.length - 1 : i; };
    const its = ((L && L.items) || []).slice().sort((a, b) => rk(a.sym) - rk(b.sym));
    if (!its.length) return "";
    return `<div class="lvbox"><p class="mm-h">🔬 SOXL · KORU 한눈에 <small>${hm(L.at)} KST</small></p><div class="lc-g">${its.map((x) => levCard(x, undefined, L.at)).join("")}</div></div>`;
  }
  /* ── ⏱ 시간대별 강세: 매시(KST) '이번 시간 상승률' 상위 종목·업종 — 한국·미국 구분 ── */
  function hourlyHtml() {
    const H = leaders && leaders.hourly; if (!H || (!H.kr && !H.us)) return "";
    const order = mode() === "us" ? ["us", "kr"] : ["kr", "us"];
    const tab = hrTab && H[hrTab] ? hrTab : order.find((k) => H[k]);
    const blk = H[tab] || {}, slots = blk.slots || [];
    const cur = slots.find((x) => x.h === hrSlot) || slots[0];
    if (!cur) return "";
    const lab = (x) => `${x.h}시${x.live ? " 진행 중" : ""}`;
    const money = (v) => tab === "us" ? usd(v) : v ? eok(v) : "-";
    const rows = sortRows(cur.stocks || [], "hr").map((r) => `<tr><td class="fl-n">${esc(r.name)}</td><td>${pct(r.slot)}</td><td>${pct(r.chg)}</td><td>${money(r.val)}</td><td class="fl-5">${esc(r.sec || "")}</td></tr>`).join("");
    return `<div class="hr"><p class="spot-h">⏱ 시간대별 강세 종목·업종 <small>${hm(H.at)} 기준 KST${blk.open ? "" : " · 장 마감"}</small></p>
      <div class="fl-sort">${order.filter((k) => H[k]).map((k) => `<button class="sc-chip${tab === k ? " on" : ""}" data-hr-tab="${k}">${k === "kr" ? "🇰🇷 한국" : "🇺🇸 미국"}</button>`).join("")}
        <span class="dim">시간대</span>${slots.map((x) => `<button class="sc-chip${x === cur ? " on" : ""}" data-hr-slot="${x.h}">${lab(x)}</button>`).join("")}</div>
      <p class="hr-sec"><b>${lab(cur)} 강한 업종</b> ${(cur.sectors || []).map((g) => `${esc(g.name)} ${pct(g.slot)} <small class="dim">상승 ${g.up}/${g.n} · ${g.top.map(esc).join(", ")}</small>`).join(" · ") || '<span class="dim">-</span>'}
        <small class="dim">· 전체 ${cur.up}/${cur.n}종목 상승</small></p>
      <div class="fl-scroll"><table class="fl-t"><tr>${sth("hr", "name", "종목")}${sth("hr", "slot", "이번 시간", cur.gap ? "시가 갭 포함" : `${cur.h}시부터`)}${sth("hr", "chg", "오늘")}${sth("hr", "val", "거래대금")}<th>업종</th></tr>${rows}</table></div>
      </div>`;
  }
  const risingLeader = (g) => Number.isFinite(g.chg) && g.chg > 0 && g.n > 0 && g.up / g.n >= .5;
  const topLeaders = (groups) => (groups || []).filter((g) => risingLeader(g) && g.chg >= MIN_LEADER_GAIN)
    .sort((a, b) => b.chg - a.chg);
  function leaderGroups(blk, kind, market) {
    const result = (blk[kind] || []).filter(risingLeader).map(g => ({...g, rows:(g.rows || []).map(r=>({...r})), relatedPatterns:[]}));
    const symbols = g => new Set((g.rows || []).map(r=>r.sym || r.code).filter(Boolean));
    for (const s of spot || []) {
      if (s.pin || s.id === "ASIA" || s.market !== (market === "us" ? "미국" : market === "cn" ? "중국" : "한국") || !Number.isFinite(s.chg) || s.chg <= 0) continue;
      const rows = s.members?.length ? s.members : s.px > 0 ? [{sym:s.id,name:s.name,px:s.px,chg:s.chg}] : [];
      if (rows.length < 3 || rows.some(r=>!Number.isFinite(r.chg) || r.stale)) continue;
      const candidate = {name:s.name, chg:s.chg, n:rows.length, up:rows.filter(r=>r.chg>0).length,
        rows:rows.map(r=>({...r})), val:null, mcap:null, score:null, breadth:rows.filter(r=>r.chg>0).length/rows.length*100, kind:"종목군", relatedPatterns:s.kw ? [s.kw] : []};
      if (!risingLeader(candidate)) continue;
      const set = symbols(candidate);
      const host = result.find(g=>{
        const old = symbols(g), matches = [...set].filter(id=>old.has(id)).length;
        return g.name === candidate.name || (Math.min(old.size,set.size)>0 && matches / Math.min(old.size,set.size) >= .5);
      });
      if (host) host.relatedPatterns.push(...candidate.relatedPatterns);
      else result.push(candidate);
    }
    return result;
  }
  function leaderNews(group) {
    const patterns = (group.relatedPatterns || []).slice();
    const literal = text => Array.from(text, c => "\\^$.*+?()[]{}|".includes(c) ? "\\"+c : c).join("");
    for (const r of group.rows || []) if ((r.name || "").length >= 2) patterns.push(literal(r.name));
    if (group.name) patterns.push(literal(group.name));
    if (!patterns.length) return "";
    let rx; try {rx=new RegExp(patterns.join("|"),"i");} catch {return "";}
    const now = Date.now();
    const related = dedupe(news.filter((n) => isRecent(n.ts, now, 24) &&
      rx.test([n.text, n.orig, n.sub].filter(Boolean).join(" ")))
      .sort((a, b) => impScore(b) - impScore(a) || b.ts - a.ts)).slice(0, 3);
    return related.length ? `<ul class="spot-news">${related.map((n) =>
      `<li><b>${hm(n.ts)}</b> ${featuredAnalysis(n) ? "시황 해석 · " : ""}${esc(newsText(n))} <small class="dim">${esc(sourceName(n))}</small>${featuredAnalysis(n) && n.sub ? `<br><small>${esc(n.sub)}</small>` : ""}</li>`).join("")}</ul>` : "";
  }
  // 11/30 운영자: 표에서 빠진 구성 종목은 사유·등락·거래대금·시가총액을 같이(시가총액 큰 순, 서버 leaders.py pick_members)
  const ldOutOpen = new Set();                                   // 1분 갱신 때 펼친 칸이 접히지 않게
  document.addEventListener("toggle", (e) => { const d = e.target; if (d.classList && d.classList.contains("ld-out")) d.open ? ldOutOpen.add(d.dataset.g) : ldOutOpen.delete(d.dataset.g); }, true);
  function ldOutHtml(g, money) {
    const o = g.out; if (!o || (!o.n && !o.unfetched)) return "";
    const rows = (o.rows || []).map((r) => `<tr><td class="fl-n">${esc(r.name)}</td><td class="fl-5">${esc(r.why)}</td><td>${pct(r.chg)}</td><td>${r.val ? money(r.val) : "-"}</td><td>${money(r.mcap)}</td></tr>`).join("");
    const more = o.n > (o.rows || []).length ? ` · 시가총액 상위 ${(o.rows || []).length}개만 표시` : "";
    const unf = o.unfetched ? `<p class="fine">구성 ${o.unfetched}종목은 조회 한도(100종목) 밖이라 값을 받지 못했습니다. 섹터 등락률·상승 비율은 원천(네이버) 전체 기준입니다.</p>` : "";
    return `<details class="ld-out" data-g="${esc(g.name)}"${ldOutOpen.has(g.name) ? " open" : ""}><summary>표에서 빠진 종목 ${o.n || 0}개${o.unfetched ? ` + 미조회 ${o.unfetched}개` : ""} <small>사유·시가총액 큰 순${more}</small></summary>
      ${rows ? `<div class="fl-scroll"><table class="fl-t"><tr><th>종목</th><th>빠진 이유</th><th>등락</th><th>거래대금</th><th>시가총액</th></tr>${rows}</table></div>` : ""}${unf}</details>`;
  }
  function leadersHtml() {
    if (!leaders && !spot.length) return "";
    const tabs = [["kr.industry", "🇰🇷 한국 업종"], ["kr.theme", "🇰🇷 한국 테마"], ["cn.industry", "🇨🇳 중국·홍콩 업종"], ["us.industry", "🇺🇸 미국 업종"]];
    if (mode() === "us") tabs.unshift(tabs.pop());
    const tab = ldTab || tabs[0][0];
    const [mk, kd] = tab.split("."), blk = (leaders || {})[mk] || {}, isUs = mk === "us";
    const money = (v) => isUs ? usd(v) : v ? eok(v) : "-";
    const candidates = leaderGroups(blk, kd, mk);
    const gs = sortRows(topLeaders(candidates), "ld");
    const watch = (label, min, max) => {
      const rows = candidates.filter((g) => g.chg >= min && g.chg < max)
        .sort((a, b) => b.chg - a.chg).slice(0, 3);
      return rows.length ? `<p class="fine"><b>${label}</b> · ${rows.map((g) => `${esc(g.name)} ${sg2(g.chg)}`).join(" · ")}</p>` : "";
    };
    const chips = gs.map((g) => `<button class="sc-chip ld-chip${ldOpen === g.name ? " on" : ""}" data-ld-open="${esc(g.name)}" aria-expanded="${ldOpen === g.name}">
      ${esc(g.name)} ${sg2(g.chg)} <small>상승 ${g.up}/${g.n}${g.limit_up ? ` · 상한가 ${g.limit_up}` : ""} · 대금 ${money(g.val)}${g.score == null ? " · 종목군" : ` · 점수 ${g.score}`}</small></button>`).join("");
    const g = gs.find((x) => x.name === ldOpen);
    const mem = g ? `<div class="sc-panel"><div class="fl-scroll"><table class="fl-t"><tr>${sth("ldm", "name", "종목")}${sth("ldm", "chg", "등락")}${sth("ldm", "val", "거래대금")}${sth("ldm", "mcap", "시가총액")}</tr>
      ${sortRows(g.rows || [], "ldm").map((r) => `<tr><td class="fl-n">${esc(r.name)}</td><td>${pct(r.chg)}</td><td>${money(r.val)}</td><td>${money(r.mcap)}</td></tr>`).join("")}</table></div>
      ${ldOutHtml(g, money)}${leaderNews(g)}</div>` : "";
    return `<div class="ld"><p class="spot-h">🏁 오늘의 주도 섹터·종목 <small>${hm(blk.at || leaders?.at || Date.now())} 기준 KST${blk.open ? "" : " · 장 마감"}</small></p>
      <div class="fl-sort">${tabs.map(([k, l]) => `<button class="sc-chip${tab === k ? " on" : ""}" data-ld-tab="${k}">${l}</button>`).join("")}</div>
      ${sortChips("ld", [["score", "주도 점수순"], ["chg", "등락률순"], ["val", "거래대금순"], ["mcap", "시가총액순"], ["breadth", "상승 비율순"]])}
      <div class="sc-bar">${chips || '<span class="dim">+5% 이상 오른 주도 섹터가 없습니다.</span>'}</div>${mem}
      ${watch("강세 관찰 (+3% 이상~+5% 미만)", 3, MIN_LEADER_GAIN)}
      ${watch("관심 (+3% 미만)", 0, 3)}
      ${mk === "cn" && blk.limit_up_n ? `<p class="fine">상한가 ${blk.limit_up_n}종목(본토 커촹반·촹예반 20%·그 밖 10%): ${(blk.limit_up || []).slice(0, 12).map((r) => `${esc(r.name.replace(" · 상한가", ""))}(${esc(r.ind || "-")})`).join(", ")} · ${esc(blk.basis || "")}</p>` : ""}
      ${methodNote("leader", "주도 점수 기준 보기", "주도 기준은 당일 등락률 +5% 이상과 구성 종목 절반 이상 상승입니다. 주도 점수는 등락률 순위 50%·거래대금 순위 30%·상승 종목 비율 20%를 반영합니다.")}</div>`;
  }
  const methodOpen = new Set();
  function methodNote(key, label, copy) {
    return `<details class="mm-f" data-method="${key}"${methodOpen.has(key) ? " open" : ""}><summary>${label}</summary><p>${copy}</p></details>`;
  }
  document.addEventListener("toggle", (event) => {
    const key = event.target.dataset?.method;
    if (!key) return;
    if (event.target.open) methodOpen.add(key);
    else methodOpen.delete(key);
  }, true);
  function drawSectors() {
    const box = q("#sectorBox"); if (!box) return;
    if (!sectors.length && !leaders && !spot.length) { box.hidden = true; return; }
    box.hidden = false;
    const won = (r) => r.cur === "KRW";
    const chips = sectors.map((c) => {
      const flags = c.rows.filter((r) => r.flags.length).length;
      return `<button class="sc-chip${openSector === c.name ? " on" : ""}" data-sec-toggle="${esc(c.name)}" aria-expanded="${openSector === c.name}">
        ${c.icon} ${esc(c.name)} <b class="${cls(c.avg)}">${c.avg > 0 ? "+" : ""}${c.avg.toFixed(2)}%</b>${flags ? '<i class="sc-dot" title="신호 종목 있음"></i>' : ""}</button>`;
    }).join("");
    const c = sectors.find((x) => x.name === openSector);
    const panel = c ? `<div class="sc-panel">
        <div class="sc-ph"><b>${c.icon} ${esc(c.name)}</b> 평균 <b class="${cls(c.avg)}">${c.avg > 0 ? "+" : ""}${c.avg.toFixed(2)}%</b>
          ${c.rows.length && Date.now() - Math.max(...c.rows.map((r) => r.at)) > 3 * 3600e3 ? '<span class="dim">· 장 마감 기준</span>' : ""}
          <button class="btn btn-ghost-dark btn-sm" data-sec-tag="${esc(c.tag)}">${esc(c.tag)} 관련 속보</button></div>
        ${sortChips("sec", [["chg", "등락률순"], ["val", "거래대금순"], ["mcap", "시가총액순"], ["name", "이름순"]])}
        <div class="sec-rows">${sortRows(c.rows, "sec").map((r) => `<div class="sec-r${r.flags.length ? " flag" : ""}"><span class="sec-n">${esc(r.name)}</span>
          <b class="${cls(r.chg)}">${r.chg > 0 ? "+" : ""}${r.chg.toFixed(2)}%</b>${r.stale ? `<em class="stale">전일</em>` : ""}
          <small>${won(r) ? `${Math.round(r.px).toLocaleString("ko-KR")}원${r.val ? ` · 거래대금(통합) ${eok(r.val)}` : ""}${r.mcap ? ` · 시총 ${eok(r.mcap)}` : ""}` : `$${r.px}`}${r.to3m != null && r.to3m > 0 ? " · 3개월 고점 돌파" : r.to52 != null ? ` · 52주 고가 ${r.to52 > 0 ? "+" : ""}${r.to52}%` : ""}</small>
          ${r.flags.length ? `<span class="sec-f">${r.flags.map(esc).join(" · ")}</span>` : ""}</div>`).join("")}</div>
      </div>` : "";
    box.innerHTML = leadersHtml() + hourlyHtml() + momHtml(momentum) + `<p class="fl-sort"><button class="sc-chip${fixSecOpen ? " on" : ""}" data-fixsec="1">📌 관심 섹터(고정) 시세 ${fixSecOpen ? "접기" : "보기"}</button></p>
      ${fixSecOpen ? `<p class="spot-h">📊 관심 섹터 시세</p>
      <div class="sc-bar">${chips}</div>${panel}` : ""}`;
  }

  /* ── 👀 운영자 관전 포인트(data/watch.json): 운영자 메모 + 장중 수치(갭·5일선·연속 양봉·가격대) ── */
  function watchHtml(w, compact) {
    const its = (w && w.items) || [];
    if (!its.length) return "";
    const $$ = (v) => v == null ? "-" : "$" + (+v).toFixed(2);
    const sgn = (v) => `<b class="${cls(v)}">${v > 0 ? "+" : ""}${(+v).toFixed(2)}%</b>`;
    const md = (d) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
    const row = (x) => {
      const lv0 = ((lev && lev.items) || []).find((y) => y.sym === x.sym);
      if (lv0 && lv0.px != null) return levCard(lv0, x.level);
      if (x.err || x.px == null) return `<div class="wt-i"><b>${esc(x.name)}</b> <span class="dim">${x.px == null && !x.err ? "개장 전 · 전일 종가 " + $$(x.prev) + " · 5일선 " + $$(x.ma5_prev) : "시세를 받지 못함"}</span></div>`;
      const st = x.open ? "진행 중" : "마감";
      const L = [];
      if (x.focus.includes("gap")) L.push(`갭: 시가 ${$$(x.o)} — 전일 종가 대비 ${sgn(x.gap)} · 전일 고가 ${$$(x.prev_h)} ${x.gap_over_high ? "위" : "아래"}에서 시작`);
      const e = ((lev && lev.items) || []).find((y) => y.sym === x.sym) || {};
      if (x.focus.includes("ma5")) L.push(`이동평균: 5일선 ${$$(x.ma5)} ${x.over_ma5 ? "위" : "아래"} ${sgn(x.vs_ma5)}${e.ma20 ? ` · 20일선 ${$$(e.ma20)} ${e.over_ma20 ? "위" : "아래"} ${sgn(e.vs_ma20)}` : ""}${x.focus.includes("gap") ? ` · 시가도 5일선 ${x.open_over_ma5 ? "위" : "아래"}` : ""}`);
      if (x.focus.includes("three")) L.push(`연속 양봉: 전일까지 ${x.streak_prev}일 → 오늘 ${x.bull ? `양봉 ${st} = ${x.streak}일째` : `양봉 아님(${st})`}${x.three ? ` · <b>적삼병 조건 ${x.open ? "충족 중(마감 전)" : "충족 마감"}</b>` : ""}`);
      if (x.level) L.push(`${$$(x.level)} 구간: ${(() => { const d = (x.px / x.level - 1) * 100; return Math.abs(d) < 0.15 ? "현재가가 그 부근" : `현재가가 ${sgn(d)} ${d > 0 ? "위" : "아래"}`; })()}${x.level_touched ? " · 오늘 고가가 도달" : ""}${(x.level_hits || []).length ? ` · 최근 10거래일 중 넘었다가 아래에서 마감한 날 ${x.level_hits.map((h) => md(h.d)).join("·")}` : ""}`);
      if (!compact) {
        if (e.ext) L.push(`🌙 ${usSess(e.ext)} $${(+e.ext.px).toFixed(4)} · 정규장 종가 ${$$(e.ext.base)} 대비 ${(e.ext.px - e.ext.base) >= 0 ? "+" : "-"}$${Math.abs(e.ext.px - e.ext.base).toFixed(4)} (${sgn(e.ext.chg)})${usVol(e.ext)} <small class="dim">${e.ext.stale ? "마지막 체결 " : "체결 "}${new Date(e.ext.at).toLocaleString(marketLocale, { timeZone: "Asia/Seoul" })} KST</small>`);
        if (e.base_chg != null) L.push(`기초: ${esc(e.base || "")} ${sgn(e.base_chg)}${e.x3 != null ? ` · ×3 = ${sgn(e.x3)}, 실제와 차이 ${e.x3_gap > 0 ? "+" : ""}${e.x3_gap}%p` : ""}${e.kr200 != null ? ` · 코스피200 야간 ${sgn(e.kr200)}` : ""}${e.members ? ` · 구성 대형주 ${e.members.n_up}/${e.members.n} 상승` : ""}`);
        if (e.h24 && !x.open) L.push(`24시간 시세(하이퍼리퀴드) ${$$(e.h24.px)} · 정규장 가격 대비 ${sgn(e.h24.vs_reg)}`);
      }
      return `<div class="wt-i"><p class="wt-n"><b>${esc(x.name)}</b> ${$$(x.px)} ${sgn(x.chg)} <small class="dim">${md(x.day)} 정규장 ${st} · 고가 ${$$(x.h)} 저가 ${$$(x.l)}</small></p><ul>${L.map((t) => `<li>${t}</li>`).join("")}</ul></div>`;
    };
    return `<div class="wt"><p class="spot-h">👀 ${compact ? esc(w.title || "운영자 관전 포인트") : "운영자 메모·가격대"} <small>${hm(w.at)} KST</small></p>
      ${w.memo ? `<blockquote class="wt-memo">${esc(w.memo)}<cite>— 운영자 관전 포인트</cite></blockquote>` : ""}
      ${its.map(row).join("")}
      ${(w.events || []).filter((e) => e.k === "level" || e.k === "ma5").length ? `<p class="wt-n" style="margin-top:8px"><b>⏱ 가격대·5일선 마지막 전환</b></p><ul class="wt-ev">${w.events.filter((e) => e.k === "level" || e.k === "ma5").slice(0, compact ? 6 : 15).map((e) => `<li><b>${hm(e.ts)}</b> <span class="${e.up ? "c-up" : "c-dn"}">${e.up ? "▲" : "▼"}</span> ${esc(e.text)}${e.n > 1 ? ` <small class="dim">· 오늘 ${e.n}번째 전환</small>` : ""}</li>`).join("")}</ul>` : ""}</div>`;
  }
  /* ── 🕗 시간대 관전 포인트(자동): 한국장 08~18시 / 미국장 18~08시(KST) — 1분마다 지금 수치로 다시 쓴다 ── */
  let leaders = null, ldTab = null, ldOpen = null, fixSecOpen = false, hrTab = null, hrSlot = null;
  const mode = () => { const h = kst(Date.now()).getHours(); return h >= 8 && h < 18 ? "kr" : "us"; };
  const sg2 = (v) => v == null ? "-" : `<b class="${cls(v)}">${v > 0 ? "+" : ""}${(+v).toFixed(2)}%</b>`;
  const usd = (v) => v == null ? "-" : `${(v / 1e8).toLocaleString("ko-KR", { maximumFractionDigits: v >= 1e10 ? 0 : 1 })}억 달러`;
  function sessionHtml() {
    const md_ = mode(), now = kst(Date.now());
    const today = kstDay(Date.now()), tmr = kstDay(Date.now() + 86400e3);
    const fut = {}; ((brief && brief.futures) || []).forEach((f) => { fut[f.name] = f; });
    const rn = (v, u) => `${u === "$" ? "$" : ""}${(+v).toLocaleString("ko-KR", { maximumFractionDigits: 3 })}${u === "원" ? "원" : ""}`;
    const rfx = (f) => f && f.ref != null ? ` <small class="dim">(기준 ${esc(f.base || "")} ${rn(f.ref, f.u)})</small>` : "";   // 11/16 운영자: 기준 지표 숫자 명시
    const fv = (n) => { const f = fut[n]; return f ? `${esc(n)}${f.code ? ` <small class="dim">${esc(f.code)} · ${esc(f.src || "")}${f.at ? ` · ${hm(f.at)} KST 조회` : ""}</small>` : ""} ${f.u === "$" ? "$" : ""}${(+f.px).toLocaleString("ko-KR", { maximumFractionDigits: 2 })}${f.u === "원" ? "원" : ""} ${sg2(f.chg)}${rfx(f)}` : ""; };
    // 한국 24시간 시세: 장 밖이면 '마지막 거래소 종가 이후 변화'(11/15 — 24시간 등락과 실제 종가가 섞여 보이던 문제)
    const fk = (n) => { const f = fut[n]; if (!f) return ""; if (f.since_close == null) return fv(n);
      return `${esc(n)} 야간·24시간 ${f.u === "$" ? "$" : ""}${(+f.px).toLocaleString("ko-KR", { maximumFractionDigits: 2 })} ${sg2(f.since_close)} <small class="dim">${kstDay(f.close_at) === kstDay(Date.now()) ? "" : `${+kstDay(f.close_at).slice(5, 7)}/${+kstDay(f.close_at).slice(8)} `}종가 이후${f.close_ref != null ? ` · 종가 시각 ${rn(f.close_ref, f.u)}` : ""}</small>`; };
    const top3 = (gs) => topLeaders(gs).slice(0, 3).map((g) => `${esc(g.name)} ${sg2(g.chg)} <small class="dim">상승 ${g.up}/${g.n}</small>`).join(" · ");
    const reg = window.trlReg || {}, kr = window.trlKr || {};
    const L = [];
    const lvl = () => ((watch && watch.items) || []).filter((x) => x.px != null).map((x) => {
      const e = ((lev && lev.items) || []).find((y) => y.sym === x.sym);
      const ext = usExtendedLive(e?.ext, e?.at) ? ` · ${usSess(e.ext, true)} $${e.ext.px} ${sg2(e.ext.chg)}${e.ext.at ? ` <small class="dim">${hm(e.ext.at)} KST</small>` : ""}` : "";
      return `${esc(x.sym)} $${(+x.px).toFixed(2)} ${sg2(x.chg)}${x.level ? (() => { const d = (x.px / x.level - 1) * 100; return ` (운영자 가격대 $${x.level} ${Math.abs(d) < 0.15 ? "부근" : `대비 ${sg2(d)} ${d > 0 ? "위" : "아래"}`})`; })() : ""}${ext}`;
    }).join(" · ");
    if (md_ === "us") {
      const u = leaders && leaders.us;
      if (top3(u?.industry)) L.push(`🏁 미국 주도 업종${u.open ? "(장중)" : "(직전 장 기준)"}: ${top3(u.industry)}`);
      const indexFutures = ["나스닥100 선물(CME)", "S&P500 선물(CME)"];
      const indices = indexFutures.map((name, i) => {
        if (fut[name]) return fv(name);
        const proxy = fv(["나스닥100", "S&P500"][i]);
        return proxy ? `${proxy} <small class="dim">하이퍼리퀴드</small>` : "";
      });
      const f = [...indices, ...["WTI", "브렌트", "달러인덱스"].map(fv)].filter(Boolean);
      if (f.length) L.push(`📈 지수 선물·유가·달러: ${f.join(" · ")}${brief && brief.us10y ? ` · 미 10년물 ${(+brief.us10y.px).toFixed(3)}%${brief.ust && brief.ust["10Y"] && brief.ust["10Y"].prev != null ? ` <small class="dim">(전일 ${(+brief.ust["10Y"].prev).toFixed(3)}%)</small>` : ""}` : ""}`);
      const hu = leaders && leaders.hourly && leaders.hourly.us && (leaders.hourly.us.slots || [])[0];
      if (hu && hu.live) L.push(`⏱ 이번 시간(${hu.h}시~) 강세: ${(hu.sectors || []).slice(0, 2).map((g) => `${esc(g.name)} ${sg2(g.slot)}`).join(" · ")} | ${(hu.stocks || []).slice(0, 3).map((r) => `${esc(r.name)} ${sg2(r.slot)}`).join(" · ")}`);
      const kc = [["KOSPI", "코스피"], ["KR200", "코스피200"]].filter(([c]) => kr[c] && !kr[c].open).map(([c, n]) => `${n} ${(+kr[c].px).toLocaleString("ko-KR", { maximumFractionDigits: 2 })} ${sg2(kr[c].chg)}`);
      if (kc.length) L.push(`🏁 한국 마지막 종가${kr.KOSPI && kr.KOSPI.at ? ` <small class="dim">(${+kstDay(kr.KOSPI.at).slice(5, 7)}/${+kstDay(kr.KOSPI.at).slice(8)} 마감)</small>` : ""}: ${kc.join(" · ")}`);
      const rf = ["코스피200 야간선물", "코스피200 주간선물"].map((n) => fut[n] ? `<b>${esc(n)}</b> ${(+fut[n].px).toLocaleString("ko-KR", { maximumFractionDigits: 2 })} ${sg2(fut[n].chg)} <small class="dim">(기준 ${esc(fut[n].base || "")}${fut[n].ref != null ? " " + rn(fut[n].ref) : ""} · NH)</small>` : "").filter(Boolean);
      const k = [...rf, ...["코스피200", "삼성전자", "SK하이닉스"].map(fk), fv("원/달러")].filter(Boolean);
      if (k.length) L.push(`🇰🇷 내일 한국장 연결: ${k.join(" · ")}`);
      const evT = (c) => new Date(`${c.date}T${c.time}:00+09:00`).getTime();
      const cs = (checks || []).filter((c) => c.time && evT(c) >= Date.now() - 30 * 60000 && evT(c) <= Date.now() + 12 * 3600e3).sort((a, b) => evT(a) - evT(b));
      if (cs.length) L.push(`🗓️ 앞으로 12시간 일정: ${cs.slice(0, 4).map((c) => `<b>${c.date !== today ? `${+c.date.slice(5, 7)}/${+c.date.slice(8)} ` : ""}${esc(c.time)}</b> ${esc(c.title)}`).join(" · ")}`);
      const ipoDates = (checks || []).filter((c) => c.kind === "ipo" && c.date >= today && c.date <= kstDay(Date.now() + 2 * 86400e3))
        .sort((a, b) => (b.priority || 0) - (a.priority || 0) || a.date.localeCompare(b.date));
      if (ipoDates.length) L.push(`🗓️ 주요 IPO: ${ipoDates.slice(0, 3).map((c) => `<b>미국 ${esc(c.market_date || c.date)}</b> ${esc(c.title)} <small class="dim">· ${esc(c.timing || "정확한 한국 시각 미정")}</small>`).join(" · ")}`);

    } else {
      const r = (k, n) => reg[k] ? `${n} ${sg2(reg[k].chg)}` : "";
      const us_ = [r("SP500", "S&P500"), r("XYZ100", "나스닥100"), r("SOXL", "SOXL"), r("KORU", "KORU"), r("EWY", "EWY")].filter(Boolean);
      if (us_.length) L.push(`🌙 간밤 미국 정규장: ${us_.join(" · ")}`);
      const ki = [["KOSPI", "코스피"], ["KOSDAQ", "코스닥"], ["KR200", "코스피200"]].filter(([k]) => kr[k]).map(([k, n]) => `${n} ${(+kr[k].px).toLocaleString("ko-KR", { maximumFractionDigits: 2 })} ${sg2(kr[k].chg)}`);
      if (now.getHours() < 9 && fut["코스피200"]) L.push(`⏰ 개장 전: ${fk("코스피200")}`);
      if (ki.length) L.push(`🇰🇷 지수: ${ki.join(" · ")}`);
      const k = leaders && leaders.kr;
      if (top3(k?.industry)) L.push(`🏁 한국 주도 업종${k.open ? "(장중)" : "(직전 장 기준)"}: ${top3(k.industry)}`);
      if (top3(k?.theme)) L.push(`🏷️ 한국 주도 테마: ${top3(k.theme)}`);
      const hk = leaders && leaders.hourly && leaders.hourly.kr && (leaders.hourly.kr.slots || [])[0];
      if (hk && hk.live) L.push(`⏱ 이번 시간(${hk.h}시~) 강세: ${(hk.sectors || []).slice(0, 2).map((g) => `${esc(g.name)} ${sg2(g.slot)}`).join(" · ")} | ${(hk.stocks || []).slice(0, 3).map((r) => `${esc(r.name)} ${sg2(r.slot)}`).join(" · ")}`);
      if (s7 && s7.s7 && s7.day === today && !s7PreOpen(s7)) {
        const kk = s7.kospi || {};
        L.push(`🏛️ S7 지수 기여 ${s7.s7.pts > 0 ? "+" : ""}${s7.s7.pts}p${s7.s7.share != null ? `(지수 변화의 ${s7.s7.share}%)` : ""} · S7 제외 코스피 ${sg2(s7.s7.ex_chg)} · 코스피 외국인 ${kk.frgn != null ? Math.round(kk.frgn).toLocaleString("ko-KR") + "억" : "-"} · 기관 ${kk.org != null ? Math.round(kk.org).toLocaleString("ko-KR") + "억" : "-"} · 프로그램 ${kk.prog != null ? Math.round(kk.prog).toLocaleString("ko-KR") + "억" : "-"}`);
      }
      const cs = (checks || []).filter((c) => c.date === today);
      if (cs.length) L.push(`🗓️ 오늘 일정: ${cs.slice(0, 4).map((c) => `${c.time ? `<b>${esc(c.time)}</b> ` : ""}${esc(c.title)}`).join(" · ")}`);
    }
    if (!L.length) return "";
    return `<div class="ses"><p class="spot-h">${md_ === "kr" ? "🇰🇷 오늘 한국장 관전 포인트" : "🇺🇸 오늘 밤 미국장 관전 포인트"} <small>${hm(Date.now())} KST</small></p>
      <ul class="ses-l">${L.map((t) => `<li>${t}</li>`).join("")}</ul></div>`;
  }
  function oilWatchHtml() {
    const oil = (brief && brief.futures || []).find((x) => x.name === "WTI");
    if (!oil || !Number.isFinite(oil.px) || oil.px <= 0) return "";
    const level = 80;   // 12/11 운영자: WTI 관전 기준 85 → 80달러
    const distance = (oil.px / level - 1) * 100;
    const side = distance > 0 ? "위" : distance < 0 ? "아래" : "부근";
    const stale = !brief.at || Date.now() - brief.at > 5 * 60000;
    const context = sessionQuotes && sessionQuotes.oil && Date.now() <= Date.parse(sessionQuotes.until) ? sessionQuotes.oil : null;
    const flow = context && Number.isFinite(context.reference) ? `<p><b>${esc(context.label)} → 현재 $${oil.px.toFixed(2)}</b> · ${oil.px < level ? `${level}달러 아래 흐름` : oil.px === level ? `${level}달러 부근 흐름` : `${level}달러 위 흐름`}</p><p class="fine">${esc(context.memo)} 주말 전 참고값과 현재 시세는 출처·거래 시점이 다릅니다.</p>` : "";
    return `<div class="ses"><p class="spot-h">🛢 WTI 유가 흐름 <small>${brief.at ? hm(brief.at) + " 기준" : "시각 미확인"}${stale ? " · 시세 지연" : ""} · 하이퍼리퀴드</small></p>
      ${flow}
      <p>WTI <b>$${oil.px.toFixed(2)}</b> · <b>${oil.px < level ? `${level}달러 아래 — 중요 변곡점 확인` : `${level}달러 ` + side}</b></p>
      <p class="fine">${level}달러 하향 이탈을 중요 변곡점으로 감지 · 이탈 시각 전후 관련 뉴스와 주요 지수 반응은 아래 변곡점 카드에서 확인</p></div>`;
  }

  function drawWatch() {
    const box = q("#watchBox"); if (!box) return;
    // 12/20 운영자: 「👀 운영자 메모·가격대」(관전 포인트) 칸은 없앤다 — watchHtml 은 남겨 두되 화면에 그리지 않음
    const h = sessionQuotesHtml() + oilWatchHtml() + sessionHtml();
    box.hidden = !h; box.innerHTML = h;
  }

  /* ── ↕ 표 정렬(등락률·거래대금·시가총액·수급 …): 머리글이나 정렬 버튼을 누르면 순서가 바뀐다. 같은 걸 다시 누르면 반대로 ── */
  const sortSt = { flow: { k: "chg", d: -1 }, s7: { k: null, d: -1 }, sec: { k: "chg", d: -1 }, ld: { k: "chg", d: -1 }, ldm: { k: "val", d: -1 }, hr: { k: "slot", d: -1 } };
  const SORTK = {
    name: (r) => r.name, chg: (r) => r.chg, val: (r) => r.val, mcap: (r) => r.mcap, pts: (r) => r.pts, w: (r) => r.w,
    win: (r) => r.win ? r.win.amt : null, frgn: (r) => r.est && r.est.frgn != null ? r.est.frgn : r.est_kw && r.est_kw.frgn != null ? r.est_kw.frgn : r.inv ? r.inv.frgn : null,
    org: (r) => r.est && r.est.org != null ? r.est.org : r.est_kw && r.est_kw.org != null ? r.est_kw.org : r.inv ? r.inv.org : null,
    s5: (r) => r.inv ? (r.inv.frgn3 ?? r.inv.frgn5 ?? 0) + (r.inv.org3 ?? r.inv.org5 ?? 0) : null, score: (r) => r.score, breadth: (r) => r.breadth, slot: (r) => r.slot, prog: (r) => r.prog ? r.prog.amt : null, prog5: (r) => r.prog ? r.prog.amt5 : null,
  };
  function sortRows(rows, t) {
    const st = sortSt[t]; if (!st.k) return rows;
    const f = SORTK[st.k];
    return [...rows].sort((a, b) => {
      const x = f(a), y = f(b);
      if (x == null || x === "") return y == null || y === "" ? 0 : 1;      // 값 없는 종목은 항상 아래
      if (y == null || y === "") return -1;
      return (typeof x === "string" ? x.localeCompare(y, "ko") : x - y) * st.d;
    });
  }
  const arrow = (t, k) => sortSt[t].k === k ? (sortSt[t].d < 0 ? " ▼" : " ▲") : "";
  const sth = (t, k, label, sub) => `<th class="srt${sortSt[t].k === k ? " on" : ""}" data-sort="${t}:${k}" title="눌러서 정렬">${label}${arrow(t, k)}${sub ? `<small>${sub}</small>` : ""}</th>`;
  const sortChips = (t, list) => `<div class="fl-sort"><span class="dim">정렬</span>${list.map(([k, l]) =>
    `<button class="sc-chip${sortSt[t].k === k ? " on" : ""}" data-sort="${t}:${k}">${l}${arrow(t, k)}</button>`).join("")}</div>`;
  const mcapS = (v) => v ? eok(v) : "-";

  /* ── 💰 주도주 수급: 종목군 전 종목 등락·거래대금·시가총액·수급(사실 집계) ── */
  const eokS = (v) => v == null ? "-" : `<b class="${cls(v / 1e8)}">${v > 0 ? "+" : v < 0 ? "−" : ""}${eok(Math.abs(v))}</b>`;
  const md = (d) => d ? `${+d.slice(5, 7)}/${+d.slice(8, 10)}` : "";
  // 운영자 11/16: 장중엔 외국인(09:20~)·기관(09:50~) 추정 가집계를 먼저, 없으면 직전 확정치. 프로그램은 KRX·넥스트레이드(08시 프리마켓) 나눠 표시
  const sgE = (v) => v == null ? "-" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${eok(Math.abs(v))}`;
  // 운영자 11/17: 키움 장중 집계(est_kw)를 두 번째 증권사로 나란히 — 한투 추정이 없으면 키움 값을 본 값으로
  const kwSub = (r, k) => r.est_kw && r.est_kw[k] != null ? `<small class="fl-k">키움 ${sgE(r.est_kw[k])}</small>` : "";
  // 12/1 운영자: 예정 시각이 아니라 한투 응답에 새 차수가 확인된 시각(round_at)으로 표시, 기관 첫 집계 전은 '미집계'
  const invCell = (r, k) => r.est ? (r.est[k] == null ? `<span class="dim">미집계</span>${kwSub(r, k)}`
    : `${eokS(r.est[k])}<small class="fl-k">추정 ${esc(r.est.round || "")}${r.est.round_at ? ` · ${esc(r.est.round_at)} 확인` : ""}</small>${kwSub(r, k)}`)
    : r.est_kw && r.est_kw[k] != null ? `${eokS(r.est_kw[k])}<small class="fl-k">키움 장중 ${esc(r.est_kw.hm || "")}</small>` : r.inv ? eokS(r.inv[k]) : "-";
  const progCell = (r) => !r.prog ? '<span class="dim">-</span>' : `${eokS(r.prog.amt)}${r.prog.nxt != null && r.prog.krx != null ? `<small class="fl-k">KRX ${sgE(r.prog.krx)} · NXT ${sgE(r.prog.nxt)}</small>` : r.prog.nxt != null ? '<small class="fl-k">NXT 프리마켓</small>' : ""}`;
  // 12/1 운영자: 외국인 순매도 전환(코스피 현물·K200 선물) — 새 집계(NH 시각)가 나왔을 때만 판정한 결과, 사실만
  const frgnTurnRow = (ft) => {
    if (!ft) return "";
    const one = (m) => { if (!m || m.val == null) return ""; const ev = (m.events || []).slice(-1)[0];
      return `${esc(m.name)} 외국인 ${sgE(m.val * 1e8)} <small>NH ${esc((m.hour || "").slice(0, 5))}</small>${ev ? ` <b class="${cls(ev.kind === "turn_sell" ? -1 : 1)}">${ev.kind === "turn_sell" ? "순매도 전환" : "순매수 전환"} ${esc(ev.hour.slice(0, 5))}</b>` : ""}`; };
    const parts = [one(ft.kospi), one(ft.fut)].filter(Boolean);
    return parts.length ? `<div><span>외국인 전환 <small>장중 잠정</small></span>${parts.join(" · ")}</div>` : "";
  };
  const invSub = (rows, dd) => { const e = (rows.find((r) => r.est) || {}).est; return e ? `오늘 추정 ${e.round || ""}` : dd; };
  function flowTable(g, n, compact) {
    const rows = compact ? [...g.rows].sort((a, b) => (b.val || 0) - (a.val || 0)).slice(0, n) : sortRows(g.rows, "flow").slice(0, n);
    const invDay = (rows.find((r) => r.inv) || {}).inv;
    const dd = invDay ? md(invDay.day) : "";
    const head = compact ? "<tr><th>종목</th><th>등락</th><th>거래대금</th></tr>"
      : `<tr>${sth("flow", "name", "종목")}${sth("flow", "chg", "등락")}${sth("flow", "val", "거래대금", "통합")}${sth("flow", "mcap", "시가총액")}${sth("flow", "win", "외국계 창구", "오늘")}${sth("flow", "frgn", "외국인", invSub(rows, dd))}${sth("flow", "org", "기관", invSub(rows, dd))}${sth("flow", "s5", "외국인·기관", "3일 합계")}${sth("flow", "prog", "프로그램", "오늘 통합")}${sth("flow", "prog5", "프로그램", "5일 합계")}</tr>`;
    const body = rows.map((r) => `<tr><td class="fl-n">${esc(r.name)}</td><td>${pct(r.chg)}</td><td>${r.val ? eok(r.val) : "-"}${!compact && r.val_krx && r.val - r.val_krx > 1e8 ? `<small class="fl-k">KRX ${eok(r.val_krx)}</small>` : ""}</td>${compact ? "" : `
      <td>${mcapS(r.mcap)}</td><td>${r.win ? eokS(r.win.amt) : "-"}</td><td>${invCell(r, "frgn")}</td><td>${invCell(r, "org")}</td>
      <td class="fl-5">${r.inv ? `${eokS(r.inv.frgn3 ?? r.inv.frgn5)} / ${eokS(r.inv.org3 ?? r.inv.org5)}` : "-"}</td><td>${progCell(r)}</td><td>${r.prog ? eokS(r.prog.amt5) : '<span class="dim">-</span>'}</td>`}</tr>`).join("");
    return `<div class="fl-g"><p class="fl-gh">${g.icon || ""} ${esc(g.name)}${g.n ? ` <small>상승 ${g.up}/${g.n}종목</small>` : ""}</p>
      <div class="fl-scroll"><table class="fl-t">${head}${body}</table></div></div>`;
  }
  /* ── 🏛️ S7: 코스피 영향 큰 삼성·SK 7종목 — 지수 기여 포인트, S7 제외 코스피, 수급 ── */
  let s7 = null;
  function normalizeS7(j) {
    const raw = j.s7, live = (j.kr || {}).KOSPI, base = raw && raw.kospi;
    if (!raw || !live || !base || Math.abs(live.chg || 0) < 0.5 || Math.sign(base.chg || 0) === Math.sign(live.chg || 0)) return raw;
    const copy = JSON.parse(JSON.stringify(raw)), quotes = new Map();
    for (const g of ((j.flows || {}).groups || [])) for (const r of (g.rows || [])) if (r.code) quotes.set(String(r.code), r);
    const kr = j.kr || {};
    if (kr.SMSN) quotes.set("005930", kr.SMSN);
    if (kr.SKHX) quotes.set("000660", kr.SKHX);
    let verified = 0;
    for (const r of copy.rows || []) {
      const q = quotes.get(String(r.code));
      r.indexUnverified = !q;
      r.pts = null; r.w = null;
      if (q && Number.isFinite(+q.px) && Number.isFinite(+q.chg)) {
        r.px = +q.px; r.chg = +q.chg;
        if (q.val != null) r.val = q.val;
        verified++;
      } else { r.px = null; r.chg = null; r.val = null; }
    }
    copy.kospi = { ...copy.kospi, px: live.px, prev: live.prev, pts: live.px - live.prev, chg: live.chg, up: null, dn: null };
    copy.s7 = { pts: null, w: null, share: null, ex_pts: null, ex_chg: null };
    copy.reconcile = { verified, total: (copy.rows || []).length };
    return copy;
  }
  /* ── 📐 추세 판단(운영자 11/17): 하락 채널 상단 돌파(+1%·5일선 위)가 진짜 반등 · 실시간 캔들 · 기록 ── */
  let chanOpen = null;
  /* https://github.com/lipis/flag-icons (4x3)
The MIT License (MIT)

Copyright (c) 2013 Panayiotis Lipiridis

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies
of the Software, and to permit persons to whom the Software is furnished to do
so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
  */
  const marketFlag = (label, svg) =>
    `<img class="ch-market-flag" alt="${label}" width="20" height="15" style="display:inline-block;width:1.15em;height:.8625em;vertical-align:-.05em;border-radius:1px" src="data:image/svg+xml,${encodeURIComponent(svg)}">`;
  const CH_FLAG = {
    kr: marketFlag("한국", "<svg xmlns=\"http://www.w3.org/2000/svg\" xmlns:xlink=\"http://www.w3.org/1999/xlink\" id=\"flag-icons-kr\" viewBox=\"0 0 640 480\">\n  <defs>\n    <clipPath id=\"kr-a\">\n      <path fill-opacity=\".7\" d=\"M-95.8-.4h682.7v512H-95.8z\"/>\n    </clipPath>\n  </defs>\n  <g fill-rule=\"evenodd\" clip-path=\"url(#kr-a)\" transform=\"translate(89.8 .4)scale(.9375)\">\n    <path fill=\"#fff\" d=\"M-95.8-.4H587v512H-95.8Z\"/>\n    <g transform=\"rotate(-56.3 361.6 -101.3)scale(10.66667)\">\n      <g id=\"kr-c\">\n        <path id=\"kr-b\" fill=\"#000001\" d=\"M-6-26H6v2H-6Zm0 3H6v2H-6Zm0 3H6v2H-6Z\"/>\n        <use xlink:href=\"#kr-b\" width=\"100%\" height=\"100%\" y=\"44\"/>\n      </g>\n      <path stroke=\"#fff\" d=\"M0 17v10\"/>\n      <path fill=\"#cd2e3a\" d=\"M0-12a12 12 0 0 1 0 24Z\"/>\n      <path fill=\"#0047a0\" d=\"M0-12a12 12 0 0 0 0 24A6 6 0 0 0 0 0Z\"/>\n      <circle cy=\"-6\" r=\"6\" fill=\"#cd2e3a\"/>\n    </g>\n    <g transform=\"rotate(236.3 191.2 62.2)scale(10.66667)\">\n      <use xlink:href=\"#kr-c\" width=\"100%\" height=\"100%\"/>\n      <path stroke=\"#fff\" d=\"M0-23.5v3M0 17v3.5m0 3v3\"/>\n    </g>\n  </g>\n</svg>"),
    us: marketFlag("미국", "<svg xmlns=\"http://www.w3.org/2000/svg\" id=\"flag-icons-us\" viewBox=\"0 0 640 480\">\n  <path fill=\"#bd3d44\" d=\"M0 0h640v480H0\"/>\n  <path stroke=\"#fff\" stroke-width=\"37\" d=\"M0 55.3h640M0 129h640M0 203h640M0 277h640M0 351h640M0 425h640\"/>\n  <path fill=\"#192f5d\" d=\"M0 0h364.8v258.5H0\"/>\n  <marker id=\"us-a\" markerHeight=\"30\" markerWidth=\"30\">\n    <path fill=\"#fff\" d=\"m14 0 9 27L0 10h28L5 27z\"/>\n  </marker>\n  <path fill=\"none\" marker-mid=\"url(#us-a)\" d=\"m0 0 16 11h61 61 61 61 60L47 37h61 61 60 61L16 63h61 61 61 61 60L47 89h61 61 60 61L16 115h61 61 61 61 60L47 141h61 61 60 61L16 166h61 61 61 61 60L47 192h61 61 60 61L16 218h61 61 61 61 60z\"/>\n</svg>"),
    jp: marketFlag("일본", "<svg xmlns=\"http://www.w3.org/2000/svg\" id=\"flag-icons-jp\" viewBox=\"0 0 640 480\">\n  <defs>\n    <clipPath id=\"jp-a\">\n      <path fill-opacity=\".7\" d=\"M-88 32h640v480H-88z\"/>\n    </clipPath>\n  </defs>\n  <g fill-rule=\"evenodd\" stroke-width=\"1pt\" clip-path=\"url(#jp-a)\" transform=\"translate(88 -32)\">\n    <path fill=\"#fff\" d=\"M-128 32h720v480h-720z\"/>\n    <circle cx=\"523.1\" cy=\"344.1\" r=\"194.9\" fill=\"#bc002d\" transform=\"translate(-168.4 8.6)scale(.76554)\"/>\n  </g>\n</svg>"),
    tw: marketFlag("대만", "<svg xmlns=\"http://www.w3.org/2000/svg\" id=\"flag-icons-tw\" viewBox=\"0 0 640 480\">\n  <clipPath id=\"tw-a\">\n    <path d=\"M0 0h640v480H0z\"/>\n  </clipPath>\n  <g clip-path=\"url(#tw-a)\">\n    <path fill=\"red\" d=\"M0 0h720v480H0z\"/>\n    <path fill=\"#000095\" d=\"M0 0h360v240H0z\"/>\n    <g fill=\"#fff\">\n      <path d=\"m154 126.9-2.5 9.6 9.4 2.6-1.8-7.1zm46.9 5.1-1.8 7.1 9.4-2.6-2.5-9.6zm-41.8-24-5.1 5.1 1.9 6.9z\"/>\n      <path d=\"m155.9 120-1.9 6.9 5.1 5.1z\"/>\n      <path d=\"m154 113.1-6.9 6.9 6.9 6.9 1.9-6.9zm14 27.8 5.1 5.1 6.9-1.9zm18.9 5.1 9.6 2.5 2.6-9.4-7.1 1.8z\"/>\n      <path d=\"m192 140.9 7.1-1.8 1.8-7.1zm-31.1-1.8 2.6 9.4 9.6-2.5-5.1-5.1zm19.1 5 6.9 1.9 5.1-5.1z\"/>\n      <path d=\"m173.1 146 6.9 6.9 6.9-6.9-6.9-1.9zm-12.2-45.1-9.4 2.6 2.5 9.6 5.1-5.1zm-1.8 31.1 1.8 7.1 7.1 1.8zm45-12 1.9-6.9-5.1-5.1z\"/>\n      <path d=\"m168 99.1-7.1 1.8-1.8 7.1zm32.9 8.9-1.8-7.1-7.1-1.8zm5.1 18.9 6.9-6.9-6.9-6.9-1.9 6.9z\"/>\n      <path d=\"m200.9 108-8.9-8.9-12-3.2-12 3.2-8.9 8.9-3.2 12 3.2 12 8.9 8.9 12 3.2 12-3.2 8.9-8.9 3.2-12z\"/>\n      <path d=\"m200.9 132 5.1-5.1-1.9-6.9zm5.1-18.9 2.5-9.6-9.4-2.6 1.8 7.1zm-6.9-12.2-2.6-9.4-9.6 2.5 5.1 5.1zm-26-6.9-9.6-2.5-2.6 9.4 7.1-1.8zm6.9 1.9-6.9-1.9-5.1 5.1z\"/>\n      <path d=\"m186.9 94-6.9-6.9-6.9 6.9 6.9 1.9z\"/>\n      <path d=\"m192 99.1-5.1-5.1-6.9 1.9zM173.1 146l-9.6 2.5 4.5 16.6 12-12.2zm-5.1 19.1 12 44.9 12-44.9-12-12.2zm-7.1-26-9.4-2.6-4.4 16.4 16.4-4.4z\"/>\n      <path d=\"m147.1 152.9-12 45.1 32.9-32.9-4.5-16.6zm-12-20.9L102 165.1l45.1-12.2 4.4-16.4z\"/>\n      <path d=\"m154 126.9-6.9-6.9-12 12 16.4 4.5zm0-13.8-2.5-9.6-16.4 4.5 12 12z\"/>\n      <path d=\"M135.1 108 90 120l45.1 12 12-12zm90 24-16.6 4.5 4.4 16.4 45.1 12.2z\"/>\n      <path d=\"m199.1 139.1-2.6 9.4 16.4 4.4-4.4-16.4zm-12.2 6.9-6.9 6.9 12 12.2 4.5-16.6zm19.1-19.1 2.5 9.6 16.6-4.5-12.2-12z\"/>\n      <path d=\"m192 165.1 33.1 32.9-12.2-45.1-16.4-4.4zm7.1-64.2 9.4 2.6 4.4-16.4-16.4 4.4z\"/>\n      <path d=\"M225.1 108 258 75.1l-45.1 12-4.4 16.4zm-12.2-20.9L225.1 42 192 75.1l4.5 16.4zm12.2 44.9 44.9-12-44.9-12-12.2 12z\"/>\n      <path d=\"m206 113.1 6.9 6.9 12.2-12-16.6-4.5zm-38-38L135.1 42l12 45.1 16.4 4.4z\"/>\n      <path d=\"m160.9 100.9 2.6-9.4-16.4-4.4 4.4 16.4z\"/>\n      <path d=\"m147.1 87.1-45.1-12 33.1 32.9 16.4-4.5zm39.8 6.9 9.6-2.5-4.5-16.4-12 12z\"/>\n      <path d=\"M192 75.1 180 30l-12 45.1 12 12z\"/>\n      <path d=\"m173.1 94 6.9-6.9-12-12-4.5 16.4z\"/>\n    </g>\n    <circle cx=\"180\" cy=\"120\" r=\"51.1\" fill=\"#000095\"/>\n    <circle cx=\"180\" cy=\"120\" r=\"45.1\" fill=\"#fff\"/>\n  </g>\n</svg>"),
    cn: marketFlag("중국", "<svg xmlns=\"http://www.w3.org/2000/svg\" xmlns:xlink=\"http://www.w3.org/1999/xlink\" id=\"flag-icons-cn\" viewBox=\"0 0 640 480\">\n  <defs>\n    <path id=\"cn-a\" fill=\"#ff0\" d=\"M-.6.8 0-1 .6.8-1-.3h2z\"/>\n  </defs>\n  <path fill=\"#ee1c25\" d=\"M0 0h640v480H0z\"/>\n  <use xlink:href=\"#cn-a\" width=\"30\" height=\"20\" transform=\"matrix(71.9991 0 0 72 120 120)\"/>\n  <use xlink:href=\"#cn-a\" width=\"30\" height=\"20\" transform=\"rotate(239 133.7 -44)scale(23.99992 23.99978)\"/>\n  <use xlink:href=\"#cn-a\" width=\"30\" height=\"20\" transform=\"rotate(-98.1 185.6 -77)scale(24 23.9997)\"/>\n  <use xlink:href=\"#cn-a\" width=\"30\" height=\"20\" transform=\"rotate(-74 255.4 -107)scale(23.99998 23.99972)\"/>\n  <use xlink:href=\"#cn-a\" width=\"30\" height=\"20\" transform=\"rotate(-51.3 344.8 -141.8)scale(23.99989 23.99982)\"/>\n</svg>"),
    hk: marketFlag("홍콩", "<svg xmlns=\"http://www.w3.org/2000/svg\" xmlns:xlink=\"http://www.w3.org/1999/xlink\" id=\"flag-icons-hk\" viewBox=\"0 0 640 480\">\n  <path fill=\"#ec1b2e\" d=\"M0 0h640v480H0\"/>\n  <path id=\"hk-a\" fill=\"#fff\" d=\"M346.3 103.1C267 98 230.6 201.9 305.6 240.3c-26-22.4-20.6-55.3-10.1-72.4l1.9 1.1c-13.8 23.5-11.2 52.7 11.1 71-12.7-12.3-9.5-39 12.1-48.9s23.6-39.3 16.4-49.1q-14.7-25.6 9.3-38.9M307.9 164l-4.7 7.4-1.8-8.6-8.6-2.3 7.8-4.3-.6-8.9 6.5 6.1 8.3-3.3-3.7 8.1 5.6 6.8z\"/>\n  <use xlink:href=\"#hk-a\" transform=\"rotate(72 312.5 243.5)\"/>\n  <use xlink:href=\"#hk-a\" transform=\"rotate(144 312.5 243.5)\"/>\n  <use xlink:href=\"#hk-a\" transform=\"rotate(216 312.5 243.5)\"/>\n  <use xlink:href=\"#hk-a\" transform=\"rotate(288 312.5 243.5)\"/>\n</svg>"),
    eu: marketFlag("유럽연합", "<svg xmlns=\"http://www.w3.org/2000/svg\" xmlns:xlink=\"http://www.w3.org/1999/xlink\" id=\"flag-icons-eu\" viewBox=\"0 0 640 480\">\n  <defs>\n    <g id=\"eu-d\">\n      <g id=\"eu-b\">\n        <path id=\"eu-a\" d=\"m0-1-.3 1 .5.1z\"/>\n        <use xlink:href=\"#eu-a\" transform=\"scale(-1 1)\"/>\n      </g>\n      <g id=\"eu-c\">\n        <use xlink:href=\"#eu-b\" transform=\"rotate(72)\"/>\n        <use xlink:href=\"#eu-b\" transform=\"rotate(144)\"/>\n      </g>\n      <use xlink:href=\"#eu-c\" transform=\"scale(-1 1)\"/>\n    </g>\n  </defs>\n  <path fill=\"#039\" d=\"M0 0h640v480H0z\"/>\n  <g fill=\"#fc0\" transform=\"translate(320 242.3)scale(23.7037)\">\n    <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" y=\"-6\"/>\n    <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" y=\"6\"/>\n    <g id=\"eu-e\">\n      <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" x=\"-6\"/>\n      <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" transform=\"rotate(-144 -2.3 -2.1)\"/>\n      <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" transform=\"rotate(144 -2.1 -2.3)\"/>\n      <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" transform=\"rotate(72 -4.7 -2)\"/>\n      <use xlink:href=\"#eu-d\" width=\"100%\" height=\"100%\" transform=\"rotate(72 -5 .5)\"/>\n    </g>\n    <use xlink:href=\"#eu-e\" width=\"100%\" height=\"100%\" transform=\"scale(-1 1)\"/>\n  </g>\n</svg>"),
    vix: "⚠️", crypto: "₿"
  };
  CH_FLAG.kr_index = CH_FLAG.kr;
  // 12/7: 지수는 통화가 아니라 포인트(S&P500 이 '$7,297' 로 보이던 문제)
  const CME_INDEX_FUTURES = new Set(["NQ=F", "ES=F"]);
  const CH_POINTS = new Set(["^GSPC", "^IXIC", "^SOX", "^GDAXI", "^FCHI", "^STOXX50E", "^HSI", "000001.SS"]);
  const chFlag = (g) => g.country === "홍콩" ? CH_FLAG.hk : CH_FLAG[g.cc] || "";
  const chartPriceFormat = {
    kr_index: new Intl.NumberFormat(marketLocale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
    us: new Intl.NumberFormat(marketLocale, { style: "currency", currency: "USD" }),
    kr: new Intl.NumberFormat(marketLocale, { style: "currency", currency: "KRW" }),
    jp: new Intl.NumberFormat(marketLocale, { style: "currency", currency: "JPY" }),
    tw: new Intl.NumberFormat(marketLocale, { style: "currency", currency: "TWD" }),
    cn: new Intl.NumberFormat(marketLocale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }),   // 중국·홍콩: 통화가 종목마다 달라(HK$·위안) 이름에 표기
    crypto: new Intl.NumberFormat(marketLocale, { style: "currency", currency: "USD", maximumFractionDigits: 0 }),
  };
  chartPriceFormat.vix = chartPriceFormat.kr_index;              // 11/30 운영자: VIX 는 포인트
  chartPriceFormat.eu = chartPriceFormat.kr_index;               // 12/7: 유럽 지수는 포인트
  const chFmt = (cc, value) => value == null ? "-"
    : (chartPriceFormat[cc] || chartPriceFormat.kr).format(value) + (cc === "kr_index" || cc === "vix" || cc === "eu" ? " pt" : "");
  function chGlyph(r) {                                       // 오늘 봉(시가·고가·저가·현재가) 작은 그림
    const [, o, h, l, c] = r, rng = (h - l) || 1, Y = (v) => 3 + (h - v) / rng * 26, col = c >= o ? "var(--market-up)" : "var(--market-down)";
    return `<svg class="ch-gl" viewBox="0 0 14 32" aria-hidden="true"><line x1="7" x2="7" y1="${Y(h)}" y2="${Y(l)}" stroke="${col}" stroke-width="1.4"/><rect x="2.5" y="${Y(Math.max(o, c))}" width="9" height="${Math.max(1.5, Math.abs(Y(o) - Y(c)))}" fill="${col}" rx="1"/></svg>`;
  }
  // 📏 수평선(운영자 11/19 "수평 및 채널 추세선에서 움직이는 걸 숫자로"): 좌우 3봉보다 높은 고점·낮은 저점(스윙) 중
  // 현재가 바로 위 고점 = 수평 저항, 바로 아래 저점 = 수평 지지. 
  function chLevels(rows, px) {
    const n = rows.length, k = 3, from = Math.max(0, n - 80), ph = [], pl = [];
    for (let i = from + k; i < n - 2; i++) {
      let isH = true, isL = true;
      for (let j = i - k; j <= Math.min(n - 1, i + k); j++) { if (j === i) continue; if (rows[j][2] > rows[i][2]) isH = false; if (rows[j][3] < rows[i][3]) isL = false; }
      if (isH) ph.push(i); if (isL) pl.push(i);
    }
    const touch = (v, col) => rows.slice(from).filter((r) => Math.abs(r[col] / v - 1) <= 0.01).length;
    const pick = (idx, col, above) => { let best = null;
      idx.forEach((i) => { const v = rows[i][col]; if (above ? v > px : v < px) if (!best || (above ? v < best.v : v > best.v)) best = {i, v}; });
      return best && {...best, n: touch(best.v, col)}; };
    return {res: pick(ph, 2, true), sup: pick(pl, 3, false), top: Math.max(...rows.slice(from).map((r) => r[2]))};
  }
  // 12/14 운영자 "코스피 전고점은 5,682(12/4), 전저점 지지는 4,600 부근(11/23)": 전고점·전저점 = 가장 최근의 큰 고점·저점.
  //   12/14 운영자 "전고점은 딱 직전 고점 하나, 그걸 넘으면 그 위 고점": 고점 = 앞뒤 2봉보다 높은 봉(뒤 2봉이 있어야 확정),
  //   그 뒤로 한 번도 넘지 않은 것 가운데 현재가보다 위이면서 날짜가 가장 가까운 하나. 전저점은 반대(뒤에 깨지지 않은 저점).
  //   예) 코스피 12/11: 12/4 5,682.55(전고점) · 11/23 4,586.80(전저점). SKDD: 12/7 8.25는 12/10에 넘었으므로 11/25 13.16.
  // 12/18 운영자 "전고점 일봉 저항이 짧아서 안 보일 수 있으니까 주봉 저항 확실히": 주봉(이번 주 봉 제외) 고점 중 앞뒤 2주보다 높은 봉,
  //   지금 가격 위 가장 가까운 것 = 주봉 저항. 자동매매 분할 매도(market-site long_pick.next_res)와 같은 규칙.
  function chWkRes(rows, px) {
    const r = rows.slice(0, -1), k = 2; let best = null;
    for (let i = k; i < r.length; i++) {
      const h = r[i][2]; let ok = true;
      for (let j = i - k; j <= Math.min(r.length - 1, i + k); j++) if (j !== i && (j < i ? r[j][2] >= h : r[j][2] > h)) { ok = false; break; }
      if (ok && h > px * 1.002 && (!best || h < best.v)) best = {i, v: h, d: r[i][0]};
    }
    return best;
  }
  // 12/20 운영자 "주봉상 저점도 표시 — 일봉상 저점과 비슷할 것": 주봉 저점 = 앞뒤 한 주보다 낮은 주봉(마지막 완성 주는 앞만 비교),
  //   그 뒤로 깨지지 않았고 지금 가격 아래이면서 날짜가 가장 가까운 것. 진행 중인 이번 주 봉은 후보에서 뺀다.
  function chWkLow(rows, px, cur) {
    const r = cur ? rows.slice(0, -1) : rows, n = r.length; let minAfter = cur ? rows[rows.length - 1][3] : Infinity;
    for (let i = n - 1; i >= 1; i--) {
      const l = r[i][3];
      if (l < px && l < minAfter && l < r[i - 1][3] && (i === n - 1 || l < r[i + 1][3])) return {i, v: l};
      minAfter = Math.min(minAfter, l);
    }
    return null;
  }
  // 12/20 운영자 "브로드컴·마벨처럼 저점이 안 맞아 보이는 차트 — 확실한 저점 위치": 주봉 저점은 일봉 전저점(chPivots, 일봉 차트의
  //   청록 칸과 같은 값·같은 날)을 그 날이 든 주에 그대로 찍는다. 일봉 전저점이 없거나(신저가 구간) 주봉 화면 밖이면 chWkLow 로.
  function chWkSup(it, w, rows, px) {
    const d = w.daily?.length ? chPivots(w.daily, w.px || px, it.odd_days || []).sup : null;
    if (d && d.v < px) {
      const wk = chMonday(w.daily[d.i][0], w.nowMs), i = rows.findIndex((r) => r[0] === wk);
      if (i >= 0) return {i, v: d.v, from: "daily"};
    }
    return chWkLow(rows, px, w.cur);
  }
  function chPivots(rows, px, oddDays = []) {
    const n = rows.length, k = 2, odd = new Set(oddDays), piv = (i, col, hi) => {
      for (let j = i - k; j <= i + k; j++) if (j !== i && !odd.has(rows[j][0]) && (hi ? rows[j][col] > rows[i][col] : rows[j][col] < rows[i][col])) return false;
      return true;
    };
    let res = null, sup = null, maxAfter = -Infinity, minAfter = Infinity;
    for (let i = n - 1; i >= k && (!res || !sup); i--) {
      if (odd.has(rows[i][0])) continue;
      if (i <= n - 1 - k) {
        if (!res && rows[i][2] > px && rows[i][2] > maxAfter && piv(i, 2, true)) res = {i, v: rows[i][2]};
        if (!sup && rows[i][3] < px && rows[i][3] < minAfter && piv(i, 3, false)) sup = {i, v: rows[i][3]};
      }
      maxAfter = Math.max(maxAfter, rows[i][2]); minAfter = Math.min(minAfter, rows[i][3]);
    }
    return {res, sup};                                          // 위로 남은 고점이 없으면(신고가 구간) 전고점 칸도 없음
  }
  // 📐 주봉 보기(12/13 운영자 "정규장 5주 20주 우선"): 카드마다 「일봉 | 주봉」 전환. 보기 전용 — 상태·시그널·판정은 일봉 그대로.
  //   data/weekly.json(Actions)·live 브랜치 weekly.json(오라클) — tools/chan_weekly.py, 정규장 주봉·그 주 월요일 날짜 — 주봉을 처음 열 때만 받는다(10분마다 새로).
  //   이번 주 봉의 고가·저가·종가는 카드 정규장 현재가로 덧그린다. 5주선·20주선은 여기서 계산.
  const WK_SRC = ["data/weekly.json", "https://raw.githubusercontent.com/ingforme82-commits/trend-lab/live/weekly.json"];
  const chTf = {all: false, on: new Set(), off: new Set()};
  const chWkState = {data: null, at: 0, loading: false, failAt: 0, failed: false};
  // 12/14 운영자 "전체 일봉·전체 주봉 불필요": 전체 전환 버튼을 없애고 카드별 「일봉 | 주봉」만 남긴다(예전에 저장된 '전체 주봉'도 쓰지 않음).
  const chIsWk = (code) => chTf.on.has(code) || (chTf.all && !chTf.off.has(code));
  function chLoadWk() {
    const w = chWkState, now = Date.now();
    if (w.loading || (w.data && now - w.at < 10 * 60000) || now - w.failAt < 60000) return;
    w.loading = true;
    const t = Math.floor(now / 600000), get = (u) => fetch(`${u}?t=${t}`).then((r) => r.ok ? r.json() : null).catch(() => null);
    // 두 곳 중 종목마다 더 최근에 받은 값: 사이트 data/weekly.json(GitHub Actions, 3시간마다) · live 브랜치 weekly.json(오라클)
    Promise.all(WK_SRC.map(get)).then((list) => {
      const items = {};
      for (const j of list) for (const [c, e] of Object.entries(j?.items || {})) if (e?.rows?.length >= (c === "998405.T" ? 50 : 1) && (!items[c] || (e.at || 0) > (items[c].at || 0))) items[c] = e;
      if (Object.keys(items).length) { w.data = {items}; w.at = Date.now(); w.failed = false; } else { w.failAt = Date.now(); w.failed = true; }
    }).finally(() => { w.loading = false; drawChan(); });
  }
  const chIso = (d) => `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
  function chMonday(md, nowMs = Date.now()) {                   // 'MM/DD'(카드 거래일) → 그 주 월요일 'YYYY-MM-DD'(연초의 12월 날짜는 작년)
    const m = /^(\d{1,2})\/(\d{1,2})/.exec(md || ""); if (!m) return null;
    const today = new Date(nowMs + 9 * 3600e3);
    let d = new Date(Date.UTC(today.getUTCFullYear(), +m[1] - 1, +m[2]));
    if (d - today > 2 * 86400e3) d = new Date(Date.UTC(today.getUTCFullYear() - 1, +m[1] - 1, +m[2]));
    d = new Date(d - ((d.getUTCDay() + 6) % 7) * 86400e3);
    return chIso(d);
  }
  // 12/18 운영자 "일봉 주봉 똑같이 시간외 포함하자": 주봉은 일봉 차트에 그린 봉과 같은 봉으로 만든다.
  //   view = 일봉 차트가 실제로 그린 자료 {rows, px, day, live} — 미국은 프리·애프터·오버나이트 포함, 한국은 NXT 포함.
  //   일봉이 있는 주는 그 주 일봉으로 시가·고가·저가·종가를 다시 만든다(첫 주는 일부만 있을 수 있어 고가·저가만 넓힘).
  //   일봉이 없는 옛 주는 받은 주봉 그대로. 이번 주 봉의 종가는 카드 현재가(시간외 포함).
  function chWkRows(it, nowMs = Date.now(), market = "", view = null) {   // → {rows, cur(이번 주 진행 중), wait(새 주 봉 준비 중), ext} | null
    const us = (market === "us" || ["^GSPC", "^IXIC", "^SOX"].includes(it.code)) && !it.code.endsWith("=F");
    const daily = (view?.rows?.length ? view.rows : (it.display?.rows || it.rows || it.trend?.rows || [])).filter((d) => d[2] > 0 && d[3] > 0);
    const ny = us && new Intl.DateTimeFormat("en-CA", {timeZone:"America/New_York", year:"numeric", month:"2-digit", day:"2-digit", hour:"2-digit", minute:"2-digit", hourCycle:"h23"}).formatToParts(nowMs);
    const local = us && Object.fromEntries(ny.map(p => [p.type, p.value]));
    const nyDate = us && new Date(Date.UTC(+local.year, +local.month - 1, +local.day));
    const nyWeek = us && chIso(new Date(+nyDate - ((nyDate.getUTCDay() + 6) % 7) * 86400e3));
    const topixWeekly = it.code === "998405.T" && (chWkState.data?.items?.[it.code]?.rows?.length || 0) >= 2;
    let src = chWkState.data?.items?.[it.code]?.rows, synthetic = false;
    if (!Array.isArray(src) || src.length < 2) {                 // 주봉 자료가 없거나 1줄뿐(530107 등)이면 일봉으로 만든다
      if (!chWkState.data && !chWkState.failed) return null;      // 주봉 파일을 받는 중이면 기다린다
      src = []; synthetic = true;
    }
    const rows = src.map((r) => r.slice()), byWk = new Map(rows.map((r) => [r[0], r]));
    const dwk = new Map();                                        // 일봉 → 주별 [시, 고, 저, 종]
    for (const d of daily) {
      const k = chMonday(d[0], nowMs); if (!k) continue;
      const r = dwk.get(k);
      dwk.set(k, r ? [k, r[1], Math.max(r[2], d[2]), Math.min(r[3], d[3]), d[4]] : [k, d[1], d[2], d[3], d[4]]);
    }
    const first = [...dwk.keys()].sort()[0];
    if (!topixWeekly) for (const [k, b] of dwk) {
      const r = byWk.get(k);
      if (!r) { rows.push(b.slice()); byWk.set(k, rows.at(-1)); continue; }
      if (k === first && !synthetic) { r[2] = Math.max(r[2], b[2]); r[3] = Math.min(r[3], b[3]); continue; }
      r.splice(1, 4, b[1], b[2], b[3], b[4]);
    }
    rows.sort((a, b) => a[0].localeCompare(b[0]));
    if (rows.length < 2) return null;
    const last = rows[rows.length - 1];
    const px = view ? view.px : it.px, day = view ? view.day : it.day, live = view ? view.live : (it.live && !it.stale);
    const wk = chMonday(day, nowMs), todayWk = chMonday(new Date(nowMs + 9 * 3600e3).toISOString().slice(5, 10).replace("-", "/"), nowMs);
    const kDow = new Date(nowMs + 9 * 3600e3).getUTCDay();
    // 이번 주 봉 종가 = 카드 현재가(정규장·시간외 구분 없이 지금 값). 카드 거래일이 이번 주 봉일 때만.
    if (!topixWeekly && live && px > 0 && wk && wk === last[0]) {
      last[2] = Math.max(last[2], px); last[3] = Math.min(last[3], px); last[4] = px;
    }
    // 미국은 금요일 애프터마켓(뉴욕 20시)까지 이번 주 봉 진행 중
    const cur = us ? last[0] === nyWeek && nyDate.getUTCDay() >= 1 && (nyDate.getUTCDay() < 5 || (nyDate.getUTCDay() === 5 && +local.hour < 20)) : last[0] === todayWk && kDow >= 1 && kDow <= 5;
    return {rows, cur, wait: !!(wk && wk > last[0]), synthetic, ext: view?.ext || "", daily, px, nowMs};
  }
  function chWkChart(it, cc, w) {
    const all = w.rows, closes = all.map((r) => r[4]);
    const avg = (k, i) => i + 1 >= k ? closes.slice(i + 1 - k, i + 1).reduce((a, b) => a + b, 0) / k : null;
    const from = Math.max(0, all.length - 52), rows = all.slice(from), n = rows.length, W = 640, H = 230, M = {l: 6, r: 74, t: 10, b: 20};
    const ma5 = rows.map((_, i) => avg(5, from + i)), ma20 = rows.map((_, i) => avg(20, from + i));
    const px = rows[n - 1][4];
    let ymax = Math.max(...rows.map((r) => r[2])), ymin = Math.min(...rows.map((r) => r[3]));
    const pad = Math.max((ymax - ymin) * 0.05, Math.abs(ymax) * 0.001, 0.0001); ymax += pad; ymin -= pad;
    const pw = W - M.l - M.r, ph = H - M.t - M.b, st = pw / (n + 1), X = (i) => M.l + st * (i + 0.5), Y = (v) => M.t + (ymax - v) / (ymax - ymin) * ph;
    const cid = "cw" + it.code.replace(/\W/g, "");
    let s = `<defs><clipPath id="${cid}"><rect x="${M.l}" y="${M.t}" width="${pw}" height="${ph}"/></clipPath></defs>`;
    const grid = [];
    for (let k = 0; k <= 3; k++) { const v = ymin + (ymax - ymin) * k / 3; grid.push(v);
      s += `<line x1="${M.l}" x2="${W - M.r}" y1="${Y(v)}" y2="${Y(v)}" class="ch-grid"/>`; }
    let lastX = -99;                                            // 가로축: 달이 바뀌는 주에 'YY.M'
    rows.forEach((r, i) => { if (i && r[0].slice(0, 7) !== rows[i - 1][0].slice(0, 7) && X(i) - lastX > 44) {
      s += `<text x="${X(i)}" y="${H - 5}" class="ch-ax" text-anchor="middle">${r[0].slice(2, 4)}.${+r[0].slice(5, 7)}</text>`; lastX = X(i); } });
    s += `<g clip-path="url(#${cid})">`;
    const cw = Math.max(2, st * 0.6);
    rows.forEach((r, i) => { const [, o, h, l, c] = r, col = c >= o ? "var(--market-up)" : "var(--market-down)", open = i === n - 1 && w.cur;
      s += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(h)}" y2="${Y(l)}" stroke="${col}"/><rect x="${X(i) - cw / 2}" y="${Y(Math.max(o, c))}" width="${cw}" height="${Math.max(1, Math.abs(Y(o) - Y(c)))}" ${open ? `fill="none" stroke="${col}" stroke-width="1.6" class="ch-live"` : `fill="${col}"`} rx="1"/>`; });
    const line = (arr, cls) => { const pts = arr.map((v, i) => v == null ? "" : `${X(i)},${Y(v)}`).join(" ").trim(); if (pts) s += `<polyline class="${cls}" points="${pts}"/>`; };
    line(ma20, "ch-ma20"); line(ma5, "ch-ma");
    // 12/13 운영자: 현재가·5주선·20주선은 선 색과 오른쪽 가격 칸 색을 같게 — 5주선 검정(5일선과 같음) · 20주선 황토 주황 ·
    //   현재가는 이번 주 봉 색(양봉 빨강·음봉 파랑) 점선.
    //   색이 겹치지 않게 주봉 전고점·전저점은 회색 점선만(칸 없이, 누르면 값).
    const L = chLevels(rows, px), inY = (v) => v != null && v <= ymax && v >= ymin;
    // 12/20 운영자 "주봉상 저점도 표시 · 오른쪽 칸은 5주선·20주선·저점·고점 4개만(현재가는 카드 위에 크게 있으니 칸 없음)":
    //   고점 = 주봉 저항(없으면 주봉 전고점) 진한 빨강 · 저점 = chWkSup(일봉 전저점과 같은 값, 없으면 chWkLow) 청록 — 점선 + 칸.
    const WR = chWkRes(rows, px) || (L.res ? {i: L.res.i, v: L.res.v} : null), WS = chWkSup(it, w, rows, px);
    if (WR && inY(WR.v)) s += `<line x1="${X(WR.i)}" x2="${W - M.r}" y1="${Y(WR.v)}" y2="${Y(WR.v)}" class="ch-hr"><title>주봉 고점 ${chFmt(cc, WR.v)}</title></line>`;
    if (WS && inY(WS.v)) s += `<line x1="${X(WS.i)}" x2="${W - M.r}" y1="${Y(WS.v)}" y2="${Y(WS.v)}" class="ch-hs"><title>주봉 저점 ${chFmt(cc, WS.v)}</title></line>`;
    const pxDir = rows[n - 1][4] >= rows[n - 1][1] ? "up" : "dn";
    s += `<line x1="${M.l}" x2="${W - M.r}" y1="${Y(px)}" y2="${Y(px)}" class="ch-wpx ${pxDir}"/></g>`;
    const v5 = ma5[n - 1], v20 = ma20[n - 1], tags = [];
    for (const [v, k] of [[v5, "t-w5"], [v20, "t-w20"], [WR?.v, "t-hr"], [WS?.v, "t-sup"]]) if (inY(v)) tags.push({label: chFmt(cc, v), k, y: Y(v)});
    tags.sort((a, b) => a.y - b.y);
    for (let i = 1; i < tags.length; i++) if (tags[i].y - tags[i - 1].y < 15) tags[i].y = tags[i - 1].y + 15;
    for (let i = tags.length - 1; i >= 0; i--) { const lim = i === tags.length - 1 ? H - M.b + 6 : tags[i + 1].y - 15; if (tags[i].y > lim) tags[i].y = lim; }
    grid.forEach((v) => { if (!tags.some((t) => Math.abs(t.y - Y(v)) < 12)) s += `<text x="${W - M.r + 5}" y="${Y(v) + 3}" class="ch-ax">${chFmt(cc, v)}</text>`; });
    tags.forEach((t) => s += `<g class="ch-tag ${t.k}"><rect x="${W - M.r + 2}" y="${t.y - 7}" width="${M.r - 3}" height="14" rx="3"/><text x="${W - M.r + 5}" y="${t.y + 4}">${t.label}</text></g>`);
    return `<svg class="ch-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(it.name)} 주봉·5주선·20주선">${s}</svg>`;   // 12/20 운영자 "멘트 불필요 · 차트만 보고 알 수 있게": 차트 아래 설명 줄 없음
  }
  // 카드의 그래프 칸: 주봉을 골랐으면 주봉(자료가 없으면 안내 + 일봉), 아니면 일봉 그대로
  // 2026-11-25 NXT 19:56 저가 및 통합 종가 (시세24, 일별 통합시세).
  // 정규장 원본·신호를 변경하지 않고 표시용 과거 봉만 보완한다.
  function chKrView(reg, quote, now = Date.now()) {
    if (reg.code !== "005930") return null;
    const rows = (quote.rows || []).map(r => {
      if (r[0] === "11/25" && chMonday(r[0], now) === "2026-11-23" &&
          r[1] === 178500 && r[2] === 179900 && r[4] === 170700)
        return [r[0], r[1], r[2], Math.min(r[3], 166000), 166900];
      return r;
    });
    const last = rows.at(-1);
    if (quote.live && !quote.stale && last && last[0] === quote.day && quote.px > 0)
      rows[rows.length-1] = [last[0],last[1],Math.max(last[2],quote.px),Math.min(last[3],quote.px),quote.px];
    return {...quote, rows, display: { ...reg.display, rows }, krView: true};
  }
  // 12/18: 주봉이 쓸 일봉 = 일봉 차트가 그린 봉 그대로 + 카드 현재가. ext = 시간외(us)·NXT(kr)가 들어갔는지(범례 문구용)
  function chWkView(dsrc, it, regular, cc) {
    const rows = dsrc?.rows || [];
    const diff = rows !== regular.rows && rows.some((r) => { const g = (regular.rows || []).find((x) => x[0] === r[0]); return !g || g[1] !== r[1] || g[2] !== r[2] || g[3] !== r[3] || g[4] !== r[4]; });
    return {rows, px: it.px, day: it.day, live: !!(it.live && !it.stale), ext: diff ? (cc === "us" ? "us" : cc === "kr" ? "kr" : "") : ""};
  }
  function chTfBox(it, cc, daily, market, view = null) {
    const wk = chIsWk(it.code);
    const tg = `<div class="ch-tf" role="group" aria-label="봉 단위"><button type="button" data-tf="d" data-code="${esc(it.code)}"${wk ? "" : ' class="on" aria-pressed="true"'}>일봉</button><button type="button" data-tf="w" data-code="${esc(it.code)}"${wk ? ' class="on" aria-pressed="true"' : ""}>주봉</button></div>`;
    const low = '';   // 12/20 운영자: 차트 아래 설명 줄 없음
    if (!wk) return tg + daily() + low;
    const w = chWkRows(it, Date.now(), market, view);
    if (w && w.rows.length >= 2) return tg + chWkChart(it, cc, w) + low;
    if (!chWkState.data) chLoadWk();
    const busy = chWkState.loading || (!chWkState.data && !chWkState.failed);
    return tg + `<p class="ch-leg">${busy ? "주봉 불러오는 중…" : "이 종목은 주봉 자료 준비 중입니다 · 일봉을 보여 드립니다"}</p>` + daily();
  }
  const CH_HIDE = new Set(["YM=F", "229200", "^SOX", "ES=F", "NQ=F"]);   // 12/11 운영자: 지수 선물은 시세 속보와 중복 → 추세 흐름에서 뺌(지수 카드의 선물 실시간 칸·SQQQ 기준은 유지)
  function antSessionPrices(it, cc) {
    const ny = new Intl.DateTimeFormat("sv-SE", {timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"});
    const nyClock = new Intl.DateTimeFormat("en-GB", {timeZone: "America/New_York", hour: "2-digit", minute: "2-digit", hourCycle: "h23"});
    const bars = (it.bars || []).filter((bar) => Number.isFinite(bar[0]) && bar[0] > 0 &&
      Number.isFinite(bar[4]) && bar[4] > 0 && ["reg", "pre", "post"].includes(bar[5])).sort((a, b) => a[0] - b[0]);
    const latest = bars.at(-1);
    const extended = bars.findLast((bar) => bar[5] !== "reg");
    const closeFor = (bar) => {
      const day = ny.format(bar[0]);
      const includeToday = bar[5] === "post";
      const inScope = (at) => includeToday ? ny.format(at) === day : ny.format(at) < day;
      const regular = bars.findLast((row) => row[5] === "reg" && inScope(row[0]));
      const official = Number.isFinite(it.source_at) && it.source_at > 0 && Number.isFinite(it.px) && it.px > 0 &&
        inScope(it.source_at) && nyClock.format(it.source_at) >= "16:00" &&
        (!regular || ny.format(it.source_at) >= ny.format(regular[0]));
      return official ? {px: it.px, at: it.source_at, source: "Yahoo Finance"} :
        regular ? {px: regular[4], at: regular[0], source: regular[6] || "Yahoo Finance", interval: true} : null;
    };
    const finished = latest?.[5] === "reg" && it.source_at > 0 &&
      ny.format(it.source_at) === ny.format(latest[0]) && nyClock.format(it.source_at) >= "16:00";
    const close = latest ? closeFor(finished ? [...latest.slice(0, 5), "post"] : latest) : null;
    const base = extended ? closeFor(extended) : null;
    const stamp = (at) => `${kstDay(at).slice(5).replace("-", "/")} ${hm(at)} KST`;
    const amount = (px, ref) => {
      if (!(ref > 0)) return "";
      const pct = (px / ref - 1) * 100;
      return `<b class="${cls(pct)}">${pct > 0 ? "+" : ""}${pct.toFixed(2)}%</b>`;
    };
    const cell = (kind, label, short, price, change, meta, basis = "") => {
      const detail = [label, meta, basis].filter(Boolean).join(" · ");
      return `<span class="cx ${kind}" title="${esc(detail)}"><span class="cx-l" aria-label="${esc(detail)}">${short}</span>
        <strong class="cx-v">${price > 0 ? chFmt(cc, price) : "—"}</strong>${change}</span>`;
    };
    const regular = cell("cx-cls", close?.interval ? "정규장 마지막 5분봉" : "정규장 종가", "종가", close?.px,
      amount(close?.px, close && !close.interval && close.at === it.source_at ? it.prev_close : null),
      close ? `${ny.format(close.at)} 뉴욕 거래일` : "정규장 종가 확인 중");
    const after = cell("cx-ext", extended ? `시간외 · ${extended[5] === "post" ? "애프터마켓" : "프리마켓"}` : "시간외", extended?.[5] === "post" ? "애프터" : extended ? "프리" : "시간외",
      extended?.[4], extended && base ? amount(extended[4], base.px) : "",
      extended ? `마지막 기록 ${stamp(extended[0])}` : "시간외 기록 없음",
      extended ? (base ? `${ny.format(base.at).slice(5).replace("-", "/")} ${base.interval ? "정규장 마지막 5분봉" : "정규장 종가"} ${chFmt(cc, base.px)} 대비`
        : "같은 세션 기준 종가 확인 중") : "");
    const hasQuote = Number.isFinite(it.px) && it.px > 0 && Number.isFinite(it.source_at) && it.source_at > 0;
    const useQuote = hasQuote && (!latest || it.source_at >= latest[0]);
    const at = useQuote ? it.source_at : latest?.[0];
    const px = useQuote ? it.px : latest?.[4];
    const session = useQuote && it.live ? "reg" : latest?.[5];
    const fresh = at && Date.now() - at >= 0 && Date.now() - at < 10 * 60000;
    const label = session === "reg" && !finished && fresh ? "장중" :
      session === "pre" && fresh ? "프리" : session === "post" && fresh ? "애프터" : "마지막 시세";
    const reference = session === "reg" ? (useQuote ? it.prev_close || close?.px : close?.px) : base?.px;
    const pct = reference > 0 ? (px / reference - 1) * 100 : 0;
    const current = px > 0 ? `<div class="ch-now ch-ant-current"><span class="ch-ptag">${label}</span>
      <span class="ch-quote"><b class="${cls(pct)}">${chFmt(cc, px)}</b>${amount(px, reference)}</span>
      <small class="ch-session">${stamp(at)}</small></div>` : "";
    return `${current}<div class="cx-row ch-ant-prices" aria-label="앤트로픽 세션별 시세">${regular}${after}</div>`;
  }
  // 11/20 운영자 "이제 대장이 ANT와 엔비디아": 상장 초기 종목의 5분봉 종가 흐름
  function chIpoCard(it, cc) {
    const bars = (it.bars || []).filter((row) => row.length >= 5 && row[0] % 300000 === 0 && row.slice(0, 5).every(Number.isFinite));
    const sessions = { pre: "프리마켓", reg: "정규장", post: "애프터마켓" };
    let graph = '<p class="fine">5분봉 시세 대기</p>';
    const refs = [["공모가", it.ipo_px], [`첫 시가${it.open1_day ? " " + it.open1_day.slice(5).replace("-", "/") : ""}`, it.open1], ["상장 뒤 고점", it.hi], ["상장 뒤 저점", it.lo]].filter(([, v]) => Number.isFinite(v) && v > 0);
    if (bars.length) {
      const W = 640, H = 180, left = 8, right = 62, top = 12, bottom = 24;
      const lo = Math.min(...bars.map((row) => row[3]));
      const hi = Math.max(...bars.map((row) => row[2]));
      const pad = (hi - lo) * 0.08 || 1;
      const step = (W - left - right) / bars.length;
      const x = (i) => left + step * (i + 0.5);
      const y = (v) => top + (hi + pad - v) / (hi - lo + 2 * pad) * (H - top - bottom);
      const axis = [...new Set([lo, hi])].map((v) => `<line class="ch-grid" x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}"/><text class="ch-ax" x="${W - right + 4}" y="${y(v) + 4}">${chFmt(cc, v)}</text>`).join("");
      const label = (t) => `${kstDay(t).slice(5)} ${hm(t)}`;
      const candles = bars.map(([, o, h, l, c, session, source], i) => {
        const color = c >= o ? "var(--market-up)" : "var(--market-down)";
        const shade = session === "pre" || session === "post"
          ? `<rect x="${left + i * step}" y="${top}" width="${step}" height="${H - top - bottom}" fill="var(--gold)" opacity=".17"/>`
          : "";
        const width = Math.min(12, step * 0.65);
        return `${shade}<g><title>${label(bars[i][0])} · ${sessions[session] || sessions.reg} · 종가 ${chFmt(cc, c)}</title><line x1="${x(i)}" x2="${x(i)}" y1="${y(h)}" y2="${y(l)}" stroke="${color}"/><rect x="${x(i) - width / 2}" y="${y(Math.max(o, c))}" width="${width}" height="${Math.max(1, Math.abs(y(o) - y(c)))}" fill="${color}"/></g>`;
      }).join("");
      graph = `<svg class="ch-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(it.name)} 정규장·시간외 5분봉">
        ${axis}${candles}<text class="ch-ax" x="${left}" y="${H - 5}">${label(bars[0][0])}</text>
        ${refs.filter(([, v]) => v >= lo - pad && v <= hi + pad).map(([name, v]) => `<line x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}" stroke="var(--gold)" stroke-dasharray="4 3"/><text class="ch-ax" x="${left + 2}" y="${y(v) - 3}">${name} ${chFmt(cc, v)}</text>`).join("")}
        <text class="ch-ax" x="${W - right}" y="${H - 5}" text-anchor="end">${label(bars.at(-1)[0])}</text></svg>`;
    }
    // 11/28 운영자 "지난 번처럼": 11/20 첫 카드의 기준선 3개(공모가·첫 시가·상장 뒤 고점) — 차트 범위 밖이면 글로만
    const px = Number.isFinite(it.px) ? it.px : bars.at(-1)?.[4];
    const refLine = refs.length && px > 0 ? `<p class="ch-lv">${refs.map(([name, v]) => `<span>${name} <b>${chFmt(cc, v)}</b> <small>${px >= v ? "+" : "−"}${Math.abs((px / v - 1) * 100).toFixed(1)}%</small></span>`).join("")}</p>` : "";
    const last = bars.at(-1);
    let summary = "";
    if (it.code === "ANT") summary = antSessionPrices(it, cc);
    else if (last) {
      const session = last[5] || "reg";
      const et = new Intl.DateTimeFormat("en-CA", {
        timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit",
      });
      const day = et.format(last[0]);
      const reference = bars.slice(0, -1).findLast((bar) => (bar[5] || "reg") === "reg"
        && (session === "post" ? et.format(bar[0]) === day : et.format(bar[0]) !== day));
      const ipoDay = new Date(bars[0][0]).toLocaleDateString("sv-SE", { timeZone: "America/New_York" });
      const useIpo = session === "reg" && !reference && ipoDay === it.listed;
      const base = reference?.[4] ?? (useIpo ? it.ipo_px : null);
      const delta = base > 0 ? last[4] - base : null;
      const signed = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(2)}`;
      const tick = delta == null ? "등락 기준가 확인 중"
        : `<b class="${cls(delta)}">${signed(delta)}달러 (${signed(delta / base * 100)}%)</b> <small>${useIpo ? "공모가" : session === "post" ? "당일 정규장 마지막 5분봉 종가" : "직전 정규장 마지막 5분봉 종가"} ${chFmt(cc, base)} 대비</small>`;
      summary = `<p class="ch-lv"><span>${sessions[session] || sessions.reg} <strong class="${delta == null ? "c-fl" : cls(delta)}">${chFmt(cc, last[4])}</strong></span><span>${tick}</span></p>`;
    }
    // 11/30 22시 운영자 "앤트로픽도 일봉상 볼 수 있게 · 색깔 단계 표시 동일 · 추세는 잡히면 표시": 단계 색은 다른 카드와 같은 체계(s1·s2·up),
    //  단계 판정 전이면 회색(wk). 채널·추세선은 일봉이 chan_min(20)개 모이면 서버가 채널 카드로 자동 전환 — 그 전엔 안내만.
    const tone = it.stage ? ["", "s1", "s2", "up"][it.stage] : "wk";
    return `<article class="ch-card ch-ipo${it.code === "ANT" ? " ch-ant" : ""}${it.stage === 3 ? " t-up" : ""}" data-viewport-key="channel:${esc(it.code)}">
      <div class="ch-top"><b class="ch-nm">${esc(it.name)} <small>${esc(it.code)}</small></b></div>${summary}${refLine}${it.code === "ANT" ? '<p class="ch-ant-chart-label">정규장 일봉</p>' : ""}${chIpoDaily(it, cc)}
      ${it.code === "ANT" ? '<p class="ch-ant-chart-label">정규장·시간외 5분봉 <small>음영은 시간외</small></p>' : ""}${graph}
      ${last && it.code !== "ANT" ? `<p class="fine">마지막 봉 · ${sessions[last[5]] || "정규장"} · ${kstDay(last[0]).slice(5)} ${hm(last[0])} · ${chFmt(cc, last[4])}</p>` : ""}</article>`;
  }
  // 상장 초기 종목 일봉(상장일부터 전부): 캔들 · 5일선(5개부터) · 공모가 · 현재가 · 오늘 봉 단계 표시. 채널·추세선은 그리지 않음.
  function chIpoDaily(it, cc) {
    const rows = (it.rows || []).filter((r) => r.length >= 5 && r.slice(1, 5).every(Number.isFinite));
    if (!rows.length) return '<p class="fine">일봉 대기</p>';
    const n = rows.length, W = 640, H = 200, M = {l: 6, r: 74, t: 12, b: 20};
    const px = it.code !== "ANT" && it.px > 0 ? it.px : rows[n - 1][4];
    const ma = rows.map((_, i) => i >= 4 ? rows.slice(i - 4, i + 1).reduce((a, r) => a + r[4], 0) / 5 : null);
    const vals = [...rows.flatMap((r) => [r[2], r[3]]), it.ipo_px, px].filter((v) => v > 0);
    const hi = Math.max(...vals), lo = Math.min(...vals), pad = (hi - lo) * 0.08 || 1;
    const step = (W - M.l - M.r) / Math.max(n, 8), X = (i) => M.l + step * (i + 0.5);
    const Y = (v) => M.t + (hi + pad - v) / (hi - lo + 2 * pad) * (H - M.t - M.b);
    const bw = Math.min(14, step * 0.6);
    let s = rows.map(([d, o, h, l, c], i) => {
      const col = c >= o ? "var(--market-up)" : "var(--market-down)";
      return `<g><title>${esc(d)} · 시가 ${chFmt(cc, o)} · 고가 ${chFmt(cc, h)} · 저가 ${chFmt(cc, l)} · 종가 ${chFmt(cc, c)}</title><line x1="${X(i)}" x2="${X(i)}" y1="${Y(h)}" y2="${Y(l)}" stroke="${col}"/><rect x="${X(i) - bw / 2}" y="${Y(Math.max(o, c))}" width="${bw}" height="${Math.max(1, Math.abs(Y(o) - Y(c)))}" fill="${col}"/></g>`;
    }).join("");
    const mp = ma.map((v, i) => v == null ? null : `${X(i)},${Y(v)}`).filter(Boolean);
    if (mp.length > 1) s += `<polyline class="ch-ma" points="${mp.join(" ")}"/>`;
    if (it.ipo_px > 0) s += `<line x1="${M.l}" x2="${W - M.r}" y1="${Y(it.ipo_px)}" y2="${Y(it.ipo_px)}" stroke="var(--sub)" stroke-dasharray="4 3"/><text class="ch-ax" x="${M.l + 2}" y="${Y(it.ipo_px) - 3}">공모가 ${chFmt(cc, it.ipo_px)}</text>`;
    // 12/14 운영자: 일봉 가격 칸에 현재가는 넣지 않는다(카드 글자로 보임). 5일선 = 검정 칸
    const m5 = ma[n - 1];
    const tg = [...(m5 && m5 <= hi + pad && m5 >= lo - pad ? [[m5, "t-w5"]] : [])]   // 12/14: 현재가 칸 없음(카드 글자로 보임).map(([v, k]) => ({v, k, y: Y(v)})).sort((a, b) => a.y - b.y);
    for (let i = 1; i < tg.length; i++) if (tg[i].y - tg[i - 1].y < 15) tg[i].y = tg[i - 1].y + 15;
    s += tg.map((t) => `<g class="ch-tag ${t.k}"><rect x="${W - M.r + 2}" y="${t.y - 7}" width="${M.r - 3}" height="14" rx="3"/><text x="${W - M.r + 5}" y="${t.y + 4}">${chFmt(cc, t.v)}</text></g>`).join("");
    s += `<text class="ch-ax" x="${M.l}" y="${H - 5}">${esc(rows[0][0])}</text><text class="ch-ax" x="${X(n - 1)}" y="${H - 5}" text-anchor="middle">${esc(rows[n - 1][0])}</text>`;
    return `<svg class="ch-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(it.name)} 상장 뒤 일봉 ${n}개·5일선·공모가">${s}</svg>`;
  }
  // 최근 저점 두 곳에서 수평 지지선을 찾는다.
  function chHorizontalLower(rows) {
    // 최근 완료 일봉에서 최소 세 거래일 떨어진 두 스윙 저점을 찾는다.
    const last = rows.length - 2;
    const pivots = [];
    for (let i = Math.max(1, last - 24); i < last; i++) {
      const low = rows[i][3];
      if (low > 0 && low < rows[i - 1][3] && low <= rows[i + 1][3]) pivots.push(i);
    }
    for (let right = pivots.length - 1; right > 0; right--) {
      const second = pivots[right];
      for (let left = right - 1; left >= 0; left--) {
        const first = pivots[left];
        if (second - first < 3) continue;
        const a = rows[first][3], b = rows[second][3], value = (a + b) / 2;
        if (Math.abs(a - b) / (2 * value) > 0.0075) continue;
        return { first, second, value, floor: Math.min(a, b), ceiling: Math.max(a, b) };
      }
    }
    return null;
  }

  function chVerifiedChannel(it) {
    return !it.channel_reset && it.channel_valid === true && it.channel_width_valid !== false &&
      it.upper_verified !== false && it.lower_verified !== false;
  }
  function chBaseRange(it, market) {
    // 12/14 운영자 "코스닥150·코스피 레버리지 밑에 표시들 없애줘": 한국 레버리지·인버스 카드 아래 기초지수 띠(코스피·코스닥150)는 그리지 않는다
    if (market === "kr") return "";
    if (it.code === "NVDL" || (market === "us" && it.lev?.inverse)) return "";
    const base = it.lev?.base;
    if (!base || !chVerifiedChannel(base) || !(base.px > 0 && base.up_now > base.lo_now && base.lo_now > 0)) return "";
    const left = Math.min(base.lo_now, base.px), right = Math.max(base.up_now, base.px);
    const x = (value) => 8 + 144 * (value - left) / (right - left);
    const cc = /^KOS/.test(base.code) ? "kr_index" : /^\d{6}$/.test(base.code) ? "kr" : "us";
    const name = esc(base.name || base.code);
    return `<div class="ch-base-range"><span>${name}</span><svg viewBox="0 0 160 16" role="img" aria-label="${name} 채널 가격 위치">
      <title>${name} · 현재 ${chFmt(cc, base.px)} · 하단 ${chFmt(cc, base.lo_now)} · 상단 ${chFmt(cc, base.up_now)}</title>
      <line class="ch-base-track" x1="${x(left)}" x2="${x(right)}" y1="8" y2="8"/>
      <line class="ch-base-zone" x1="${x(base.lo_now)}" x2="${x(base.up_now)}" y1="8" y2="8"/>
      <circle class="ch-base-low" cx="${x(base.lo_now)}" cy="8" r="3"/><circle class="ch-base-high" cx="${x(base.up_now)}" cy="8" r="3"/>
      <circle class="ch-base-price" cx="${x(base.px)}" cy="8" r="4"/>
    </svg></div>`;
  }
  // 11/20 운영자 "통합 종가로 하자 · KRX 종가도 따로 표시해 체크(종가가 지금은 기준가)": 5일선 = 통합(KRX+넥장 20시), 등락률 기준가 = KRX 종가
  // 11/21 운영자 "각 종목들 종가와 시간외 현재 시각 금액을 별도로 표시": 정규장 종가 줄 + 시간외(프리·애프터·넥장) 현재가·시각·종가 대비 따로
  function chCloseExt(regular, it, cc) {
    // 11/28 운영자 "전에 했던 방식"(05907d823, 11/21 색 칸): 종가 두 칸을 나란히 — 국내 = KRX 종가 | 통합 종가(넥장 20시),
    // 미국 = 정규장 종가 | 애프터·프리마켓, 일본·대만·중국 = 종가 | 전일 종가(장중엔 전일 종가 | 장중). 현재가·등락은 카드 위 따로 한 줄.
    const sgn = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
    const kc = (v) => v > 0.00005 ? "up" : v < -0.00005 ? "down" : "dim";
    const when = (ms) => { if (!(ms > 0)) return ""; const d = kstDay(ms), t = kstDay(Date.now()); return (d === t ? "" : d.slice(5).replace("-", "/") + " ") + hm(ms); };
    const cell = (k, label, val, sub) => `<div class="cx ${k}"><span class="cx-l">${label}</span><b class="cx-v">${val}</b>${sub ? `<span class="cx-s">${sub}</span>` : ""}</div>`;
    const ext = (label, px, ms, base, vs) => px > 0 && base > 0
      ? cell("cx-ext", label, `<span class="cx-quote"><span class="${kc(px / base - 1)}">${chFmt(cc, px)}</span><span class="cx-pct ${kc(px / base - 1)}">${sgn((px / base - 1) * 100)}</span></span>`, `${vs}${ms > 0 ? ` · ⏱ ${when(ms)}` : ""}`) : "";
    const none = (label, why) => cell("cx-off", label, "—", why);
    // 12/7: 지수 카드의 선물 실시간(미국 CME·유럽 유렉스) — 표시만, 판정엔 안 씀
    const futCell = (fr) => fr && fr.px > 0 && Number.isFinite(fr.chg) ? cell("cx-ext", esc(fr.name) + (fr.live ? " 실시간" : " 마지막"),
      `<span class="cx-quote"><span class="cx-pct ${kc(fr.chg)}">${sgn(fr.chg)}</span></span>`,   // 12/14 운영자: 선물 가격은 지수와 헷갈려 등락률만
      `선물 전일 정산가 대비 · 지수 아님 · 표시만${fr.at > 0 ? ` · ⏱ ${when(fr.at)}` : ""}`) : "";
    const row = (cells) => `<div class="cx-row cx-two">${cells.filter(Boolean).join("")}</div>`;
    const rows = regular.rows || [], n = rows.length;
    if (cc === "kr") {
      const kx = regular.krx_close > 0 ? regular.krx_close : null;
      if (!kx) return "";
      const nx = regular.nxt || {}, hmK = (() => { const d = kst(Date.now()); return d.getHours() * 100 + d.getMinutes(); })();
      const krxOpen = regular.live && hmK >= 900 && hmK < 1530;
      let cells, hideLast;
      if (regular.code === "005930") {
        const uni = regular.uni_close > 0
          ? cell("cx-cls cx-uni", "통합 종가 · 20시", chFmt(cc, regular.uni_close), esc(regular.uni_close_day || "") + (regular.uni_final_at ? " · 20시 마감 시세" : ""))
          : none("통합 종가 · 20시", "확인 중");
        cells = [cell("cx-cls", "KRX 종가 · 기준가", chFmt(cc, kx), esc(regular.krx_close_day || "")), uni];
        const closedView = !krxOpen && regular.krx_close_day && it.base > 0;
        if (closedView) {
          const todayMd = kstDay(Date.now()).slice(5).replace("-", "/");
          const pvIx = n > 0 && rows[n - 1][0] !== todayMd ? n - 1 : n - 2;
          const pvDay = pvIx >= 0 ? rows[pvIx][0] : "";
          const uniPx = regular.uni_close > 0 ? regular.uni_close : 0;
          const pvUni = pvIx === n - 2 && !regular.nxt_none ? rows[pvIx][4] : 0;   // 장 전엔 통합 종가가 오른쪽 칸에 있으므로 왼쪽은 KRX만
          const pvBase = pvIx === n - 1 && kx > 0 ? kx : regular.base > 0 ? regular.base : it.base;
          const uniWait = pvIx === n - 2 && pvBase > 0 && regular.uni_close_day !== regular.krx_close_day;
          const pvVal = pvUni > 0 && pvUni !== pvBase
            ? `<span class="cx-pv"><span><small>KRX</small> ${chFmt(cc, pvBase)}</span><span><small>통합</small> ${chFmt(cc, pvUni)}</span></span>`
            : chFmt(cc, pvBase);
          cells = [cell("cx-cls", pvUni > 0 && pvUni !== pvBase ? "전일 종가 · KRX 기준가" : "전일 KRX 종가 · 기준가", pvVal, esc(pvDay) + (pvUni > 0 && pvUni !== pvBase ? " · 등락은 KRX 기준" : "")),
            uniWait ? cell("cx-cls", "KRX 종가", `<span class="cx-quote"><span class="${kc(kx / pvBase - 1)}">${chFmt(cc, kx)}</span><span class="cx-pct ${kc(kx / pvBase - 1)}">${sgn((kx / pvBase - 1) * 100)}</span></span>`, `${esc(regular.krx_close_day)} · 전일 KRX 종가 대비`)
              : regular.nxt_none && !regular.uni_final_at ? none("통합 종가 · 20시", "시간외 시세 확인 중")
              : uniPx ? cell("cx-cls cx-uni", "통합 종가 · 20시", `<span class="cx-quote"><span class="${kc(uniPx / kx - 1)}">${chFmt(cc, uniPx)}</span><span class="cx-pct ${kc(uniPx / kx - 1)}">${sgn((uniPx / kx - 1) * 100)}</span></span>`, `${esc(regular.uni_close_day || "")} · KRX 종가 대비`)
              : none("통합 종가 · 20시", "확인 중")];
        }
        hideLast = closedView && ((regular.nxt_none && !regular.uni_final_at) || (nx.last_only && nx.px === regular.uni_close));
      } else {
        const day = regular.krx_close_day;
        const sameDay = day && regular.uni_close_day === day;
        const today = kstDay(Date.now()).slice(5).replace("-", "/");
        const pending = day === today && hmK < 2000 && !regular.uni_final_at;
        const uniPx = sameDay && !pending && regular.uni_close > 0 ? regular.uni_close : null;
        const delta = uniPx ? (uniPx / kx - 1) * 100 : 0;
        cells = [
          cell("cx-cls", "KRX 종가 · 기준가", chFmt(cc, kx), esc(day || "")),
          uniPx ? cell("cx-cls cx-uni", regular.uni_final_at ? "통합 종가 · 20시" : "통합 종가",
            `<span class="cx-quote"><span class="${kc(delta)}">${chFmt(cc, uniPx)}</span><span class="cx-pct ${kc(delta)}">${sgn(delta)}</span></span>`,
            esc(day) + " · KRX 종가 대비")
            : none("통합 종가", pending ? "20시 마감 전" : "자료 없음")
        ];
        hideLast = nx.last_only && nx.px === uniPx;
      }
      const nxtInHeader = regular.display && it.live && !it.stale && /^NXT (프리|애프터)$/.test(it.session);
      let nxLine = "";
      if (hideLast) nxLine = "";
      else if (!krxOpen && !nxtInHeader && nx.px > 0) {
        const lbl = nx.venue === "KRX" ? (nx.last_only ? "KRX 시간외 마지막 체결" : "KRX 시간외") : nx.last_only ? "NXT 마지막 체결" : `넥장 ${nx.session === "프리" ? "프리마켓" : "애프터마켓"}`;
        nxLine = `<p class="cx-ma">${lbl} <b class="${kc(nx.px / kx - 1)}">${chFmt(cc, nx.px)} ${sgn((nx.px / kx - 1) * 100)}</b> <small>KRX 종가 대비 · ${when(nx.at)} KST${nx.time_kind === "1분봉" ? " · 1분봉" : ""}</small></p>`;
      }
      return { cells: row(cells), notes: nxLine };
    }
    if (!n) return { cells: "", notes: "" };
    if (cc === "us" && /=F$/.test(regular.code || "")) {
      const base = it.base > 0 ? it.base : rows[n - 2]?.[4];
      const cme = CME_INDEX_FUTURES.has(regular.code);
      const previous = base > 0 ? cell("cx-cls", cme ? "전일 기준가" : "전일 정산가",
        chFmt(cme ? "kr_index" : cc, base), esc(it.base_day || rows[n - 2]?.[0] || "")) : "";
      return { cells: row(cme ? [previous] : [previous,
        none("선물", "아래 가격 줄에서 확인")]), notes: "" };
    }
    if (cc === "us" && !CH_POINTS.has(regular.code)) {
      const now = Date.now();
      const display = regular.display;
      const displaySession = {"프리마켓": "pre", "애프터마켓": "post", "오버나이트": "overnight", "주간거래": "day"};
      const board = opticalPremarketSymbols.has(regular.code) && usPremarket(now)
        ? opticalPremarketQuote(regular.code, usExtendedBoard, now)
        : usExtendedBoard?.rows?.find((quote) => quote.sym === regular.code);
      const quotes = [board, regular.overnight, regular.after && {...regular.after, sess: "post"},
        display && displaySession[display.session] && {...display, sess: displaySession[display.session], at: display.source_at}]
        .filter((quote) => quote?.px > 0 && (quote.source_timestamp || quote.at) > 0 &&
          (quote.source_timestamp || quote.at) <= now && ["pre", "post", "day", "overnight"].includes(quote.sess))
        .sort((a, b) => (b.source_timestamp || b.at) - (a.source_timestamp || a.at));
      const quote = quotes[0];
      const quoteAt = quote?.source_timestamp || quote?.at;
      const quoteBase = quote?.regular_close || quote?.base;
      const nhClose = quotes.find((q) => q.regular_close > 0 && /^(NH|NH투자증권)$/.test(q.src || q.source || "") &&
        ["post", "day"].includes(q.sess));
      const reg = window.trlReg?.[regular.code];
      const daily = regular.live ? rows[n - 2] : rows[n - 1];
      const exchangeDay = reg?.at > 0 ? usTradeDay.format(reg.at).slice(5).replace("-", "/") : "";
      const nhDay = nhClose ? usTradeDay.format(nhClose.source_timestamp || nhClose.at).slice(5).replace("-", "/") : "";
      const confirmed = reg?.px > 0 && !reg.open && exchangeDay >= (daily?.[0] || "") &&
        (!nhDay || exchangeDay >= nhDay);
      const brokerClose = nhClose && nhDay >= (daily?.[0] || "");
      const closePx = confirmed ? reg.px : brokerClose ? nhClose.regular_close : daily?.[4];
      // 12/14: 오버나이트(주간거래) 체결의 '정규장 종가'는 직전 정규장(일봉 마지막 날) 값 — 체결 거래일(12/14)이 아니라 12/11 로 적는다
      const day = confirmed ? exchangeDay : brokerClose ? (nhClose.sess === "post" ? nhDay : daily?.[0]) : daily?.[0];
      const live = quote && !regular.live && now - quoteAt < 15 * 60000 && usExtendedLive(quote, 0, now) &&
        ({pre: "PRE", post: "AFTER", day: "OVERNIGHT", overnight: "OVERNIGHT"})[quote.sess] === usExtendedBoard?.us?.market_session;
      const label = quote ? esc(usSess(quote)) + (live ? "" : " 마지막 체결") : "시간외";
      const detail = quote ? esc(when(quoteAt) + " KST") : "";   // 12/14 규칙 9: 시세 공급사 이름은 화면에 쓰지 않는다
      const matched = closePx > 0 && quoteBase > 0 && Math.abs(closePx - quoteBase) < 0.011 &&
        (confirmed || brokerClose || quote.regular_close > 0);
      const af = regular.after;
      const side = it.onLive ? (af?.px > 0 && af.base > 0 ? ext("애프터마켓 마지막 체결", af.px, af.at, af.base, "정규장 종가 대비") : none("애프터마켓", "체결 없음"))   // 12/14: 큰 줄이 오버나이트 현재가
        : !quote ? none(label, "시세 확인 중")
        : matched ? ext(label, quote.px, 0, closePx, `종가 ${chFmt("us", closePx)} 대비 · ${detail}`)
        : cell("cx-ext", label, chFmt("us", quote.px), `${detail} · 비교 종가 확인 중`);
      return { cells: row([
        closePx > 0 ? cell("cx-cls", "정규장 종가", chFmt("us", closePx), `${esc(day || "")} 미국 거래일`)
          : none("정규장 종가", "시세 확인 중"),
        side
      ]), notes: "" };
    }
    const close = regular.live ? rows[n - 2] : rows[n - 1];
    if (!close || !(close[4] > 0)) return { cells: "", notes: "" };
    if (cc === "us") {
      // 11/28 운영자 "조기 마감 종가 위주": 정규장 마감 뒤 머리 등락 = 정규장 종가 등락, 애프터마켓은 오른쪽 칸
      // 12/7: 지수(S&P500·나스닥 등)는 시간외 거래가 없다 — 수집기가 붙인 '애프터마켓'(=정규장 종가)·확장세션 값은 무시하고 선물 실시간(fut_ref)
      const point = CH_POINTS.has(regular.code);
      const af = point ? null : regular.after, d = point ? null : regular.display, on = point ? null : regular.overnight, fr = regular.fut_ref;
      const cu = CH_POINTS.has(regular.code) ? "kr_index" : cc;   // 12/7: 지수는 pt
      // 12/1 dev-20261201-1300: 오버나이트(거래소)·주간거래(증권사) 진행 중이면 오른쪽 칸에 먼저 — 정규장 종가 대비, 판정(채널·5일선)에는 안 씀
      const side = it.sharedPremarket ? ""
        : it.onLive ? (af && af.px > 0 && af.base > 0 ? ext("애프터마켓 마지막 체결", af.px, af.at, af.base, "정규장 종가 대비") : "")   // 12/14: 큰 줄이 오버나이트라 오른쪽은 지난 애프터
        : on && on.px > 0 && (on.regular_close || on.base) > 0 ? ext(usSess(on), on.px, on.at, on.regular_close || on.base, `정규장 종가 대비${usVol(on)} · 표시만`)
        : af && af.px > 0 && af.base > 0 ? ext(af.live ? "애프터마켓" : "애프터마켓 마지막 체결", af.px, af.at, af.base, "정규장 종가 대비")
        : d && d.session && d.session !== "정규장" && d.px > 0 &&
          !(d.session === "프리마켓" && opticalPremarketSymbols.has(regular.code)) ? ext(d.session === "프리마켓" && !usPremarketLive(d.checked_at || d.source_at, Date.now()) ? "프리마켓 마지막 체결" : d.session, d.px, d.source_at, close[4], "정규장 종가 대비")
        : regular.live ? none("시간외", "정규장 진행 중")
        // 12/7 운영자 "미국 지수 실시간": 지수는 시간외 거래가 없어 대응 CME 선물 현재가를 표시만(판정엔 안 씀)
        : futCell(fr) || none("시간외", "거래 없음");
      // 11/28 운영자 "중복 표시 수정": 마감 뒤에는 정규장 종가·등락이 아래 큰 줄에 있으므로 왼쪽 칸은 등락 기준인 전일 정규장 종가
      const pv = it.sharedPremarket || regular.live || it.onLive ? close : rows[n - 2], pvPx = it.base > 0 ? it.base : pv?.[4];
      return { cells: row([pvPx > 0 ? cell("cx-cls", "전일 정규장 종가", chFmt(cu, pvPx), esc(it.base_day || (!it.sharedPremarket ? pv?.[0] : "") || "")) : "", side]), notes: "" };
    }
    const prev = regular.live ? null : rows[n - 2];
    // 12/11 CTO: 상단 '장중' 칸은 수집 payload(regular.px)를, 중앙 현재가는 chLive 가 덮은 실시간 체결(it.px)을 써서
    // 같은 화면에 두 가격이 떴다(12/10 14:21 코스피 5,361.69 / 5,364.04 · 코스닥 732.68 / 733.17).
    // 한 거래 세션 안에서는 유효한 최신 시세 하나만 쓴다 — 다른 세션 값은 아래 보조 칸에서 따로 구분한다.
    const nowPx = regular.live && Number.isFinite(it.px) && it.px > 0 ? it.px : regular.px;
    const second = regular.live ? cell("cx-live", "장중", `<span class="${kc(nowPx / close[4] - 1)}">${chFmt(cc, nowPx)}</span>`, `${sgn((nowPx / close[4] - 1) * 100)} 전일 종가 대비`)
      : prev && prev[4] > 0 ? cell("cx-cls", "전일 종가", chFmt(cc, prev[4]), esc(prev[0])) : "";
    // 11/28: 마감 뒤 '종가'는 아래 큰 줄과 같아 빼고 전일 종가만
    // 12/7: 유럽 지수는 장 밖에서 유렉스 선물 실시간을 오른쪽 칸에(개장 전 방향)
    return { cells: row(regular.live ? [cell("cx-cls", "전일 종가", chFmt(cc, close[4]), esc(close[0])), second] : [second, futCell(regular.fut_ref)]), notes: "" };
  }
  function chDisplayOffset(rows, now = new Date()) {
    if (!rows.length) return 0;
    const [lastMonth, lastDay] = rows.at(-1)[0].split("/").map(Number);
    const year = now.getUTCFullYear() - (lastMonth > now.getUTCMonth() + 1 ? 1 : 0);
    const cutoff = Date.UTC(year, lastMonth - 1, lastDay - 39);
    let offset = rows.length - 1;
    while (offset > 0) {
      const [month, day] = rows[offset - 1][0].split("/").map(Number);
      const rowYear = year - (month > lastMonth ? 1 : 0);
      if (Date.UTC(rowYear, month - 1, day) < cutoff) break;
      offset--;
    }
    return offset;
  }

  // 정규장 갭·돌파는 통합 봉의 프리 시가와 분리한다.
  function chReview(reg, it, units) {
    const bar = it.rows?.at(-1), day = bar?.[0];
    if (!day || it.awaiting || it.sharedPremarket || (it.day && it.day !== day) || !(bar[2] > 0)) return {};
    const r = reg.rows?.at(-1), same = r?.[0] === day;
    const d = reg.display?.rows?.at(-1);
    const extra = [d?.[0] === day && d[2], reg.session_high?.day === day && reg.session_high.high]
      .filter(v => Number.isFinite(v) && v > 0);
    const high = Math.max(bar[2], same ? r[2] : 0, ...extra);
    const label = extra.length ? "통합 고가" : "일봉 고가";
    const parts = [esc(day) + " " + label + " " + chFmt(units, high)];
    let state = "";
    if (same && !reg.stale && !it.stale && !/=F$/.test(reg.code)) {
      const px = (!it.session || it.session === "정규장") ? it.px : r[4];
      const closes = chCl(reg).slice(0,-1), pc = reg.base_day === reg.rows.at(-2)?.[0] && reg.base > 0 ? reg.base : reg.rows.at(-2)?.[4];
      const prior = closes.slice(-5);
      if (prior.length === 5 && prior.every(v => Number.isFinite(v) && v > 0) && px > 0) {
        const sum = prior.reduce((a,b)=>a+b,0), threshold = (sum-prior[0])/4;
        const above = prior[4] > sum/5;
        state = px > threshold ? (above ? "상회" : "상향 돌파") : px === threshold ? "접촉" : above ? "이탈" : "하회";
        parts.push("정규장 5일선 " + chFmt(units,(threshold*4+px)/5) + " " + state + (reg.live ? " 중" : ""));
      }
      const addGap = (bar, basis) => {
        const r = bar;
        const gap = r[1]-pc;
        if (pc > 0 && r[1] > 0 && px > 0 && gap) {
          const retrace = (r[1]-px)/gap;
          const touched = gap > 0 ? r[3] > 0 && r[3] <= pc : r[2] >= pc;
          parts.push(basis + (gap > 0 ? "갭상승 +" : "갭하락 ") + (100*gap/pc).toFixed(2) + "% · " +
            (retrace >= 1 ? "갭 메움" : (touched ? "갭 메운 뒤 " : "") + (retrace > 0 ? "되돌림 " + Math.floor(100*retrace) + "%" : retrace < 0 ? "갭 확대" : "시가 수준")));
        }
      };
      addGap(r,"정규장 ");
      if (d?.[0] === day && d[1] > 0 && d[1] !== r[1] && (reg.live || it.session === "정규장")) addGap(d,"통합 ");
    }
    // 12/12 운영자: 카드마다 붙던 「통합 고가 · 정규장 5일선 하회 중 · 정규장 갭 · 통합 갭」 글줄은 화면에서 뺀다(판정 값은 그대로 계산·전달).
    return {high,label,state,day,html:"",parts};
  }
  // 12/12 운영자 "KORU 등 미국 주식 시간외까지 차트 흐름 다시 — 레버리지·인버스·다른 종목도":
  // 미국 종목은 장 마감 뒤(애프터마켓·주말·다음 프리 전)에도 차트 봉을 확장세션(프리+정규+애프터) 봉으로 그린다.
  // 카드 현재가·등락·5일선 판정은 11/28 규칙대로 정규장 종가 — 차트 봉과 시간외 가격표만 바꾼다. 지수·CME 선물은 제외.
  function chExtChart(src, regular, cc) {
    if (cc !== "us" || CH_POINTS.has(regular.code) || /=F$/.test(regular.code || "")) return src;
    if (src.rows !== regular.rows) return chOnBar(src, regular);   // 이미 확장 봉(진행 중 세션) 또는 실시간 덮어쓰기
    const ext = regular.ext_chart || regular.display;
    if (!(ext?.rows?.length >= 6)) return chOnBar(src, regular);
    const reg = (ext.reg_closes || []).slice(), last = regular.rows?.at(-1);
    if (last && last[4] > 0 && !reg.some((x) => x[0] === last[0])) reg.push([last[0], last[4]]);
    return chOnBar({...src, rows: ext.rows, reg_closes: reg, maLastReg: true, extPx: ext.px > 0 ? ext.px : null}, regular);
  }
  // 12/14 운영자 "추세 흐름이 12/11 종가로 멈춰 있다 — 차트 안에 시간외 흐름을": 다음 미국 거래일의 오버나이트·프리 체결로
  // 진행 중 봉을 차트 끝에 붙인다(서버 chan.on_bar 가 관측 체결로 모은 시·고·저·종). 같은 거래일 봉이 이미 있으면(프리 1분봉 봉)
  // 오버나이트 시가·고가·저가를 합친다. 표시용 — 카드 현재가·판정·시그널은 그대로.
  function chOnBar(src, regular) {
    const on = regular.overnight, v = on?.ohlc;
    if (!Array.isArray(v) || v.length !== 4 || !v.every((x) => x > 0) || !/^\d{4}-\d{2}-\d{2}$/.test(on.trade_date || "")) return src;
    const rows = src.rows || [], last = rows.at(-1);
    if (!last) return src;
    const md = on.trade_date.slice(5).replace("-", "/");
    // 애프터 첫 관측가는 당일 시가가 아니다. 정규장 몸통과 시간외 범위·체결가를 분리한다.
    if (on.sess === "post" || on.market_session === "AFTER") {
      const bar = regular.rows?.at(-1);
      if (last[0] !== md || bar?.[0] !== md || !(bar[1] > 0 && bar[4] > 0)) return src;
      const merged = [md, bar[1], Math.max(last[2], bar[2], v[1]), Math.min(last[3], bar[3], v[2]), bar[4]];
      return {...src, rows: [...rows.slice(0, -1), merged], onBar: on, afterMark: v[3]};
    }
    if (last[0] === md) {
      const merged = [md, v[0], Math.max(last[2], v[1]), Math.min(last[3], v[2]), last[4]];
      return {...src, rows: [...rows.slice(0, -1), merged], onBar: on};
    }
    if (!(md > last[0] || (last[0].startsWith("12") && md.startsWith("01")))) return src;
    return {...src, rows: [...rows, [md, ...v]], maLastReg: false, onBar: on,
      up_now: Number.isFinite(src.up_now) && Number.isFinite(src.su) ? src.up_now + src.su : src.up_now,
      lo_now: Number.isFinite(src.lo_now) && Number.isFinite(src.sl) ? src.lo_now + src.sl : src.lo_now};
  }

  // 통합 봉이 결측이어도 같은 거래일에 확인한 실제 NXT 체결/20시 통합 종가는 점으로 분리.
  // 정규장 시가·고가·저가·종가는 수정하지 않는다.
  function chKrQuoteMarker(it, cc, now = Date.now()) {
    if (cc !== "kr" || !it.rows?.length) return null;
    const last = it.rows.at(-1), nx = it.nxt || {};
    const valid = (px, at, day) => px > 0 && Number.isFinite(at) && at > 0 && at <= now &&
      kstDay(at).slice(5).replace("-", "/") === last[0] && day === last[0] && px !== last[4];
    const nxDay = typeof nx.day === "string" ? nx.day.slice(5).replace("-", "/") : "";
    if (valid(it.uni_close, it.uni_final_at, it.uni_close_day)) return {px:it.uni_close, label:"통합 종가 · 20시"};
    if (nx.venue !== "KRX" && nx.session === "애프터" && valid(nx.px,nx.at,nxDay))
      return {px:nx.px, label:nx.last_only ? "NXT 마지막 체결" : "넥장 애프터마켓"};
    return null;
  }
  // KORU: 이탈한 12/10 기준선 대신 차트 봉의 12/15 저점을 연결한다. 판정용 원본은 유지.
  function chKoruSupport(it) {
    if (it.code !== "KORU" || !chVerifiedChannel(it)) return it;
    const rows = it.rows, dates = rows.map(r => r[0]);
    const a = dates.indexOf("11/25"), b = dates.indexOf("12/15");
    if (a < 0 || b - a < 8 || b >= rows.length - 1 ||
        dates[it.lower_start] !== "11/25" || !it.lo?.some(i => dates[i] === "12/10")) return it;
    const start = rows[a][3], end = rows[b][3], sl = (end - start) / (b - a);
    if (!(end > start && start > 0) || rows.slice(a + 1, b).some((r, i) =>
        r[3] < start + sl * (i + 1) - 0.0001)) return it;
    return {...it, lower_start:a, lo:[a,b], lower_path:[], sl,
      lo_now:end + sl * (rows.length - 1 - b), koruGuide:true};
  }
  // 일봉 표시 전용. 완성된 봉으로만 두 저점을 확정하고 진행 중 저가도 이탈 검사에 포함한다.
  function chRisingGuide(it, rows) {
    const end = rows.length - 1, last = end - (it.live || it.onBar ? 1 : 0);
    if (it.koruGuide || it.stale || last < 6 || !(it.px > 0)) return null;
    const closes = chCl(it).slice(-rows.length);
    const ma = i => closes.slice(i-4,i+1).reduce((sum,v) => sum + v,0)/5;
    if (!((it.extPx || it.px) > ma(last) && closes[last] > ma(last) &&
          closes[last-1] > ma(last-1) && ma(last) > ma(last-1))) return null;
    const pivots = [], odd = new Set(it.odd_days || []);
    for (let i = 2; i <= last-2; i++) {
      const v = rows[i][3];
      if (v > 0 && !odd.has(rows[i][0]) && v < rows[i-1][3] && v <= rows[i-2][3] &&
          v <= rows[i+1][3] && v <= rows[i+2][3]) pivots.push(i);
    }
    const b = pivots.pop();
    if (b == null || last-b > 12) return null;
    for (const a of pivots.reverse()) {
      if (b-a < 3 || b-a > 22) continue;
      const start = rows[a][3], slope = (rows[b][3]-start)/(b-a);
      const at = i => start + slope*(i-a);
      if (!(slope > 0 && at(end) < it.px)) continue;
      if (rows.slice(a).every((r,j) => r[3] >= at(a+j)-start*1e-9))
        return {a,b,at};
    }
    // 연속 상승으로 두 번째 스윙이 없으면 이전 저점부터 모든 저가 아래를 지나는 접선만 잠정 표시.
    for (const a of pivots.slice().reverse()) {
      if (b-a < 3 || last-a > 22) continue;
      const start = rows[a][3];
      let slope = Infinity, touch = -1;
      for (let i=a+1; i<=last; i++) {
        const m = (rows[i][3]-start)/(i-a);
        if (m < slope) { slope=m; touch=i; }
      }
      const at = i => start + slope*(i-a);
      if (touch > b && touch < last && !odd.has(rows[touch][0]) && slope > 0 &&
          at(end) < it.px && rows[end][3] >= at(end)) return {a,b:touch,at,provisional:true};
    }
    return null;
  }
  function chChart(it, cc, horizontal, review = {}) {
    it = chKoruSupport(it);
    const fullRows = it.rows || [], allCloses = chCl(it), verified = chVerifiedChannel(it), krMark = chKrQuoteMarker(it, cc);
    const offset = chDisplayOffset(fullRows); // 마지막 일봉 포함 최근 40일
    if (offset) {
      const shift = (values) => (values || []).filter((i) => i >= offset).map((i) => i - offset);
      const oldLowerPath = it.lower_path || [];
      let lowerPath = oldLowerPath
        .filter((point) => point[0] >= offset)
        .map((point) => [point[0] - offset, point[1]]);
      if (oldLowerPath.length === 3 && oldLowerPath[1][0] < offset && oldLowerPath[2][0] >= offset) {
        const [[a, av], [b, bv], end] = oldLowerPath;
        const atOffset = av + (bv - av) * (offset - a) / (b - a);
        lowerPath = [[0, atOffset], [end[0] - offset, end[1]]];
      }
      it = {
        ...it,
        rows: fullRows.slice(offset),
        hi: shift(it.hi),
        lo: shift(it.lo),
        upper_start: Math.max(0, (it.upper_start ?? it.hi?.[0] ?? offset) - offset),
        lower_start: Math.max(0, (it.lower_start ?? it.lo?.[0] ?? offset) - offset),
        lower_path: lowerPath
      };
    }

    if (offset && horizontal) {
      horizontal = {
        ...horizontal,
        first: Math.max(0, horizontal.first - offset),
        second: Math.max(0, horizontal.second - offset)
      };
    }
    const rows = it.rows, n = rows.length, N = n + 1, W = 640, H = 230, M = {l: 6, r: 74, t: 10, b: 20};
    const up = (i) => it.up_now + it.su * (i - (n - 1)), lo = (i) => {
      const path = it.lower_path;
      if (path?.length === 3 && i <= path[1][0]) {
        const [[a, av], [b, bv]] = path;
        return av + (bv - av) * (i - a) / (b - a);
      }
      return it.lo_now + it.sl * (i - (n - 1));
    };
    let ymax = Math.max(review.high || 0, krMark?.px || 0, ...rows.map((r) => r[2])), ymin = Math.min(krMark?.px || Infinity, ...rows.map((r) => r[3]));
    // 12/14 운영자(코스닥 "저점 지지라인 다시"): 현재가가 채널 상단 위로 올라선 종목은 옛 하단선(멀리 아래)을 그리지 않고,
    //   화면 아래쪽은 지지 역할이 된 황금 추세선까지만 넓힌다.
    const guide = chRisingGuide(it, rows);
    const okCh = verified && !(guide && (it.up_now <= it.px || up(n) <= guide.at(n)));
    const aboveCh = okCh && it.px > it.up_now * 1.01;
    if (okCh && !guide) ymin = Math.max(Math.min(ymin, aboveCh ? up(n) : lo(n)), ymin * 0.85);
    const pad = Math.max((ymax - ymin) * 0.05, Math.abs(ymax) * 0.001, 0.0001); ymax += pad; ymin -= pad;
    const pw = W - M.l - M.r, ph = H - M.t - M.b, st = pw / N, X = (i) => M.l + st * (i + 0.5), Y = (v) => M.t + (ymax - v) / (ymax - ymin) * ph;
    const cid = "cc" + it.code.replace(/\W/g, "");
    let s = `<defs><clipPath id="${cid}"><rect x="${M.l}" y="${M.t}" width="${pw}" height="${ph}"/></clipPath></defs>`;
    for (let k = 0; k <= 3; k++) { const v = ymin + (ymax - ymin) * k / 3;
      s += `<line x1="${M.l}" x2="${W - M.r}" y1="${Y(v)}" y2="${Y(v)}" class="ch-grid"/><text x="${W - M.r + 5}" y="${Y(v) + 3}" class="ch-ax">${chFmt(cc, v)}</text>`; }
    for (let i = 0; i < n - 4; i += 10) s += `<text x="${X(i)}" y="${H - 5}" class="ch-ax" text-anchor="middle">${rows[i][0]}</text>`;
    s += `<text x="${X(n - 1)}" y="${H - 5}" class="ch-ax" text-anchor="middle">${rows[n - 1][0]}</text><g clip-path="url(#${cid})">`;
    const upperStart = it.upper_start ?? it.hi?.[0] ?? 0, lowerStart = it.lower_start ?? it.lo?.[0] ?? 0;
    // 11/21 운영자 "상단 저항 채널 돌파했는데도 선이 그대로": 종가가 상단 +1% 위로 마감한 첫 봉(bk)부터는
    // 상단선을 '돌파한 상단 → 지지'(회색 점선)로 바꾸고, 새 저항은 돌파 뒤 최고가 수평선으로 그린다
    const clB = chCl(it), hiLast = Math.max(0, ...((it.hi && it.hi.length) ? it.hi : [upperStart]).filter(Number.isFinite));   // 11/28: 기준점이 표시 창(28봉) 밖이면 hi=[] → -Infinity 무한 반복으로 화면 멈춤
    let bk = null;
    if (okCh) for (let i = hiLast + 1; i < n; i++) {
      const c = i === n - 1 && it.live ? it.px : clB[i];   // 마감 봉은 정규장 종가로 판단
      if (c > up(i) * 1.01) { bk = i; break; }
    }
    const cw = Math.max(2, st * 0.6);
    rows.forEach((r, i) => { const [, o, h, l, c] = r, col = c >= o ? "var(--market-up)" : "var(--market-down)";
      s += `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(h)}" y2="${Y(l)}" stroke="${col}"/><rect x="${X(i) - cw / 2}" y="${Y(Math.max(o, c))}" width="${cw}" height="${Math.max(1, Math.abs(Y(o) - Y(c)))}" fill="${col}" rx="1"${i === n - 1 && (it.live || it.onBar) ? ' class="ch-live"' : ""}/>`; });
    if (krMark) {
      const y = Y(krMark.px), col = krMark.px >= rows[n-1][4] ? "var(--market-up)" : "var(--market-down)";
      s += `<line x1="${X(n-1)}" x2="${W-M.r}" y1="${y}" y2="${y}" stroke="${col}" stroke-width="1.3" stroke-dasharray="3 3"/><circle cx="${X(n-1)}" cy="${y}" r="2.8" fill="${col}" stroke="#fff" stroke-width=".7"><title>${esc(krMark.label)} ${chFmt(cc,krMark.px)}</title></circle>`;
    }
    if (it.onBar && rows[n - 1]) {                   // 12/14: 오버나이트·프리 진행 봉 표시(세션 이름 · 마지막 체결 시각)
      if (it.afterMark > 0) s += `<circle cx="${X(n - 1)}" cy="${Y(it.afterMark)}" r="2.5" fill="#a78bfa" stroke="#fff" stroke-width=".6"/>`;
      const lb = `${it.onBar.session_label || "시간외"} ${hm(it.onBar.at)}`;
      s += `<text x="${X(n - 1) - 6}" y="${Math.max(M.t + 9, Y(rows[n - 1][2]) - 5)}" class="ch-ax" text-anchor="end">${esc(lb)}</text>`;
    }
    const cl5 = allCloses, ma = rows.map((_, i) => {
      const end = offset + i + 1;
      return end >= 5 ? cl5.slice(end - 5, end).reduce((a, b) => a + b, 0) / 5 : null;
    });
    s += `<polyline class="ch-ma" points="${ma.map((v, i) => v == null ? "" : `${X(i)},${Y(v)}`).join(" ").trim()}"/>`;
    if (okCh && bk == null) s += `<line x1="${X(upperStart)}" y1="${Y(up(upperStart))}" x2="${X(n - 1)}" y2="${Y(up(n - 1))}" class="ch-res"/><line x1="${X(n - 1)}" y1="${Y(up(n - 1))}" x2="${X(n)}" y2="${Y(up(n))}" class="ch-res ch-dash"/>`;
    else if (okCh) {
      s += `<line x1="${X(upperStart)}" y1="${Y(up(upperStart))}" x2="${X(bk)}" y2="${Y(up(bk))}" class="ch-res"/>`
        // 12/14 운영자: 돌파한 뒤에도 추세 저항선은 황금색으로 계속 이어 그린다(이제는 지지 역할 — 점선)
        + `<line x1="${X(bk)}" y1="${Y(up(bk))}" x2="${X(n)}" y2="${Y(up(n))}" class="ch-res ch-dash"><title>추세 저항선 ${chFmt(cc, up(n - 1))}</title></line>`;
    }
    const supportPoints = [lowerStart, ...(it.lower_path || []).map(p => p[0]).filter(i => i > lowerStart && i < n - 1), n - 1];
    if (guide) {
      const {a,b,at,provisional} = guide;
      s += `<line x1="${X(a)}" y1="${Y(at(a))}" x2="${X(n-1)}" y2="${Y(at(n-1))}" class="ch-sup${provisional ? " ch-dash" : ""}"><title>${provisional ? "잠정" : "상승"} 지지선 ${chFmt(cc,at(n-1))}</title></line><line x1="${X(n-1)}" y1="${Y(at(n-1))}" x2="${X(n)}" y2="${Y(at(n))}" class="ch-sup ch-dash"/>`;
      for (const i of [a,b]) s += `<circle cx="${X(i)}" cy="${Y(at(i))}" r="3.5" class="ch-dot-s"/>`;
    } else if (okCh && !aboveCh) s += `<polyline points="${supportPoints.map(i => `${X(i)},${Y(lo(i))}`).join(" ")}" fill="none" class="ch-sup"><title>지지 추세선 ${chFmt(cc, lo(n - 1))}</title></polyline><line x1="${X(n - 1)}" y1="${Y(lo(n - 1))}" x2="${X(n)}" y2="${Y(lo(n))}" class="ch-sup ch-dash"/>`;
    s += `</g>`;
    if (okCh) {
      it.hi.forEach((i) => s += `<circle cx="${X(i)}" cy="${Y(rows[i][2])}" r="3.5" class="ch-dot-r"/>`);
      if (!guide) it.lo.forEach((i) => s += `<circle cx="${X(i)}" cy="${Y(rows[i][3])}" r="3.5" class="ch-dot-s"/>`);
    }
    const fullL = chPivots(fullRows, it.px, it.odd_days || []);
    const visible = p => p ? {...p, i: Math.max(0,p.i-offset)} : null;
    const L = {res:visible(fullL.res),sup:visible(fullL.sup)};
    const inY = (v) => v != null && v <= ymax && v >= ymin;
    const drawnPrices = new Set();
    const levelLine = (value, index, attrs, title = "") => {
      if (!inY(value)) return false;
      const price = chFmt(cc, value);
      if (drawnPrices.has(price)) return false;
      drawnPrices.add(price);
      s += `<line x1="${index < 0 ? M.l : X(index)}" x2="${W - M.r}" y1="${Y(value)}" y2="${Y(value)}" ${attrs}>${title ? `<title>${esc(title)} ${price}</title>` : ""}</line>`;
      return true;
    };
    if (review.high && review.high !== it.px) levelLine(review.high, -1, 'stroke="#bc842e" stroke-width="1.7" stroke-dasharray="6 4"', review.label);
    let nh = null;
    if (bk != null) { for (let i = bk; i < n; i++) if (!nh || rows[i][2] > nh.v) nh = {i, v: rows[i][2]}; if (nh && !(nh.v > it.px)) nh = null; }
    if (horizontal && levelLine(horizontal.value, horizontal.first, 'stroke="#d6a348" stroke-width="2" stroke-dasharray="5 3"', "수평 하단 기준")) {
      for (const i of [horizontal.first, horizontal.second]) s += `<circle cx="${X(i)}" cy="${Y(rows[i][3])}" r="3" fill="#d6a348"/>`;
    }
    if (L.res) levelLine(L.res.v, L.res.i, 'class="ch-hr"', "전고점");
    if (L.sup) levelLine(L.sup.v, L.sup.i, 'class="ch-hs"', "전저점");
    // 12/18 운영자 "주봉 저항 확실히": 일봉 화면에도 주봉 저항(이번 주 제외, 지금 가격 위 가장 가까운 주봉 고점)을 점선·칸으로
    const wkRows = chWkState.data?.items?.[it.code]?.rows;     // 주봉을 이미 받았으면 그것으로, 아니면 서버가 붙인 wk_res(추가로 받지 않음)
    const WR = wkRows?.length > 3 ? chWkRes(wkRows, it.px) : (it.wk_res?.v > it.px * 1.002 ? it.wk_res : null);
    const wres = WR && (!L.res || chFmt(cc, WR.v) !== chFmt(cc, L.res.v)) ? WR.v : null;
    if (wres != null) levelLine(wres, -1, 'class="ch-wres"', "주봉 저항");
    // 12/14 운영자: 화면 안 최고점·최저점이 전고점·전저점과 다르면 숫자 칸 없이 같은 색 점선만(전고점·전저점이 우선, 숫자는 하나씩)
    { let hi = 0, lo = 0;
      rows.forEach((r, i) => { if (r[2] > rows[hi][2]) hi = i; if (r[3] < rows[lo][3]) lo = i; });
      if (!L.res || rows[hi][2] !== L.res.v) levelLine(rows[hi][2], hi, 'class="ch-hr ch-ext-lv"', "최고점");
      if (!L.sup || rows[lo][3] !== L.sup.v) levelLine(rows[lo][3], lo, 'class="ch-hs ch-ext-lv"', "최저점"); }
    // 12/14 운영자: 서버 swing 고저점 점선은 그리지 않는다 — 전고점·전저점은 하나씩만(chPivots)
    // 12/14 운영자: 일봉 오른쪽 가격 칸 = 5일선(검정) · 추세 저항선(황금, 돌파 뒤에도 같은 선의 오늘 값) · 전고점(빨강, 가장 최근 큰 고점)
    //   · 전저점 지지(청록, 가장 최근 큰 저점). 현재가는 카드 글자로 보이므로 칸·선 없음. 같은 가격 표시면 앞 순서를 남긴다.
    const ma5Now = Number.isFinite(it.ma5) && it.ma5 > 0 ? it.ma5 : ma[n - 1];
    const labels = new Set(), tags = [];
    // 12/15 운영자 "스퀘어 등 저가 지지 라인 가격 맞는지": 차트의 청록 실선(저점을 이은 지지 추세선)에는 가격 칸이 없고 청록 칸은
    //   전저점(점선) 값이라, 선과 숫자가 어긋나 보였다(SK스퀘어 선 ≈59만 · 칸 628,000(11/25 저가)). 저항 쪽과 같게 지지 추세선의
    //   오늘 값을 청록 칸(t-lsup, 실선 = 꽉 찬 칸)으로 붙이고, 전저점은 테두리 칸(t-sup, 점선)으로 구분한다. 선을 그리는 종목만.
    const supLine = guide ? guide.at(n-1) : okCh && !aboveCh ? lo(n - 1) : null;
    for (const level of [ma5Now && [ma5Now, "t-w5"], okCh && [up(n - 1), "t-res"], supLine != null && [supLine, "t-lsup"], L.res && [L.res.v, "t-hr"], wres != null && [wres, "t-wres"], L.sup && [L.sup.v, "t-sup"]]) {
      if (!level || !inY(level[0])) continue;
      const [value, k] = level, label = chFmt(cc, value);
      if (labels.has(label)) continue;
      labels.add(label);
      tags.push({label, k, y: Y(value)});
    }
    tags.sort((a, b) => a.y - b.y);
    for (let i = 1; i < tags.length; i++) if (tags[i].y - tags[i - 1].y < 15) tags[i].y = tags[i - 1].y + 15;
    for (let i = tags.length - 1; i >= 0; i--) { const lim = i === tags.length - 1 ? H - M.b + 6 : tags[i + 1].y - 15; if (tags[i].y > lim) tags[i].y = lim; }
    s = s.replace(/<text x="([^"]+)" y="([^"]+)" class="ch-ax">([^<]*)<\/text>/g, (m, x, y, label) => +x !== W - M.r + 5 ? m : tags.some((t) => Math.abs(t.y - (+y - 3)) < 12) || labels.has(label) ? "" : m);
    tags.forEach((t) => s += `<g class="ch-tag ${t.k}"><rect x="${W - M.r + 2}" y="${t.y - 7}" width="${M.r - 3}" height="14" rx="3"/><text x="${W - M.r + 5}" y="${t.y + 4}">${t.label}</text></g>`);
    return `<svg class="ch-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(it.name)} 일봉·지지와 저항·5일선">${s}</svg>`;   // 12/20 운영자: 차트 아래 설명 줄 없음(가격은 오른쪽 칸)
  }
  // 08:00 직후(추세 피드가 아직 어제 봉일 때)나 프리장 봉이 안 오는 종목(삼성전자우): 넥장 실제 시·고·저가로 오늘 봉을 붙인다. 판정용 원본은 그대로.
  function chKrPre(regular, now = Date.now()) {
    const rows = regular.rows || [], last = rows.at(-1), v = chNx(regular.code, now);
    if (!last || !v || v.session !== "프리" || !Array.isArray(v.ohlc) || v.ohlc.length !== 4 || !v.ohlc.every((x) => x > 0)) return regular;
    const md = kstDay(v.at).slice(5).replace("-", "/"), base = last[4];
    if (kstDay(v.at) !== kstDay(now) || last[0] === md || !(base > 0)) return regular;
    if (regular.display?.live && regular.display.day === md) return regular;
    const o = v.ohlc[0], all = [...rows, [md, ...v.ohlc]];
    const up = regular.up_now + regular.su, lo = regular.lo_now + regular.sl;
    const d = {rows: all, reg_closes: rows.map((r) => [r[0], r[4]]), day: md, px: v.px, base, base_day: last[0], change_basis: "정규장 종가",
      up_now: up, lo_now: lo, up_next: up + regular.su, lo_next: lo + regular.sl, gap_next: ((up + regular.su) / v.px - 1) * 100, gap_low: (lo / v.px - 1) * 100,
      ma5: all.slice(-5).reduce((a, r) => a + r[4], 0) / Math.min(5, all.length),
      candle: {name: v.px > o ? "양봉" : v.px < o ? "음봉" : "보합", kind: v.px > o ? "up" : v.px < o ? "dn" : "flat"},
      live: true, stale: false, session: "NXT 프리", source_at: v.at, checked_at: now, reference_only: true, signal_eligible: false};
    d.state = chState({...regular, ...d}, v.px);
    return {...regular, display: d};
  }
  // 12/29 운영자 "난야·왈신 차트 안 보임": 거래소 시세에 차트 자료(trend)가 없어도 추세 피드의 일봉이 있으면 그 차트를 그린다.
  // 오늘 봉이 있으면 현재가만 맞추고, 없으면 전일 종가가 이어질 때만 오늘 봉을 붙인다. 이어지지 않으면 null(가격만 표시).
  function chTwBars(it, quote, md) {
    const last = it.rows?.at(-1), px = quote.px;
    if (!last || it.rows.length < 5) return null;
    const v = quote.ohlc, ok = Array.isArray(v) && v.length === 4 && v.every((x) => x > 0);
    if (last[0] === md) {
      if (last[4] === px) return it;
      const bar = ok ? [md, ...v] : [md, last[1], Math.max(last[2], px), Math.min(last[3], px), px];
      return chTwLevels({...it, rows: [...it.rows.slice(0, -1), bar]}, px);
    }
    const next = md > last[0] || (last[0].startsWith("12") && md.startsWith("01"));
    if (!ok || !next || !(Math.abs(last[4] - quote.prev) < 0.01)) return null;
    const up = it.up_now + it.su, lo = it.lo_now + it.sl;
    return chTwLevels({...it, rows: [...it.rows, [md, ...v]], up_now: up, lo_now: lo, up_next: up + it.su, lo_next: lo + it.sl}, px);
  }
  function chTwLevels(it, px) {
    const o = {...it, px, ma5: chCl(it).slice(-5).reduce((a, b) => a + b, 0) / 5,
      gap_next: (it.up_next / px - 1) * 100, gap_low: (it.lo_now / px - 1) * 100};
    o.state = chState(o, px);
    return o;
  }
  function chMarketQuote(regular, cc) {
    if (cc === "kr") regular = chKrPre(regular);
    // 11/28 운영자: 장 마감 뒤(넥장·애프터 거래 끝)엔 카드 현재가·등락 = 그날 정규장 종가·등락. 끝난 시간외 값(NXT 마지막 −0.06%)을
    // 일간 등락처럼 머리에 쓰지 않고, 시간외는 종가 칸·보조 줄로만 보인다. CME 선물(24시간)은 그대로.
    const display = regular.display;
    if (cc === "us" && opticalPremarketSymbols.has(regular.code)) {
      const now = Date.now();
      if (usPremarket(now)) {
        const day = usTradeDay.format(now).slice(5).replace("-", "/");
        const quote = opticalPremarketQuote(regular.code, usExtendedBoard, now);
        if (!quote) return {...regular, day, live: false, stale: true, awaiting: day + " 프리마켓 시세 확인 중"};
        const close = regular.rows?.at(regular.live ? -2 : -1);
        return {...regular, day, session: "프리마켓", px: quote.px, chg: quote.chg, base: quote.base,
          base_day: close?.[4] === quote.base ? close[0] : null, change_basis: "전일 정규장 종가",
          source_at: quote.at, live: true, stale: false, sharedPremarket: true};
      }
      if (display?.session === "프리마켓") return regular;
    }
    if (cc === "us" && display?.live && display.session === "프리마켓" &&
        !usPremarketLive(display.checked_at || display.source_at, Date.now())) {
      return {...regular, live: false, stale: true};
    }
    // 12/14 운영자 "추세 흐름이 12/11 종가로 멈춰 있다 — 시간외도 실시간으로": 다음 거래일 오버나이트·프리(증권사 주간거래 포함)
    // 체결이 살아 있으면 카드 큰 줄도 그 세션 현재가·정규장 종가 대비 등락으로 바꾼다. 채널·5일선 판정·시그널은 그대로(표시만).
    const on = regular.overnight;
    if (cc === "us" && !CH_POINTS.has(regular.code) && !/=F$/.test(regular.code || "") && on?.live && !on.stale &&
        on.px > 0 && (on.regular_close || on.base) > 0 && /^\d{4}-\d{2}-\d{2}$/.test(on.trade_date || "") &&
        Date.now() - on.at < 20 * 60000 && !(display?.live && display.session === "정규장")) {
      const md = on.trade_date.slice(5).replace("-", "/");
      if (md > (regular.day || "") || (String(regular.day || "").startsWith("12") && md.startsWith("01"))) {
        const base = on.regular_close || on.base;
        return {...regular, day: md, session: on.session_label || "시간외", px: on.px, chg: Math.round((on.px / base - 1) * 10000) / 100,
          change: on.px - base, base, base_day: regular.day, change_basis: "정규장 종가", source_at: on.at, live: true, stale: false, onLive: true};
      }
    }
    const extDone = (cc === "kr" || cc === "us") && regular.display && !/=F$/.test(regular.code || "") &&
      (!regular.display.live || (cc === "us" && regular.display.session === "애프터마켓"));   // 미국 애프터마켓은 진행 중이어도 보조 칸
    let it = chLive(extDone ? regular : chDisplay(regular));
    if (cc === "jp") {
      const quote = worldQuotes().find((row) => row.sym === it.code);
      if (quote?.trend?.source_at === quote?.at && quote?.trend &&
          quote.trend.day === kstDay(Date.now()).slice(5).replace("-", "/") &&
          (quote.trend.day !== it.day || it.stale || (it.source_at > 0 && quote.at > it.source_at))) {
        it = {...quote.trend, stale: quote.trend.live && Date.now() - quote.at > 900000};
      }
    }
    if (cc === "tw" && it.code.endsWith(".TW")) {
      const quote = worldQuotes().find((row) => row.sym === it.code);
      const now = Date.now(), today = kstDay(now);
      const stamp = quote && kstDay(quote.at);
      const md = stamp && stamp.slice(5).replace("-", "/");
      const valid = quote && quote.at <= now && (quote.day === md || quote.day === stamp);
      // 자정 이후에도 같은 거래일의 TWSE 마감값을 유지한다. 새 거래일 봉은 덮지 않는다.
      const closed = valid && quote.intraday === false && quote.prev > 0 &&
        (it.day === md || it.day === stamp) && now - quote.at < 14 * 86400e3;
      const current = valid && stamp === today && (!quote.intraday || taiwanIntradayCurrent(quote.at, now));
      if (closed || current) {
        const trend = quote.trend?.source_at === quote.at ? quote.trend : null;
        const chg = quote.prev > 0 ? Math.round((quote.px / quote.prev - 1) * 10000) / 100 : quote.chg;
        const bars = trend ? null : chTwBars(it, quote, md);
        return {...(trend ? {odd_days: it.odd_days, wk_res: it.wk_res, ...trend} : bars || it), day: md, px: quote.px, chg, base: quote.prev,
          source_at: quote.at, live: !!quote.intraday, stale: false, quoteOnly: !trend && !bars};
      }
    }
    if (cc === "tw" && it.live && it.source_at > 0 && !taiwanIntradayCurrent(it.source_at)) {
      // 12/14 운영자 "대만도 현재 시각 차트": 오늘 장중 봉과 마지막 체결 시각이 있으면 차트는 그대로 그리고 시각 옆에 '지연'만 붙인다.
      const now = Date.now(), local = new Date(now + 8 * 3600e3);
      const end = Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate(), 5, 30);   // 대만 13:30
      if (it.day === kstDay(now).slice(5).replace("-", "/") && kstDay(it.source_at) === kstDay(now) && now - it.source_at < 3600e3 && now < end + 600e3) {
        return {...it, delayed: true};
      }
    }
    if (cc === "tw" && it.live && !taiwanIntradayCurrent(it.source_at)) {
      const today = kstDay(Date.now());
      if ((it.day === today || it.day === today.slice(5).replace("-", "/")) &&
          Number.isFinite(it.px) && it.px > 0 && Number.isFinite(it.chg)) {
        return {...it, live: false, stale: true, quoteOnly: true, quoteNote: "장중 참고 시세 · 지연 가능"};
      }
      return {...it, live: false, stale: true, awaiting: (it.day ? it.day + " " : "") + "마지막 장중값"};
    }
    // 11/28 운영자 "지난 것 최신으로": 추수감사절(11/26~27)·일본 11/26 임시 처리 삭제 — 휴장·조기 마감 안내는 index.html 장 일정 공지로
    return it;
  }
  function chMarketSession(it, cc) {
    if (it.awaiting) return it.awaiting;
    const day = it.day ? it.day + " " : "";
    if (cc === "jp" && it.day === kstDay(Date.now()).slice(5).replace("-", "/")) {
      const now = kst(Date.now()), minute = now.getHours() * 60 + now.getMinutes();
      // 12/8 운영자 "왜 오전장 마감?": 도쿄증권거래소 점심 휴장(11:30~12:30, 한국·일본 같은 시각) — 오후장 재개 시각을 함께 적는다
      if (minute >= 690 && minute < 750) return day + "점심 휴장 · 12:30 오후장";
    }
    if (it.stale) return day + "시세 확인 중";
    if (it.session && it.session !== "정규장") return day + it.session + (it.live ? "" : " 마지막");
    if (it.live) return day + "장중";
    return day + (cc === "tw" && it.code === "TAIEX" ? "공식 종가" : "정규장 종가");
  }
  function chDisplay(regular) {
    if (!regular.display) return regular;
    const it = {...regular, ...regular.display};
    const rows = regular.rows || [];
    const same = it.day === regular.day, pre = String(it.session).includes("프리") || String(it.session).includes("선물");   // 11/21: 선물 24시간도 전일 대비
    const baseRow = rows[same && (pre || it.session === "정규장") ? rows.length - 2 : rows.length - 1];
    // 옛 게시본이 전일 시간외 종가로 계산했어도 브라우저에서 정규장 기준으로 바로잡는다.
    const base = it.change_basis && Number.isFinite(it.base) && it.base > 0 ? it.base : baseRow?.[4];
    if (Number.isFinite(base) && base > 0) {
      it.base = base; it.base_day = it.change_basis ? it.base_day : baseRow[0];
      it.change = it.px - base;
      it.chg = Math.round((it.px / base - 1) * 10000) / 100 || 0;
      it.change_basis = String(it.session).includes("선물") ? "전일 정산가" : it.session === "정규장" ? "전일 정규장 종가" : "정규장 종가";
    } else { it.base = null; it.chg = null; it.change = null; }
    return it;
  }
  // ⚡ 실시간 체결(KIS 웹소켓 rt.json, 2초) 덮어쓰기 — 11/18 운영자 "실시간 숫자들 api 연동해서 추세추종 차트 수정"
  // 진행 중인 마지막 봉만 현재가로 바꾸고(고가·저가 갱신) 5일선·상태·거리를 다시 계산한다. 15초 넘은 값은 쓰지 않는다.
  const CH_RT = {KOSPI: "KOSPI", KOSDAQ: "KOSDAQ", "005930": "SMSN", "000660": "SKHX", "005935": "SMSNP", "402340": "SKSQ", SOXL: "SOXL", KORU: "KORU", SKHY: "SKHY", NVDA: "NVDA"};
  // 11/20 운영자: 5일선은 NH·KRX와 같은 정규장 종가로 — 시간외 차트(display)는 지난 날 종가를 정규장 종가(reg_closes)로 바꿔 계산, 오늘은 현재가
  function chCl(it) {
    const m = new Map((it.reg_closes || []).map((x) => [x[0], x[1]])), rows = it.rows || [];
    return rows.map((r, i) => (i === rows.length - 1 && !it.maLastReg ? r[4] : (m.get(r[0]) ?? r[4])));   // maLastReg: 마감 뒤 확장 봉 — 5일선은 정규장 종가
  }
  function chState(it, px) {                                  // tools/chan.py state() 와 같은 규칙
    if (it.channel_reset) return "채널 재설정 필요";              // 11/30 티켓: 상·하단 기울기 부호가 반대(쐐기·확산)면 채널로 판단하지 않음
    if (it.channel_width_valid === false) return "채널선 교차·재확인";
    if (it.channel_valid === false) return "접촉 검증 대기";
    const above = px > it.up_now * 1.01, overRes = !it.res_h || px > it.res_h;   // 11/19 운영자: 채널 상단·수평 저항(전고점) 둘 다
    if (above && px > it.ma5 && overRes) return "돌파 시도(장중)";
    if (above && px > it.ma5) return "채널 돌파·전고점 아래";
    if (above) return "채널 위·5일선 아래";
    if (px < it.lo_now) return "하단 이탈";
    if (px > it.ma5 && Math.abs(it.up_now / px - 1) <= 0.03) return "돌파 관찰·상단 근접";
    if (Math.max(it.gap_next, it.res_h ? (it.res_h / px - 1) * 100 : -Infinity) <= 3) return "상단 근접";
    return "채널 안";
  }
  // 12/30 운영자 "8시 시작하면 바로 · 프리장부터 실시간": 웹소켓 3종목 밖의 넥장 종목은 서버가 약 2초마다 모은 체결(rt.nx)을 쓴다.
  // 종목 체결이 뜸할 수 있어 '모은 시각'이 15초 안이면 그 종목의 마지막 체결로 본다.
  function chNx(code, now = Date.now()) {
    const n = (window.trlRt || {}).nx, v = n && n.q && n.q[code];
    if (!v || !(v.px > 0) || !Number.isFinite(v.at) || !(now - n.at <= 15000 && n.at <= now + 1000) || v.at > now + 1000 || n.session !== v.session) return null;
    return v;
  }
  function chLive(it) {
    const k = CH_RT[it.code];
    let q = k && ((window.trlRt || {}).q || {})[k];
    if ((!q || Date.now() - q.at > 15000) && /^NXT (프리|애프터)$/.test(it.session || "")) {
      const v = chNx(it.code);
      if (v && it.session === `NXT ${v.session}` && !(it.source_at > v.at)) q = {px: v.px, at: Date.now(), mk: "NXT"};
    }
    if (!q || !(q.px > 0) || !Number.isFinite(q.at) || Date.now() - q.at > 15000 || q.at > Date.now() + 1000 || !it.live || !(it.rows || []).length) return it;
    if (it.code === "005935" && (q.mk !== "NXT" || !/^NXT (프리|애프터)$/.test(it.session || ""))) return it;
    const rows = it.rows.map((r) => r.slice()), n = rows.length, last = rows[n - 1];
    last[2] = Math.max(last[2], q.px); last[3] = Math.min(last[3], q.px); last[4] = q.px;
    const closes = chCl({...it, rows}), ma5 = closes.slice(-5).reduce((a, b) => a + b, 0) / Math.min(5, n);
    const pc = n > 1 ? rows[n - 2][4] : null;
    const o = {...it, rows, px: q.px, chg: it.base > 0 ? Math.round((q.px / it.base - 1) * 10000) / 100 || 0 : pc ? Math.round((q.px / pc - 1) * 10000) / 100 || 0 : it.chg, ma5,
      gap_next: (it.up_next / q.px - 1) * 100, gap_low: (it.lo_now / q.px - 1) * 100, rt_at: q.at, rt_mk: q.mk};
    o.state = chState(o, q.px);
    return o;
  }
  // 신호 앞 시점 P(dev-20261122-2300, 11/22 운영자 "추천대로" · 11/23 운영자 '장중' 정의 decisions/trading.md)
  //  국내: 장중 = 평일 08:00~20:00(NXT 프리·KRX 정규장·NXT 애프터) — live 일 때 '장중(정규장)'·'장중(NXT 프리)'·'장중(NXT 애프터)'처럼 세션을 같이 적는다.
  //        20시 뒤·live 아님 → '종가'(정규장) 또는 '<세션> 마지막 체결'(시간외 값을 보여 줄 때).
  //  미국·일본: live 정규장 → '장중', live 시간외 → 세션명(카드 ch-ptag 와 같은 짧은 표기), 마감 → '종가' 또는 '<세션> 마지막 체결'.
  //  지연(stale) 값은 chSigNow 가 아예 신호를 내지 않는다 — 마감 뒤·지연에 '장중'이 붙는 경우는 없다(tests/test_chan_labels.cjs).
  const chSesShort = (s) => s && s !== "정규장" ? String(s).replace("마켓", "").replace("선물 24시간", "선물") : "";
  function chKrOpen(now) {                                     // 국내 장중 시간(평일 08:00~20:00 KST)
    const k = new Date((now ?? Date.now()) + 9 * 3600e3), d = k.getUTCDay(), m = k.getUTCHours() * 60 + k.getUTCMinutes();
    return d > 0 && d < 6 && m >= 480 && m < 1200;
  }
  function chPhase(it, cc, now) {
    const sh = chSesShort(it.session);
    if (cc === "kr" || cc === "kr_index") return it.live && chKrOpen(now) ? `장중(${sh || "정규장"})` : sh ? sh + " 마지막 체결" : "종가";
    return it.live ? sh || "장중" : sh ? sh + " 마지막 체결" : "종가";
  }
  // 11/19 운영자: 시그널도 실시간 값으로 다시 판단 — 돌파 쪽은 빨강(up), 저항·하락 쪽은 파랑(dn)
  //  신호 종류·순서·색은 그대로, 글자 앞에 시점 P 만 붙인다("P · 신호"). base = P 없는 신호 글자.
  // 11/30 운영자 "추천대로 · 사이트와 자동매매 같은 기준": 3단계 분할 매수 신호(tools/chan.py stage() 와 같은 규칙)
  //  1단계 🟠 채널 상단 +1%·5일선 위 · 2단계 연한 빨강 = 1단계 + (저점 적삼병·20일선 위·돌파 후 눌림 지지 재상승) · 3단계 빨강 = 1단계 + 전고점 위
  const CH_STAGE = {1: "1단계 · 하락 채널 탈출", 2: "2단계 · 강한 반등", 3: "3단계 · 상승 전환 확정"};
  function chStage(it) {
    const rows = it.rows || [], n = rows.length - 1, px = it.px, up = it.up_now, ma5 = it.ma5, su = it.su || 0;
    if (it.channel_valid === false || it.channel_width_valid === false || !(up > 0) || !(ma5 > 0) || n < 6 || !(px >= up * 1.01 && px > ma5)) return {stage: 0, why: []};
    const cl = rows.map((r) => r[4]), why2 = [];
    if (n >= 22) {
      const l3 = rows.slice(-3), low20 = Math.min(...rows.slice(-23, -3).map((r) => r[3]));
      if (l3.every((r) => r[4] > r[1]) && l3[0][4] < l3[1][4] && l3[1][4] < l3[2][4] && Math.min(...l3.map((r) => r[3])) <= low20 * 1.05) why2.push("저점 적삼병");
    }
    if (cl.length >= 20 && px > cl.slice(-20).reduce((a, b) => a + b, 0) / 20) why2.push("20일선 위");
    const line = (i) => up + su * (i - n);
    let brk = null;
    for (let i = Math.max(1, n - 10); i < n; i++) if (cl[i] >= line(i) * 1.01 && cl[i - 1] < line(i - 1) * 1.01) brk = i;
    if (brk != null && px > cl[n - 1]) for (let j = brk + 1; j < n; j++) if (rows[j][3] <= line(j) * 1.01 && cl[j] >= line(j)) { why2.push("돌파 후 눌림 지지·재상승"); break; }
    let hi = null;                                             // 가장 최근 스윙 고점(chan.py last_swing_high 와 같은 규칙)
    for (let i = rows.length - 3; i >= Math.max(0, rows.length - 80) + 3 && hi == null; i--) {
      let ok = true;
      for (let j = i - 3; j <= Math.min(rows.length - 1, i + 3); j++) if (j !== i && rows[j][2] > rows[i][2]) { ok = false; break; }
      if (ok) hi = i;
    }
    if (hi == null && rows.length - 2 > Math.max(0, rows.length - 80)) {   // 스윙 고점이 없으면 구간 최고가(chan.py 와 같음)
      hi = Math.max(0, rows.length - 80);
      for (let j = hi; j < rows.length - 2; j++) if (rows[j][2] > rows[hi][2]) hi = j;
    }
    const lv = hi == null || px > rows[hi][2] ? 3 : why2.length ? 2 : 1;
    const why = ["채널 상단 +1% 돌파·5일선 위", ...why2, ...(lv === 3 ? [hi != null ? `직전 고점 ${rows[hi][0]} 돌파` : "위 고점 없음"] : [])];
    return {stage: lv, why, next: lv === 3 && it.res_h > px ? it.res_h : null, nextDay: it.res_day};
  }
  // 서버 intraday(그날 카드 값)만 쓴다: 하향 중이면 그날 기준 단계 −1(바닥 1), 지금 채널 단계가 더 낮으면 그 값. 관찰 중·복귀는 글만 덧붙임
  function chIntradayDn(it, stage) {
    const d = it.intraday;
    if (!d || d.day !== it.day || !d.state || d.state === "none") return null;
    if (d.state === "lowered" && d.stage_base >= 1) {
      const eff = Math.min(stage, Math.max(1, d.stage_base - 1));
      return {state: "lowered", eff, label: d.why ? d.why.replace(/장중 \d단계/, `장중 ${eff}단계`) : `전일 ${d.stage_base}단계 → 오늘 장중 ${eff}단계`};
    }
    return {state: d.state, label: d.why || ""};
  }
  function chMicronBreakout(regular, ext, units) {
    if (regular.code !== "MU" || regular.stale) return "";
    const daily = regular.rows || [];
    const currentWeek = chMonday(regular.day);
    const priorDays = daily.slice(-21, -1);
    if (priorDays.length < 20 || !currentWeek) return "";
    const dailyHigh = Math.max(...priorDays.map(row => row[2]));
    if (!chWkState.data && !chWkState.failed) chLoadWk();
    const weekly = chWkState.data?.items?.MU?.rows || [];
    const completedWeeks = weekly.filter(row => row[0] < currentWeek).slice(-12);
    const fallback = daily.filter(row => {
      const week = chMonday(row[0]);
      return week && week < currentWeek;
    }).map(row => row[2]);
    const highs = completedWeeks.length ? completedWeeks.map(row => row[2]) : fallback;
    const weeklyHigh = highs.length ? Math.max(...highs) : 0;
    const closes = chCl(regular);
    if (closes.length < 6) return "";
    const previousMa5 = closes.slice(-6, -1).reduce((sum, close) => sum + close, 0) / 5;
    let state = "일봉 전고점 아래";
    if (regular.px > dailyHigh && regular.px > regular.ma5) {
      state = regular.live ? "일봉 돌파 시도(장중)" :
        regular.ma5 > previousMa5 ? "일봉 상승 전환 후보" : "일봉 종가 돌파";
    } else if (ext?.px > dailyHigh) {
      state = "일봉 돌파 시도(시간외)";
    }
    const resistance = weeklyHigh > 0 ? ` · 주봉 고점 저항 ${chFmt(units, weeklyHigh)}` : "";
    return `<p class="fine">${esc(state)} · 일봉 전고점 ${chFmt(units, dailyHigh)}${resistance}</p>`;
  }
  function chResistance(it, h, pc, ma5p) {
    // 11/20 운영자(마이크론): 채널 상단을 넘었다가 밀린 것과 5일선에 막힌 것을 구분
    if (it.up_now > 0 && it.channel_width_valid !== false) {
      // 11/20 운영자(엔비디아): 5일선과 채널 상단이 0.5% 안으로 겹치면 5일선 저항으로 부른다(채널 상단과 겹침 표시)
      const ma5h = it.ma5 + (h - it.px) / 5, near = Math.abs(ma5h / it.up_now - 1) <= 0.005;   // 고가 때의 5일선(오늘 값이 고가였을 때)
      if (h >= it.up_now * 1.01 && it.px < it.up_now) return near ? "5일선 돌파 실패(채널 상단과 겹침)" : "채널 상단 돌파 실패";
      if (h >= it.up_now && it.px < it.up_now * 0.997) return near ? "5일선 저항(채널 상단과 겹침)" : "채널 상단 저항";
    }
    if (pc <= ma5p && h >= it.ma5 && it.px < it.ma5 * 0.997) return "5일선 저항";   // chan.py 저항 규칙과 같음
    return "";
  }

  function chResistanceLowering(it, resistance) {
    const rows = it.rows || [], last = rows.at(-1);
    if (!resistance || !(last?.[1] > 0 && it.px < last[1])) return null;
    const prevRows = rows.slice(0, -1), closes = chCl(it).slice(-6, -1);
    const prev = it.intraday && it.intraday.day === it.day ? it.intraday.stage_base || 0 : 0;
    const base = prev || chStage({...it, rows: prevRows, px: closes.at(-1),
      up_now: it.up_now - (it.su || 0), ma5: closes.reduce((a, b) => a + b, 0) / 5}).stage;
    if (base <= 1) return null;
    const eff = base - 1;
    return {eff, label: `${resistance}·음봉 · ${base}→${eff}단계`};
  }

  // 카드 테두리만 확정 방향으로 제한. 반등·관찰·혼조는 기본색.
  function chCardFrame(it, signal, change, candle) {
    if (!signal || it.stale || !(it.ma5 > 0) || !(it.px > 0) || change !== candle) return "";
    if (change === 1 && signal.tone === "up" && it.px > it.ma5) return " t-up";
    if (change === -1 && signal.tone === "dn" && it.px < it.ma5 &&
        (it.state === "하단 이탈" || /5일선 이탈|시가부터 5일선 아래/.test(signal.base))) return " t-dn";
    return "";
  }

  function chSigNow(it, cc, now) {
    const rows = it.rows || [], n = rows.length;
    if (it.stale || n < 6 || !(it.px > 0)) return null;
    const phase = chPhase(it, cc, now), sig = (tone, base) => ({tone, base, phase, label: phase + " · " + base});
    const cl = chCl(it), ma5p = cl.slice(-6, -1).reduce((a, b) => a + b, 0) / 5, pc = cl[n - 2], h = rows[n - 1][2], open = rows[n - 1][1];
    const resistance = it.channel_valid !== false && it.ma5 > 0 ? chResistance(it, h, pc, ma5p) : "";
    const lowered = chResistanceLowering(it, resistance);
    if (it.state === "하단 이탈") return sig("dn", "하락 시그널 · 채널 하단 이탈");
    if (lowered) {
      return {...sig(["", "s1", "s2"][lowered.eff], lowered.label), resistanceLowered: true};
    }
    const stg = chStage(it);
    if (stg.stage) {
      // 12/1 운영자 'CIO 정한대로': 국내 장중 음봉(시가 −1%·10:00부터 30분 2회) → 표시 단계 −1(바닥 1, 하루 한 단계) — tools/intraday_dn.py 판정
      const dn = chIntradayDn(it, stg.stage);
      if (dn && dn.state === "lowered") {
        return {...sig(["", "s1", "s2", "up"][dn.eff], dn.label), why: [dn.label, ...stg.why]};
      }
      // 11/30 운영자: 직전 고점을 넘고 위에 더 높은 고점이 남아 있으면 '2차 상승 중'(다음 저항까지)
      const base = stg.next ? `3단계 · 2차 상승 중 → ${chFmt(cc, stg.next)}` : CH_STAGE[stg.stage];
      const tail = dn && dn.label ? " · " + dn.label : "";
      return {...sig(["", "s1", "s2", "up"][stg.stage], base + (it.live ? "(종가 확인 전)" : "") + tail),
        why: [...stg.why, ...(stg.next ? [`다음 저항 ${stg.nextDay || ""} ${chFmt(cc, stg.next)}`] : []), ...(tail ? [dn.label] : [])]};
    }
    if (it.channel_valid === false || !(it.ma5 > 0)) return null;
    if (resistance) return sig("dn", resistance);
    // 정규장 값일 때만 '시가부터' 구분: 시가 때 5일선 = ma5 + (시가 − 현재가)/5
    const regular = !it.session || it.session === "정규장", openMa5 = it.ma5 + (open - it.px) / 5;
    if (pc > ma5p && it.px < it.ma5) return sig("dn", regular && open > 0 && open < openMa5 ? "시가부터 5일선 아래" : "하락 시그널 · 5일선 이탈");
    if (pc <= ma5p && it.px > it.ma5) return sig("wk", regular && open > 0 && open > openMa5 ? "시가부터 5일선 위(돌파 전)" : "5일선 위로(돌파 전)");   // 11/19 운영자: 빨강은 진짜 돌파(채널 상단+1%·5일선·전고점)만
    return null;
  }
  const chEvTone = (s) => s.kind === "resist" || /저항|이탈|하락/.test(s.text || "") ? "dn" : "up";
  // 11/19 운영자: 시각과 멘트 전체를 종목 아래에 그대로(조사만 바로잡음: '6,710엔로' → '6,710엔으로')
  const CH_JOSA = {"가": "이", "는": "은", "를": "을", "로": "으로"};
  const chEvText = (t) => String(t || "").replace(/(\d)(원|엔)(가|는|를|로)(?=[\s,·(])/g, (m, d, u, j) => d + u + CH_JOSA[j]);
  function chSigBox(c, live) {                                // 국가 → 종목별: 지금 시그널 + 오늘 기록
    const evs = {};
    (c.signals || []).concat(c.watch_signals || [], c.resists || []).forEach((s) => { (evs[s.code] = evs[s.code] || []).push(s); });
    const seen = new Set(), by = [];
    live.forEach(({g, it}) => {
      if (seen.has(it.code)) return; seen.add(it.code);
      const now = chSigNow(it, g.cc), ev = (evs[it.code] || []).sort((a, b) => b.ts - a.ts);
      if (!now && !ev.length) return;
      let ctry = by.find((x) => x.country === g.country);
      if (!ctry) by.push(ctry = {country: g.country, cc: g.cc, rows: []});
      ctry.rows.push({g, it, now, ev});
    });
    if (!by.length) return "";
    const pxCls = (v) => v == null || !isFinite(v) ? "dim" : v > 0.005 ? "up" : v < -0.005 ? "down" : "dim";
    return `<p class="ch-sg-h">⚡ 돌파·저항 시그널 <small><i class="ch-dot up"></i>돌파 시도·확정 <i class="ch-dot dn"></i>저항·하락 시그널 · 실시간 값으로 다시 판단</small></p>` +
      by.map((x) => `<div class="ch-sgc"><p class="ch-sgc-h">${chFlag(x)} ${esc(x.country)}</p><ul>${x.rows.map(({g, it, now, ev}) =>
        `<li><b class="ch-nm">${esc(it.name)}</b> <b class="mn ${pxCls(it.chg)}">${chFmt(units, it.px)}</b> <small class="${pxCls(it.chg)}">${it.chg == null ? "" : `${it.chg > 0 ? "+" : ""}${(+it.chg).toFixed(2)}%`}</small>
          ${now ? `<span class="ch-sg ${now.tone}">${esc(now.label)}</span>` : ""}
          ${ev.map((s) => `<p class="ch-evl ${chEvTone(s)}"><time>⏱ ${hm(s.ts)}</time> ${esc(chEvText(s.text))}</p>`).join("")}</li>`).join("")}</ul></div>`).join("");
  }
  let chanRtSig = "";
  if (typeof window.addEventListener === "function") window.addEventListener("trl:quotes", () => {   // 실시간 값이 바뀌었을 때만 다시 그림
    const c = window.trlChan, q = (window.trlRt || {}).q || {}; if (!c) return;
    const nq = ((window.trlRt || {}).nx || {}).q || {};
    const sig = Object.values(CH_RT).map((k) => q[k] ? `${k}:${q[k].px}` : "").join("|") + "|" + Object.keys(nq).map((k) => `${k}:${nq[k].px}`).join("|");
    if (sig !== chanRtSig) { chanRtSig = sig; drawChan(); }
  });
  /* ── 📐 추세 상태(12/20 운영자 승인): 주요 지수가 5일선 위·아래인지 숫자로만 — 매매 권유·방향 판단 문구 없음 ── */
  const TS_ROWS = [["us", "NQ=F", "나스닥100 선물"], ["us", "^IXIC", "나스닥 종합"], ["us", "^GSPC", "S&P500"], ["kr", "KOSPI", "코스피"], ["kr", "KOSDAQ", "코스닥"]];
  function drawTrendState() {
    const box = q("#trendState"), c = window.trlChan; if (!box) return;
    const by = new Map(); for (const g of (c && c.groups) || []) for (const i of g.items || []) if (i.code && !by.has(i.code)) by.set(i.code, i);
    const fmt = (v) => Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 });
    const rows = TS_ROWS.map(([mk, code, name]) => { const i = by.get(code); return i && i.px > 0 && i.ma5 > 0 ? { mk, name, i, up: i.px >= i.ma5, gap: (i.px / i.ma5 - 1) * 100 } : null; }).filter(Boolean);
    if (!rows.length) { box.hidden = true; return; }
    const sum = (mk, label) => { const r = rows.filter((x) => x.mk === mk); return r.length ? `${label} ${r.length}개 중 <b>${r.filter((x) => x.up).length}개</b> 5일선 위` : ""; };
    const li = rows.map((x) => `<li><span class="ts-n">${esc(x.name)}</span> <b>${fmt(x.i.px)}</b> <span class="dim">5일선 ${fmt(x.i.ma5)}</span> <b class="${x.up ? "up" : "down"}">${x.up ? "위" : "아래"} ${x.gap > 0 ? "+" : ""}${x.gap.toFixed(2)}%</b> <small class="dim">${esc(x.i.day || "")} ${x.i.live ? "장중" : "마지막 체결"}</small></li>`).join("");
    box.innerHTML = `<p class="spot-h">📐 추세 상태 <small>${[sum("us", "미국"), sum("kr", "국내")].filter(Boolean).join(" · ")}</small></p><ul class="ts-l">${li}</ul>`
      + `<p class="fine">지수와 5일 이동평균선의 위치를 보여 주는 것이며 매매 권유가 아닙니다.</p>`;
    box.hidden = false;
  }
  function drawChan() {
    try { drawTrendState(); } catch { /* 표시 실패는 채널 그래프에 영향 없음 */ }
    return window.trlViewport ? window.trlViewport.update(drawChanRaw) : drawChanRaw();
  }
  function drawChanRaw() {                                       // 11/17 운영자: 표 대신 채널 그래프를 항상 펼쳐서(1분마다 갱신)
    const box = q("#chan"), c = window.trlChan; if (!box) return;
    // A newer tick may precede its candles. Keep the latest complete Japanese snapshot.
    const jpOrder = ["^N225", "998405.T"];
    const merged = worldQuotes();
    const candidates = [...merged, ...asiaQuotes.filter(r => jpOrder.includes(r.sym))];
    const validIndices = candidates.filter((row) => {
      if (!asiaTrendIndices.has(row.sym) || !row.trend ||
          !Array.isArray(row.trend.rows) || row.trend.rows.length < 20 ||
          !Number.isFinite(row.trend.source_at) || row.trend.source_at !== row.at || row.trend.px !== row.px || row.trend.chg !== row.chg) return false;
      const zone = row.sym === "TAIEX" ? "Asia/Taipei" : "Asia/Tokyo";
      const quoteDay = new Intl.DateTimeFormat("en-US", {timeZone: zone, month: "2-digit", day: "2-digit"}).format(row.at);
      return row.trend.day === quoteDay;
    });
    const jpIndices = jpOrder.map(code => validIndices.filter(r => r.sym === code && r.trend.code === code)
      .sort((a,b) => b.at - a.at)[0]).filter(Boolean);
    const asiaGroups = [...validIndices.filter(r => r.sym === "TAIEX"), ...jpIndices].map((row) => ({cc: row.sym === "TAIEX" ? "tw" : "jp", country: row.region, sector: row.sym === "TAIEX" ? "대표 지수" : `대표 지수 · ${row.trend.day} ${hm(row.at)} KST`,
      index: true, items: [row.trend]}));
    const allGroups = [...asiaGroups, ...(c?.groups || [])].filter((g) => g.items.some((it) => !CH_HIDE.has(it.code)));
    if (!allGroups.length) { box.hidden = true; return; }
    box.hidden = false;
    const sgBox = q("#chanSig"), liveItems = [];
    const live = allGroups.some((g) => g.items.some((it) => it.display ? it.display.live : it.live));
    const rtOn = Object.values(CH_RT).some((k) => { const r = ((window.trlRt || {}).q || {})[k]; return r && Date.now() - r.at < 15000; })
      || Object.keys(((window.trlRt || {}).nx || {}).q || {}).some((k) => chNx(k));
    const at = Math.max(c?.at || 0, ...asiaGroups.map((g) => g.items[0].source_at || 0));
    q("#chanStamp").textContent = `${hm(at)} KST${live ? " · 진행 중인 봉 포함" : ""}${rtOn ? " · 일부 실시간 체결" : ""}`;
    let html = "", lastC = null;
    // Cross-country sector comparison stays separate from local-currency price charts.
    const globalByCode = new Map();
    allGroups.forEach((g) => (g.items || []).forEach((regular) => {
      if (CH_HIDE.has(regular.code) || globalByCode.has(regular.code)) return;
      const it = chMarketQuote(regular, g.cc);
      const stock = g.cc === "us" && !g.index && !regular.code.startsWith("^") && !regular.code.endsWith("=F");
      const now = Date.now();
      const extended = stock && !regular.live && !it.sharedPremarket
        ? [regular.overnight, usExtendedBoard?.rows?.find((row) => row.sym === regular.code),
          regular.after && {...regular.after, sess: "post"}]
          .filter((quote) => quote && quote.px > 0 && (quote.regular_close || quote.base) > 0 &&
            Number.isFinite(quote.at) && now - quote.at >= 0 && now - quote.at < 15 * 60000 &&
            ["pre", "post", "overnight", "day"].includes(quote.sess) &&
            (!usExtendedBoard?.us?.market_session ||
              ({pre: "PRE", post: "AFTER", overnight: "OVERNIGHT", day: "OVERNIGHT"})[quote.sess] === usExtendedBoard.us.market_session) &&
            usExtendedLive(quote, 0, now))
          .sort((a, b) => b.at - a.at)[0]
        : null;
      globalByCode.set(regular.code, {g, regular, stock, it: extended ? {
        ...it, px: extended.px, chg: (extended.px / (extended.regular_close || extended.base) - 1) * 100,
        session: usSess(extended, true), quoteAt: extended.at
      } : it});
    }));
    const globalViews = (c?.global_sectors || []).map((view) => {
      const rows = (view.codes || []).map((code) => globalByCode.get(code)).filter(Boolean);
      return {view, rows};
    }).filter(({rows}) => rows.length > 1);
    for (const codes of [["NVDA","MU","AVGO","AMD","TSM","SOXL","SKHY"],["005930","000660","009150"]]) {
      const byDay = new Map();
      for (const code of codes) {
        const entry = globalByCode.get(code);
        if (!entry) continue;
        const {g,regular,it} = entry;
        if (!regular?.live || !it.live || (it.session && it.session !== "정규장")) continue;
        const {state,day} = chReview(regular,it,g.cc);
        if (!state) continue;
        if (!byDay.has(day)) byDay.set(day,[]);
        byDay.get(day).push({state,name:it.name});
      }
      for (const [day,list] of byDay) {
        const up = list.filter(x=>x.state === "상향 돌파");
        html += `<p class="fine"><b>${esc(day)} 주요 롱 · 장중 5일선 상향 돌파 ${up.length}/${list.length}</b> · 돌파 포함 선 위 ${list.filter(x=>["상회","상향 돌파"].includes(x.state)).length}개${up.length ? " · "+up.map(x=>esc(x.name)).join(", ") : ""}</p>`;
      }
    }
    if (globalViews.length) {
      html += '<section class="ch-global-flow"><p class="ch-global-title">글로벌 섹터 흐름 <small>국가별 등락 비교 · 실제 자금 유출입 집계가 아닙니다</small></p><div class="ch-global-grid">';
      globalViews.forEach(({view, rows}) => {
        const ordered = [...rows].sort((a, b) => (Number.isFinite(b.it.chg) ? b.it.chg : -Infinity) - (Number.isFinite(a.it.chg) ? a.it.chg : -Infinity));
        html += `<article class="ch-global-card"><h3>${esc(view.label)}</h3><ul>${ordered.map(({g, it, stock}) => {
          const value = Number.isFinite(it.chg) ? `${it.chg > 0 ? "+" : ""}${it.chg.toFixed(2)}%` : "—";
          const tone = !Number.isFinite(it.chg) ? "dim" : it.chg > 0 ? "up" : it.chg < 0 ? "down" : "dim";
          const session = it.quoteAt ? `${it.session} · ${hm(it.quoteAt)} KST` : chMarketSession(it, g.cc);
          const price = stock && it.px > 0 && !it.awaiting ? chFmt("us", it.px) + " " : "";
          return `<li><span>${chFlag(g)} ${esc(it.name)} <small>${esc(it.code)} · ${esc(session)}</small></span><b class="${tone}">${price}${value}</b></li>`;
        }).join("")}</ul></article>`;
      });
      html += "</div></section>";
    }
    // 한국 거래시간에는 한국과 미국을 연속 배치한다.
    const hrK = (new Date().getUTCHours() + 9) % 24;
    const slot = hrK >= 8 && hrK < 20 ? ["kr", "us", "jp", "tw", "cn", "eu", "vix", "crypto"] : ["us", "kr", "jp", "tw", "cn", "eu", "vix", "crypto"];
    const cOrd = (cc) => slot.indexOf(cc === "kr_index" ? "kr" : cc);
    const nvidiaCodes = ["NVDA"];
    const nvidiaGroups = nvidiaCodes.flatMap((code) => allGroups.flatMap((g) => {
      const item = g.cc === "us" && g.items.find((row) => row.code === code);
      return item ? [{...g, sector: code === "NVDA" ? "엔비디아" : "엔비디아 2배 롱", items: [item]}] : [];
    }));
    const remainingGroups = allGroups.map((g) => g.cc === "us"
      ? {...g, items: g.items.filter((it) => !nvidiaCodes.includes(it.code))} : g).filter((g) => g.items.length);
    const groups = [...nvidiaGroups, ...remainingGroups].sort((a, b) => cOrd(a.cc) - cOrd(b.cc));
    const pairs = new Map([["^N225", "998405.T"], ["1357.T", "1356.T"], ["^VIX", "BTC-USD"], ["^HSI", "7500.HK"], ["7226.HK", "7552.HK"]]);
    let pairEnd = null;
    groups.forEach((g, groupIndex) => {
      if (g.country !== lastC) { if (lastC) html += `</div>`; html += `<div class="ch-country"><p class="ch-ch">${chFlag(g)} ${esc(g.country)}${(window.trlMarketNoticesFor?.(g.cc === "kr_index" ? "kr" : g.cc) || []).map(({href,text}) => ` <a class="ch-holiday" href="${esc(href)}">${esc(text)}</a>`).join("")}</p>`; lastC = g.country; }
      const next = groups[groupIndex + 1];
      const partner = g.items.length === 1 && pairs.get(g.items[0].code);
      if (partner && next?.country === g.country && next.items.length === 1 && next.items[0].code === partner) {
        html += '<div class="ch-pair">';
        pairEnd = next;
      }
      const many = g.items.length > 1 && g.cc !== "kr_index";
      const items = g.items.filter((r) => !CH_HIDE.has(r.code)).map((regular) => ({regular, it: chMarketQuote(regular, g.cc)}));   // 11/19 운영자: 다우 선물 내림
      const leverageSeven = g.sector === "미국 핵심 레버리지 7종";
      const currentExt = (regular) => {
        const q = regular.overnight;
        const age = Date.now() - q?.at;
        return q && q.live && !q.stale && Number.isFinite(q.chg) && age >= 0 && age < 15 * 60000 ? q : null;
      };
      // 12/15: '일봉 축적 중' 종목은 서버가 예전엔 늘 stale 로 보냈다 → 시세가 살아 있으면(live) 등락률 순위에 넣는다
      const rankable = ({it, regular}) => (leverageSeven && !!currentExt(regular)) || (Number.isFinite(it.chg) && (!it.stale || (it.history_pending && it.live)));
      const strength = (item) => rankable(item) ? (leverageSeven ? currentExt(item.regular)?.chg ?? item.it.chg : item.it.chg) : -Infinity;
      // 12/7 운영자: AI 대장은 앤트로픽(ANT) 맨 앞 고정, 그 뒤 종목끼리 등락률 순 금·은·동
      const pin = g.sector === "AI 대장" ? "ANT" : null;
      const pinned = (item) => item.regular.code === pin ? 1 : 0;
      if (many) items.sort((a, b) => pinned(b) - pinned(a) || strength(b) - strength(a));
      const pinN = many && items.length && pinned(items[0]) ? 1 : 0;
      html += `<div class="ch-sec"><p class="ch-sh">${esc(g.sector)}</p><div class="ch-grid2">`;
      items.forEach((item, index) => {
        const {regular, it} = item;
        const units = g.index || CH_POINTS.has(regular.code) || CME_INDEX_FUTURES.has(regular.code) ? "kr_index" : g.cc;
        const review = chReview(regular,it,units);
        if (it.history_pending && !it.sharedPremarket && !it.awaiting) {
          // 12/15 운영자 "앤트로픽은 왜 7번째 그대로": 일봉 축적 중 종목도 등락률 순위·금은동을 같이 단다
          const hpRank = index - pinN + 1;
          const hpMedal = many && hpRank >= 1 && rankable(item) ? `<span class="ch-md m${Math.min(hpRank, 4)} notranslate" translate="no">${(/^(?:|ko)$/i.test(new URLSearchParams(location.search).get("lang") || "") && !/googtrans=\/ko\/(?!ko)/.test(document.cookie) ? ["금", "은", "동"][hpRank - 1] : "") || hpRank}</span>` : "";
          const on = currentExt(it), active = on && on.px > 0;
          const px = active ? on.px : it.px, chg = active ? on.chg : it.chg;
          const tone = chg > 0 ? "up" : chg < 0 ? "down" : "dim";
          const pct = Number.isFinite(chg) ? (chg > 0 ? "+" : "") + chg.toFixed(2) + "%" : "—";
          html += `<article class="ch-card" data-viewport-key="channel:${esc(it.code)}"><div class="ch-top">${hpMedal}<b class="ch-nm">${esc(it.name)}</b></div><div class="ch-now"><span class="ch-quote"><b class="mn ${tone}">${px > 0 ? chFmt(units, px) : "—"}</b><b class="${tone}">${pct}</b></span><small>${active ? esc(on.session_label || ({pre:"프리마켓",post:"애프터마켓",overnight:"오버나이트",day:"주간거래"})[on.sess] || "시간외") + " " + hm(on.at) + " KST" : esc(it.day || "") + (it.live ? " 정규장 장중 · 시세 확인" : " 정규장 기준")}</small></div><p class="fine">${esc(it.history_pending)} · 일봉 ${it.daily_n || 0}개 / 최소 20개</p><p class="fine">${it.ma5 > 0 ? "5일선 " + chFmt(units, it.ma5) : "5일선 자료 부족"} · 채널/매매 시그널 미확정</p>${active && it.px > 0 ? `<p class="fine">${esc(it.day || "")} 정규장 종가 ${chFmt(units, it.px)}</p>` : ""}${review.html || ""}${(it.rows || []).length ? chChart({...it, live: false, channel_valid: false, hi: [], lo: []}, units, null, review) : ""}</article>`;
          return;
        }
        if (it.awaiting) {
          html += `<article class="ch-card" data-viewport-key="channel:${esc(it.code)}"><div class="ch-top"><b class="ch-nm">${esc(it.name)}</b><small>${esc(it.awaiting)}</small></div></article>`;
          return;
        }
        if (it.quoteOnly) {
          const tone = it.chg > 0 ? "up" : it.chg < 0 ? "down" : "dim";
          html += `<article class="ch-card" data-viewport-key="channel:${esc(it.code)}"><div class="ch-top"><b class="ch-nm">${esc(it.name)}</b><span class="ch-quote"><b class="${tone}">${chFmt(units, it.px)}</b><b class="${tone}">${it.chg > 0 ? "+" : ""}${it.chg.toFixed(2)}%</b></span><small>${it.quoteNote ? esc(it.quoteNote) : `TWSE · ${hm(it.source_at)} KST`}</small></div></article>`;
          return;
        }
        if (it.ipo) { html += chIpoCard(it, g.cc); return; }      // 상장 초기 종목은 5분봉 흐름을 표시
        if (!it.sharedPremarket) liveItems.push({g, it});
        const horizontal = g.cc === "us" ? chHorizontalLower(it.rows || []) : null;
        const invB = it.lev && it.lev.inverse && it.lev.base;   // 12/1 운영자 '추천대로': 인버스는 자체 채널이 아니라 기초 채널(반대 방향)로 판정
        const sgNow = invB || it.sharedPremarket ? null : chSigNow(it, g.cc);
        const mi = index - pinN;   // 고정 종목은 순위·메달에서 뺀다
        const rank = mi + 1;
        const mdl = many && mi >= 0 && rankable(item) ? `<span class="ch-md m${Math.min(rank, 4)} notranslate" translate="no">${(/^(?:|ko)$/i.test(new URLSearchParams(location.search).get("lang") || "") && !/googtrans=\/ko\/(?!ko)/.test(document.cookie) ? ["금", "은", "동"][mi] : "") || rank}</span>` : "";
        // 12/11 CTO 결정: 등락률 색은 전일 종가 대비 그대로 두되(11/19 결정·한국 증시 관행),
        //   현재가는 시가 대비(=봉 모양)와 전일 대비 방향이 "엇갈리면 중립색"으로 둔다.
        //   갭상승 뒤 음봉에 빨강을 쓰면 상승 지속으로 읽히고, 갭하락 뒤 양봉에 파랑을 쓰면 반등을 놓친다.
        // vso: 그 세션의 시가와 비교할 수 있을 때만 값이 있다. 시간외·선물은 기준가격이 달라 제외한다
        //   (인계서 "시간외·선물은 해당 거래 세션의 기준가격을 검증한 후 적용") — 그때는 색·배지·줄 모두 손대지 않는다.
        const vso = (() => {
          const rr = it.rows || [], lastBar = rr.length ? rr[rr.length - 1] : null;
          if (!it.live || it.stale || !lastBar || !(lastBar[1] > 0) || !(it.px > 0)) return null;
          if (it.session && it.session !== "정규장") return null;
          return { open: lastBar[1], pct: (it.px / lastBar[1] - 1) * 100 };
        })();
        const vsoDir = vso == null ? 0 : vso.pct > 0.005 ? 1 : vso.pct < -0.005 ? -1 : 0;
        const chgDir = it.chg == null || !isFinite(it.chg) ? 0 : it.chg > 0.005 ? 1 : it.chg < -0.005 ? -1 : 0;
        const kPct = chgDir > 0 ? "up" : chgDir < 0 ? "down" : "dim";                      // 등락률 — 전일 종가 대비
        const k = vsoDir !== 0 && chgDir !== 0 && vsoDir !== chgDir ? "dim" : kPct;         // 현재가 — 엇갈리면 중립색
        // 봉 배지는 .ch-quote(nowrap) 바깥, .ch-now(flex-wrap) 의 형제로 둔다 —
        // 390px 에서 가격 줄을 밀어내지 않고 줄바꿈되고, .ch-quote>b+b 글자 크기 규칙도 건드리지 않는다.
        // 12/12 운영자 "모바일 양봉 음봉 표시 다시": 장중(vso)뿐 아니라 마감 뒤에도 그날 정규장 봉(시가→종가)이 양봉인지 음봉인지 표시.
        //   마감 봉은 정규장 일봉(regular.rows) 기준 — 확장세션 봉·시간외 값으로 판정하지 않는다.
        const closedDir = (() => {
          if (vso != null || it.live || it.stale || it.awaiting || it.sharedPremarket) return 0;
          const bar = (regular.rows || []).at(-1);
          if (!bar || bar[0] !== it.day || !(bar[1] > 0) || !(bar[4] > 0)) return 0;
          const pct = (bar[4] / bar[1] - 1) * 100;
          return pct > 0.005 ? 1 : pct < -0.005 ? -1 : 0;
        })();
        const cdlDir = vsoDir || closedDir;
        const candleTag = cdlDir === 0 ? ""
          : `<b class="ch-cdl ${cdlDir > 0 ? "up" : "down"}" title="${vsoDir ? "시가 대비 진행 중" : "정규장 시가 대비 종가"}">${cdlDir > 0 ? "양봉" : "음봉"}</b>`;
        // 12/12 운영자: 카드마다 붙던 「시가 ○○ 대비 ±% · 양봉 진행 중」 줄은 뺀다 — 현재가 옆 양봉·음봉 배지(Codex 12/12)와 중복.
        const cmeLabel = it.live && !it.stale ? "CME 현재가" : "CME 마지막 시세";
        const ses = [CME_INDEX_FUTURES.has(regular.code) ? cmeLabel : chMarketSession(it, g.cc), it.stale ? "cls" : it.session && it.session !== "정규장" ? "ext" : it.live ? "live" : "cls"];
        // 12/7: 지수 pt 표기(units=kr_index)와 별개로 미국 카드는 미국 경로(정규장 종가 | 시간외·선물 실시간)를 타야 한다
        const krView = chKrView(regular, it);
        const cx = chCloseExt(regular, it, g.cc === "us" ? "us" : units) || {cells: "", notes: ""};
        const dsrc = krView || chExtChart(it.sharedPremarket ? regular : it, regular, g.cc);   // 일봉 차트가 그리는 봉 — 주봉도 같은 봉으로(12/18)
        // 11/28 운영자 "전에 했던 방식": ① 종목명 + 상태 색 네모 ② 종가 두 칸 나란히 ③ 현재가·등락 따로 한 줄 크게
        html += `<article class="ch-card${chCardFrame(it, sgNow, chgDir, cdlDir)}" data-viewport-key="channel:${esc(it.code)}">
          <div class="ch-top">${mdl}<b class="ch-nm">${esc(it.name)}</b>${sgNow?.resistanceLowered ? `<span class="ch-sg ${sgNow.tone}">${esc(sgNow.base)}</span>` : ""}</div>
          ${cx.cells}<div class="ch-now"><span class="ch-ptag p-${ses[1]}">${esc(ses[0])}</span><span class="ch-quote"><b class="mn ${k}">${chFmt(units, it.px)}</b><b class="${kPct}" title="${esc(it.change_basis || "전일 정규장 종가")}${it.base > 0 ? ` ${chFmt(units, it.base)}` : ""} 대비">${it.chg == null ? "확인 중" : `${it.chg > 0 ? "+" : ""}${(+it.chg).toFixed(2)}%`}</b></span>${candleTag}<small class="ch-session">${g.cc === "kr_index" && it.stale ? `${esc(it.day)} 기준 · ${it.source_at ? "지연 " + hm(it.source_at) : "일봉"}` : it.rt_at || it.source_at ? hm(it.rt_at || it.source_at) + " KST" + (String(it.source || "").includes("15분 지연") ? " · 15분 지연" : it.delayed ? " · 지연" : "") : ""}</small></div>
          ${review.html || ""}${cx.notes}${chTfBox(krView || regular, units, () => chChart(dsrc, units, horizontal, review), g.cc, chWkView(dsrc, it, regular, g.cc))}${chBaseRange(it.sharedPremarket ? regular : it, g.cc)}</article>`;
      });
      html += `</div></div>`;
      if (g === pairEnd) { html += `</div>`; pairEnd = null; }
    });
    if (lastC) html += `</div>`;
    const board = q("#chanBoard");
    board.innerHTML = html;
    if (board.addEventListener && !board.dataset?.tfBound) {        // 일봉|주봉 전환(카드·전체) — 한 번만 연결
      if (board.dataset) board.dataset.tfBound = "1";
      board.addEventListener("click", (e) => {
        const all = e.target.closest?.("[data-tfall]"), one = e.target.closest?.("[data-tf]");
        if (all) {
          chTf.all = all.dataset.tfall === "w"; chTf.on.clear(); chTf.off.clear();
          try { localStorage.setItem("trl-ch-tf", chTf.all ? "w" : "d"); } catch (err) { /* 저장 안 되는 브라우저 */ }
        } else if (one) {
          const code = one.dataset.code, w = one.dataset.tf === "w";
          chTf.on.delete(code); chTf.off.delete(code);
          if (w !== chTf.all) (w ? chTf.on : chTf.off).add(code);
        } else return;
        if (chIsWk(one?.dataset.code) || chTf.all) chLoadWk();
        drawChan();
      });
    }
    if (sgBox) { sgBox.hidden = true; sgBox.innerHTML = ""; }   // 11/19 운영자: 위쪽 시그널 글 칸은 내림 — 카드 색·차트 표시로만
    // 11/17 운영자: 추세 기록 칸은 내림 — 그래프만 실시간으로
  }
  function s7IntegratedShares(record, key) {
    const value = record?.[key];
    if (!Number.isSafeInteger(value)) return "";
    return `<b class="${cls(value)}">${value > 0 ? "+" : ""}${value.toLocaleString("ko-KR")}주</b><small class="fl-k">KRX+NXT · ${esc(record.day.slice(5))}</small>`;
  }
  function s7Org(r) {
    if (s7?.open && r.est && r.est.org != null) return `${eokS(r.est.org)}<small class="fl-k">기관 장중 추정 ${esc(r.est.round || "")}</small>`;
    if (s7?.open && r.est_kw && r.est_kw.org != null) return `${eokS(r.est_kw.org)}<small class="fl-k">기관 장중 추정 · 키움 ${esc(r.est_kw.hm || "")}</small>`;
    const p = r.org_public;
    if (p) return `<b class="${cls(p.org_q)}">${p.org_q > 0 ? "+" : ""}${p.org_q.toLocaleString("ko-KR")}주</b><small class="fl-k">기관 추정 ${esc(p.round)}</small>`;
    return invCell(r, "org") + (r.inv && !r.est && !r.est_kw ? `<small class="fl-k">${esc(md(r.inv.day))} 확정</small>` : "");
  }
  function s7Program(r) {
    if (!r.prog) return '<span class="dim">오늘 미확인</span>';
    if (r.prog.scope) return `${eokS(r.prog.amt)}<small class="fl-k">매동 잠정 · ${esc(r.prog.hm)}</small>`;
    return progCell(r);
  }
  /* ── 넥장(NXT) 프리·애프터 현재가 · 등락은 KRX 종가 대비. 12/30 운영자 "8시 시작하면 바로 · 프리장부터 실시간":
     ① 서버가 약 2초마다 모은 값(/rt 의 nx) ② 그 밖의 ⭐ 내 종목은 /nx(15초) ③ 실시간 통로가 끊기면 속보 자료에 실린 값(s7.nx) — 종목마다 체결이 더 최근인 것 ── */
  let nx = null, nxHttp = null, nxBusy = false, nxSig = "";
  function nxSession(now = Date.now()) {
    const d = new Date(now + 9 * 3600e3), wd = d.getUTCDay(), t = d.getUTCHours() * 100 + d.getUTCMinutes();
    return wd < 1 || wd > 5 ? null : t >= 800 && t < 850 ? "프리" : t >= 1530 && t < 2000 ? "애프터" : null;
  }
  function nxPick(sources, session, now = Date.now()) {
    const out = {};
    if (session) for (const src of sources) for (const [code, v] of Object.entries((src && src.q) || {})) {
      if (!v || !(v.px > 0) || v.session !== session || !(v.at > 0) || v.at > now + 1000 || kstDay(v.at) !== kstDay(now)) continue;
      if (!out[code] || v.at > out[code].at) out[code] = v;
    }
    return Object.keys(out).length ? {session, q: out} : null;
  }
  function nxRefresh() {
    const session = nxSession(), rt = (window.trlRt || {}).nx, fast = rt && Date.now() - rt.at < 20000 ? rt : null;
    nx = nxPick([fast, nxHttp, s7 && s7.nx], session);
    window.trlNx = nx;
    const sig = nx ? session + Object.keys(nx.q).sort().map((c) => `${c}:${nx.q[c].px}:${hm(nx.q[c].at)}`).join("|") : "";
    if (sig === nxSig) return false;
    nxSig = sig;
    return true;
  }
  function nxDraw() { if (nxRefresh()) { drawS7(); document.dispatchEvent(new Event("trl-nx")); } }
  function loadNx() {
    nxDraw();
    if (!nxSession()) { nxHttp = null; return; }
    const base = window.trlRtUrl; if (!base || nxBusy || document.hidden) return;
    const rt = (window.trlRt || {}).nx, fast = rt && Date.now() - rt.at < 20000 ? rt.q || {} : {};
    const codes = [...new Set([...((s7 && s7.rows) || []).map((r) => String(r.code)),
      ...(window.trlMineCodes || [])].filter((c) => /^[0-9][0-9A-Z]{5}$/.test(c) && !fast[c]))].slice(0, 20);
    if (!codes.length) return;
    nxBusy = true;
    fetch(`${base}/nx?codes=${codes.join(",")}`, { mode: "cors", signal: AbortSignal.timeout(8000) }).then((r) => r.ok ? r.json() : null)
      .then((j) => { if (j && j.q && j.session) { nxHttp = j; nxDraw(); } })
      .catch(() => {}).finally(() => { nxBusy = false; });
  }
  window.trlLoadNx = loadNx;
  if (typeof window.addEventListener === "function") window.addEventListener("trl:quotes", nxDraw);   // 2초마다 받는 값이 바뀌었을 때만 다시 그림
  setInterval(loadNx, 15000); setTimeout(loadNx, 2500); setTimeout(loadNx, 6000);
  // KRX 개장 전(평일 07:00~09:00): 거래가 없어 0 으로 오는 지수·기여·수급을 '보합·0억'처럼 보이지 않게 한다
  function s7PreOpen(d, now = Date.now()) {
    const k = new Date(now + 9 * 3600e3), t = k.getUTCHours() * 100 + k.getUTCMinutes();
    return !!d && !d.open && t >= 700 && t < 900 && d.day === kstDay(now);
  }
  function drawS7() {
    const box = q("#s7Box"); if (!box) return;
    nxRefresh();
    const scrollX = box.querySelector(".fl-scroll")?.scrollLeft || 0, before = s7PreOpen(s7);
    if (!s7 || !(s7.rows || []).length) { box.hidden = true; return; }
    box.hidden = false;
    const k = s7.kospi || {}, s = s7.s7 || {};
    const pt = (v) => v == null ? "-" : `<b class="${cls(v)}">${v > 0 ? "+" : ""}${(+v).toFixed(1)}p</b>`;
    const ek = (v) => v == null ? "-" : `<b class="${cls(v)}">${v > 0 ? "+" : ""}${Math.round(v).toLocaleString("ko-KR")}억</b>`;
    const mx = Math.max(...s7.rows.map((r) => Math.abs(r.pts || 0)), 1);
    const bar = (v) => `<span class="s7-bar"><i class="${v >= 0 ? "s7-u" : "s7-d"}" style="width:${Math.round(Math.abs(v || 0) / mx * 100)}%"></i></span>`;
    const nq = (nx && nx.session && nx.q) || {}, nxOn = !s7.open && Object.keys(nq).length > 0, pre = before || (nxOn && nx.session === "프리");
    const partial = s7.reconcile, st = `${hm(s7.at)} 기준${s7.open ? " · 1분마다 갱신" : nxOn ? "" : before ? " · KRX 개장 전" : " · 장 마감"}${partial ? " · 일부 종목 시세 확인 중" : ""}`;
    const nxSt = nxOn ? ` <small class="s7-nx-st">${nx.session === "프리" ? "넥장 프리 진행 중 · KRX 개장 전" : "넥장 애프터 진행 중 · KRX 마감"}</small>` : "";
    const nxCell = (r) => { const v = nq[String(r.code)]; return v ? `<span class="mn">${(+v.px).toLocaleString("ko-KR")}</span> ${v.chg != null ? pct(v.chg) : ""}${v.at > 0 ? `<small class="fl-k">${hm(v.at)} KST${v.time_kind === "1분봉" ? " · 1분봉" : ""}</small>` : ""}` : '<span class="dim">-</span>'; };
    const body = sortRows(s7.rows, "s7").map((r) => `<tr><td class="fl-n">${esc(r.name)}</td><td>${pre ? '<span class="dim">개장 전</span>' : pct(r.chg)}</td>${nxOn ? `<td>${nxCell(r)}</td>` : ""}
      <td class="s7-c">${partial ? (r.indexUnverified ? '<span class="dim">대조 중</span>' : r.code === "005935" ? '<span class="dim">지수 미포함</span>' : '<span class="dim">재계산 중</span>') : r.w == null ? '<span class="dim">지수 미포함</span>' : before ? '<span class="dim">개장 전</span>' : `${pt(r.pts)}${bar(r.pts)}`}</td><td>${partial ? (r.code === "005935" ? "-" : '<span class="dim">대조 중</span>') : r.w == null ? "-" : r.w.toFixed(1) + "%"}</td>
      <td>${r.val ? eok(r.val) : "-"}</td><td>${s7IntegratedShares(r.win_integrated, "qty") || (r.win ? eokS(r.win.amt) : "-")}</td><td>${s7IntegratedShares(r.inv_integrated, "frgn_qty") || invCell(r, "frgn")}</td><td>${s7IntegratedShares(r.inv_integrated, "org_qty") || s7Org(r)}</td>
      <td class="fl-5">${r.inv ? `${eokS(r.inv.frgn3 ?? r.inv.frgn5)} / ${eokS(r.inv.org3 ?? r.inv.org5)}` : "-"}</td><td>${s7Program(r)}</td></tr>`).join("");
    const orgRows = s7.rows.map((r) => {
      const value = s7.open
        ? (r.est?.org ?? r.est_kw?.org)
        : (r.inv?.day === s7.day ? r.inv.org : null);
      return value != null && Number.isFinite(+value) ? +value : null;
    }).filter((value) => value != null);
    const orgToday = orgRows.length ? orgRows.reduce((sum, value) => sum + value, 0) : null;
    const orgBasis = s7.open ? "장중 추정" : "당일 확정";
    const invDay = (s7.rows.find((r) => r.inv) || {}).inv;
    const futures = (brief?.futures || []).filter((f) =>
      ["코스피200 주간선물", "코스피200 야간선물"].includes(f.name) && Number.isFinite(f.px));
    box.innerHTML = `<p class="spot-h">🏛️ S7 · 코스피 영향 큰 7종목 <small>${st}</small>${nxSt}</p>
      <div class="s7-sum">
        <div><span>코스피</span><b>${(+k.px).toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</b> ${before ? '<span class="dim">전일 종가</span>' : `${pct(k.chg)} ${pt(k.pts)}`}</div>
        <div><span>S7 기여</span>${partial ? '<b class="dim">재검증 중</b>' : before ? '<span class="dim">개장 전</span>' : `${pt(s.pts)} <small>${s.share != null ? `지수 변화의 ${s.share}%` : ""} · 비중 ${s.w}%</small>`}</div>
        <div><span>S7 제외 코스피</span>${partial ? '<b class="dim">재검증 중</b>' : before ? '<span class="dim">개장 전</span>' : `${s.ex_chg != null ? pct(s.ex_chg) : "-"} ${pt(s.ex_pts)}`}</div>
        <div><span>상승·하락 종목</span><b>${before ? '<span class="dim">개장 전</span>' : k.up != null ? `${k.up} / ${k.dn}` : "-"}</b></div>
        <div><span>S7 기관 합계 <small>${orgBasis} · ${orgRows.length}/7종목</small></span>${eokS(orgToday)}</div>
        <div><span>코스피 투자자 <small>${k.flow_day ? md(k.flow_day.replace(/(\d{4})(\d{2})(\d{2})/, "$1-$2-$3")) : ""}${s7.open ? " · 장중 잠정" : ""}</small></span>${before ? '<span class="dim">개장 전</span>' : `개인 ${ek(k.ind)} · 외국인 ${ek(k.frgn)} · 기관 ${ek(k.org)}`}</div>
        ${frgnTurnRow(s7.frgn_turn)}
        <div><span>코스닥 투자자 <small>${s7.kosdaq?.flow_day ? md(s7.kosdaq.flow_day.replace(/(\d{4})(\d{2})(\d{2})/, "$1-$2-$3")) : ""}</small></span>${s7.kosdaq?.px ? `<b>${(+s7.kosdaq.px).toLocaleString("ko-KR", {minimumFractionDigits:2,maximumFractionDigits:2})}</b> ${before ? '<span class="dim">전일 종가</span>' : pct(s7.kosdaq.chg)} · ` : ""}${before ? '<span class="dim">개장 전</span>' : `개인 ${ek(s7.kosdaq?.ind)} · 외국인 ${ek(s7.kosdaq?.frgn)} · 기관 ${ek(s7.kosdaq?.org)}`}</div>
        <div><span>프로그램 매매</span>${before ? '<span class="dim">개장 전</span>' : `차익 ${ek(k.arb)} · 비차익 ${ek(k.nonarb)} · 합계 ${ek(k.prog)}`}</div>
        ${futures.map((f) => `<div><span>${esc(f.name)}</span><b>${f.px.toLocaleString("ko-KR", { maximumFractionDigits: 2 })}</b> ${f.chg == null ? "" : pct(f.chg)}${f.base ? ` <small>기준 ${esc(f.base)}</small>` : ""}</div>`).join("")}
      </div>
      <div class="fl-scroll"><table class="fl-t"><tr>${sth("s7", "name", "종목")}${sth("s7", "chg", "등락")}${nxOn ? `<th>넥장<small>${nx.session} · KRX 종가 대비</small></th>` : ""}${sth("s7", "pts", "지수 기여", "추정 포인트")}${sth("s7", "w", "코스피 비중", "전일 시총")}${sth("s7", "val", "거래대금", "통합")}${sth("s7", "win", "외국계 창구", "오늘")}${sth("s7", "frgn", "외국인", invSub(s7.rows, invDay ? md(invDay.day) : ""))}${sth("s7", "org", "기관", invSub(s7.rows, invDay ? md(invDay.day) : ""))}${sth("s7", "s5", "외국인·기관", "3일 합계")}${sth("s7", "prog", "프로그램", "오늘 순매수")}</tr>${body}</table></div>`;
    if (scrollX) { const sc = box.querySelector(".fl-scroll"); if (sc) sc.scrollLeft = scrollX; }   // 2초마다 다시 그려도 옆으로 민 자리 유지
  }
  function drawFlows() {
    const box = q("#flowBox"); if (!box) return;
    const gs = (flows && flows.groups) || [];
    if (!gs.length) { box.hidden = true; return; }
    box.hidden = false;
    const st = `${hm(flows.at)} KST${flows.open ? " · 장중" : " · 마감 · 시간외 포함"}`;
    const sum = (rows, f) => rows.reduce((a, r) => a + (f(r) || 0), 0);
    const metric = (label, value) => `<span class="fl-metric"><span>${label}</span><span>${value}</span></span>`;
    const cards = gs.map((g) => {
      const open = flowOpen === g.name;
      const turnover = g.val || sum(g.rows, (r) => r.val);
      const windowFlow = sum(g.rows, (r) => r.win && r.win.amt);
      const program = g.rows.some((r) => r.prog) ? eokS(sum(g.rows, (r) => r.prog && r.prog.amt)) : "—";
      const foreign = g.rows.some((r) => r.est) ? eokS(sum(g.rows, (r) => r.est && r.est.frgn)) : "—";
      const institution = g.rows.some((r) => r.est && r.est.org != null)
        ? eokS(sum(g.rows, (r) => r.est && r.est.org)) : "—";
      const breadth = g.n > 0 ? Math.max(0, Math.min(100, 100 * g.up / g.n)) : 0;
      return `<button type="button" class="fl-card" data-flow-open="${esc(g.name)}" aria-expanded="${open}"${open ? ' aria-controls="flowDetails"' : ""}>
        <span class="fl-card-head"><strong><span aria-hidden="true">${esc(g.icon || "")}</span> ${esc(g.name)}</strong><span class="fl-chevron" aria-hidden="true">⌄</span></span>
        <span class="fl-card-summary"><span>상승 <b>${g.up}/${g.n}</b></span><span>거래대금 <b>${eok(turnover)}</b></span></span>
        <span class="fl-breadth" aria-hidden="true"><span style="width:${breadth}%"></span></span>
        <span class="fl-metrics">
          ${metric("외국계 창구", eokS(windowFlow))}${metric("프로그램", program)}
          ${metric("외국인 추정", foreign)}${metric("기관 추정", institution)}
        </span>
      </button>
      ${open ? `<div class="sc-panel fl-details" id="flowDetails">${sortChips("flow", [["chg", "등락률순"], ["val", "거래대금순"], ["mcap", "시가총액순"], ["frgn", "외국인순"], ["org", "기관순"], ["win", "외국계 창구순"], ["prog", "프로그램순"], ["name", "이름순"]])}${flowTable(g, 99)}
      ${methodNote("flow", "수급 기준 보기", "외국계 창구는 증권사 창구 집계입니다. 외국인·기관 수급의 장중 추정치와 거래소 확정치는 표에서 구분합니다.")}</div>` : ""}`;
    }).join("");
    box.innerHTML = `<p class="spot-h">💰 주도주 수급 <small>${st}</small></p><div class="fl-grid">${cards}</div>`;
  }

  /* ── 📋 시장 브리핑(실시간 + 매일 12시 기록) ── */
  function briefHtml(b) {
    if (!b) return "";
    const of = b.official || {};
    const bk = of.bok || {}, ymd = (d) => String(d || "").replace(/^(\d{4})(\d{2})(\d{2})?$/, (_, y, m, dd) => dd ? `${m}/${dd}` : `${y}-${m}`);
    return (of.ust || of.eia || (of.bls || []).length || bk.usdkrw || bk.ktb3y || bk.base) ? `<div class="bcol"><h4>🏛 공식 발표 데이터 <small class="dim">미 재무부·EIA·BLS·한국은행 원자료</small></h4><ul class="bn">
      ${bk.usdkrw || bk.ktb3y || bk.base ? `<li><b>한국은행</b> <small class="dim">ECOS 공식 확정치</small><br>${bk.usdkrw ? `원/달러 매매기준율 ${bk.usdkrw.v.toFixed(1)}원${bk.usdkrw.chg ? ` <small class="${cls(bk.usdkrw.chg)}">${bk.usdkrw.chg > 0 ? "+" : ""}${bk.usdkrw.chg.toFixed(1)}</small>` : ""} <small class="dim">${esc(ymd(bk.usdkrw.date))}</small>` : ""}${bk.ktb3y ? ` · 국고채 3년 ${bk.ktb3y.v.toFixed(3)}%${bk.ktb3y.chg ? ` <small class="${cls(bk.ktb3y.chg)}">${bk.ktb3y.chg > 0 ? "+" : ""}${Math.round(bk.ktb3y.chg * 1000) / 10}bp</small>` : ""}` : ""}${bk.base ? ` · 기준금리 ${bk.base.v.toFixed(2)}% <small class="dim">${esc(ymd(bk.base.date))}</small>` : ""}</li>` : ""}
      ${of.ust ? `<li><b>미 국채 종가</b> <small class="dim">${esc(of.ust.date)}</small><br>${[["3M", "3개월"], ["2Y", "2년"], ["10Y", "10년"], ["30Y", "30년"]].filter(([k]) => of.ust.rates[k] && of.ust.rates[k].v != null).map(([k, n]) => `${n} ${of.ust.rates[k].v.toFixed(2)}%${of.ust.rates[k].bp ? ` <small class="${cls(of.ust.rates[k].bp)}">${of.ust.rates[k].bp > 0 ? "+" : ""}${of.ust.rates[k].bp}bp</small>` : ""}`).join(" · ")}${of.ust.s10_2 != null ? `<br><small class="dim">10년−2년 ${of.ust.s10_2}bp · 10년−3개월 ${of.ust.s10_3m}bp</small>` : ""}</li>` : ""}
      ${of.eia ? `<li><b>EIA 주간 석유 재고</b> <small class="dim">${esc(of.eia.week)} 주 · 백만 배럴 · 전주 대비</small><br>${of.eia.items.map((x) => `${esc(x.name)} ${x.v.toFixed(1)} <small class="${cls(x.chg)}">${x.chg > 0 ? "+" : ""}${x.chg.toFixed(2)}</small>`).join(" · ")}</li>` : ""}
      ${(of.bls || []).length ? `<li><b>BLS 물가·고용</b> <small class="dim">${esc(of.bls[0].period)}</small><br>${of.bls.filter((x) => x.v != null).map((x) => `${esc(x.name)} ${x.v > 0 && x.unit.startsWith("천") ? "+" : ""}${x.v}${x.unit.startsWith("%") ? "%" : x.unit.startsWith("천") ? "천 명" : ""}`).join(" · ")}<br><small class="dim">물가는 전년 같은 달 대비, 고용은 전월 대비 증감</small></li>` : ""}
    </ul></div>` : "";
  }
  function telegramMarketHtml(b) {
    const cards = b?.telegram_market || [];
    if (!cards.length || kstDay(b.at) !== kstDay(Date.now())) return "";
    const story = (n) => `<b>${esc(n.text)}</b>${n.sub ? `<br>${esc(n.sub)}` : ""}<br><small class="dim">${hm(n.ts)} · ${esc(n.osrc ? n.osrc + " · " + n.src + " 경유" : n.src)}</small>`;
    return `<div class="bcol"><h4>텔레그램 주요 이슈 <small class="dim">${hm(b.at)} KST 갱신</small></h4><ul class="bn">${cards.map((c) =>
      `<li><h5>${esc(c.name)}</h5>${story(c.lead)}
      ${c.related.length ? `<ul class="bn"><li><small class="dim">같은 주제의 보도·속보</small></li>${c.related.map((n) => `<li>${story(n)}</li>`).join("")}</ul>` : ""}
      ${c.quotes.length ? `<p><small class="dim">관련 종목·지수 등락 · 전일 종가 대비</small><br>${c.quotes.map((r) => `${esc(r.name)} ${Number(r.px).toLocaleString("ko-KR")} ${esc(r.cur || "")} <b class="${cls(r.chg)}">${r.chg > 0 ? "+" : ""}${Number(r.chg).toFixed(2)}%</b> <small class="dim">${esc(kstDay(r.at))} ${hm(r.at)} KST${r.stale ? " 마지막 시세" : ""}${r.src ? " · " + esc(r.src) : ""}</small>`).join("<br>")}</p>` : ""}
      ${c.move ? `<p>관련 속보에 연결된 변곡점 · ${esc(c.move.name)} ${fmtMove(c.move)} <small class="dim">${hm(c.move.start)}–${hm(c.move.end)} KST</small></p>` : ""}</li>`
    ).join("")}</ul></div>`;
  }
  function drawBrief() {
    const section = q("#brief"), box = q("#briefNow");
    if (!section || !box) return;
    const html = telegramMarketHtml(brief) + briefHtml(brief);
    section.hidden = !html;
    const link = q('nav a[href="#brief"]');
    if (link) link.hidden = !html;
    box.innerHTML = html;
  }
  const kstDay = (ms) => { const d = kst(ms); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

  /* ── 최근 24시간 뉴스에 많이 나온 종목 ── */
  /* ── 📡 텔레그램 통합 정리 — 리서치·시황 방 글을 주제별로 묶음(1분마다, tools/tg_digest.py) ── */
  /* ── 🧠 분석 채널 요약(AI 요약) — data/ai_digest.json(tools/ai_digest.py · 12/19 운영자) ── */
  let aiDigest = null;
  async function loadAiDigest() {
    try { const r = await fetch(`data/ai_digest.json?t=${Math.floor(Date.now() / 300000)}`); if (r.ok) { aiDigest = await r.json(); drawAiDigest(); } } catch { /* 없음 */ }
  }
  function drawAiDigest() {
    const box = q("#aiDigest"); if (!box) return;
    const d = aiDigest, at = d && Date.parse(d.at);
    if (!d || !(d.topics || []).length || !Number.isFinite(at) || Date.now() - at > 36 * 3600e3) { box.hidden = true; return; }
    const open = box.querySelector("details") ? (box.querySelector("details").open ? " open" : "") : " open";
    // 12/24 운영자 "저녁인데 오전 시황이면 시간이 안 맞고" — 어느 때 요약인지 표시, 다음 회차(최대 10시간 간격)를 놓쳐 11시간 넘으면 지난 요약 표시
    const hr = parseInt(hm(at), 10), slot = hr < 6 ? "새벽 요약" : hr < 12 ? "오전 요약" : hr < 18 ? "오후 요약" : "저녁 요약";
    const stale = Date.now() - at > 11 * 3600e3;
    box.innerHTML = `<details${open}><summary class="tg-head">🧠 분석 채널 요약 <b class="ai-slot">${esc(slot)}</b>${stale ? ` <b class="down">⚠ 지난 요약</b>` : ""} <small>${esc(md2(at))} ${esc(hm(at))} KST · 최근 ${esc(String(d.hours))}시간 · 채널 ${esc(String(d.n_ch))}곳 · AI 요약</small></summary>`
      + `<div class="tg-grid">` + d.topics.map((tp) => `<div class="tg-card"><p class="tg-name">${esc(tp.name)}<span>${esc((tp.srcs || []).join(" · "))}</span></p><ul>`
        + (tp.bullets || []).map((b) => `<li><span class="tg-t">${esc(b)}</span></li>`).join("") + `</ul></div>`).join("")
      + `</div>` + ((d.views || []).length ? `<p class="tg-name">🧭 채널별 시장 시각</p><ul class="ai-views">` + d.views.map((v) => `<li><b class="${v.side === "상승" ? "up" : v.side === "하락" ? "down" : ""}">${esc(v.side)}</b> <span class="tg-m">${esc(v.src)}</span> ${esc(v.view)}</li>`).join("") + `</ul><p class="fine">각 채널·증권사의 의견이며 이 사이트의 판단이 아닙니다.</p>` : "")
      + `<p class="fine">채널 글을 요약한 것으로 채널의 해석은 출처를 붙였습니다. 투자 권유가 아닙니다.</p></details>`;
    box.hidden = false;
  }
  loadAiDigest(); setInterval(loadAiDigest, 300000);
  function drawTgSum() {
    const box = q("#tgSum"); if (!box) return;
    const t = tgsum; if (!t || !(t.topics || []).length) { box.hidden = true; return; }
    const lines = (ln) => `<li${ln.hot ? ' class="hot"' : ""}><span class="tg-t">${esc(gist(ln.text, 110))}</span>`
      + `<span class="tg-m">${hm(ln.last)} · ${ln.srcs.map(esc).join(" · ")}</span></li>`;
    // 12/20 운영자 "주제별 뉴스는 항상 볼 수 있게 열어두고" — 접기(details) 없이 늘 펼침
    box.innerHTML = `<div class="tg-head"><h3>📰 주제별 뉴스</h3></div>`
      + `<div class="tg-grid">` + t.topics.map((tp) => `<div class="tg-card"><p class="tg-name">${esc(tp.name)}</p><ul>${tp.lines.map(lines).join("")}</ul></div>`).join("") + `</div>`;
    box.hidden = false;
  }
  function drawTrend() {
    const box = q("#trendBox"); if (!box) return;
    box.innerHTML = trend.length ? `<span class="trend-h">📈 최근 24시간 뉴스에 많이 나온 종목</span>` + trend.map((t) =>
      `<button class="trend-i${kwFilter && kwFilter.label === t.name ? " on" : ""}" data-kw="${esc(t.kw)}" data-name="${esc(t.name)}">${esc(t.name)} <b>${t.n}</b></button>`).join("") : "";
  }

  /* ── 첫 화면 '📰 메인 뉴스' — 운영자 주요 이슈(data/headline.json) + 최근 중요 속보(1분마다 갱신) ── */
  let headline = [], checks = [];
  async function loadHeadline() {
    try { checks = (await (await fetch(`data/checkpoints.json?t=${Math.floor(Date.now() / 600000)}`)).json()).filter((c) => c.kind !== "ipo"); } catch { /* 없음 */ }
    // 12/19: IPO 원본은 data/earnings.json 의 ipos 하나 — 체크포인트의 IPO 는 읽지 않는다
    try { const e = await (await fetch(`data/earnings.json?t=${Math.floor(Date.now() / 600000)}`)).json(); checks = [...checks, ...(e.ipos || []).map((x) => ({...x, kind: "ipo"}))]; } catch { /* 없음 */ }
    try {
      const h = await (await fetch(`data/headline.json?t=${Math.floor(Date.now() / 60000)}`)).json();
      const today = kstDay(Date.now());
      headline = (h.items || []).filter((x) => !x.until || x.until >= today);
    } catch { /* 없음 */ }
  }
  const normT = (t) => String(t || "").replace(/^\[[^\]]*\]\s*/, "").replace(/[^0-9A-Za-z가-힣]/g, "").slice(0, 18);
  function mainNews(limit, featured) {
    const now = Date.now();
    const pool = news.filter((n) => n.text && isRecent(n.ts, now, 1) && !isStrat(n) && impScore(n) >= 55)
      .sort((a, b) => impScore(b) - impScore(a) || b.ts - a.ts);
    const differs = (n) => !featured || simTxt(bigr(featured), bigr(n.text)) < 0.45;
    const top = dedupe(pool.filter(differs), false).slice(0, limit);
    // 중요 속보가 적은 시간대(11/18 운영자 "앞단은 뉴스 위주로"): 같은 1시간 범위의 최신 속보를 더 보여 준다
    if (top.length < limit) {
      const seen = new Set(top.map((n) => n.ts));
      const fill = dedupe(news.filter((n) => n.text && isRecent(n.ts, now, 1) && !isStrat(n) && !seen.has(n.ts) && differs(n)).sort((a, b) => b.ts - a.ts));
      for (const n of fill) { if (top.length >= limit) break; if (!top.some((o) => simTxt(o._g || bigr(o.text), n._g) >= 0.45)) top.push(n); }
    }
    return top.sort((a, b) => b.ts - a.ts);
  }
  // 메인 뉴스 한 줄 요약: 앞머리 [속보]·❗·◈ 같은 꼬리표, 날짜·시각, 끝의 [작성자]·(종합) 제거 → 첫 문장 → 80자 안쪽
  function gist(t, max = 80) {
    let s = String(t || "").replace(/\s+/g, " ").trim();
    s = s.replace(/\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}\.?\s*\d{1,2}:\d{2}(:\d{2})?/g, " ");
    for (let k = 0; k < 3; k++) s = s.replace(/^\s*(\[[^\]]{1,14}\]|【[^】]{1,14}】|[❗❕‼️⚠🔴🟥🚨⚡📢📣◈◆◇■□▶▷●○※•·\-–—>\uFE0F]+)\s*/u, "");
    s = s.replace(/\s*(\[[^\]]{2,30}\]|\((종합|상보|속보)\d?\))\s*$/u, "").replace(/…$/, "").trim();
    const m = s.match(/^(.{18,}?)(?:\.{2,}|…|[.!?。])(\s|$)/u);
    if (m && m[1].length < s.length) s = m[1];
    s = s.replace(/[.。…\s]+$/, "");
    if (s.length > max) {
      const cut = s.slice(0, max), sp = Math.max(cut.lastIndexOf(" "), cut.lastIndexOf(","));
      s = (sp > max * 0.6 ? cut.slice(0, sp) : cut).replace(/[,\s]+$/, "") + "…";
    }
    return s;
  }
  function drawHeroLive() {
    const box = q("#heroLive"); if (!box) return;
    // 11/22 UX: 기한(until)·'장중' 카드 마감(app.js trlHlStale)을 그릴 때마다 다시 확인 — 지난 카드가 첫 화면에 남지 않게
    const live_ = (x) => (!x.until || x.until >= kstDay(Date.now())) && !(window.trlHlStale && window.trlHlStale(x));
    const autoC = (window.trlAuto || []).filter(live_), autoT = new Set(autoC.map((x) => x.tag));
    const hl = [...autoC, ...headline.filter((x) => live_(x) && !autoT.has(x.tag))];
    const L = window.trlHlLang || ((y) => y);
    const featured = hl.find((x) => x.main) || hl[0];
    const pins = (featured ? [featured] : []).map((x0) => { const x = L(x0); return `<li class="mn-pin${x.main ? " mn-main" : ""}"><a href="#headline"${x._fixed ? ' translate="no"' : ""}><span class="mn-t">${x.main ? "🔴" : "📌"} ${esc(x.tag || "주요 이슈")}</span> <b>${esc(x.title)}</b>${x.when ? ` <small>${esc(x.when)}</small>` : ""}</a></li>`; });
    const live = mainNews(3 - pins.length, featured?.title).map((n) => {
      const g = gist(newsText(n)), full = newsText(n).replace(/…$/, "");
      const t = g !== full ? `<span class="mn-x" data-open="0" title="눌러서 전체 보기">${esc(g)}</span><span class="mn-full" hidden>${esc(full)}</span>` : esc(g);
      const v = n.verify === "official" ? " · 🏛 공식" : n.verify === "multi" ? " · ✔ 복수 출처" : n.verify === "unconfirmed" ? " · ⚠ 미확인" : "";
      return `<li class="mn-nw"><span class="mn-t">${hm(n.ts)}</span> <span class="mn-b">${t}${n.series_n > 1 ? ` <small>· 같은 발언 외 ${n.series_n - 1}건</small>` : ""} <small>${esc(sourceName(n))}${v}</small></span></li>`;
    });
    if (!pins.length && !live.length) { box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = `<p class="mn-h"><span class="hl-dot"></span><b>📰 메인 뉴스</b> <small>핵심 뉴스 최대 3개</small><a href="#news">속보 전체 →</a></p><ul class="mn-list">${pins.join("")}${live.join("")}</ul>`;
  }

  /* ── 속보 목록 ── */
  const serOpen = new Set(), followOpen = new Set();
  document.addEventListener("toggle", (e) => { const d = e.target; if (d && d.matches && d.matches(".nw-ser")) { if (d.open) serOpen.add(d.dataset.ser); else serOpen.delete(d.dataset.ser); } }, true);
  document.addEventListener("toggle", (e) => {
    const d = e.target;
    if (!d.matches?.(".nw-follow")) return;
    if (d.open) followOpen.add(d.dataset.follow);
    else followOpen.delete(d.dataset.follow);
  }, true);
  const VER = { official: ["🏛 공식 발표", "v-ok"], multi: ["✔ 복수 출처", "v-ok"], single: ["단일 출처", "v-one"], unconfirmed: ["⚠ 미확인·보도 인용", "v-warn"] };
  const isStrat = (n) => n.kind === "증권사 시황" || n.kind === "시황 분석";
  // 중요도: 서버가 매긴 imp(0~100, 상 60↑·중 35↑) — 없으면 예전 계산
  const baseImpScore = (n) => n.imp != null ? n.imp : (n.pivot ? 8 : 0) + (n.hot ? 4 : 0) + (n.verify === "multi" ? 2 : 0) + (n.verify === "official" ? 3 : 0) + (n.nsrc || 1);
  const impScore = (n) => baseImpScore(n) + (featuredAnalysis(n) ? 24 : 0);
  const isMajor = (n) => featuredAnalysis(n) || (n.imp != null ? n.imp >= 60 : (n.pivot || n.hot || n.verify === "multi" || n.verify === "official" || n.kind === "섹터 시세"));
  // 12/19 운영자 "중요하지 않는 뉴스들은 거르고 … 여러 곳에서 나온 뉴스들 위주로": 중(35↑)·여러 곳 보도·공식·변곡점 관련만
  const isKey = (n) => isMajor(n) || n.pivot || (n.nsrc || 1) >= 2 || ["multi", "official"].includes(n.verify) || (n.imp != null ? n.imp >= 35 : true);
  const mktScore = (n) => { const w = windows(reactKey(n).k, n.ts); if (!w) return -1; const d = w.slice().reverse().find((x) => x.v != null); return d ? Math.abs(d.v) : -1; };
  function drawFilters() {
    const box = q("#newsFilt"); if (!box || box.dataset.ready) return;
    const sel = (k, label, opts) => `<label>${label}<select data-f="${k}">${opts.map(([v, t]) => `<option value="${v}"${String(flt[k]) === String(v) ? " selected" : ""}>${t}</option>`).join("")}</select></label>`;
    box.innerHTML = sel("imp", "중요도", [["piv", "변곡점"], ["key", "중요"], ["major", "주요만"], ["all", "전체"]])
      + sel("hrs", "시간", [[0, "전체"], [1, "1시간"], [3, "3시간"], [12, "12시간"]])
      + sel("ver", "검증", [["all", "전체"], ["ok", "공식·복수 출처만"], ["noun", "미확인 제외"], ["un", "미확인만"]])
      + sel("sort", "정렬", [["new", "최신순"], ["imp", "중요도순"], ["mkt", "시장 반응순"]]);
    box.dataset.ready = "1";
    box.addEventListener("change", (e) => { const f = e.target.dataset.f; if (!f) return; flt[f] = f === "hrs" ? +e.target.value : e.target.value; shown = 10; drawList(); });
  }
  const VIEWS = [["all", "전체", "모든 속보"], ["morning", "아침 시황", "증권사 시황·시황 분석 중 05~10시(한국 시간)에 올라온 글"],
    ["kr", "국내장", "'한국' 태그 또는 코스피·코스닥·외국인·한국거래소 등 국내 시장 단어가 든 글"],
    ["us", "미국장", "해외 뉴스·영문 기사, 'AI·빅테크' 태그, 나스닥·S&P·뉴욕증시 등 미국 시장 단어가 든 글"],
    ["macro", "매크로", "'연준·금리'·'중동·유가'·'환율'·'러·우' 태그 또는 금리·물가·환율·유가 단어가 든 글"],
    ["research", "증권사 리서치", "증권사 시황·시황 분석 채널 글"]];
  const KR_RX = /코스피|코스닥|KOSPI|KOSDAQ|외국인|기관 순매|한국거래소|KRX|넥스트레이드|NXT|국내 증시|국내증시|삼성전자|SK하이닉스|원\/달러 환율/;
  const US_RX = /나스닥|S&P|다우|뉴욕증시|뉴욕 증시|미국 증시|미 증시|월가|엔비디아|테슬라|애플|마이크로소프트|아마존|알파벳|메타|Nasdaq|Wall St/i;
  const MAC_RX = /금리|국채|연준|FOMC|CPI|PCE|고용지표|비농업|물가|환율|달러인덱스|유가|WTI|브렌트|OPEC|Fed\b|Treasury|yield|inflation/i;
  const MAC_T = new Set(["연준·금리", "중동·유가", "환율", "러·우"]);
  const hayOf = (n) => `${n.text || ""} ${n.orig || ""} ${n.sub || ""}`;
  const byView = (n, v = view) => {
    if (v === "all") return true;
    const t = n.tags || [], h = hayOf(n);
    if (v === "research") return isStrat(n);
    if (v === "morning") { const k = kst(n.ts).getHours(); return isStrat(n) && k >= 5 && k < 10; }
    if (v === "macro") return t.some((x) => MAC_T.has(x)) || MAC_RX.test(h);
    if (v === "kr") return t.includes("한국") || ["조선", "원전", "2차전지"].some((x) => t.includes(x)) || KR_RX.test(h);
    if (v === "us") return n.kind === "해외 뉴스" || n.lang === "en" || t.includes("AI·빅테크") || US_RX.test(h);
    return true;
  };
  const qNorm = (x) => String(x || "").toLowerCase().replace(/\s+/g, " ").trim();
  const bySearch = (n) => !query || qNorm(`${hayOf(n)} ${sourceName(n)} ${(n.tags || []).join(" ")} ${n.kind || ""}`).includes(query);
  const hit = (html) => {
    if (!query) return html;
    const rx = new RegExp(esc(query).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi");
    return html.replace(/(^|>)([^<]+)/g, (m, a, t) => a + t.replace(rx, (x) => `<mark class="nw-hit">${x}</mark>`));
  };
  function drawViews(base) {
    const box = q("#newsViews"); if (!box) return;
    box.innerHTML = VIEWS.map(([k, label, rule]) => {
      const c = base.filter((n) => byView(n, k)).length;
      return `<button type="button" class="chip" data-view="${k}" aria-pressed="${k === view}" title="${esc(rule)}">${esc(label)} <small>${c}</small></button>`;
    }).join("");
  }
  function drawList() {
    drawFilters();
    const PIV = "🔴 변곡점 뉴스", STRAT = "📊 시황·전략";
    const tags = ["전체", PIV, STRAT, ...new Set(news.flatMap((n) => n.tags).filter((t) => t !== "시황"))];
    q("#newsChips").innerHTML = tags.map((t) => `<button class="chip${t === tag ? " on" : ""}" data-t="${esc(t)}">${esc(t)}</button>`).join("");
    const byTag = (n) => tag === "전체" || (tag === PIV ? n.pivot : tag === STRAT ? isStrat(n) : n.tags.includes(tag));
    const byKw = (n) => !kwFilter || kwFilter.rx.test(n.text + " " + (n.orig || "") + " " + (n.sub || ""));
    const now = Date.now();
    // 변곡점(기본): '전체' 칩에서만 변곡점 뉴스 — 다른 칩·고른 뉴스·변곡점이 없을 땐 '중요'로
    const pivOnly = flt.imp === "piv" && tag === "전체" && !kwFilter && !query && news.some((n) => n.pivot);
    const impOk = (n) => flt.imp === "all" || (pivOnly ? (n.pivot || n.ts === sel) : flt.imp === "major" ? isMajor(n) : isKey(n));
    const byF = (n) => impOk(n) && (!flt.hrs || isRecent(n.ts, now, flt.hrs))
      && (flt.ver === "all" || (flt.ver === "ok" ? ["multi", "official"].includes(n.verify) : flt.ver === "noun" ? n.verify !== "unconfirmed" : n.verify === "unconfirmed"));
    const base = news.filter((n) => byKw(n) && byF(n) && bySearch(n));
    drawViews(base.filter(byTag));
    let list = base.filter((n) => byTag(n) && byView(n));
    if (flt.sort === "imp") list = list.slice().sort((a, b) => impScore(b) - impScore(a) || b.ts - a.ts);
    if (flt.sort === "mkt") list = list.slice().sort((a, b) => mktScore(b) - mktScore(a) || b.ts - a.ts);
    if (kwFilter) q("#newsChips").insertAdjacentHTML("afterbegin", `<button class="chip on kw-chip" data-clear-kw="1">🔎 ${esc(kwFilter.label)} ✕</button>`);
    q("#newsList").innerHTML = list.slice(0, shown).map((n) => {
      const pv = n.pivot ? `<p class="nw-pv">🔴 변곡점 관련 뉴스 — ${movesOfNews(n.ts).map((m) => `${esc(m.name)} ${fmtMove(m)} (${hm(m.start)}–${hm(m.end)})`).join(", ") || (n.pv || []).map(esc).join(", ")}</p>` : "";

      const v = VER[n.verify] ? `<span class="nw-v ${VER[n.verify][1]}">${VER[n.verify][0]}${n.nsrc > 1 ? ` ${n.nsrc}곳` : ""}</span>` : "";
      const tr = n.tr === "auto" ? `<span class="nw-v v-tr" title="${esc(n.orig || "")}">🌐 자동 번역</span>` : "";
      const XC = { ok: ["🌐 외신 확인", "v-ok"], ref: ["🌐 해외 보도", "v-one"], diff: ["⚠ 외신과 수치 다름", "v-warn"] };
      const xc = n.xc && XC[n.xc.st] ? `<span class="nw-v ${XC[n.xc.st][1]}">${XC[n.xc.st][0]} · ${n.xc.src.map(esc).join("·")}</span>` : "";
      const xcl = n.xc && XC[n.xc.st] ? `<p class="nw-xc"><b>원문</b> ${esc(n.xc.en)} <small class="dim">— ${esc(n.xc.src[0])}${n.xc.ko ? ` · 번역: ${esc(n.xc.ko)}` : ""}</small></p>` : "";
      const also = (n.also || []).length ? `<details class="nw-follow" data-follow="${n.ts}"${followOpen.has(String(n.ts)) ? " open" : ""}><summary>후속 보도 ${n.also.length}건</summary><p class="nw-m">${n.also.map((a) => `${esc(sourceName(a))} ${hm(a.ts)}`).join(", ")}</p></details>` : "";
      return `<li class="nw${n.pivot ? " piv" : ""}${sel === n.ts ? " sel" : ""}${n.verify === "unconfirmed" ? " unv" : ""}" data-ts="${n.ts}">
        <div class="nw-t"><b>${hm(n.ts)}</b><span>${ago(n.ts)}</span></div>
        <div class="nw-b"><p class="nw-txt${n.kind === "섹터 시세" ? " sector" : ""}">${n.pivot ? "🔴 " : ""}${hit(esc(newsText(n)))}</p>${n.sub ? `<p class="nw-sub">${hit(esc(n.sub))}</p>` : ""}${pv}
          <p class="nw-m">${n.tags.map((t) => `<span class="nw-tag">${esc(t)}</span>`).join("")}${isStrat(n) ? `<span class="nw-tag strat">${esc(n.kind)}</span>` : ""}${v}${xc}${tr}
          <span class="nw-src">${esc(sourceName(n))}${n.tgch ? ` <small class="nw-tg">텔레그램</small>` : ""}</span> <button type="button" class="chip nw-chart-open">차트 보기</button></p>
          ${xcl}${also}${n.series_n > 1 ? `<details class="nw-ser" data-ser="${n.ts}"${serOpen.has(String(n.ts)) ? " open" : ""}><summary>🧹 같은 ${esc(n.series_key)} 발언·발표 ${n.series_n - 1}건 더(2시간 안 연속, 한 줄로 묶음)</summary><ul>${(n.series || []).map((x) => `<li><b>${hm(x.ts)}</b> ${esc(x.text)}</li>`).join("")}</ul></details>` : ""}</div></li>`;
    }).join("") || `<li class="empty">조건에 맞는 속보가 없습니다.</li>`;
    q("#newsMore").hidden = list.length <= shown;
    const cnt = q("#newsCount");
    if (cnt) {
      const vl = (VIEWS.find((x) => x[0] === view) || VIEWS[0])[1];
      cnt.textContent = `${query ? `'${query}' 검색 · ` : ""}${view !== "all" ? vl + " · " : ""}${list.length}건${list.length > shown ? ` 중 ${shown}건 표시` : ""}`;
    }
  }

  const open = (coin, ts) => window.trlChart && window.trlChart.open({ coin, sel: ts, news: news.filter((n) => isKey(n) || n.ts === ts) });   // 차트 점도 중요한 뉴스만
  const full = !!q("#newsList");
  if (full) {
    q("#newsChips").addEventListener("click", (e) => { const b = e.target.closest(".chip"); if (!b) return; tag = b.dataset.t; shown = 10; drawList(); });
    q("#newsList").addEventListener("click", (e) => {
      if (e.target.closest("a, details")) return;
      const li = e.target.closest(".nw"); if (!li) return;
      const ts = +li.dataset.ts; sel = ts; if (window.trlCount) window.trlCount("news");
      drawCharts(); drawList();
      const m = movesOfNews(ts)[0], n = news.find((x) => x.ts === ts) || { tags: [] };
      const coin = m ? COIN[m.asset] : reactKey(n).k;
      open(coin, ts);
    });
    q("#newsMore").addEventListener("click", () => { shown += 10; drawList(); });
    const vb = q("#newsViews");
    if (vb) vb.addEventListener("click", (e) => { const b = e.target.closest("[data-view]"); if (!b) return; view = b.dataset.view; shown = 10; drawList(); });
    const si = q("#newsSearch");
    if (si) {
      let t = 0;
      si.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { query = qNorm(si.value); shown = 10; drawList(); }, 160); });
      si.addEventListener("keydown", (e) => { if (e.key === "Escape" && si.value) { si.value = ""; query = ""; shown = 10; drawList(); } });
    }
    const openCard = (e) => { const c = e.target.closest(".nc[data-coin]"); if (c) open(c.dataset.coin, +c.dataset.contextTs || sel); };
    compactNewsCharts.addEventListener("change", drawCharts);
    q("#newsCharts").addEventListener("click", openCard);
    q("#newsCharts").addEventListener("keydown", (e) => { if (e.key === "Enter") openCard(e); });
    const ml = q("#moveList");
    if (ml) ml.addEventListener("click", (e) => {
      if (e.target.closest("a")) return;
      const ni = e.target.closest(".mv-ni");                 // 11/30 운영자: 변곡점 뉴스 줄 → 그 시각 속보로 바로(스크롤 없이)
      if (ni) { jumpNews(+ni.dataset.ts); return; }
      const c = e.target.closest(".mv"); if (!c) return;
      const m = moves.find((x) => x.asset === c.dataset.asset && x.start === +c.dataset.start);
      if (window.trlCount) window.trlCount("move");
      open(COIN[c.dataset.asset], (m && m.news && m.news[0]) || +c.dataset.start);
    });
    document.addEventListener("click", (e) => {
      const a = e.target.closest(".tk-i"); if (!a) return;
      e.preventDefault(); jumpNews(+a.dataset.ts);
    });
  }

  // 11/30 운영자 "모바일에서 변곡점 뉴스 누르면 스크롤 없이 그 뉴스 시각으로": 누른 속보 줄이 목록에 꼭 그려지게 한다.
  //  검색·키워드·보기·필터에 걸려 빠졌거나 표시 건수(shown) 밖이면 풀고 늘린 뒤, 그 줄로 즉시 이동해 고정한다.
  function jumpNews(ts) {
    if (!full) return;
    const find = () => q(`#newsList li[data-ts="${ts}"]`);
    sel = ts; tag = "전체";
    const at = news.findIndex((n) => n.ts === ts);
    shown = Math.max(shown, 40, at + 5);
    drawCharts(); drawList();
    if (!find()) {
      kwFilter = null; query = ""; view = "all"; Object.assign(flt, { imp: "piv", hrs: 0, ver: "all", sort: "new" });
      const si = q("#newsSearch"); if (si) si.value = "";
      q("#newsFilt")?.querySelectorAll("select[data-f]").forEach((x) => { x.value = String(flt[x.dataset.f]); });
      drawTrend(); drawList();
    }
    const li = find();
    goNews(li);
    if (li) { li.classList.remove("nw-jump"); void li.offsetWidth; li.classList.add("nw-jump"); }
  }
  // 속보 칸으로 이동: 즉시 이동 + 잠깐 고정(viewport.js go). 없으면 예전 방식
  const goNews = (el) => { const t = el || q("#news"); if (!t) return; if (window.trlViewport && window.trlViewport.go) window.trlViewport.go(t); else t.scrollIntoView({ block: "start" }); };
  const redraw = () => (window.trlViewport ? window.trlViewport.update : (fn) => fn())(() => { if (full) drawCharts(); drawBrief(); drawChan(); drawTgSum(); drawHeroLive(); drawMarketFlows(); drawTreasurySpread(); drawWorld(); drawSpot(); drawWatch(); drawSectors(); drawS7(); drawFlows(); if (full) { drawMoves(); drawTrend(); drawList(); } });
  const setKw = (label, pat) => {
    try { kwFilter = { label, rx: new RegExp(pat, "i") }; } catch { kwFilter = null; }
    tag = "전체"; shown = 30; drawTrend(); drawList(); goNews();
  };
  document.addEventListener("click", (e) => {
    const mx = e.target.closest(".mn-x, .mn-full");
    if (mx) { const li = mx.closest("li"), x = li.querySelector(".mn-x"), f = li.querySelector(".mn-full"), open = f.hidden; f.hidden = !open; x.hidden = open; return; }
    const t = e.target.closest("[data-kw]");
    if (t && q("#trendBox") && q("#trendBox").contains(t)) {
      if (kwFilter && kwFilter.label === t.dataset.name) { kwFilter = null; drawTrend(); drawList(); } else setKw(t.dataset.name, t.dataset.kw);
      return;
    }
    if (e.target.closest("[data-clear-kw]")) { kwFilter = null; drawTrend(); drawList(); return; }
    const ht = e.target.closest("[data-hr-tab]"); if (ht) { hrTab = ht.dataset.hrTab; hrSlot = null; drawSectors(); return; }
    const hs = e.target.closest("[data-hr-slot]"); if (hs) { hrSlot = hs.dataset.hrSlot; drawSectors(); return; }
    const lt = e.target.closest("[data-ld-tab]"); if (lt) { ldTab = lt.dataset.ldTab; ldOpen = null; drawSectors(); return; }
    const lo = e.target.closest("[data-ld-open]"); if (lo) { const n = lo.dataset.ldOpen; ldOpen = ldOpen === n ? null : n; drawSectors(); return; }
    if (e.target.closest("[data-fixsec]")) { fixSecOpen = !fixSecOpen; drawSectors(); return; }
    const so = e.target.closest("[data-sort]");
    if (so) {
      const [t, k] = so.dataset.sort.split(":"), st = sortSt[t];
      if (st.k === k) st.d = -st.d; else { st.k = k; st.d = k === "name" ? 1 : -1; }
      if (t === "flow") drawFlows(); else if (t === "s7") drawS7(); else drawSectors();
      return;
    }
    const fo = e.target.closest("[data-flow-open]"); if (fo) {
      const n = fo.dataset.flowOpen;
      flowOpen = flowOpen === n ? null : n;
      drawFlows();
      q(`[data-flow-open="${CSS.escape(n)}"]`)?.focus({ preventScroll: true });
      return;
    }
    const tg = e.target.closest("[data-sec-toggle]");
    if (tg) { const n = tg.dataset.secToggle; openSector = openSector === n ? null : n; drawSectors(); return; }
    const st = e.target.closest("[data-sec-tag]"); if (st && q("#news")) { kwFilter = null; tag = st.dataset.secTag; shown = 30; drawTrend(); drawList(); goNews(); return; }
    const sk = e.target.closest("[data-spot-kw]"); if (sk && q("#news")) { setKw(sk.dataset.spotName, sk.dataset.spotKw); return; }
    const sc = e.target.closest("[data-spot-chart]"); if (sc && window.trlChart) window.trlChart.open({ coin: sc.dataset.spotChart, name: sc.dataset.spotName, sel: null, news: news.filter(isKey) });
  });
  (async () => { await Promise.all([loadNews(), loadNotes(), loadSessionQuotes(), loadHeadline()]); redraw(); })();
  if (full) {
    drawCharts();
    const refreshCandles = async () => {
      if (document.hidden) return;
      await loadCandles();
      if (window.trlViewport) window.trlViewport.update(drawList); else drawList();
    };
    refreshCandles();
    setInterval(refreshCandles, 120000);
  }
  const refreshLive = async () => { if (document.hidden) return; await Promise.all([loadNews(), loadSessionQuotes()]); redraw(); };
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshLive(); });
  window.addEventListener("online", refreshLive);
  loadTreasurySpreadHistory();
  setInterval(refreshLive, 60000);                 // 속보·변곡점 1분마다
  const refreshDirect = async () => {
    if (document.hidden || fastBusy) return;
    fastBusy = true;
    try {
      const data = await directNews();
      if (data && data.updated > (window.trlUpdated || 0)) { await loadNews(data); redraw(); }
    } catch { window.trlNewsHealth = {direct:false, checked:Date.now(), failed:true}; }
    finally { fastBusy = false; window.dispatchEvent(new Event('trl:news')); }
  };
  setInterval(refreshDirect, 10000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshDirect(); });
  // 새 버전이 배포되면 오래 열어 둔 페이지도 스스로 새로고침(11/9: 고친 코드가 배포됐는데 열린 창은 옛 코드로 '시간외 확인 불가'를 계속 보여 줌)
  (() => {
    let first = null;
    const files = ["news.js", "app.js"];
    const stamp = async () => (await Promise.all(files.map(async (f) => {
      const r = await fetch(`${f}?v=${Date.now()}`, { method: "HEAD", cache: "no-store" });
      return r.ok ? (r.headers.get("last-modified") || r.headers.get("etag") || "") : "";
    }))).join("|");
    setInterval(async () => {
      try {
        const now = await stamp();
        if (!now.replace(/\|/g, "")) return;
        if (first === null) { first = now; return; }
        if (now !== first) { first = now; window.trlViewport?.offerUpdate(); }
      } catch { /* 다음에 다시 */ }
    }, 5 * 60000);
    stamp().then((v) => { if (first === null && v.replace(/\|/g, "")) first = v; }).catch(() => {});
  })();
  loadAsiaQuotes();
  setInterval(loadAsiaQuotes, 60000);
  setTimeout(() => loadAsiaRt(true), 3000); setTimeout(() => loadAsiaRt(true), 12000);   // 처음엔 시간과 관계없이(마지막 체결·세션 표시)
  setInterval(() => loadAsiaRt(false), 15000);
  loadMarketCredit();
  setInterval(loadMarketCredit, 60000);
  setInterval(loadNotes, 600000);
  setInterval(async () => { await loadHeadline(); drawHeroLive(); }, 300000);   // 주요 이슈 5분마다
})();
