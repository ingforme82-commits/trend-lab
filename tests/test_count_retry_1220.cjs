// 12/20: 전송 실패 시 오늘 방문 표시를 저장하지 않아 다음 방문에 다시 센다
const fs = require("fs"), vm = require("vm"), assert = require("assert");
const src = fs.readFileSync(__dirname + "/../count.js", "utf8");
async function run(ok, store) {
  const calls = [];
  const ctx = { Date, URLSearchParams, Promise, location: { search: "", hostname: "trlab.net", protocol: "https:" }, navigator: {},
    localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } }, window: {},
    document: { addEventListener() {} }, fetch: async (u) => { calls.push(u.split("/").pop()); if (!ok) throw new Error("x"); return { ok: true }; } };
  vm.createContext(ctx); vm.runInContext(src, ctx); await new Promise((r) => setTimeout(r, 10)); return calls;
}
(async () => {
  const st = {};
  let c = await run(false, st);
  assert.ok(c.some((k) => k.startsWith("v-2")) && !st["trl-day"] && !st["trl-first"]);   // 실패 → 표시 안 함
  c = await run(true, st);
  assert.ok(c.some((k) => k.startsWith("v-2")) && c.includes("v-total") && st["trl-day"] && st["trl-first"]);
  c = await run(true, st);
  assert.ok(!c.some((k) => k.startsWith("v-")));                                          // 같은 날 다시 세지 않음
  console.log("test_count_retry ok");
})().catch((e) => { console.error(e); process.exit(1); });
