/* 12/11 CTO 인계 회귀 테스트.
   ① 상단 '장중' 칸과 중앙 현재가가 같은 시세를 쓰는지(12/10 코스피 5,361.69 / 5,364.04 불일치)
   ② 현재가 색 — 전일 대비가 기준이지만 시가 대비(=봉 모양)와 방향이 엇갈리면 중립색
   ③ 등락률 색 — 전일 종가 대비 그대로(11/19 운영자 결정 · 한국 증시 관행)
   ④ 봉 배지와 '시가 대비' 줄
   news.js 의 실제 코드 조각을 파일에서 꺼내 평가한다(테스트용으로 다시 구현하지 않는다). */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const src = fs.readFileSync(path.join(__dirname, "..", "news.js"), "utf8");
const chFmt = (u, v) => Number(v).toLocaleString("ko-KR", { maximumFractionDigits: 2 });

function slice(from, to, label) {
  const a = src.indexOf(from), b = src.indexOf(to, a);
  assert.ok(a > -1 && b > a, `news.js 에서 ${label} 를 못 찾음 — 코드가 바뀌었으면 이 테스트도 함께 고칠 것`);
  return src.slice(a, b);
}

const nowPxSrc = slice("const nowPx = regular.live", "\n", "nowPx");
const nowPx = (regular, it) => new Function("regular", "it", nowPxSrc + " return nowPx;")(regular, it);

const colorSrc = slice("const vso = (() => {", "const cmeLabel", "색 판정 블록");
const paint = (it, units = "kr_index", regular = it) =>
  new Function("it", "units", "chFmt", "regular",
    colorSrc + " return {vso, vsoDir, chgDir, k, kPct, candleTag};")(it, units, chFmt, regular);

/* 12/10 실제 값: 코스피 전일 5,260.88 · 시가 5,424.23 · 14:21 5,364.04 → 전일 +1.96% · 시가 −1.11% */
const kospi = (px, open, chg) => ({
  live: true, stale: false, px, chg,
  rows: [["12/09", 5200, 5270, 5190, 5260.88], ["12/10", open, 5440, 5350, px]],
});

/* ── ① 가격 일원화 ── */
test("장중 칸은 중앙 현재가와 같은 실시간 체결을 쓴다", () => {
  assert.equal(nowPx({ live: true, px: 5361.69 }, { live: true, px: 5364.04 }), 5364.04);
  assert.equal(nowPx({ live: true, px: 732.68 }, { live: true, px: 733.17 }), 733.17);
});
test("실시간이 없으면 payload 값으로 떨어진다", () => {
  assert.equal(nowPx({ live: true, px: 5361.69 }, { live: true, px: null }), 5361.69);
  assert.equal(nowPx({ live: true, px: 5361.69 }, { live: true, px: 0 }), 5361.69);
});
test("장 마감이면 payload 값(= 정규장 종가)", () => {
  assert.equal(nowPx({ live: false, px: 5260.88 }, { live: false, px: 9999 }), 5260.88);
});

/* ── ②③ 색 기준: 인계서 4번 필수 회귀표 ── */
test("갭상승 후 양봉 — 현재가 빨강 · 등락률 빨강", () => {
  const r = paint(kospi(5450, 5424.23, 3.59));
  assert.equal(r.k, "up");
  assert.equal(r.kPct, "up");
  assert.match(r.candleTag, /양봉/);
});
test("갭상승 후 음봉·전일 대비 상승 — 현재가 중립 · 등락률 빨강 (12/10 코스피)", () => {
  const r = paint(kospi(5364.04, 5424.23, 1.96));
  assert.equal(r.k, "dim", "갭상승 뒤 음봉에 빨강을 쓰면 상승 지속으로 읽힌다");
  assert.equal(r.kPct, "up");
  assert.match(r.candleTag, /음봉/);
  assert.equal(r.vso.open, 5424.23);                // 12/12: 「시가 대비」 줄은 화면에서 뺐고 배지 판정에만 쓴다
  assert.equal(r.vso.pct.toFixed(2), "-1.11");
  assert.equal(r.vsoDir, -1);
});
test("갭하락 후 양봉·전일 대비 하락 — 현재가 중립 · 등락률 파랑", () => {
  const r = paint(kospi(5200, 5100, -1.16));
  assert.equal(r.k, "dim", "갭하락 뒤 양봉에 파랑을 쓰면 반등을 놓친다");
  assert.equal(r.kPct, "down");
  assert.match(r.candleTag, /양봉/);
});
test("갭하락 후 음봉 — 현재가 파랑 · 등락률 파랑", () => {
  const r = paint(kospi(5100, 5200, -3.06));
  assert.equal(r.k, "down");
  assert.equal(r.kPct, "down");
  assert.match(r.candleTag, /음봉/);
});
test("시가와 현재가가 같으면 — 현재가는 전일 대비 색 · 배지 없음 · '시가 부근'", () => {
  const r = paint(kospi(5424.23, 5424.23, 3.1));
  assert.equal(r.k, "up");
  assert.equal(r.candleTag, "");
  assert.equal(r.vsoDir, 0);
});
test("시가 데이터가 없으면 — 전일 대비 색 유지 · 배지·줄 없음(추정하지 않는다)", () => {
  const r = paint(kospi(5364.04, 0, 1.96));
  assert.equal(r.vso, null);
  assert.equal(r.k, "up");
  assert.equal(r.candleTag, "");
  assert.equal(r.vsoDir, 0);
});
test("코스닥 갭상승 후 음봉 — 같은 판정", () => {
  const r = paint({ live: true, stale: false, px: 733.17, chg: 1.18,
    rows: [["12/09", 0, 0, 0, 724.63], ["12/10", 740.90, 744, 731, 733.17]] });
  assert.equal(r.k, "dim");
  assert.equal(r.kPct, "up");
  assert.equal(r.vso.pct.toFixed(2), "-1.04");
});

