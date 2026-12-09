const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const src = fs.readFileSync(require("node:path").join(__dirname, "../news.js"), "utf8");
const cut = (a, b) => src.slice(src.indexOf(a), src.indexOf(b));
const at = (s) => Date.parse("2026-12-09T" + s + "+09:00");
const close = at("15:30:00"), now = at("22:22:00");
const clock = new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Seoul", hour:"2-digit", minute:"2-digit"});
const day = new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Seoul", year:"numeric", month:"2-digit", day:"2-digit"});
const ctx = { hm: (v) => clock.format(v), md2: (v) => day.format(v).slice(5).replace("-", "/"), esc: String, pct: (v) => v.toFixed(2) + "%", kstDay: (v) => day.format(v), window: {trlSeries: {KOSPI: [[close, 5260.88]]}} };
vm.createContext(ctx);
vm.runInContext(cut("  const EXCHANGE_FUTURES", "  function drawCharts(") +
  cut("  function chQuoteClock(", "  function chMarketSession("), ctx);
const {quoteCardValue, futuresClock, chQuoteClock, exchangeFutureQuote, exchangeFutureLine} = ctx;
const snapshot = [
  { name:"나스닥100", px:26538, at:at("22:21:00"), contract:"NQZ26", ref:26577 },
  { name:"나스닥100 선물(CME)", px:26609.50, chg:-0.69, real:true, contract:"NQZ26", ref:26713, at:at("22:21:00") },
  { name:"S&P500 선물(CME)", px:7247, real:true, contract:"ESZ26", ref:7261.5, at:at("22:18:00") },
  { name:"코스피200 야간선물", px:815.30, real:true, contract:"KA016C000", ref:810.10, at:at("22:21:00") },
];
assert.equal(exchangeFutureQuote("NQ",snapshot,now).px,26609.5);
assert.match(exchangeFutureLine("NQ",snapshot,now),/CME 선물.*NQZ26.*26,609.50 -0.39%/);
assert.match(exchangeFutureLine("SP",snapshot,now),/전일 정산가 7,261.50 · 지난 조회 12\/09 22:18 KST/);
assert.match(exchangeFutureLine("K200",snapshot,now),/KRX 야간선물/);
assert.match(exchangeFutureLine("K200",snapshot,now),/주간 종가 810.10/);
assert.match(exchangeFutureLine("K200",[{...snapshot[3],name:"코스피200 주간선물"}],now),/KRX 주간선물/);
assert.match(exchangeFutureLine("NQ",[{...snapshot[1],ref:null}],now),/26,609.50<\/strong>/);
for (const invalid of [snapshot[0],{...snapshot[1],contract:"ESZ26"},{...snapshot[1],at:null},{...snapshot[1],at:at("22:25:00")}]) {
  assert.equal(exchangeFutureQuote("NQ",[invalid],now),null);
}
assert.equal(exchangeFutureLine("KOSPI",snapshot,now),"");
const kospi = {px:5260.88, chg:-1.27, open:false};
const trend = {day:"12/09",live:false};
assert.equal(quoteCardValue("KOSPI",5237.26,5260.88,close,kospi,trend,now).chg,-1.27);
assert.equal(quoteCardValue("KOSDAQ",719.67,724.64,close,{px:724.63,chg:-0.67,open:false},trend,now).px,724.63);
assert.ok(quoteCardValue("KOSPI",5237.26,5260.88,close,kospi,{...trend,day:"12/08"},now).chg > 0);
assert.ok(quoteCardValue("KOSPI",5237.26,5260.88,close,kospi,{...trend,stale:true},now).chg > 0);
assert.ok(quoteCardValue("KOSPI",5237.26,5260.88,close,{...kospi,px:5000},trend,now).chg > 0);
assert.equal(quoteCardValue("SP",7230,7250,at("22:20:00"),null,null,now).basis,"참고 시세");
assert.equal(quoteCardValue("NQ",26500,26580,at("22:06:00"),null,null,now).basis,"마지막 시세");
assert.equal(quoteCardValue("K200",800,811,at("22:27:00"),null,null,now).basis,"마지막 시세");
assert.equal(futuresClock({at:at("22:21:00"),live:true},now).at,null);
assert.equal(futuresClock({at:at("22:21:00"),live:true,time_kind:"증권사 조회 시각"},now).live,true);
assert.equal(futuresClock({at:at("22:18:00"),live:true,time_kind:"증권사 조회 시각"},now).live,false);
assert.equal(futuresClock({at:at("22:21:00"),live:false,time_kind:"1분봉 시작"},now).live,false);
assert.equal(futuresClock({at:at("22:28:00"),live:true,time_kind:"1분봉 시작"},now).at,null);
assert.equal(futuresClock({at:at("22:18:00"),live:true,src:"유렉스 · 한국투자증권"},now).live,true);
assert.equal(chQuoteClock({source_at:at("15:45:00"),live:false},"jp"),"15:30 KST · 제공 15:45 KST");
assert.equal(chQuoteClock({source_at:at("12:59:00"),live:true},"jp"),"12:59 KST");
assert.equal(chQuoteClock({source_at:at("14:30:00"),live:false},"tw"),"14:30 KST");
assert.equal(chQuoteClock({code:"KOSPI",source_at:at("20:15:00"),live:false},"kr_index"),"15:30 KST · 제공 20:15 KST");
ctx.window.trlSeries = undefined;
assert.equal(chQuoteClock({code:"KOSPI",source_at:at("20:15:00"),live:false},"kr_index"),"20:15 KST");
console.log("quote-clock tests passed");
