// 12/20 운영자 승인: 📐 추세 상태 — 5일선 위·아래 숫자만, 권유 문구 없음
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const src = fs.readFileSync(__dirname + "/../news.js", "utf8");
const cut = (a, b) => { const i = src.indexOf(a); return src.slice(i, src.indexOf(b, i)); };
const box = { hidden: true, innerHTML: "" };
const ctx = { window: { trlChan: { groups: [
  { items: [{ code: "NQ=F", px: 28126, ma5: 26699.3, day: "12/18" }, { code: "^IXIC", px: 24888.18, ma5: 23834.41, day: "12/18" }, { code: "^GSPC", px: 7000, ma5: 7070, day: "12/18" }] },
  { items: [{ code: "KOSPI", px: 5150.48, ma5: 5097.02, day: "12/18", live: true }] }] } },
  q: () => box, esc: (s) => String(s) };
vm.createContext(ctx);
vm.runInContext(cut("const TS_ROWS =", "  function drawChan()") + "\nglobalThis.run = drawTrendState;", ctx);
ctx.run();
assert.equal(box.hidden, false);
assert.ok(box.innerHTML.includes("미국 3개 중 <b>2개</b> 5일선 위") && box.innerHTML.includes("국내 1개 중 <b>1개</b>"));
assert.ok(box.innerHTML.includes("26,699.3") && box.innerHTML.includes("아래 -0.99%"));
assert.ok(!/롱|숏|매수|매도/.test(box.innerHTML.replace("매매 권유가 아닙니다", "")));
console.log("test_trend_state ok");
