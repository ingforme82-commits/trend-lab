// 12/29 운영자 "난야·왈신 차트 안 보임": 거래소 시세에 trend 가 없어도 추세 피드 일봉으로 차트를 그린다.
const test = require("node:test"), assert = require("node:assert"), fs = require("fs"), path = require("path");
const src = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const cut = (a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a)));
const {chTwBars} = new Function(cut("function chCl(it)", "function chLive(it)") + cut("function chTwBars", "function chMarketQuote") + "return {chTwBars};")();
const rows = [["12/22", 1, 1, 1, 260], ["12/23", 1, 1, 1, 265], ["12/24", 1, 1, 1, 270], ["12/25", 1, 1, 1, 268], ["12/28", 266, 275, 259, 270]];
const it = {rows, su: -2, sl: -1, up_now: 300, lo_now: 200, up_next: 298, lo_next: 199, ma5: 266.6, state: "채널 안"};
test("오늘 봉이 있고 현재가가 같으면 그대로", () => assert.equal(chTwBars(it, {px: 270, prev: 268}, "12/28"), it));
test("오늘 봉이 있으면 현재가로 맞춤", () => {
  const o = chTwBars(it, {px: 280, prev: 268}, "12/28");
  assert.deepEqual(o.rows.at(-1), ["12/28", 266, 280, 259, 280]); assert.equal(o.rows.length, 5); assert.equal(o.up_now, 300);
});
test("오늘 봉이 없으면 전일 종가가 이어질 때 붙이고 선을 한 칸 옮김", () => {
  const o = chTwBars(it, {px: 287.5, prev: 270, ohlc: [275, 290.5, 271.5, 287.5]}, "12/29");
  assert.equal(o.rows.length, 6); assert.equal(o.up_now, 298); assert.equal(o.lo_now, 199); assert.equal(o.ma5, (265 + 270 + 268 + 270 + 287.5) / 5);
});
test("봉이 빠졌거나 시·고·저가 없으면 붙이지 않음", () => {
  assert.equal(chTwBars(it, {px: 287.5, prev: 281, ohlc: [275, 290.5, 271.5, 287.5]}, "12/29"), null);
  assert.equal(chTwBars(it, {px: 287.5, prev: 270}, "12/29"), null);
});
