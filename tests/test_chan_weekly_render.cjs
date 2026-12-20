// 📐 주봉 보기(12/13): 일봉|주봉 전환 · 주봉(12/18부터 일봉과 같은 봉 — 시간외·NXT 포함) · 5주선·20주선 · 이번 주 봉 덧그리기 · 연초 날짜
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const source = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const start = source.indexOf("const marketFlag"), end = source.indexOf("function drawS7()", start);
const elements = new Map();
const q = (id) => { if (!elements.has(id)) elements.set(id, {dataset: {}}); return elements.get(id); };
const rows = Array.from({length: 25}, (_, i) => ["11/" + String(i + 1).padStart(2, "0"), 100, 102, 99, 101]);
const item = {code: "005930", name: "삼성전자", px: 130, chg: 1.5, rows, day: "12/09", rank: 1, live: true,
  candle: {name: "양봉"}, state: "채널 안", up_now: 105, lo_now: 95, up_next: 105, lo_next: 95, su: 0, sl: 0, ma5: 101,
  gap_next: 3, gap_low: -6, hi: [2, 16], lo: [0, 14], upper_start: 2, lower_start: 0, channel_valid: true};
const weeks = Array.from({length: 72}, (_, i) => {
  const d = new Date(Date.UTC(2025, 6, 28) + i * 7 * 86400e3).toISOString().slice(0, 10);
  return [d, 100 + i, 104 + i, 98 + i, 102 + i];
});
let fetched = 0;
const store = new Map();
const NOW = Date.UTC(2026, 11, 9, 3);                       // 2026-12-09(수) 12:00 KST
const RealDate = Date;
class FakeDate extends RealDate { constructor(...a) { super(...(a.length ? a : [NOW])); } static now() { return NOW; } }
const context = {URLSearchParams, setInterval: () => 0, setTimeout: () => 0, location: {search: ""}, document: {cookie: ""}, q, CH_ST: {},
  marketLocale: "ko-KR", Intl, Date: FakeDate, worldQuotes: () => [], usPremarketLive: () => true, asiaQuotes: [], jpOrder: [],
  kstDay: (ms) => new Date(ms + 9 * 3600e3).toISOString().slice(0, 10),
  esc: (s) => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll('"', "&quot;"), hm: () => "12:00",
  localStorage: {getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v)},
  fetch: () => { fetched++; return new Promise(() => {}); },
  window: {trlChan: {at: 1000, rule: "합성", groups: [{cc: "kr", country: "한국", sector: "반도체", items: [item]}]}}};
vm.createContext(context);
vm.runInContext(source.slice(start, end) + "\nglobalThis.render = drawChanRaw; globalThis.tf = chTf; globalThis.wk = chWkState; globalThis.monday = chMonday; globalThis.wkRows = chWkRows;", context);

