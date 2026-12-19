const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const source=fs.readFileSync("app.js","utf8");
const start=source.indexOf("async function loadEarnings()");
const end=source.indexOf("/* ───────── 2-1.",start);
assert.ok(start>0&&end>start);
// 12/6: 실제 data/checkpoints.json·headline.json 은 날마다 바뀜(앤트로픽 IPO 항목은 지나서 빠짐) → 11/18 당시 항목을 고정 표본으로 써서 화면 코드만 검사
const cps=[{"date": "2026-11-18", "time": "", "kind": "ipo", "priority": 100, "sym": "ANT", "market_date": "2026-11-18", "timing": "공모가 결정일 예정 · 정확한 한국 시각 미정", "title": "앤트로픽(Claude 개발사) IPO 공모가 결정 예정", "note": "MSCI 공지상 미국 11/18 최종 가격 공개 예정. SEC 11/17 예비 투자설명서의 70~78달러는 확정 공모가가 아님. 가격 확정·변경 공지는 별도 확인.", "source": "MSCI 11/12 공지 · SEC S-1/A 11/17"}, {"date": "2026-11-19", "time": "", "kind": "ipo", "priority": 100, "sym": "ANT", "market_date": "2026-11-19", "timing": "나스닥 첫 거래 예정 · IPO 첫 체결 시각 미정", "title": "앤트로픽 ANT 나스닥 첫 거래 예정", "note": "Nasdaq Trader DTN2026-28에서 11/19 상장·거래 시작 예정 확인. 정규장 개장 시각이 IPO의 첫 체결 시각이라는 뜻은 아님. 최종 공모가·시초가·이후 가격과 거래량을 구분.", "source": "Nasdaq Trader DTN2026-28 · Anthropic 공식 발표"}];
// 12/19: IPO·실적 원본은 data/earnings.json 하나(ipos·items). 체크포인트 IPO 는 읽지 않는다. 지난 일정(한국 날짜 < 오늘)은 숨김.
async function check(fail, extra={}){
 const els=new Map();const q=k=>{if(!els.has(k))els.set(k,{});return els.get(k);};
 const FixedDate=class extends Date{static now(){return Date.parse("2026-11-17T20:00:00Z");}};
 const items=[{date:"2026-11-17",kst_date:"2026-11-18",name:"엔비디아",sym:"NVDA",sector:"반도체",hour:"장마감 뒤",kst:"11/18 06시 이후",check:"확정"},
   {date:"2026-11-15",kst_date:"2026-11-16",name:"지난실적",sym:"OLD",sector:"반도체",hour:"장마감 뒤",kst:"11/16 06시 이후",check:"발표 완료",eps_act:1,eps_est:1}];
 const context={console,Promise,Date:FixedDate,DOW:["일","월","화","수","목","금","토"],
  KST:()=>new Date("2026-11-18T20:00:00Z"),ymd:d=>d.toISOString().slice(0,10),$:q,
  esc:s=>String(s??"").replaceAll("&","&amp;").replaceAll("<","&lt;"),
  fetch:async url=>({ok:!(fail&&url.includes(fail)),json:async()=>url.includes("checkpoints")?[{...cps[0],title:"체크포인트IPO"}]:
    {updated:"2026-11-18 04:00",items,ipos:[...cps,{...cps[0],date:"2026-11-10",title:"지난IPO"}],...extra}})};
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
 assert.ok(!html.includes("체크포인트IPO")); // 원본 하나
 assert.ok(!html.includes("지난IPO")&&!html.includes("지난실적")); // 지난 일정 숨김
 assert.ok(!els.get("#earnStamp").textContent.includes("갱신 지연"));
 els=await check(null,{updated:"2026-11-16 04:00"});
 assert.ok(els.get("#earnStamp").textContent.includes("갱신 지연"));
 els=await check("earnings.json");
 assert.equal(els.get("#earnings").hidden,true);
 console.log("실적·IPO 한 원본, IPO 우선 표시, 지난 일정 숨김, 갱신 지연 표시: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});