/* ── 세션 구분: 시간외·선물은 그 세션 기준가가 달라 손대지 않는다 ── */
test("시간외·선물·프리마켓은 색·배지·줄을 손대지 않는다", () => {
  for (const session of ["NXT 애프터", "프리마켓", "애프터마켓", "오버나이트", "선물"]) {
    const r = paint({ ...kospi(5364.04, 5424.23, 1.96), session });
    assert.equal(r.vso, null, session);
    assert.equal(r.k, "up", session + " — 전일 대비 색 그대로여야 한다");
    assert.equal(r.candleTag, "", session);
  }
});
test("정규장이면 적용된다", () => {
  const r = paint({ ...kospi(5364.04, 5424.23, 1.96), session: "정규장" });
  assert.equal(r.k, "dim");
});
test("장중이 아니거나 지연값이면 끝난 봉에 '진행 중'을 쓰지 않는다", () => {
  assert.equal(paint({ ...kospi(5364.04, 5424.23, 1.96), live: false }).candleTag, "");
  assert.equal(paint({ ...kospi(5364.04, 5424.23, 1.96), stale: true }).candleTag, "");
});
/* 12/12 운영자 "모바일 양봉 음봉 표시 다시": 마감 뒤에도 그날 정규장 봉 모양 표시 */
test("마감 뒤에는 정규장 일봉 시가→종가로 양봉·음봉 배지", () => {
  const closed = { ...kospi(5364.04, 5424.23, 1.96), live: false, day: "12/10" };
  assert.match(paint(closed).candleTag, /음봉/);
  const upDay = { ...kospi(5450, 5424.23, 3.59), live: false, day: "12/10" };
  assert.match(paint(upDay).candleTag, /양봉/);
  assert.equal(paint(closed).k, "up", "마감 배지는 현재가 색(엇갈림 중립화)을 바꾸지 않는다");
});
test("마감 배지는 날짜가 다르거나 지연·프리 공유값이면 쓰지 않는다", () => {
  const closed = { ...kospi(5364.04, 5424.23, 1.96), live: false, day: "12/11" };
  assert.equal(paint(closed).candleTag, "");
  assert.equal(paint({ ...closed, day: "12/10", stale: true }).candleTag, "");
  assert.equal(paint({ ...closed, day: "12/10", sharedPremarket: true }).candleTag, "");
});
test("마감 배지는 확장세션 봉이 아니라 정규장 봉(regular.rows)으로 판정", () => {
  const regular = { rows: [["12/09", 30, 31, 29, 30.5], ["12/11", 31.5, 34, 31, 33.73]] };
  const it = { live: false, stale: false, px: 33.73, chg: 10.37, day: "12/11",
    rows: [["12/09", 30, 31, 29, 30.5], ["12/11", 34.5, 34.6, 31, 33.9]] };   // 확장 봉이면 음봉
  assert.match(paint(it, "us", regular).candleTag, /양봉/);
});
test("등락률을 못 받으면 둘 다 중립", () => {
  const r = paint(kospi(5364.04, 5424.23, null));
  assert.equal(r.kPct, "dim");
  assert.equal(r.k, "dim");
});

/* ── 머리 줄 마크업이 두 색을 따로 쓰는지 ── */
test("현재가는 k, 등락률은 kPct — 같은 class 를 돌려쓰지 않는다", () => {
  assert.ok(src.includes('<b class="mn ${k}">${chFmt(units, it.px)}</b><b class="${kPct}"'),
    "현재가(k)와 등락률(kPct)이 각자 색을 쓰지 않는다");
  assert.ok(src.includes('</b></span>${candleTag}<small class="ch-session">'),
    "봉 배지가 .ch-quote(nowrap) 바깥 · .ch-now 의 형제로 놓이지 않았다 — 390px 에서 가격 줄이 넘칠 수 있다");
});
