// 12/22 운영자: 15:30~20시엔 통합 종가(20시)가 아니라 오늘 KRX 종가를 보인다. 어제 날짜에 오늘 값이 붙지 않는다.
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm"), assert = require("node:assert/strict");
const news = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const cut = (a, b) => { const i = news.indexOf(a), j = news.indexOf(b, i); assert.ok(i >= 0 && j > i, a); return news.slice(i, j); };
function run(now, reg, base) {
  class D extends Date { constructor(...a) { super(...(a.length ? a : [Date.parse(now)])); } static now() { return Date.parse(now); } }
  const ctx = {Date: D, Math, Number, String, Set, Intl, window: {}};
  vm.createContext(ctx);
  vm.runInContext(`const esc=(s)=>String(s??""), chFmt=(c,v)=>"₩"+Number(v).toLocaleString("en-US"), CME_INDEX_FUTURES=new Set(), CH_POINTS=new Set();
    const kst=(ms)=>new Date(new Date(ms).getTime()+9*3600e3+new Date(ms).getTimezoneOffset()*60e3), p2=(n)=>String(n).padStart(2,"0");
    const kstDay=(ms)=>{const d=kst(ms);return d.getFullYear()+"-"+p2(d.getMonth()+1)+"-"+p2(d.getDate())}, hm=(ms)=>{const d=kst(ms);return p2(d.getHours())+":"+p2(d.getMinutes())};
    ${cut("  function chCloseExt(regular, it, cc) {", "\n  }\n")}\n  }
    globalThis.f=chCloseExt;`, ctx);
  return ctx.f(reg, {base, live: true, session: "NXT 애프터"}, "kr").cells.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
}
const rows = [["12/18", 0, 0, 0, 177800], ["12/21", 0, 0, 0, 186200], ["12/22", 0, 0, 0, 178900]];
const reg = {code: "005930", rows, live: false, krx_close: 178900, krx_close_day: "12/22", base: 185600, uni_close: 186200, uni_close_day: "12/21", uni_final_at: 1, nxt_none: false};

const after = run("2026-12-22T17:46:00+09:00", reg, 178900);               // 넥장 애프터: it.base = 오늘 KRX 종가
assert.ok(after.includes("KRX ₩185,600") && after.includes("통합 ₩186,200"), after);
assert.ok(after.includes("KRX 종가 ₩178,900 −3.61% 12/22 · 전일 KRX 종가 대비"), after);
assert.ok(!after.includes("20시") && !after.includes("+4.08%"), after);

const etf = run("2026-12-22T17:46:00+09:00", {...reg, nxt_none: true, uni_final_at: null, uni_close: 185600}, 185600);
assert.ok(etf.includes("KRX 종가 ₩178,900 −3.61%"), etf);

const night = run("2026-12-22T20:10:00+09:00", {...reg, uni_close: 178000, uni_close_day: "12/22"}, 178900);   // 20시 확정 뒤엔 통합 종가
assert.ok(night.includes("통합 종가 · 20시 ₩178,000 −0.50% 12/22 · KRX 종가 대비") && night.includes("₩185,600"), night);

const pre = run("2026-12-23T08:10:00+09:00", {...reg, uni_close: 178000, uni_close_day: "12/22"}, 185600);     // 다음 날 장 전
assert.ok(pre.includes("₩178,900 12/22") && pre.includes("통합 종가 · 20시 ₩178,000"), pre);
console.log("ok");
