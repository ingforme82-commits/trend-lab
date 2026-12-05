const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const crypto = require('node:crypto').webcrypto;
const source = fs.readFileSync(require('node:path').join(__dirname, '../presence.js'), 'utf8');

async function browser(options = {}) {
  const calls = [], storage = new Map(options.storage || []), session = new Map(options.session || []), timers = [], listeners = {};
  const element = () => ({ style: {}, append() {}, addEventListener() {} });
  const context = {
    crypto, Date, Uint8Array, JSON, Array, AbortSignal, URL, URLSearchParams, Number, String,
    addEventListener: (e, fn) => { listeners[e] = fn; }, removeEventListener: e => { delete listeners[e]; },
    window: {trlRtUrl: options.url ?? 'https://example-test.trycloudflare.com'},
    location: {hostname: options.host ?? 'ingforme82-commits.github.io', search: options.search || ''},
    navigator: {userAgent: 'Mozilla/5.0', ...(options.navigator || {})},
    document: {hidden: options.hidden || false, referrer: options.referrer || '', createElement: element, querySelector: element, addEventListener() {}, body: element()},
    localStorage: {getItem: k => storage.get(k) ?? null, setItem: (k,v) => storage.set(k,v)},
    sessionStorage: {getItem: k => session.get(k) ?? null, setItem: (k,v) => session.set(k,v)},
    fetch: async (url, request) => { calls.push({url, ...request}); return {ok:true}; },
    setInterval: fn => timers.push(fn), setTimeout: fn => timers.push(fn)
  };
  vm.runInNewContext(source, context);
  await timers.at(-1)();
  return {calls, storage, session, context, timers, listeners};
}

test('anonymous payload contains only random identifiers', async () => {
  const {calls} = await browser();
  assert.equal(calls.length, 1);
  const payload = JSON.parse(calls[0].body);
  assert.deepEqual(Object.keys(payload).sort(), ['browser', 'human', 'page', 'session', 'src']);
  assert.match(payload.session, /^[a-f0-9]{32}$/);
  assert.equal(payload.src, 'direct');
  assert.equal(payload.human, 0);
  assert.match(payload.browser, /^[a-f0-9]{32}$/);
  assert.equal(calls[0].credentials, 'omit');
  assert.equal(calls[0].referrerPolicy, 'no-referrer');
});
test('owner, opt-out, privacy signals, hidden and local screens excluded', async () => {
  for (const options of [{storage:[['trl-me','1']]}, {storage:[['trl-analytics-off','1']]}, {navigator:{globalPrivacyControl:true}}, {navigator:{doNotTrack:'1'}}, {hidden:true}, {host:'localhost'}, {url:'https://malicious.example'}, {navigator:{webdriver:true}}, {navigator:{userAgent:'HeadlessChrome/120'}}, {navigator:{userAgent:'Googlebot/2.1'}}]) {
    assert.equal((await browser(options)).calls.length, 0);
  }
});
test('same-day browser survives reload while page id changes', async () => {
  const a = await browser();
  const b = await browser({storage:[...a.storage]});
  const first = JSON.parse(a.calls[0].body), second = JSON.parse(b.calls[0].body);
  assert.equal(first.browser, second.browser);
  assert.notEqual(first.page, second.page);
});
test('inflow channel: from= allowlist first, then referrer class, no raw address', async () => {
  const src = async o => JSON.parse((await browser(o)).calls[0].body).src;
  assert.equal(await src({search:'?from=blog'}), 'blog');
  assert.equal(await src({search:'?from=evil'}), 'direct');
  assert.equal(await src({referrer:'https://m.blog.naver.com/x'}), 'blog');
  assert.equal(await src({referrer:'https://search.naver.com/?q=secret'}), 'naver');
  assert.equal(await src({referrer:'https://www.google.co.kr/'}), 'google');
  assert.equal(await src({referrer:'https://trlab.net/study.html'}), 'internal');
  assert.equal(await src({referrer:'https://unknown.example/'}), 'other');
  const {calls} = await browser({referrer:'https://search.naver.com/?q=secret'});
  assert.ok(!calls[0].body.includes('secret') && !calls[0].body.includes('naver.com'));
});
test('same window keeps session within 30 min; new window gets new session', async () => {
  const a = await browser();
  const again = await browser({storage:[...a.storage], session:[...a.session]});
  const fresh = await browser({storage:[...a.storage]});
  const s = r => JSON.parse(r.calls[0].body).session;
  assert.equal(s(a), s(again));
  assert.notEqual(s(a), s(fresh));
  const old = await browser({storage:[...a.storage], session:[...a.session].map(([k,v]) => [k, k === 'trl-session-at' ? String(Date.now() - 31*60000) : v])});
  assert.notEqual(s(a), s(old));
});
test('human flag set after first interaction', async () => {
  const b = await browser();
  b.listeners.pointerdown();
  await new Promise(r => setImmediate(r));
  assert.equal(JSON.parse(b.calls.at(-1).body).human, 1);
});
