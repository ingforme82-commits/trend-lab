// dev-20261201-1300: 추세 판단 미국 카드 — 오버나이트(거래소)·주간거래(증권사)는 오른쪽 칸에 '정규장 종가 대비 · 표시만'으로.
// 실행: node tests/test_us_overnight_card.cjs
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const news = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const cut = (a, b) => { const i = news.indexOf(a), j = news.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return news.slice(i, j); };
const ctx = { window: {},  Date, Math, Number, String, JSON };
vm.createContext(ctx);
vm.runInContext(`
  const esc = (s) => String(s ?? "");
  const kst = (ms) => new Date(ms + (new Date().getTimezoneOffset() + 540) * 60000);
  const hm = (ms) => { const d = kst(ms); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
  const kstDay = (ms) => { const d = kst(ms); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); };
  const chFmt = (cc, v) => "$" + (+v).toFixed(2);
  ${cut("  const US_SESS", "  const ago = ")}
  ${cut("  const CH_POINTS", "\n")}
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
assert.match(out.cells, /종가 \$100\.00 대비 · \d\d:\d\d KST/);   // 12/19: 화면 문구 바뀜(시각 표시·거래량 줄 뺌, AGENTS 9번)
assert.match(out.cells, /마지막 체결/);
assert.doesNotMatch(out.cells, /애프터마켓 마지막 체결/);
// 오버나이트가 없으면 예전처럼 애프터마켓 칸
const out2 = ctx.chCloseExt({ ...regular, overnight: undefined }, { base: 98 }, "us");
assert.match(out2.cells, /애프터마켓 마지막 체결/);
// 증권사 주간거래
const out3 = ctx.chCloseExt({ ...regular, overnight: { ...regular.overnight, sess: "day", venue: "BROKER_DAY", venue_name: "증권사 주간거래" } }, { base: 98 }, "us");
assert.match(out3.cells, /주간거래\(증권사\)/);
console.log("test_us_overnight_card.cjs OK");
