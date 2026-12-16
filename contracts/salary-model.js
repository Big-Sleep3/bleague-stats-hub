"use strict";
/* Illustrative allocation scenario, NOT actual or independently verified pay. */
const $=s=>document.querySelector(s);
let official=null,stats=null,history=null,players=[],language="ja",club="",query="",order="high",dir="desc";
try{language=(localStorage.getItem("stats-hub-language")||localStorage.getItem("bcontract-lang"))==="en"?"en":"ja"}catch{}
let assumedShare=.84,useHistory=true,activeKey="",career="none",followers="";
const text=(ja,en)=>language==="ja"?ja:en;
const norm=s=>String(s||"").normalize("NFKC").replace(/[\s　・･.-]/g,"").toLowerCase();
const safeNum=v=>v===null||v===undefined||v===""?null:Number.isFinite(Number(v))?Number(v):null;
const cap=(v,a,b)=>Math.min(b,Math.max(a,v));
const jpy=x=>Number.isFinite(x)?text("", "¥")+new Intl.NumberFormat(language==="ja"?"ja-JP":"en-US",{maximumFractionDigits:0}).format(Math.round(x/1000000)*1000000)+text("円",""):"—";
const oku=x=>Number.isFinite(x)?(x/100000).toFixed(2)+text("億円"," x ¥100M"):"—";
const mins=s=>{const m=String(s||"").match(/^(\d+):(\d\d)$/);return m?Number(m[1])+Number(m[2])/60:null};
const val=(s,k)=>Math.max(0,safeNum(s&&s[k])||0);
function performance(p){
 const s=p.stat,g=safeNum(s&&s.G);
 if(!s||!g||g<1)return {weight:1,verified:false,gp:0,minpg:null};
 const total=mins(s.MIN),minute=total!==null?total/g:mins(s.MINPG);
 if(minute===null)return {weight:1,verified:false,gp:g,minpg:null};
 const observed=.45+.88*cap(minute/28,0,1.6)+.53*cap(val(s,"PPG")/18,0,2.7)
    +.17*cap(val(s,"RPG")/8,0,2.4)+.20*cap(val(s,"APG")/6,0,2.6)
    +.12*cap((val(s,"STPG")+val(s,"BSPG"))/2.2,0,2)
    +.15*cap(val(s,"EFFPG")/20,0,2.4);
 return {weight:cap(1+(observed-1)*cap(g/12,.1,1),.5,5.5),
   verified:true,gp:g,minpg:minute,ppg:val(s,"PPG"),rpg:val(s,"RPG"),apg:val(s,"APG")};
}
function hist(abbr){
 const h=history.seasons;
 return {y25:h["2025-26"][abbr]?.thousandYen??null,
         y24:h["2024-25"][abbr]?.thousandYen??null,
         y23:h["2023-24"][abbr]?.thousandYen??null};
}
function median(list){
 const a=list.filter(Number.isFinite).sort((x,y)=>x-y);if(!a.length)return null;
 const m=Math.floor(a.length/2);return a.length%2?a[m]:(a[m-1]+a[m])/2;
}
function adjustment(abbr){
 if(!useHistory)return 1;
 const h=hist(abbr),ref=median(Object.values(history.seasons["2025-26"]).map(x=>x.thousandYen));
 if(!h.y25||!ref)return 1;
 const level=cap(Math.log(h.y25/ref),-1.6,1.6);
 const recentTrend=h.y24?Math.log(h.y25/h.y24):0;
 const earlierTrend=h.y23&&h.y24?Math.log(h.y24/h.y23):recentTrend;
 const trend=h.y24?cap(.75*recentTrend+.25*earlierTrend,-.8,.8):0;
 return cap(1+.035*Math.tanh(level)+.025*Math.tanh(trend),.94,1.06);
}
function weight(p){
 let w=performance(p).weight;
 if(p.key!==activeKey)return w;
 const weights={none:1,domestic:1.08,national:1.18,international:1.25,nba:1.34};
 w*=weights[career]||1;
 const f=followers===""?null:Number(followers);
 if(f!==null&&Number.isFinite(f)&&f>=0)
   w*=1+cap(Math.log10(1+f/10000)*.025,0,.06);
 return w;
}
function compute(){
 const teams=new Map();
 for(const p of players){
   if(p.status!=="opening_roster")continue;
   if(!teams.has(p.club))teams.set(p.club,[]);
   teams.get(p.club).push(p);
 }
 const output=[];
 for(const group of teams.values()){
   const budget=group[0].capThousand;
   if(!Number.isFinite(budget))continue;
   const correction=adjustment(group[0].abbr),pool=budget*1000*assumedShare*correction;
   const weights=group.map(weight),sum=weights.reduce((a,b)=>a+b,0);
   for(let i=0;i<group.length;i++){
     const p=group[i],perf=performance(p);
     const center=pool*weights[i]/sum,spread=perf.verified&&perf.gp>=10?.50:.72;
     output.push({...p,perf,center,low:Math.max(0,center*(1-spread)),
                  high:center*(1+spread),correction,pool});
   }
 }
 return output;
}
function ordered(){
 const list=compute().filter(p=>(!club||p.abbr===club)&&(!query||
     (p.name+" "+(p.verifiedNameEn||"")+" "+p.club+" "+ContractDisplay.club(p.club,"en")).toLowerCase().includes(query.toLowerCase())));
 list.sort((a,b)=>{
   const av=order==="ppg"?a.perf.ppg:order==="minpg"?a.perf.minpg:a.center;
   const bv=order==="ppg"?b.perf.ppg:order==="minpg"?b.perf.minpg:b.center;
   if(av==null)return 1;if(bv==null)return -1;
   return av===bv?a.name.localeCompare(b.name,"ja"):(dir==="desc"?bv-av:av-bv);
 });return list;
}
function el(tag,str,cls){
 const e=document.createElement(tag);e.textContent=str;if(cls)e.className=cls;return e;
}
function words(){
 document.documentElement.lang=language;
 document.querySelectorAll("[data-ja][data-en]").forEach(e=>e.textContent=e.dataset[language]);
 $("#search").placeholder=text("選手名で検索","Search player name");$("#followers").placeholder=text("未入力（実測していない）","Not entered (unmeasured)");
 for(const id of ["ja","en"])$("#"+id).setAttribute("aria-pressed",String(language===id));
 for(const o of $("#club").options)if(o.value&&stats){const t=stats.advanced.find(x=>x.abbr===o.value);if(t)o.textContent=ContractDisplay.club(t.name,language)}
 $("#title").textContent=text("選手年俸シナリオ・ラボ","Player Salary Scenario Lab");
 $("#subtitle").textContent=text("公開成績・クラブ総報酬・過去の人件費から仮想的に配分。実年俸ではない。","Hypothetical allocation from performance and club budgets, not actual wages.");
}
function render(){
 words();if(!official)return;
 const every=compute(),list=ordered();
 const current=every.find(x=>x.key===activeKey)||every[0];
 if(!current)return;
 activeKey=current.key;
 $("#rows").replaceChildren();
 for(const p of list){
   const tr=document.createElement("tr");if(p.key===activeKey)tr.className="selected";
   const first=document.createElement("td"),btn=el("button",ContractDisplay.player(p,language),"player-link");
   btn.type="button";btn.addEventListener("click",()=>{activeKey=p.key;career="none";followers="";render()});
   first.append(btn,el("div",ContractDisplay.secondary(p,language),"subtle"));tr.append(first);
   [ContractDisplay.club(p.club,language),p.perf.gp||"—",p.perf.minpg==null?"—":p.perf.minpg.toFixed(1),
    p.perf.ppg==null?"—":p.perf.ppg.toFixed(1),jpy(p.low)+text(" ～ "," – ")+jpy(p.high),
    oku(hist(p.abbr).y25)].forEach(v=>tr.appendChild(el("td",v)));
   $("#rows").appendChild(tr);
 }
 const h=hist(current.abbr);
 $("#visibleCount").textContent=list.length+" / "+every.length;
 $("#activeCount").textContent=every.length;
 $("#matchedCount").textContent=every.filter(p=>p.perf.verified).length;
 $("#poolLabel").textContent=Math.round(assumedShare*100)+"%";
 $("#detailName").textContent=ContractDisplay.player(current,language)+" · "+ContractDisplay.club(current.club,language);
 $("#center").textContent=jpy(current.center);
 $("#range").textContent=jpy(current.low)+text(" ～ "," – ")+jpy(current.high);
 $("#detailStats").textContent=current.perf.verified
  ?("GP "+current.perf.gp+" / MIN "+current.perf.minpg.toFixed(1)+" / PTS "+current.perf.ppg.toFixed(1)+
      " / REB "+current.perf.rpg.toFixed(1)+" / AST "+current.perf.apg.toFixed(1))
  :text("現行成績が照合できず、中立ウェイトで配分","No matched current player stats: neutral allocation");
 $("#cap").textContent=oku(current.capThousand);
 $("#history25").textContent=oku(h.y25);$("#history24").textContent=oku(h.y24);$("#history23").textContent=oku(h.y23);
 $("#impact").textContent=useHistory?(100*(current.correction-1)).toFixed(1)+"%":"OFF";
 $("#status").textContent=text("公式データ読込済（年俸実額は未検証）","Official team data loaded; individual pay unverified");
 $("#confidence").textContent=current.perf.verified&&current.perf.gp>=10
    ?text("信頼度：低（実年俸と照合できない）","Confidence: low; no observed player pay")
    :text("信頼度：非常に低（成績不足・実年俸未検証）","Confidence: very low; incomplete performance & pay data");
 $("#sourceOld").href=history.sources["2025-26"];
 $("#sourceNew").href=official.salarySource;
 $("#title").textContent=text("選手年俸シナリオ・ラボ","Player Salary Scenario Lab");
 $("#subtitle").textContent=text("公開成績・クラブ総報酬・過去の人件費から仮想的に配分。実年俸ではない。",
                                     "Hypothetical allocation from performance and club budgets, not actual wages.");
 $("#disclaimer").textContent=text(
   "実年俸の観測データがないため、この金額は未検証のシナリオであって年俸の事実や精度保証ではない。前年人件費はコーチ・スタッフを含み、今年のサラリーキャップとは定義が異なる。キャリアやSNSの数値は自動取得していない。",
   "Unvalidated model allocation; not an actual salary estimate with measured accuracy. Past top-team payroll includes coaches/staff and differs from current salary-cap totals. Career and social data are not auto-collected.");
 $("#career").value=career;$("#followers").value=followers;
 $("#historical").checked=useHistory;$("#pool").value=Math.round(assumedShare*100);
 $("#sort").value=order;$("#direction").value=dir;
 document.documentElement.lang=language;
}
function csv(){
 const lines=[["Player","Club","ScenarioCenterJPY","ScenarioLowJPY","ScenarioHighJPY",
    "Games","MINPG","PPG","ReportedTeamCapThousandJPY","PastPersonnel2025ThousandJPY",
    "PastPersonnel2024ThousandJPY","PastPersonnel2023ThousandJPY","HistoryMultiplier",
    "AssumedTeamPoolShare","UNVERIFIED_NOT_ACTUAL_PAY"]];
 for(const p of ordered()){
  const h=hist(p.abbr);
  lines.push([p.name,p.club,Math.round(p.center),Math.round(p.low),Math.round(p.high),
    p.perf.gp,p.perf.minpg??"",p.perf.ppg??"",p.capThousand,h.y25??"",h.y24??"",h.y23??"",
    p.correction,assumedShare,"true"]);
 }
 const content="\uFEFF"+lines.map(r=>r.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(",")).join("\r\n");
 const url=URL.createObjectURL(new Blob([content],{type:"text/csv;charset=utf-8"}));
 const a=document.createElement("a");a.href=url;a.download="bleague_salary_scenarios_unverified.csv";a.click();URL.revokeObjectURL(url);
}
function start(){
 Promise.all([
  fetch("./official-2026-27.json",{cache:"no-store"}),
  fetch("../data/stats.json",{cache:"no-store"}),
  fetch("./historical-payroll.json",{cache:"no-store"})
 ]).then(async responses=>{
   if(responses.some(r=>!r.ok))throw Error("Required official data source missing");
   [official,stats,history]=await Promise.all(responses.map(r=>r.json()));
   const englishNames=await ContractDisplay.names();
   if(official.players.length!==719||official.salary.length!==51||
      stats.advanced.length!==26||history.clubCoverage["2025-26"]!==26)
       throw Error("Incomplete source coverage");
   const clubMap=new Map(stats.advanced.map(x=>[norm(x.name),x.abbr]));
   const statMap=new Map(stats.players.map(p=>[p.club+"|"+norm(p.name),p]));
   const teamBudgets=new Map(official.salary.filter(x=>x.category==="B.PREMIER")
        .map(x=>[norm(x.club),x.amountThousandYen]));
   players=official.players.filter(x=>x.category==="B.PREMIER").map(p=>{
     const abbr=clubMap.get(norm(p.club));
     return {...p,key:norm(p.club)+"|"+norm(p.name)+"|"+p.number,abbr,
        verifiedNameEn:ContractDisplay.verifiedName(statMap.get(abbr+"|"+norm(p.name)),englishNames),stat:statMap.get(abbr+"|"+norm(p.name))||null,capThousand:teamBudgets.get(norm(p.club))||null};
   });
   if(players.length!==350||new Set(players.map(x=>x.abbr)).size!==26)
     throw Error("Expected 350 B.PREMIER players in 26 clubs");
   const clubSelect=$("#club");for(const entry of stats.advanced){
     const op=el("option",entry.name);op.value=entry.abbr;clubSelect.appendChild(op);
   }
   render();
 }).catch(e=>{$("#status").textContent=text("データ未確認・表示中止","Official data not available");console.error(e)});
}
$("#search").addEventListener("input",e=>{query=e.target.value;render()});
$("#club").addEventListener("change",e=>{club=e.target.value;render()});
$("#historical").addEventListener("change",e=>{useHistory=e.target.checked;render()});
$("#pool").addEventListener("input",e=>{assumedShare=Number(e.target.value)/100;render()});
$("#sort").addEventListener("change",e=>{order=e.target.value;render()});
$("#direction").addEventListener("change",e=>{dir=e.target.value;render()});
$("#career").addEventListener("change",e=>{career=e.target.value;render()});
$("#followers").addEventListener("input",e=>{followers=String(e.target.value).replace(/[^\d]/g,"").slice(0,9);render()});
$("#ja").addEventListener("click",()=>{language="ja";try{localStorage.setItem("stats-hub-language",language)}catch{}render()});
$("#en").addEventListener("click",()=>{language="en";try{localStorage.setItem("stats-hub-language",language)}catch{}render()});
$("#export").addEventListener("click",csv);
words();start();
