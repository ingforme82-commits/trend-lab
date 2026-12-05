const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const source=fs.readFileSync("app.js","utf8");
const start=source.indexOf("async function loadEarnings()");
const end=source.indexOf("/* ───────── 2-1.",start);
assert.ok(start>0&&end>start);
// 12/6: 실제 data/checkpoints.json·headline.json 은 날마다 바뀜(앤트로픽 IPO 항목은 지나서 빠짐) → 11/18 당시 항목을 고정 표본으로 써서 화면 코드만 검사
const cps=[{"date": "2026-11-18", "time": "", "kind": "ipo", "priority": 100, "sym": "ANT", "market_date": "2026-11-18", "timing": "공모가 결정일 예정 · 정확한 한국 시각 미정", "title": "앤트로픽(Claude 개발사) IPO 공모가 결정 예정", "note": "MSCI 공지상 미국 11/18 최종 가격 공개 예정. SEC 11/17 예비 투자설명서의 70~78달러는 확정 공모가가 아님. 가격 확정·변경 공지는 별도 확인.", "source": "MSCI 11/12 공지 · SEC S-1/A 11/17"}, {"date": "2026-11-19", "time": "", "kind": "ipo", "priority": 100, "sym": "ANT", "market_date": "2026-11-19", "timing": "나스닥 첫 거래 예정 · IPO 첫 체결 시각 미정", "title": "앤트로픽 ANT 나스닥 첫 거래 예정", "note": "Nasdaq Trader DTN2026-28에서 11/19 상장·거래 시작 예정 확인. 정규장 개장 시각이 IPO의 첫 체결 시각이라는 뜻은 아님. 최종 공모가·시초가·이후 가격과 거래량을 구분.", "source": "Nasdaq Trader DTN2026-28 · Anthropic 공식 발표"}];
async function check(fail){
 const els=new Map();const q=k=>{if(!els.has(k))els.set(k,{});return els.get(k);};
 // 11/22: 발표 시각 지난 대기 항목은 내림(app.js) → 시계를 NVDA 발표(11/18 06시 KST) 전으로 고정
 const FixedDate=class extends Date{static now(){return Date.parse("2026-11-17T20:00:00Z");}};
 const context={console,Promise,Date:FixedDate,DOW:["일","월","화","수","목","금","토"],
  KST:()=>new Date("2026-11-18T20:00:00Z"),ymd:d=>d.toISOString().slice(0,10),$:q,
  esc:s=>String(s??"").replaceAll("&","&amp;").replaceAll("<","&lt;"),
  fetch:async url=>({ok:!(fail&&url.includes(fail)),json:async()=>url.includes("checkpoints")?cps:
    {updated:"fixture",items:[{date:"2026-11-17",kst_date:"2026-11-18",name:"엔비디아",sym:"NVDA",sector:"반도체",hour:"장마감 뒤",kst:"11/18 06시 이후",check:"확정"}]}})};
 vm.createContext(context);
 vm.runInContext(source.slice(start,end)+"\nglobalThis.run=loadEarnings;",context);
 await context.run();return els;
}
(async()=>{
 let els=await check();let html=els.get("#earnList").innerHTML;
 assert.ok(html.includes("앤트로픽")&&html.includes("NVDA"));
 assert.ok(html.indexOf("앤트로픽")<html.indexOf("NVDA"));
 assert.ok(html.includes("첫 체결 시각")||html.includes("첫 거래"));
 assert.ok(!html.includes("예상 EPS $70")); // IPO price is not earnings.
 els=await check("earnings.json");
 assert.ok(els.get("#earnList").innerHTML.includes("앤트로픽"));
 assert.equal(els.get("#earnings").hidden,false);
 els=await check("checkpoints.json");
 assert.ok(els.get("#earnList").innerHTML.includes("NVDA"));
 console.log("실적·IPO 병합, IPO 우선 표시, 원천 실패 격리: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});
