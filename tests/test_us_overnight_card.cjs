// dev-20261201-1300: 추세 판단 미국 카드 — 오버나이트(거래소)·주간거래(증권사)는 오른쪽 칸에 '정규장 종가 대비 · 표시만'으로.
// 실행: node tests/test_us_overnight_card.cjs
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const news = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const cut = (a, b) => { const i = news.indexOf(a), j = news.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return news.slice(i, j); };
const ctx = { Date, Math, Number, String, JSON };
vm.createContext(ctx);
vm.runInContext(`
  const esc = (s) => String(s ?? "");
  const kst = (ms) => new Date(ms + (new Date().getTimezoneOffset() + 540) * 60000);
  const hm = (ms) => { const d = kst(ms); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
  const kstDay = (ms) => { const d = kst(ms); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); };
  const chFmt = (cc, v) => "$" + (+v).toFixed(2);
  ${cut("  const US_SESS", "  const ago = ")}
  ${news.split("\n").find((line) => line.includes("const CH_POINTS = "))}
  ${cut("  function futuresClock(", "  function drawCharts(")}
  ${cut("  function chCloseExt(regular, it, cc) {", "\n  }\n") + "\n  }"}
  globalThis.chCloseExt = chCloseExt;`, ctx);

const at = Date.now() - 60000;
const rows = [["12/04", 1, 1, 1, 98], ["12/07", 1, 1, 1, 100]];
const regular = { code: "NVDA", rows, live: false, overnight: { px: 103, at, regular_close: 100, sess: "overnight", market_session: "OVERNIGHT", venue: "XNAS", venue_name: "나스닥", session_volume: 1200 },
  after: { px: 101, base: 100, at: at - 3600000, live: false } };
const out = ctx.chCloseExt(regular, { base: 98, base_day: "12/04" }, "us");
assert.match(out.cells, /오버나이트\(나스닥\)/);
assert.match(out.cells, /\$103\.00/);
assert.match(out.cells, /\+3\.00%/);
assert.match(out.cells, /정규장 종가 대비 · 세션 거래량 1,200주 · 표시만/);
assert.doesNotMatch(out.cells, /애프터마켓 마지막 체결/);
// 오버나이트가 없으면 예전처럼 애프터마켓 칸
const out2 = ctx.chCloseExt({ ...regular, overnight: undefined }, { base: 98 }, "us");
assert.match(out2.cells, /애프터마켓 마지막 체결/);
// 증권사 주간거래
const out3 = ctx.chCloseExt({ ...regular, overnight: { ...regular.overnight, sess: "day", venue: "BROKER_DAY", venue_name: "증권사 주간거래" } }, { base: 98 }, "us");
assert.match(out3.cells, /주간거래\(증권사\)/);
const futures = {name:"S&P500 선물", px:7225, chg:-0.42, live:true, at, time_kind:"증권사 조회 시각"};
const index = {code:"^GSPC", rows, live:false, fut_ref:futures};
const fresh = ctx.chCloseExt(index, {base:98}, "us");
assert.match(fresh.cells, /선물 실시간/);
assert.match(fresh.cells, /증권사 조회 시각.*KST/);
const legacy = ctx.chCloseExt({...index, fut_ref:{...futures,time_kind:undefined}}, {base:98}, "us");
assert.match(legacy.cells, /선물 마지막/);
assert.match(legacy.cells, /시각 미확인/);
console.log("test_us_overnight_card.cjs OK");
