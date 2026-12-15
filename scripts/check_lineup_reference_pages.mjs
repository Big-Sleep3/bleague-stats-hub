import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const base=process.argv[2];
if(!base)throw Error('Provide site root URL');
function validateRating(r,label){
 const fields=['off_poss','def_poss','pts','opp_pts'];
 for(const k of fields)assert.ok(Number.isInteger(r[k])&&r[k]>=0,label+' '+k);
 const o=r.off_poss?100*r.pts/r.off_poss:null,d=r.def_poss?100*r.opp_pts/r.def_poss:null;
 assert.equal(r.off_rtg,o,label+' ORtg');assert.equal(r.def_rtg,d,label+' DRtg');
 assert.equal(r.net_rtg,o===null||d===null?null:o-d,label+' NetRtg');
}
function validateSamples(data,club){
 const keys=['off_poss','def_poss','pts','opp_pts'];
 for(const entry of data.entries){
  const s=entry.data,label=club+' '+s.scope;
  for(const r of [...s.lineups,...s.groups])validateRating(r,label);
  for(const size of [2,3,4]){
   const rows=s.groups.filter(r=>r.size===size),factor=size===3?10:size===2?10:5;
   for(const k of keys)assert.equal(rows.reduce((n,r)=>n+r[k],0),factor*s.lineups.reduce((n,r)=>n+r[k],0),label+' group conservation '+size+' '+k);
  }
  for(const r of s.onoff){
   validateRating(r.on,label+' ON');validateRating(r.off,label+' OFF');
   assert.equal(r.net_rtg_diff,r.on.net_rtg===null||r.off.net_rtg===null?null:r.on.net_rtg-r.off.net_rtg,label+' ON/OFF difference');
   for(const k of keys)assert.equal(r.on[k],s.lineups.filter(l=>l.players.includes(r.player)).reduce((n,l)=>n+l[k],0),label+' ON counts '+k);
  }
  const coverage=s.clubs?.[club];
  if(coverage?.included!==undefined){
   assert.equal(s.lineups.reduce((n,r)=>n+r.off_poss+r.def_poss,0),coverage.included,label+' included possessions');
   assert.ok(Number.isInteger(coverage.total)&&coverage.total>=coverage.included,label+' coverage denominator');
   if(Object.hasOwn(coverage,'coverage'))assert.equal(coverage.coverage,coverage.total?coverage.included/coverage.total:null,label+' coverage');
  }
 }
}
function validatePaceCoverage(d,club,v){
 const seen=new Set(),sum=(rows,k)=>rows.reduce((n,r)=>n+r[k],0);
 for(const key of ['pace','pace_ft','pace_tov','pace_near','pace_low','pace_repaired','pace_partial']){
  const rows=d[key]||[],five=rows.filter(r=>r.size===5),label=club+' '+key;
  for(const gid of new Set(five.flatMap(r=>r.games.map(String)))){
   assert.ok(!seen.has(gid),label+' duplicate game across scopes '+gid);seen.add(gid);
  }
  for(const r of rows){
   for(const k of ['seconds','off_poss','def_poss'])assert.ok(Number.isInteger(r[k])&&r[k]>=0,label+' '+k);
   assert.equal(r.players.length,r.size,label+' lineup size');
   assert.equal(new Set(r.players).size,r.size,label+' unique players');
   assert.equal(r.pace_per40,r.seconds?1200*(r.off_poss+r.def_poss)/r.seconds:null,label+' rate');
  }
  for(const [size,factor] of [[2,10],[3,10],[4,5]])for(const k of ['seconds','off_poss','def_poss']){
   assert.equal(sum(rows.filter(r=>r.size===size),k),factor*sum(five,k),label+' group conservation '+size+' '+k);
  }
 }
 assert.ok(seen.size<=v.games,club+' PACE coverage denominator');
 const periodMap=d.pace_partial_periods||{},five=(d.pace_partial||[]).filter(r=>r.size===5),periods=[];
 assert.deepEqual(Object.keys(periodMap).sort(),[...new Set(five.flatMap(r=>r.games.map(String)))].sort(),club+' partial game IDs');
 for(const [gid,g] of Object.entries(periodMap)){
  const all=[...g.accepted,...g.excluded].map(q=>q.period);
  assert.equal(new Set(all).size,all.length,club+' duplicate period '+gid);
  for(const q of g.accepted){
   assert.equal(q.duration_seconds,q.period<=4?600:300,club+' period duration '+gid);
   for(const side of ['home','away'])assert.ok(Number.isInteger(q.possessions[side])&&q.possessions[side]>=0,club+' period possessions '+gid);
   periods.push(q);
  }
 }
 assert.equal(periods.reduce((n,q)=>n+q.duration_seconds,0),sum(five,'seconds'),club+' partial exposure conservation');
 assert.equal(periods.reduce((n,q)=>n+q.possessions.home+q.possessions.away,0),sum(five,'off_poss')+sum(five,'def_poss'),club+' partial possession conservation');
}
const browser=await chromium.launch({headless:true});
let checked=0,tiers=0;
try{
 const p=await browser.newPage({viewport:{width:390,height:844}});
 const errors=[];p.on('pageerror',e=>errors.push(String(e)));
 const expected=process.env.VERIFY_CURRENT_SNAPSHOT==='1'?JSON.parse(readFileSync('lineup-reference/manifest.json','utf8')):null;
 const manifestUrl=new URL('lineup-reference/manifest.json',base);
 if(expected)manifestUrl.searchParams.set('snapshot',expected.generated_at);
 const response=await p.request.get(manifestUrl.href,{timeout:30000});
 assert.equal(response.status(),200);
 const m=await response.json();
 assert.equal(m.reference_only,true);assert.equal(Object.keys(m.clubs).length,26);
 if(expected){assert.equal(m.generated_at,expected.generated_at,'Public snapshot generation mismatch');assert.deepEqual(m.clubs,expected.clubs,'Public coverage differs from main');}
 for(const [club,v] of Object.entries(m.clubs)){
  const root=new URL('lineup-reference/'+v.file,base);
  root.searchParams.set('run',m.generated_at||m.source_run);
  const r=await p.goto(root.href,{timeout:30000});
  assert.equal(r.status(),200);
  await p.locator('#tier').waitFor();
  const d=await p.locator('#hub-data').evaluate(e=>JSON.parse(e.textContent));
  assert.equal(d.club,club);assert.equal(d.covered,v.games);
  validateSamples(d,club);
  validatePaceCoverage(d,club,v);
  const n=await p.locator('#tier option').count();assert.equal(n,d.entries.length);
  tiers+=n;await p.locator('#min').fill('0');
  for(let i=0;i<n;i++){
   await p.locator('#tier').selectOption(String(i));
   for(const mode of ['5','4','3','2','onoff']){
    await p.locator('#mode').selectOption(mode);
    assert.ok(await p.locator('#table tbody tr').count()>0,club+' '+i+' '+mode);
   }
  }
  await p.locator('#lang').click();assert.equal(await p.locator('html').getAttribute('lang'),'en');
  assert.equal(await p.locator('#rotationGame option').count(),v.rotation_games);
  await p.locator('#paceMin').fill('0');
  for(const [scope,key,field] of [['strict','pace','pace_games'],['ft','pace_ft','pace_ft_games'],['tov','pace_tov','pace_tov_games'],['near','pace_near','pace_near_games'],['low','pace_low','pace_low_games'],['repaired','pace_repaired','pace_repaired_games'],['partial','pace_partial','pace_partial_games']]){
   if(!Array.isArray(d[key])){assert.equal(v[field]||0,0);continue;}
   const rows=d[key].filter(r=>r.size===5);
   assert.equal(new Set(rows.flatMap(r=>r.games.map(String))).size,v[field]||0,club+' '+scope+' games');
   await p.locator('#paceScope').selectOption(scope);
   await p.locator('#paceSize').selectOption('5');
   assert.equal(await p.locator('#paceTable tbody tr').count(),rows.length,club+' '+scope+' rows');
   for(const r of rows)assert.equal(r.pace_per40,r.seconds?1200*(r.off_poss+r.def_poss)/r.seconds:null,club+' '+scope+' rate');
  }
  checked++;
 }
 assert.deepEqual(errors,[]);
 await p.goto(new URL('lineup-preview.html',base).href);
 for(const club of ['広島','信州','富山','宇都宮']){
  await p.locator('#club option[value="'+club+'"]').waitFor({state:'attached'});
  await p.locator('#club').selectOption(club);
  await p.locator('#hiroshima-inline').waitFor({state:'visible'});
  const iframe=p.locator('#hiroshima-inline-frame');
  await p.waitForFunction(file=>document.querySelector('#hiroshima-inline-frame')?.getAttribute('src')?.startsWith('lineup-reference/'+file+'?run='),m.clubs[club].file);
  // The production iframe is lazy-loaded and is below the fold on mobile.
  await iframe.scrollIntoViewIfNeeded();
  const frame=p.frameLocator('#hiroshima-inline-frame');
  await frame.locator('#hubTitle').filter({hasText:club}).waitFor({timeout:60000});
 }
 console.log(JSON.stringify({browser:'pass',club_pages:checked,tiers,source_run:m.source_run,site:base}));
}finally{await browser.close()}
