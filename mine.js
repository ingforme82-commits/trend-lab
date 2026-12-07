/* mine.js — ⭐ 내 종목(12/5 운영자 "각자 자기 종목이 어딨냐고 물어봄 · 내용이 어렵다")
 * 1) 검색(이름·줄임말·초성·코드) → ★로 담기 → 이 브라우저에만 저장(localStorage, 서버 전송 없음)
 * 2) 종목마다 신호등(추세 위·경계·추세 아래)과 사실 한 줄 — 5일선·20일선·외국인 수급·캔들. 매수·매도 표현은 쓰지 않는다.
 * 3) 📖 용어 사전 — 화면에 나오는 말을 한 줄로.
 * 자료: news.js 가 채우는 window.trlChan(일봉) · trlSectors(섹터 시세) · trlFlows(국내 수급) — 'trl:news' 때 다시 그린다.
 * 1단계 범위는 사이트가 이미 받는 종목(약 200개).
 * 2단계(12/5 "테슬라가 안 보임 · 일봉 없는 종목도"): 검색은 data/symbols.json(국내 전 종목·ETF + 미국 주요 종목, 검색창을 누를 때 한 번 받음),
 *   일봉이 없는 종목은 Oracle /q(daily_q.py)에서 최근 60일 종가를 받아 같은 방식으로 계산한다. 받은 값은 '○/○ 종가 기준'으로 표시. */
