// 12/30: 넥장 값 합치기 · 08:00 직후 오늘 봉 · 개장 전 0% 숨김
const test = require("node:test"), assert = require("node:assert"), fs = require("fs"), path = require("path");
const src = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const cut = (a, b) => { const i = src.indexOf(a); return src.slice(i, src.indexOf(b, i)); };
const window = {}, kstDay = (t) => new Date(t + 9 * 3600e3).toISOString().slice(0, 10);
const f = new Function("window", "kstDay", cut("const CH_RT", "// 신호 앞 시점 P(") + cut("function chKrPre", "// 12/29 운영자") + cut("function nxSession", "function nxRefresh") + cut("function s7PreOpen", "function drawS7")
  + "return {chNx, chLive, chKrPre, nxSession, nxPick, s7PreOpen};")(window, kstDay);
const T = Date.parse("2026-12-30T08:00:10+09:00");
test("세션 시각", () => { for (const [t, s] of [["07:59:59", null], ["08:00:00", "프리"], ["08:50:00", null], ["09:10:00", null], ["16:00:00", "애프터"]]) assert.equal(f.nxSession(Date.parse(`2026-12-30T${t}+09:00`)), s); });
test("더 최근 체결을 고르고 지난 세션·지난 날은 버림", () => {
  const r = f.nxPick([{q: {A: {px: 1, at: T - 5000, session: "프리"}}}, {q: {A: {px: 2, at: T - 1000, session: "프리"}, B: {px: 3, at: T - 86400e3, session: "프리"}, C: {px: 3, at: T, session: "애프터"}}}], "프리", T);
  assert.deepEqual(Object.keys(r.q), ["A"]); assert.equal(r.q.A.px, 2);
});
const reg = {code: "005935", rows: [["12/23", 1, 1, 1, 100], ["12/24", 1, 1, 1, 100], ["12/28", 1, 1, 1, 100], ["12/29", 1, 1, 1, 100]], su: -1, sl: -1, up_now: 90, lo_now: 50, px: 100, live: false};
test("오늘 봉을 실제 시·고·저로 붙임", () => {
  window.trlRt = {nx: {at: T, session: "프리", q: {"005935": {px: 98, at: T - 2000, session: "프리", ohlc: [99, 99.5, 97, 98]}}}};
  const o = f.chKrPre(reg, T).display;
  assert.deepEqual(o.rows.at(-1), ["12/30", 99, 99.5, 97, 98]); assert.equal(o.base, 100); assert.equal(o.up_now, 89); assert.equal(o.ma5, 99.6); assert.equal(reg.display, undefined);
});
test("시·고·저가 없거나 자료가 오래되면 붙이지 않음", () => {
  assert.equal(f.chKrPre(reg, T + 30000), reg);
  window.trlRt.nx.q["005935"].ohlc = null; assert.equal(f.chKrPre(reg, T), reg);
});
test("개장 전 표시", () => { assert.equal(f.s7PreOpen({open: false, day: "2026-12-30"}, T), true); assert.equal(f.s7PreOpen({open: true, day: "2026-12-30"}, T), false); assert.equal(f.s7PreOpen({open: false, day: "2026-12-29"}, T), false); });
