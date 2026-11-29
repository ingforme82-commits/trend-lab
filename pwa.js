/* TRL 앱 설치(PWA) — 서비스 워커 등록 + '📲 앱 설치' 버튼 + '🔔 알림 받기'(웹 푸시). 2026-11-12 */
const VAPID_PUBLIC = "BKwWSi_sQqLn6ROiJ8CR0AecFzcWyuYUvjQ_cps6NNVinyzus6NKCbP2DNWXT4lpOu9SYZ8nUh4LeIow3QIAxUA";   // tools/push_notify.py 개인 키와 짝
(function () {
  if ("serviceWorker" in navigator) {
    let reloading = false;
    const hadController = !!navigator.serviceWorker.controller;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (hadController && !reloading) { reloading = true; window.trlViewport?.offerUpdate(); }
    });
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("sw.js", { updateViaCache: "none" }).then((reg) => {
        document.addEventListener("visibilitychange", () => {
          if (!document.hidden) reg.update().catch(() => {});
        });
      }).catch(() => {});
    });
  }
  const standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  const btn = document.getElementById("installBtn");
  if (!btn || standalone) return;                       // 이미 앱으로 열었으면 버튼 숨김
  // 11/29 운영자 "앱 다운로드 기능 살려줘": 설치 창이 안 뜨는 브라우저(카톡·네이버 앱 안, 삼성 인터넷, 아이폰)에서도
  // 버튼은 항상 보이고, 누르면 그 브라우저에 맞는 설치 방법을 화면 안내로 보여 준다(alert는 번역·인앱에서 막혀 쓰지 않음).
  let deferred = null;
  btn.hidden = false;
  window.addEventListener("beforeinstallprompt", (e) => {   // 안드로이드·PC 크롬·엣지
    e.preventDefault(); deferred = e;
  });
  const ua = navigator.userAgent || "";
  const ios = /iphone|ipad|ipod/i.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const android = /android/i.test(ua);
  const kakao = /KAKAOTALK/i.test(ua);
  const inapp = kakao || /NAVER\(inapp|Instagram|FBAN|FBAV|Line\/|DaumApps|everytimeApp|; wv\)/i.test(ua);
  const samsung = /SamsungBrowser/i.test(ua);
  const here = location.href.split("#")[0];
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  function guide() {
    let title = "TRL 앱 설치", steps = [], open = "";
    if (inapp) {
      title = "외부 브라우저에서 설치할 수 있습니다";
      steps = ["지금 화면은 앱 안의 브라우저라 바로 설치되지 않습니다.",
        ios ? "오른쪽 아래(또는 위) ⋯ 메뉴 → 'Safari로 열기'(다른 브라우저로 열기)를 누르세요." : "아래 버튼으로 크롬에서 연 뒤 다시 '📲 앱 설치'를 누르세요.",
        ios ? "Safari에서 공유 버튼(□↑) → '홈 화면에 추가'를 누르면 설치됩니다." : "크롬 메뉴(⋮) → '앱 설치' 또는 '홈 화면에 추가'로도 설치됩니다."];
      if (kakao) open = "kakaotalk://web/openExternal?url=" + encodeURIComponent(here);
      else if (android) open = "intent://" + here.replace(/^https?:\/\//, "") + "#Intent;scheme=https;package=com.android.chrome;end";
    } else if (ios) {
      steps = /CriOS|FxiOS|EdgiOS/i.test(ua)
        ? ["주소창 옆 공유 버튼(□↑)을 누르세요.", "'홈 화면에 추가'를 누르면 TRL 앱이 설치됩니다.", "메뉴에 없으면 Safari로 열어서 같은 방법으로 설치하세요."]
        : ["아래쪽(또는 위쪽) 공유 버튼(□↑)을 누르세요.", "목록을 올려 '홈 화면에 추가'를 누르세요.", "'추가'를 누르면 홈 화면에 TRL 아이콘이 생깁니다."];
    } else if (samsung) {
      steps = ["아래쪽 메뉴(≡)를 누르세요.", "'현재 페이지 추가' → '홈 화면'을 누르면 TRL 앱이 설치됩니다.", "주소창에 설치 아이콘(⤓)이 보이면 그것을 눌러도 됩니다."];
    } else if (android) {
      steps = ["오른쪽 위 메뉴(⋮)를 누르세요.", "'앱 설치' 또는 '홈 화면에 추가'를 누르세요.", "설치하면 홈 화면에 TRL 아이콘이 생깁니다."];
    } else {
      steps = ["주소창 오른쪽의 설치 아이콘(⊕ 또는 ⤓)을 누르세요.", "아이콘이 없으면 브라우저 메뉴(⋮ 또는 …) → '앱' → 'TRL 설치'를 누르세요.", "휴대폰에서는 trlab.net 에 들어가 같은 버튼을 누르면 됩니다."];
    }
    let box = document.getElementById("pwaGuide");
    if (!box) {
      box = document.createElement("div"); box.id = "pwaGuide"; box.className = "pwa-guide";
      box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-labelledby", "pwaGuideT");
      document.body.appendChild(box);
      box.addEventListener("click", (e) => { if (e.target === box || e.target.closest("[data-close]")) box.hidden = true; });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape") box.hidden = true; });
    }
    box.innerHTML = `<div class="pwa-panel"><button class="pwa-x" type="button" data-close aria-label="닫기">×</button>
      <p class="pwa-t" id="pwaGuideT">📲 ${esc(title)}</p>
      <ol class="pwa-s">${steps.map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
      ${open ? `<a class="btn btn-gold pwa-open" href="${esc(open)}">${kakao ? "외부 브라우저로 열기" : "크롬으로 열기"}</a>` : ""}
      <p class="pwa-f">앱 마켓 없이 홈 화면에 바로 설치되며, 설치 후에는 앱처럼 전체 화면으로 열립니다.</p></div>`;
    box.hidden = false;
    box.querySelector(".pwa-x").focus();
  }
  btn.addEventListener("click", async () => {
    if (deferred) {
      const d = deferred; deferred = null;
      d.prompt();
      const r = await d.userChoice.catch(() => null);
      if (r && r.outcome === "accepted") btn.hidden = true;
    } else guide();
  });
  window.addEventListener("appinstalled", () => { btn.hidden = true; });
})();

