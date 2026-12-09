const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const src = fs.readFileSync(path.resolve(__dirname,"../news.js"),"utf8");
const chart = fs.readFileSync(path.resolve(__dirname,"../chart.js"),"utf8");
const raw = (a,b) => src.slice(src.indexOf(a),src.indexOf(b));
const ctx = vm.createContext({});
vm.runInContext(raw("  const US_INDEX_NEWS", "  function reactKey(")+"\nglobalThis.rate = treasuryNews;",ctx);
const n = (ts,text,tags=["연준·금리"],kind="해외 뉴스")=>({ts,text,tags,kind});
const rows = [
  n(112,"Gold rises as dollar pauses ahead of Fed rate decision"),
  n(111,"Stock Futures Slide With Nvidia Filing, Fed in Focus"),
  n(110,"Fed issues FOMC statement"),
  n(109,"Bank of Japan stays hawkish as 10-year JGB yields surge"),
  n(108,"Fed gets closer to debate over future of balance sheet"),
  n(107,"미 국채 2년물 금리 하락"),
  n(106,"Treasury 30-year bond auction draws strong demand",[]),
  n(105,"Yield on the U.S. 10-year Treasury falls",[]),
  n(104,"US Treasury sanctions business",[]),
  n(103,"일본 30년물 수익률 급등",["연준·금리"],"섹터 시세"),
  n(102,"Treasury auction for 20-year bond",[]),
  n(100,"미국채 30년물 금리 급등"),
  n(99,"미국채 30년물 금리 과거 기록"),
  n(113,"미국채 30년물 금리 미래 시각"),
];
const rate = (code) => Array.from(ctx.rate(code,rows,100,112),x=>x.ts);
assert.deepEqual(rate("US2Y"),[107,110,108]);
assert.deepEqual(rate("US10Y"),[105,108,110]);
assert.deepEqual(rate("US30Y"),[106,100,108,110]);
assert.deepEqual(rate("NQ"),[]);
assert.match(src,/US10Y.*rate: "10Y"/);
assert.match(src,/s\.rate \? treasuryNews\(s\.code/);
assert.match(chart,/window\.trlTreasuryNews\(st\.coin\.slice\(4\)/);
console.log("Treasury spot-news maturity filter passed");