context.render();
let html = elements.get("#chanBoard").innerHTML;
assert.ok(html.includes('data-tf="w" data-code="005930"'), "카드 전환 버튼(전체 버튼은 12/14 7862834에서 삭제)");
assert.ok(/aria-label="삼성전자 일봉·/.test(html) && !html.includes("주봉·5주선"), "기본은 일봉");   // 12/17 Codex 채널 형성 검증 뒤 합성 자료는 지지·저항 표시
assert.equal(fetched, 0, "주봉을 고르기 전엔 받지 않음");

context.tf.all = true;
context.render();
html = elements.get("#chanBoard").innerHTML;
assert.ok(html.includes("주봉 불러오는 중"), "받는 중 안내 + 일봉");
assert.equal(fetched, 2, "두 곳(사이트 data/·live 브랜치)");
// 받기 실패면 '불러오는 중'에 멈추지 않음
context.wk.loading = false; context.wk.failed = true; context.wk.failAt = NOW; context.render();
assert.ok(elements.get("#chanBoard").innerHTML.includes("주봉·5주선·20주선"), "주봉 파일이 없으면 일봉으로 만든 주봉(12/14)");
context.wk.failed = false;

context.wk.data = {basis: "정규장", items: {"005930": {rows: weeks, at: NOW}}}; context.wk.loading = false;
context.render();
html = elements.get("#chanBoard").innerHTML;
assert.ok(html.includes("주봉·5주선·20주선"), "주봉 그래프");
// 12/20 운영자 "멘트 불필요 · 차트만 보고": 차트 아래 설명 줄 없음, 가격은 오른쪽 칸(5주선·20주선)
assert.ok(html.includes("t-w5") && html.includes("t-w20") && !html.includes("ch-leg") && !html.includes("추세 판정은 일봉 기준"));
assert.ok(!/NaN|Infinity|undefined/.test(html), "숫자 오류 없음");
assert.equal((html.match(/class="ch-ma20"/g) || []).length, 1);
assert.ok(html.includes(">26.1<") && html.includes(">26.12<"), "가로축 'YY.M'");

// 이번 주(12/7 월) 봉에 카드 현재가 덧그리기 — 고가 갱신·종가 = 현재가, 테두리만(진행 중)
const lastWk = weeks[weeks.length - 1][0];
assert.equal(lastWk, "2026-12-07");
const w = context.wkRows({...item, px: 200});
assert.deepEqual(w.rows.at(-1), ["2026-12-07", 171, 200, 169, 200]);
assert.ok(w.cur && !w.wait);
assert.ok(html.includes('fill="none"') && !html.includes("이번 주 봉 진행 중"));
// 12/18 운영자 "일봉 주봉 똑같이 시간외 포함": 시간외 현재가도 이번 주 봉에 덧그림
assert.equal(context.wkRows({...item, px: 300, session: "애프터마켓"}).rows.at(-1)[4], 300);

// 연초: 'MM/DD'가 12월이면 작년 주
assert.equal(context.monday("12/31", RealDate.UTC(2027, 0, 3, 3)), "2026-12-28");
assert.equal(context.monday("01/04", RealDate.UTC(2027, 0, 4, 3)), "2027-01-04");

// 카드 하나만 일봉으로
context.tf.off.add("005930");
context.render();
assert.ok(!elements.get("#chanBoard").innerHTML.includes("주봉·5주선"));
console.log("주봉 보기: PASS");
// 12/13 운영자: 현재가·5주선·20주선 가격 칸 = 선 색(클래스로 짝), 전고점·전저점은 칸 없이 회색 선
{
  context.tf.off.clear(); context.render();
  const h = elements.get("#chanBoard").innerHTML;
  for (const k of ["t-w5", "t-w20"]) assert.ok(h.includes(`ch-tag ${k}`), k);
  // 12/20 운영자: 오른쪽 칸은 5주선·20주선·고점(t-hr)·저점(t-sup) 4개만 — 현재가 칸은 카드 위에 있으니 없음
  assert.ok(!h.includes("ch-tag t-wpx"), "주봉 현재가 칸 없음");
  const wkSvg = h.split("주봉·5주선·20주선")[1].split("</svg>")[0];
  assert.ok((wkSvg.match(/class="ch-tag /g) || []).length <= 4, "주봉 칸 네 개 이하");
  assert.ok(h.includes('class="ch-wpx dn"') && !h.includes('<b class="lm5">'), "현재가 선은 차트에, 설명 줄(범례)은 없음(12/20)");
  console.log("주봉 색 짝: PASS");
}
// 12/14 운영자: 일봉 가격 칸 = 5일선(검정)·추세 저항선(황금)·전고점(빨강)·전저점 지지(청록). 현재가 칸·선 없음
{
  item.px = 100.2; item.up_now = 101.8; item.lo_now = 99.2; context.tf.all = false; context.tf.on.clear(); context.tf.off.clear(); context.render();
  const h = elements.get("#chanBoard").innerHTML;
  assert.ok(/aria-label="삼성전자 일봉·/.test(h), "일봉 그래프");
  assert.ok(h.includes("ch-tag t-w5") && h.includes("ch-tag t-res"), "5일선·추세 저항선 칸");
  for (const k of ["t-wpx", "t-hs", "t-ext", "t-old", "t-px\""]) assert.ok(!h.includes(`ch-tag ${k}`), k);
  assert.ok(!h.includes('class="ch-wpx'), "일봉 현재가 선 없음");
  // 12/15 운영자: 청록 실선(지지 추세선)의 오늘 값 칸 — 전저점 칸(테두리)과 따로
  assert.ok(h.includes("ch-tag t-lsup") && h.includes(">₩99<"), "지지 추세선 칸 = lo_now");
  assert.ok((h.match(/class="ch-tag /g) || []).length <= 5, "다섯 개 이하");
  console.log("일봉 가격 칸: PASS");
}
// 전고점·전저점 = 가장 최근 큰 고점·저점(앞 5봉·뒤 3~5봉) — 코스피 12/4 5,682.55 · 11/23 4,586.80 모양
{
  const r = (h, l) => ["d", (h + l) / 2, h, l, (h + l) / 2];
  const rows = [r(60, 55), r(61, 56), r(62, 57), r(64, 58), r(63, 57), r(62, 56), r(58, 50), r(55, 46), r(54, 47), r(56, 49), r(57, 50), r(58, 52), r(60, 53),
    r(63, 55), r(66, 58), r(70, 61), r(65, 57), r(64, 56), r(63, 55), r(61, 53), r(60, 52)];
  // 앞뒤 3봉 기준 · 현재가 위 고점 중 가장 최근 하나
  const P = vm.runInContext("chPivots", context)(rows, 54);
  assert.equal(P.res.v, 70, "최근 큰 고점");
  assert.equal(P.sup.v, 46, "최근 큰 저점");
  console.log("전고점·전저점: PASS");
}
// 12/14 운영자: 주봉 저가 ≤ 그 주 일봉 최저 · 주봉 자료에 없는 이번 주는 일봉으로 봉 만들기
{
  const W = context.wkRows({...item, px: 0, day: "12/14", display: {rows: [["12/09", 172, 175, 95, 174], ["12/14", 101, 104, 99, 103]]}}, RealDate.UTC(2026, 11, 14, 3));
  assert.equal(W.rows.find((r) => r[0] === "2026-12-07")[3], 95, "12/7 주 저가 = 일봉 최저");
  assert.equal(JSON.stringify(W.rows.at(-1)), JSON.stringify(["2026-12-14", 101, 104, 99, 103]), "이번 주 봉을 일봉으로");
  console.log("주봉·일봉 고저 대조: PASS");
}

// 12/18 운영자 "일봉 주봉 똑같이 시간외 포함하자": 미국 주봉 = 일봉 차트 봉(시간외 포함) + 카드 현재가, 금요일 애프터(뉴욕 20시)까지 진행 중
for (const code of ["MU", "^GSPC", "^IXIC", "SOXL"]) {
  context.wk.data.items[code] = {rows: weeks};
  const feed = {code, day:"12/11", live:true, px:174, rows:[["12/11",170,178,168,174]],
    display:{rows:[["12/11",170,300,50,250]]}};
  const get = (h, it = feed, d = 11) => context.wkRows(it, RealDate.UTC(2026,11,d,h), "us");
  assert.equal(JSON.stringify(get(20).rows.at(-1)), JSON.stringify(["2026-12-07",171,300,50,174]), code + " 시간외 고저 포함");
  assert.equal(get(20).cur, true);
  assert.equal(get(21).cur, true, "금요일 16시 뒤 애프터마켓도 진행 중");
  assert.equal(get(1, feed, 12).cur, false, "금요일 20시 뒤 마감");
  assert.equal(get(22, {...feed,session:"애프터마켓",px:260}).rows.at(-1)[4], 260, "애프터 현재가 = 주봉 종가");
  const monday = context.wkRows({...feed,day:"12/14",px:205,display:{rows:[["12/14",210,230,200,210]]}}, RealDate.UTC(2026,11,14,12),"us");
  assert.equal(JSON.stringify(monday.rows.at(-1)), JSON.stringify(["2026-12-14",210,230,200,205]), "월요일 프리마켓부터 새 주 봉");
}
// 일봉 차트 봉(view)이 있는 주는 시·고·저·종을 일봉으로 다시 만든다 — KORU 12/18 프리마켓 모양
{
  context.wk.data.items.KORU = {rows: [["2026-11-30",8,9,6.9,7.6], ["2026-12-07",6.98,8.01,6.4,6.64], ["2026-12-14",6.9,7.07,5.56,7.03]]};
  const view = {rows: [["12/03",8.1,8.4,7.9,8.2], ["12/04",7.5,7.6,6.64,6.93], ["12/07",7.36,8.37,7.1,8.0], ["12/11",6.5,6.9,6.22,6.74],
    ["12/14",6.8,7.1,6.6,6.7], ["12/17",6.9,7.05,5.25,6.9], ["12/18",6.5,6.6,6.1,6.17]], px: 6.16, day: "12/18", live: true, ext: "us"};
  const W = context.wkRows({code: "KORU", day: "12/17", px: 7.03, rows: []}, RealDate.UTC(2026,11,18,13,56), "us", view);
  assert.equal(JSON.stringify(W.rows.find((r) => r[0] === "2026-11-30")), JSON.stringify(["2026-11-30",8,9,6.64,7.6]), "첫 주(일부 일봉)는 고저만 넓힘");
  assert.equal(JSON.stringify(W.rows.find((r) => r[0] === "2026-12-07")), JSON.stringify(["2026-12-07",7.36,8.37,6.22,6.74]), "지난주 = 일봉으로");
  assert.equal(JSON.stringify(W.rows.at(-1)), JSON.stringify(["2026-12-14",6.8,7.1,5.25,6.16]), "이번 주 종가 = 카드 현재가");
  assert.equal(W.ext, "us");
  // 주봉 자료가 1줄뿐이면 일봉으로 만든 주봉(530107)
  context.wk.data.items["530107"] = {rows: [["2026-12-14",1780,1837,1718,1787]]};
  const E = context.wkRows({code: "530107", day: "12/18", px: 1787, live: true, rows: [["12/07",1865,2060,1865,2015], ["12/11",2040,2095,1967,2060], ["12/14",1955,1968,1842,1882], ["12/18",1780,1837,1718,1787]]}, RealDate.UTC(2026,11,18,6), "kr");
  assert.ok(E.synthetic && E.rows.length === 2 && E.rows.at(-1)[1] === 1955, "1줄 주봉 → 일봉으로");
  // 월요일 휴장 주에 받은 주봉 시가·고가(휴장 전 종가)는 일봉으로 바로잡힘(1356.T 11/23 주)
  context.wk.data.items["1356.T"] = {rows: [["2026-11-16",108.1,125,108.1,124.7], ["2026-11-23",124.7,124.7,114.9,115.2], ["2026-11-30",112.1,113.1,105.5,109.7]]};
  const J = context.wkRows({code: "1356.T", day: "11/30", px: 0, rows: [["11/20",120.7,125,119.7,124.7], ["11/24",120.6,121.6,117.2,118.5], ["11/27",118.1,118.2,114.9,115.2], ["11/30",112.1,113.1,105.5,109.7]]}, RealDate.UTC(2026,11,1,6), "jp");
  assert.equal(JSON.stringify(J.rows.find((r) => r[0] === "2026-11-23")), JSON.stringify(["2026-11-23",120.6,121.6,114.9,115.2]), "휴장 월요일 가짜 꼬리 제거");
  console.log("주봉 = 일봉 봉(시간외·NXT 포함): PASS");
}
console.log("US weekly candles: PASS");