/* 🔔 알림 받기: 이 기기의 받는 주소를 만들어 '코드'로 보여 준다 → 노트북에서 push_notify.py add 로 한 번 등록 */
(function () {
  const btn = document.getElementById("pushBtn");
  if (!btn || !("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) return;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  // 11/27 운영자 결정: 웹 푸시 공개 등록 보류(개인정보처리방침 전까지) — 관리자 판별이 없어 모든 방문자에게 버튼을 숨긴다.
  const PUSH_PUBLIC = false;
  if (!PUSH_PUBLIC) { btn.hidden = true; return; }
  btn.hidden = false;
  const b64 = (s) => btoa(unescape(encodeURIComponent(s))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const key = (s) => { const p = "=".repeat((4 - s.length % 4) % 4), r = atob((s + p).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from(r, (c) => c.charCodeAt(0)); };
  btn.addEventListener("click", async () => {
    if (ios && !standalone) { alert("아이폰은 먼저 '홈 화면에 추가'로 TRL 앱을 설치한 뒤, 그 앱에서 '알림 받기'를 눌러 주세요."); return; }
    try {
      if ((await Notification.requestPermission()) !== "granted") { alert("알림이 꺼져 있습니다. 휴대폰 설정에서 TRL(또는 브라우저) 알림을 허용해 주세요."); return; }
      const reg = await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key(VAPID_PUBLIC) });
      const code = "TRLPUSH:" + b64(JSON.stringify(sub.toJSON()));
      try { await navigator.clipboard.writeText(code); alert("알림 코드를 복사했습니다.\n카톡 '나에게'나 Claude에게 붙여 넣어 보내 주시면 이 기기를 등록합니다(한 번만)."); }
      catch { prompt("아래 알림 코드를 길게 눌러 복사한 뒤 Claude에게 보내 주세요(한 번만).", code); }
    } catch (e) { alert("알림 등록 실패: " + (e && e.message ? e.message : e)); }
  });
})();
