const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("news.js", "utf8");
const cut = (a,b) => source.slice(source.indexOf(a), source.indexOf(b, source.indexOf(a)));
const now = Date.parse("2026-12-08T13:45:00Z");
const ctx = vm.createContext({Date: class extends Date { static now() { return now; } }, chLive: (quote) => quote, chDisplay: (quote) => quote.display ?? quote});
vm.runInContext(cut("  const US_SESS", "  const ago = ") +
  cut("  function chMarketQuote(", "  function chMarketSession(") +
  "globalThis.select = (regular, board) => { usExtendedBoard = board; return chMarketQuote(regular, 'us'); };", ctx);
const market = {market_session:"PRE",trade_date:"2026-12-08"};
for (const [sym, px, chg] of [["COHR",103.25,3.25],["LITE",197.50,-1.25]]) {
  const base = px > 150 ? 200 : 100;
  const regular = {code:sym,day:"12/07",px:base,chg:0,rows:[["12/07",base,base,base,base]],display:{session:"프리마켓",day:"12/08",px:999,chg:999,live:true}};
  const row = {sym,sess:"pre",trade_date:"2026-12-08",at:now-60000,checked_at:now-1000,px,chg,base,live:true,stale:false};
  const visible = ctx.select(regular,{us:market,rows:[row]});
  assert.deepEqual([visible.px,visible.chg,visible.base,visible.source_at,visible.day],[px,chg,base,row.at,"12/08"]);
  assert.equal(visible.base_day,"12/07");
  for (const bad of [{trade_date:"2026-12-07"},{at:now-86400000},{checked_at:now-180000},{stale:true},{sess:"post"},{base:0}]) {
    const missing = ctx.select(regular,{us:market,rows:[{...row,...bad}]});
    assert.equal(missing.stale,true);
    assert.match(missing.awaiting,/12\/08/);
  }
  assert.equal(ctx.select(regular,{us:{...market,trade_date:"2026-12-07"},rows:[row]}).stale,true);
}
console.log("12/08 optical premarket regression OK");

