/* Visible-page presence only. Random browser id; no names/IP/accounts/addresses. */
"use strict";
(() => {
  const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* session fallback */ } };
  const sread = key => { try { return sessionStorage.getItem(key); } catch { return null; } };
  const swrite = (key, value) => { try { sessionStorage.setItem(key, value); } catch { /* ignore */ } };
  const random = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, "0")).join("");
  const hex = v => /^[a-f0-9]{32}$/.test(v || "");
  const page = random();
  let busy = false, human = 0;
  // 11/30 운영자: 11/19 trlab.net 이전 뒤 집계가 꺼져 있었음 — 공개 주소(trlab.net·www)와 예전 github.io 모두 집계
  const SITES = new Set(["trlab.net", "www.trlab.net", "ingforme82-commits.github.io"]);
  // 12/5 운영자: 유입 채널·새 창·사람만·재방문. 브라우저 번호는 이 브라우저에 남는 임의 번호(재방문 확인용), 주소·검색어 원문은 보내지 않는다.
  const FROM = new Set(["blog", "kakao", "qr", "yt", "clip", "threads", "meetup", "en"]);
  const IDLE = 30 * 60000;                 // 30분 넘게 쉬었다 오면 새 방문(창)으로 센다
  function excluded() {
    return read("trl-me") === "1" || read("trl-analytics-off") === "1" || navigator.globalPrivacyControl === true || navigator.doNotTrack === "1"
      || navigator.webdriver === true || /HeadlessChrome|bot|crawl|spider|Lighthouse/i.test(navigator.userAgent) || !SITES.has(location.hostname);
  }
  function source() {
    const from = new URLSearchParams(location.search).get("from");
    if (FROM.has(from)) return from;
    const ua = navigator.userAgent;
    let host = "";
    try { host = new URL(document.referrer).hostname.toLowerCase(); } catch { /* no referrer */ }
    if (!host) return /KAKAOTALK/i.test(ua) ? "kakao" : /Telegram/i.test(ua) ? "telegram" : "direct";
    if (SITES.has(host)) return "internal";
    if (/(^|\.)blog\.naver\.com$/.test(host)) return "blog";
    if (/(^|\.)naver\.com$/.test(host)) return "naver";
    if (/(^|\.)google\.[a-z.]+$/.test(host)) return "google";
    if (/(^|\.)(daum\.net|bing\.com|duckduckgo\.com|yahoo\.com|zum\.com)$/.test(host)) return "search";
    if (/(^|\.)(kakao\.com|kakaocdn\.net)$/.test(host)) return "kakao";
    if (/(^|\.)(t\.me|telegram\.org)$/.test(host)) return "telegram";
    if (/(^|\.)(youtube\.com|youtu\.be)$/.test(host)) return "yt";
    if (/(^|\.)threads\.net$/.test(host)) return "threads";
    if (/(^|\.)(instagram\.com|facebook\.com|x\.com|twitter\.com|t\.co)$/.test(host)) return "sns";
    return "other";
  }
  function ids() {
    let browser = read("trl-visitor");
    if (!hex(browser)) { browser = random(); write("trl-visitor", browser); }
    let session = sread("trl-session");
    const last = Number(sread("trl-session-at") || 0);
    if (!hex(session) || Date.now() - last > IDLE) {
      session = random(); swrite("trl-session", session); swrite("trl-session-src", source());
    }
    swrite("trl-session-at", String(Date.now()));
    return {browser, session, src: sread("trl-session-src") || "direct"};
  }
  async function beat() {
    if (busy || document.hidden || excluded()) return;
    const url = window.trlRtUrl;
    if (!/^https:\/\/[a-z0-9-]+\.trycloudflare\.com$/.test(url || "")) return;
    const {browser, session, src} = ids();
    busy = true;
    try {
      await fetch(url + "/presence", {method:"POST", mode:"cors", credentials:"omit", referrerPolicy:"no-referrer", headers:{"Content-Type":"text/plain"}, body:JSON.stringify({browser, page, session, src, human}), signal:AbortSignal.timeout(7000)});
    } catch { /* Failed collection must not interrupt market data. */ }
    finally { busy = false; }
  }
  const EVENTS = ["pointerdown", "keydown", "wheel", "touchstart", "scroll"];
  const markHuman = () => {               // 사람 표시: 클릭·키·스크롤이 한 번이라도 있던 창
    if (human) return;
    human = 1;
    EVENTS.forEach(e => removeEventListener(e, markHuman, true));
    beat();
  };
  EVENTS.forEach(e => addEventListener(e, markHuman, {capture: true, passive: true}));
  const note = document.createElement("div");
  note.style.cssText = "font-size:11px;margin:10px auto;text-align:center;color:inherit";
  const label = document.createElement("span");
  label.textContent = "익명 방문 집계 · 이 브라우저의 임의 번호와 유입 경로 분류, ★ 담은 종목코드 횟수만(이름·계좌·주소 수집 없음) ";
  const toggle = document.createElement("button");
  toggle.type = "button";
  const updateLabel = () => { toggle.textContent = read("trl-analytics-off") === "1" ? "이 브라우저 집계 켜기" : "이 브라우저 집계 끄기"; };
  toggle.addEventListener("click", () => { write("trl-analytics-off", read("trl-analytics-off") === "1" ? "0" : "1"); updateLabel(); beat(); });
  updateLabel(); note.append(label, toggle); (document.querySelector("footer") || document.body).append(note);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) beat(); });
  setInterval(beat, 30000);
  setTimeout(beat, 5000);
})();