(() => {
  "use strict";
  const KEY = "trl.mine.v1";
  const box = document.getElementById("mine");
  if (!box) return;
  const $ = (s) => box.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  const load = () => { try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v.filter((x) => typeof x === "string").slice(0, 30) : []; } catch { return []; } };
  const save = (v) => { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch { /* 사생활 보호 모드 등 — 화면에서만 */ } };
  let mine = load();

  // ── 전 종목 검색표 · 일봉 조회(2단계) ─────────────
  let SYM = null, symLoading = null;
  const MKT = { ks: "코스피", kq: "코스닥", etf: "ETF", us: "미국" };
  function loadSym() {
    if (SYM || symLoading) return symLoading;
    // 12/7: force-cache 는 한 번 받은 사본을 계속 써서 새로 추가된 종목·한글 이름(스페이스X·모덱서스)이 안 보였다.
    // 검색표는 symbols-sync 가 매일 새벽 갱신하고 이 요청은 검색창을 누를 때 한 번뿐이라, 늘 ETag 로 확인한다(바뀐 게 없으면 304).
    symLoading = fetch("data/symbols.json", { cache: "no-cache" }).then((r) => r.ok ? r.json() : null).then((d) => {
      SYM = new Map();
      for (const [code, name, mkt, alt] of (d && d.s) || []) SYM.set(code, { code, name, mkt, alt, cc: mkt === "us" ? "us" : "kr", key: norm(name) + " " + norm(code) + " " + norm(alt) + " " + cho(norm(name)) });
      render(); if ($("#mineQ").value.trim()) showHits();
    }).catch(() => { SYM = new Map(); });
    return symLoading;
  }
  const USQ = new Map();                                // 미국 종목 → 현재 세션 시세(/usq)
  let usqSeq = 0;
  const US_SESS = { overnight: "오버나이트", pre: "프리마켓", reg: "정규장", post: "애프터마켓" };
  const usSessionLabel = (v) => v && (v.session_label || US_SESS[v.sess] || v.market_session || "미국 시세");
  const usPrice = (v) => v && +v.px > 0 ? "$" + (+v.px).toLocaleString("en-US", { maximumFractionDigits: 2 }) : "";
  const usChange = (v) => v && Number.isFinite(+v.chg) ? `${+v.chg > 0 ? "+" : ""}${(+v.chg).toFixed(2)}%` : "";
  const usFresh = (v) => v && +v.px > 0 && Number.isFinite(+v.at) && Date.now() - (+v.at) < 20 * 60_000;
  function usQuoteLine(code) {
    const v = USQ.get(code); if (!v || !(+v.px > 0)) return "";
    const c = +v.chg, k = c > 0 ? "up" : c < 0 ? "down" : "flat";
    const at = +v.at ? new Date(+v.at).toLocaleTimeString("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hour12: false }) : "";
    const state = v.stale || !usFresh(v) ? "마지막 체결" : usSessionLabel(v);
    return `<p class="mine-nx"><span class="mn">${usPrice(v)}</span>${Number.isFinite(c) ? ` <span class="${k} mn">${c > 0 ? "▲" : c < 0 ? "▼" : ""}${Math.abs(c).toFixed(2)}%</span>` : ""} <small class="fine">${esc(state)}${at ? " " + esc(at) : ""} · 정규장 종가 대비</small></p>`;
  }
  async function loadUSQuotes(codes, redrawHits = false) {
    const base = window.trlRtUrl;
    const need = [...new Set((codes || []).filter((c) => /^[A-Z][A-Z0-9]{0,5}(?:[.-][A-Z]{1,2})?$/.test(c)))].filter((c) => {
      const v = USQ.get(c);
      return !v || !Number.isFinite(+v.checked_at) || Date.now() - (+v.checked_at) > 20_000;
    });
    if (!base || !need.length) return;
    const seq = ++usqSeq;
    for (let i = 0; i < need.length; i += 4) {
      const batch = need.slice(i, i + 4);
      try {
        const r = await fetch(`${base}/usq?codes=${encodeURIComponent(batch.join(","))}`, { mode: "cors", cache: "no-store" });
        const j = r.ok ? await r.json() : null;
        if (j && j.us) window.trlUsState = j.us;
        for (const [code, v] of Object.entries((j && j.q) || {})) USQ.set(code, v);
      } catch { /* 기존 종가 표시 유지 */ }
    }
    if (seq !== usqSeq && redrawHits) return;
    render();
    if (redrawHits && $("#mineQ").value.trim()) showHits(false);
  }
  const Q = new Map();                                   // code → {rows, d, src} | "wait" | {fail: 시각}
  function needQ(code) {
    const o = U.get(code), q = Q.get(code);
    if (o && (o.rows || []).length >= 21) return false;
    if (q === "wait" || (q && q.rows && q.rows.length)) return false;
    return !(q && q.fail && Date.now() - q.fail < 60000);
  }
  function loadQ() {
    const base = window.trlRtUrl; if (!base) return;
    for (const code of mine.filter(needQ).slice(0, 8)) {
      Q.set(code, "wait");
      fetch(`${base}/q?code=${encodeURIComponent(code)}`, { mode: "cors" }).then((r) => r.ok ? r.json() : null)
        .then((j) => { Q.set(code, j && (j.rows || []).length >= 2 ? j : { fail: Date.now() }); render(); })
        .catch(() => { Q.set(code, { fail: Date.now() }); render(); });
    }
  }
  function withQ(code, o) {                              // 사이트 자료에 일봉이 없으면 조회한 일봉을 붙인다
    const q = Q.get(code);
    if (!q || !q.rows || !q.rows.length) return o;
    const s = SYM && SYM.get(code), rows = q.rows, L = rows.length;
    if (o && (o.rows || []).length >= 21) return o;
    if (o) return { ...o, rows, qd: q.d };
    const c = +rows[L - 1][4], p = L > 1 ? +rows[L - 2][4] : null;
    return { code, name: s ? s.name : code, px: c, chg: p ? (c / p - 1) * 100 : null, cc: q.cc || (s && s.cc), cur: (q.cc || (s && s.cc)) === "us" ? "USD" : null, rows, qd: q.d, closeOnly: true };
  }

  // ── 줄임말 · 초성 ─────────────────────────────
  const ALIAS = {
    "삼전": "005930", "삼성": "005930", "삼성전자": "005930", "삼전우": "005935", "하닉": "000660", "닉스": "000660", "하이닉스": "000660", "sk하닉": "000660",
    "스퀘어": "402340", "엔비": "NVDA", "엔비댜": "NVDA", "엔디비아": "NVDA", "마이크론": "MU", "티에스엠씨": "TSM", "대만반도체": "TSM", "앤트": "ANT", "클로드": "ANT",
    "코스피": "KOSPI", "코스닥": "KOSDAQ", "레버리지": "122630", "인버스": "252670", "곱버스": "252670", "속슬": "SOXL", "삭슬": "SOXL", "솩스": "SOXS", "코루": "KORU",
  };
  const CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
  const cho = (s) => [...s].map((c) => { const n = c.charCodeAt(0) - 0xac00; return n >= 0 && n < 11172 ? CHO[Math.floor(n / 588)] : c; }).join("");
  const norm = (s) => String(s || "").toLowerCase().replace(/[\s·()\-_.]/g, "");

  // ── 자료 합치기 ──────────────────────────────
  function universe() {
    const map = new Map();
    const put = (code, v) => { if (!code) return; code = String(code).replace(/\.K[SQ]$/, ""); const o = map.get(code) || { code }; for (const [k, x] of Object.entries(v)) if (x != null && o[k] == null) o[k] = x; map.set(code, o); };
    for (const g of (window.trlChan && window.trlChan.groups) || []) {
      for (const it of g.items || []) put(it.code, { name: it.name, px: it.px, chg: it.chg, rows: it.rows, candle: it.candle && it.candle.name, cc: g.cc, day: it.day, chan: true });
    }
    for (const g of (window.trlFlows && window.trlFlows.groups) || []) {
      for (const r of g.rows || []) put(r.code, { name: r.name, px: r.px, chg: r.chg, inv: r.inv, val: r.val, cc: "kr", sector: g.name });
    }
    for (const s of window.trlSectors || []) {
      for (const r of s.rows || []) put(r.sym, { name: r.name, px: r.px, chg: r.chg, cur: r.cur, flags: r.flags, val: r.val, cc: r.cur === "USD" ? "us" : "kr", sector: s.name });
    }
    for (const o of map.values()) o.key = norm(o.name) + " " + norm(o.code) + " " + cho(norm(o.name));
    return map;
  }

  // 담기 익명 집계(운영자 전용, 12/5) — 종목코드 하나만. '이 브라우저 집계 끄기'를 누른 경우 보내지 않는다.
  function pick(code) {
    const base = window.trlRtUrl;
    let off = false; try { off = localStorage.getItem("trl-analytics-off") === "1" || localStorage.getItem("trl-me") === "1"; } catch { /* 저장 불가 */ }   // ?me=1 운영자 기기도 빼고 센다
    if (!base || off) return;
    try { fetch(`${base}/pick`, { method: "POST", mode: "no-cors", keepalive: true, headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ code }) }).catch(() => {}); } catch { /* 무시 */ }
  }
  function toast(msg) {
    let t = document.getElementById("mineToast");
    if (!t) { t = document.createElement("div"); t.id = "mineToast"; t.className = "mine-toast"; t.setAttribute("role", "status"); document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("on"); clearTimeout(toast.h); toast.h = setTimeout(() => t.classList.remove("on"), 1800);
  }

  // ── 사실 계산 ───────────────────────────────
  function trend(o) {
    const c = (o.rows || []).map((r) => +r[4]).filter((x) => x > 0);
    if (c.length < 21) return null;
    const ma = (n, end) => { const s = c.slice(end - n, end); return s.reduce((a, b) => a + b, 0) / n; };
    const L = c.length, ma5 = ma(5, L), ma5p = ma(5, L - 1), ma20 = ma(20, L);
    const above = c[L - 1] >= ma5;
    let days = 0;
    for (let i = L; i >= 6; i--) { if ((c[i - 1] >= ma(5, i)) === above) days++; else break; }
    const state = above && ma5 >= ma5p ? "up" : !above && ma5 < ma5p ? "down" : "mid";
    return { above, days, state, over20: c[L - 1] >= ma20, ma5, ma20 };
  }
    const price = (o) => o.px == null ? "—" : (o.cur === "USD" || o.cc === "us" ? "$" + (+o.px).toLocaleString("en-US", { maximumFractionDigits: 2 }) : (+o.px).toLocaleString("ko-KR", { maximumFractionDigits: 2 }));
  const LIGHT = { up: ["추세 위", "lt-up"], mid: ["경계", "lt-mid"], down: ["추세 아래", "lt-down"] };

  function facts(o, t) {
    const f = [], term = (k, txt) => `<span class="term" data-term="${esc(k)}">${esc(txt)}</span>`;
    if (t) {
      f.push(term("5일선", `5일선 ${t.above ? "위" : "아래"} ${t.days}일째`));
      f.push(term("20일선", `20일선 ${t.over20 ? "위" : "아래"}`));
    }
    const inv = o.inv, amt = (w) => Math.abs(Math.round(w / 1e8)).toLocaleString("ko-KR");
    if (inv && inv.frgn != null) {
      f.push(term("외국인 순매수", `외국인 오늘 ${amt(inv.frgn)}억 ${inv.frgn >= 0 ? "순매수" : "순매도"}`));
      if (inv.frgn3 != null && inv.n3 > 1) f.push(term("외국인 순매수", `외국인 ${inv.n3}일 합계 ${amt(inv.frgn3)}억 ${inv.frgn3 >= 0 ? "순매수" : "순매도"}`));
    }
    if (o.candle) f.push(term("캔들", o.candle));
    for (const x of o.flags || []) if (!/^[+-]\d/.test(x)) f.push(`<span>${esc(x)}</span>`);
    return f.slice(0, 4);
  }

  // ── 그리기 ─────────────────────────────────
  let U = new Map();
  function card(code) {
    const o = withQ(code, U.get(code)), s = SYM && SYM.get(code), q = Q.get(code);
    if (!o) return `<article class="mine-card mine-none"><div class="mine-top"><b class="mine-name">${esc(s ? s.name : code)}</b><span class="mine-code">${esc(code)}</span><button type="button" class="mine-x" data-del="${esc(code)}" aria-label="빼기">✕</button></div><p class="fine">${q === "wait" || (!q && window.trlRtUrl) ? "일봉을 불러오는 중입니다." : "지금은 이 종목 일봉을 받지 못했습니다. 잠시 뒤 다시 확인합니다."}</p></article>`;
    const t = trend(o), L = t ? LIGHT[t.state] : null;
    const uq = o.cc === "us" ? USQ.get(code) : null;
    const uqNow = uq && +uq.px > 0 && uq.live;
    const mainPx = uqNow ? usPrice(uq) : price(o);
    const mainChg = uqNow && Number.isFinite(+uq.chg) ? +uq.chg : o.chg;
    const cls = mainChg > 0 ? "up" : mainChg < 0 ? "down" : "flat";
    const chg = mainChg == null ? "" : `${mainChg > 0 ? "▲" : mainChg < 0 ? "▼" : ""}${Math.abs(mainChg).toFixed(2)}%`;
    const liveTag = uqNow ? `<small class="mine-live-tag">${esc(uq.stale ? "마지막 체결" : usSessionLabel(uq))}</small>` : "";
    const regularRef = uqNow && +uq.base > 0
      ? `<p class="mine-nx"><small class="fine">정규장 종가 ${usPrice({px: uq.base})} 대비 · ${esc(uq.kst || "")}${uq.venue_name ? " · " + esc(uq.venue_name) : ""}</small></p>`
      : "";
    const spark = t ? sparkline((o.rows || []).slice(-20).map((r) => +r[4])) : "";
    return `<article class="mine-card"><div class="mine-top"><b class="mine-name"><span class="mine-star" aria-hidden="true">★</span>${esc(o.name || code)}</b><span class="mine-code">${esc(code)}</span>
      <button type="button" class="mine-x" data-del="${esc(code)}" aria-label="빼기">✕</button></div>
      <div class="mine-px"><span class="mn">${mainPx}</span> <span class="${cls} mn">${chg}</span>${liveTag}
      ${L ? `<span class="mine-light term ${L[1]}" data-term="추세 위·경계·추세 아래"><i></i>${L[0]}</span>` : `<span class="mine-light lt-none"><i></i>${q === "wait" ? "일봉 불러오는 중" : "일봉 자료 없음"}</span>`}</div>
      ${o.cc === "us" ? regularRef : nxLine(code)}${o.qd ? `<p class="mine-asof fine">${esc(o.qd.slice(5).replace("-", "/"))} 종가 기준</p>` : ""}${spark}<p class="mine-facts">${facts(o, t).join("<span class=\"mine-dot\"> · </span>") || "<span>오늘 등락만 확인됩니다.</span>"}</p></article>`;
  }
  function nxLine(code) {                                // 12/7 넥장 프리·애프터 현재가(등락은 KRX 종가 대비)
    const n = window.trlNx, v = n && n.q && n.q[code];
    if (!v || !(+v.px > 0)) return "";
    const c = v.chg, k = c > 0 ? "up" : c < 0 ? "down" : "flat";
    const t = new Date(+v.at + 9 * 3600e3), hhmm = `${String(t.getUTCHours()).padStart(2, "0")}:${String(t.getUTCMinutes()).padStart(2, "0")}`;
    return `<p class="mine-nx"><span class="mn">${(+v.px).toLocaleString("ko-KR")}</span>${c != null ? ` <span class="${k} mn">${c > 0 ? "▲" : c < 0 ? "▼" : ""}${Math.abs(c).toFixed(2)}%</span>` : ""} <small class="fine">넥장 ${v.session === "애프터" ? "애프터" : "프리"} ${hhmm} · KRX 종가 대비</small></p>`;
  }
  function sparkline(c) {
    if (c.length < 2) return "";
    const lo = Math.min(...c), hi = Math.max(...c), w = 120, h = 28, k = hi > lo ? h / (hi - lo) : 0;
    const pts = c.map((v, i) => `${(i * w / (c.length - 1)).toFixed(1)},${(h - (v - lo) * k).toFixed(1)}`).join(" ");
    const col = "#5b6474";                                    // 20일 흐름 모양만 — 색은 오늘 등락(빨강·파랑)과 헷갈리지 않게 회색
    return `<svg class="mine-spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline fill="none" stroke="${col}" stroke-width="1.6" points="${pts}"/></svg>`;
  }
  const SUGGEST = ["005930", "000660", "NVDA", "KOSPI"];
  function render() {
    U = universe();
    window.trlMineCodes = mine.slice();
    const list = $("#mineList");
    if (!mine.length) {
      list.innerHTML = `<p class="mine-empty">관심 종목 3개를 골라 보세요. 다음에 들어오면 여기 먼저 보입니다.</p><div class="mine-chips">${SUGGEST.filter((c) => U.has(c)).map((c) => `<button type="button" class="chip" data-add="${c}">＋ ${esc(U.get(c).name)}</button>`).join("")}</div>`;
    } else list.innerHTML = `<div class="mine-grid">${mine.map(card).join("")}</div>`;
    if (mine.some((c) => !U.has(c)) && !SYM) loadSym();
    if (mine.some(needQ)) setTimeout(loadQ, 0);
    const usMine = mine.filter((c) => (U.get(c) || SYM?.get(c))?.cc === "us");
    if (usMine.some((c) => !USQ.has(c) || !Number.isFinite(+USQ.get(c).checked_at) || Date.now() - (+USQ.get(c).checked_at) > 20_000))
      setTimeout(() => loadUSQuotes(usMine), 0);
  }
  function hits(q) {
    const n = norm(q); if (!n) return [];
    const ali = ALIAS[n];
    const out = [];
    if (ali && U.has(ali)) out.push(U.get(ali));
    for (const o of U.values()) { if (o !== U.get(ali) && o.key.includes(n)) out.push(o); if (out.length >= 8) break; }
    if (SYM && out.length < 8) {                         // 전 종목 — 코드·이름 앞부분이 맞는 것 먼저
      const seen = new Set(out.map((o) => o.code)), more = [];
      for (const o of SYM.values()) if (!seen.has(o.code) && o.key.includes(n)) { more.push(o); if (more.length >= 200) break; }
      const rank = (o) => (norm(o.code) === n ? 0 : norm(o.name).startsWith(n) || norm(o.code).startsWith(n) ? 1 : 2);
      more.sort((a, b) => rank(a) - rank(b));
      out.push(...more.slice(0, 8 - out.length));
    }
    return out;
  }
  function showHits(fetchLive = true) {
    const ul = $("#mineHits"), q = $("#mineQ").value, h = hits(q);
    ul.hidden = !q.trim();
    const hitQuote = (o) => {
      if (o.cc !== "us") return o.mkt ? `<span class="mine-mkt">${esc(MKT[o.mkt] || "")}</span>` : `<span class="${o.chg > 0 ? "up" : o.chg < 0 ? "down" : "flat"} mn">${o.chg == null ? "" : (o.chg > 0 ? "+" : "") + (+o.chg).toFixed(2) + "%"}</span>`;
      const v = USQ.get(o.code);
      if (!v || !(+v.px > 0)) return `<span class="mine-mkt">미국 · 시세 확인 중</span>`;
      const c = +v.chg, k = c > 0 ? "up" : c < 0 ? "down" : "flat";
      return `<span class="mine-hit-quote"><b>${usPrice(v)}</b> <span class="${k} mn">${usChange(v)}</span> <small>${esc(v.stale || !usFresh(v) ? "마지막 체결" : usSessionLabel(v))}</small></span>`;
    };
    ul.innerHTML = h.length ? h.map((o) => `<li><button type="button" data-add="${esc(o.code)}"><b>${esc(o.name)}</b> <span class="mine-code">${esc(o.code)}</span> ${hitQuote(o)}<span class="mine-addtag${mine.includes(o.code) ? " on" : ""}">${mine.includes(o.code) ? "★ 담김" : "＋ 담기"}</span></button></li>`).join("")
      : `<li class="fine">${SYM ? "찾는 종목이 없습니다. 종목명이나 코드(예: 005930, TSLA)로 찾아 보세요." : "종목 목록을 불러오는 중입니다."}</li>`;
    if (fetchLive) {
      const us = h.filter((o) => o.cc === "us").map((o) => o.code);
      if (us.length) setTimeout(() => loadUSQuotes(us, true), 120);
    }
  }
  box.addEventListener("click", (e) => {
    const a = e.target.closest("[data-add]"), d = e.target.closest("[data-del]"), t = e.target.closest(".term");
    if (a) {
      const c = a.dataset.add, fresh = !mine.includes(c);
      if (fresh) { mine = [c, ...mine].slice(0, 30); save(mine); pick(c); window.trlMineCodes = mine.slice(); if (window.trlLoadNx) setTimeout(window.trlLoadNx, 300); }
      $("#mineQ").value = ""; $("#mineHits").hidden = true; render();
      toast(fresh ? "★ 내 종목에 담았습니다" : "이미 담은 종목입니다");
    }
    else if (d) { mine = mine.filter((x) => x !== d.dataset.del); save(mine); render(); }
    else if (t) openTerms(t.dataset.term);
  });
  $("#mineQ").addEventListener("input", () => { loadSym(); showHits(); });
  $("#mineQ").addEventListener("focus", loadSym, { once: true });
  $("#mineQ").addEventListener("keydown", (e) => { if (e.key === "Enter") { const b = $("#mineHits button"); if (b) b.click(); } if (e.key === "Escape") $("#mineHits").hidden = true; });
  document.addEventListener("click", (e) => { if (!e.target.closest(".mine-search")) $("#mineHits").hidden = true; });
  $("#mineTerms").addEventListener("click", () => openTerms());

  // ── 📖 용어 사전 ──────────────────────────────
  const TERMS = {
    "5일선": "최근 5거래일 종가의 평균. 종가가 이 선 위면 단기 흐름이 위쪽, 아래면 아래쪽이라는 뜻입니다.",
    "20일선": "최근 20거래일(약 한 달) 종가의 평균. 한 달 흐름의 기준선으로 봅니다.",
    "이동평균선": "일정 기간 종가의 평균을 이은 선. 5일선·20일선·60일선처럼 기간을 붙여 부릅니다.",
    "추세 위·경계·추세 아래": "추세 위 = 종가가 5일선 위이고 5일선이 오르는 중. 추세 아래 = 종가가 5일선 아래이고 5일선이 내리는 중. 그 사이는 경계. 사실 표시이며 매수·매도 신호가 아닙니다.",
    "외국인 순매수": "외국인이 산 금액에서 판 금액을 뺀 값. +면 더 많이 샀고 −면 더 많이 팔았다는 뜻입니다.",
    "캔들": "하루 가격을 시가·고가·저가·종가로 그린 막대. 장대양봉은 크게 오른 날, 장대음봉은 크게 내린 날입니다.",
    "채널": "최근 고점들을 이은 윗선과 저점들을 이은 아랫선 사이의 길. 가격이 어느 쪽 끝에 있는지 봅니다.",
    "거래대금": "그날 거래된 금액의 합. 평소보다 크면 관심과 돈이 몰렸다는 뜻입니다.",
    "프로그램 매매": "컴퓨터가 정해진 조건으로 여러 종목을 한꺼번에 사고파는 것. 차익(선물과 현물 가격 차이 이용)과 비차익으로 나눕니다.",
    "베이시스": "선물 가격 − 현물 가격. +(콘탱고)면 선물이 비싸고, −(백워데이션)면 선물이 쌉니다.",
    "NXT(넥장)": "넥스트레이드. 한국거래소 밖의 대체거래소로 아침 8시~저녁 8시에 거래됩니다.",
    "프리·애프터마켓": "정규장 전·후 시간외 거래. 거래가 적어 가격이 크게 움직일 수 있습니다.",
    "오버나이트": "미국 정규장이 끝난 뒤 한국 낮 시간에 이어지는 미국 주식 거래(주간거래).",
    "무기한 선물": "만기 없이 24시간 거래되는 선물(perp). 주말·밤에도 방향을 미리 볼 때 씁니다.",
    "변곡점": "짧은 시간에 평소보다 크게 움직인 순간. 같은 시각 뉴스를 붙이지만 원인이라고 단정하지 않습니다.",
  };
  function openTerms(focus) {
    let d = document.getElementById("termSheet");
    if (!d) {
      d = document.createElement("dialog"); d.id = "termSheet"; d.className = "term-sheet";
      d.innerHTML = `<div class="ts-head"><b>📖 용어 사전</b><button type="button" class="mine-x" aria-label="닫기">✕</button></div><dl>${Object.entries(TERMS).map(([k, v]) => `<div data-k="${esc(k)}"><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`;
      d.addEventListener("click", (e) => { if (e.target === d || e.target.closest(".mine-x")) d.close(); });
      document.body.appendChild(d);
    }
    d.querySelectorAll("[data-k]").forEach((x) => x.classList.toggle("on", x.dataset.k === focus));
    try { d.showModal(); } catch { d.setAttribute("open", ""); }
    const on = focus && d.querySelector(`[data-k="${CSS.escape(focus)}"]`); if (on) on.scrollIntoView({ block: "center" });
  }

  render();
  window.addEventListener("trl:news", () => { render(); if ($("#mineQ").value.trim()) showHits(); });
  document.addEventListener("trl-nx", render);           // 넥장 프리·애프터 현재가가 오면 카드 다시 그리기
})();
