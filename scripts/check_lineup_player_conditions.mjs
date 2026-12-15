import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const base=process.argv[2];
const browser=await chromium.launch({headless:true});
let checked=0;
try{
 const page=await browser.newPage({viewport:{width:390,height:844}});
 const response=await page.request.get(new URL('lineup-reference/manifest.json',base).href);
 assert.equal(response.status(),200);
 const manifest=await response.json();
 for(const [club,entry] of Object.entries(manifest.clubs)){
  await page.goto(new URL('lineup-reference/'+entry.file,base).href);
  const d=await page.locator('#hub-data').evaluate(e=>JSON.parse(e.textContent));
  await page.locator('#min').fill('0');
  await page.locator('#mode').selectOption('5');
  const tier=d.entries.findIndex(e=>e.data.lineups.length>=2&&new Set(e.data.lineups.flatMap(r=>r.players)).size>5);
  assert.ok(tier>=0,club);
  await page.locator('#tier').selectOption(String(tier));
  const rows=d.entries[tier].data.lineups;
  const first=rows[0],on=first.players[0],off=rows.flatMap(r=>r.players).find(id=>!first.players.includes(id));
  await page.locator('#includePlayer').selectOption(on);
  await page.locator('#excludePlayer').selectOption(off);
  const eligible=rows.filter(r=>r.players.includes(on)&&!r.players.includes(off));
  const total=eligible.reduce((n,r)=>n+r.off_poss+r.def_poss,0);
  assert.equal(await page.locator('#table tbody tr').count(),eligible.length,club);
  assert.ok((await page.locator('#conditionSummary').textContent()).includes(total+' POSS'),club);
  for(const mode of ['2','3','4']){
   await page.locator('#mode').selectOption(mode);
   const actual=await page.locator('#table tbody tr').count();
   const combine=(a,n)=>n===0?[[]]:a.flatMap((v,i)=>combine(a.slice(i+1),n-1).map(b=>[v,...b]));
   const expected=new Set(eligible.flatMap(r=>combine([...r.players].sort(),Number(mode)).map(x=>JSON.stringify(x))));
   assert.equal(actual,expected.size,club+' '+mode);
  }
  await page.locator('#mode').selectOption('5');
  await page.locator('#extraTitle').click();
  const on2=first.players[1];
  const off2=rows.flatMap(r=>r.players).find(id=>!first.players.includes(id)&&id!==off);
  await page.locator('#extraOn input[value="'+on2+'"]').check();
  if(off2)await page.locator('#extraOff input[value="'+off2+'"]').check();
  const multi=eligible.filter(r=>r.players.includes(on2)&&(!off2||!r.players.includes(off2)));
  assert.equal(await page.locator('#table tbody tr').count(),multi.length,club+' multi');
  assert.ok((await page.locator('#conditionSummary').textContent()).includes(multi.reduce((n,r)=>n+r.off_poss+r.def_poss,0)+' POSS'),club+' multi POSS');
  const idsOn=[on,on2],idsOff=[off,...(off2?[off2]:[])];
  const matches=r=>idsOn.every(p=>r.players.map(String).includes(p))&&idsOff.every(p=>!r.players.map(String).includes(p));
  const selectedGame=d.rotations.find(g=>g.id===undefined?false:g.id===null?false:true);
  if(selectedGame){
   await page.locator('#rotationGame').selectOption(String(selectedGame.id));
   assert.equal(await page.locator('#rotationTable tbody tr').count(),selectedGame.rows.filter(matches).length,club+' rotation conditions');
  }
  await page.locator('#paceMin').fill('0');
  await page.locator('#paceScope').selectOption('strict');
  await page.locator('#paceSize').selectOption('5');
  assert.equal(await page.locator('#paceTable tbody tr').count(),d.pace.filter(r=>r.size===5&&matches(r)).length,club+' pace conditions');
  if(d.pace_ft){
   await page.locator('#paceScope').selectOption('ft');
   const ft=d.pace_ft.filter(r=>r.size===5&&matches(r));
   assert.equal(await page.locator('#paceTable tbody tr').count(),ft.length,club+' FT pace conditions');
   assert.ok((await page.locator('#paceTable thead').textContent()).includes('ZERO-SEC FT'));
   await page.locator('#paceScope').selectOption('strict');
  }
  if(d.pace_tov){
   await page.locator('#paceScope').selectOption('tov');
   const tov=d.pace_tov.filter(r=>r.size===5&&matches(r));
   assert.equal(await page.locator('#paceTable tbody tr').count(),tov.length,club+' TOV pace conditions');
   assert.ok((await page.locator('#paceTable thead').textContent()).includes('ZERO-SEC TOV'));
   await page.locator('#paceScope').selectOption('strict');
  }
  if(d.pace_near){
   await page.locator('#paceScope').selectOption('near');
   const near=d.pace_near.filter(r=>r.size===5&&matches(r));
   assert.equal(await page.locator('#paceTable tbody tr').count(),near.length,club+' near-clock pace conditions');
   assert.ok((await page.locator('#paceTable thead').textContent()).includes('ZERO-SEC FT'));
   await page.locator('#paceScope').selectOption('strict');
  }
  if(d.pace_low){
   await page.locator('#paceScope').selectOption('low');
   const low=d.pace_low.filter(r=>r.size===5&&matches(r));
   assert.equal(await page.locator('#paceTable tbody tr').count(),low.length,club+' unbalanced clock pace conditions');
   await page.locator('#paceScope').selectOption('strict');
  }
  if(d.pace_repaired){
   await page.locator('#paceScope').selectOption('repaired');
   const repaired=d.pace_repaired.filter(r=>r.size===5&&matches(r));
   assert.equal(await page.locator('#paceTable tbody tr').count(),repaired.length,club+' repaired clock pace conditions');
   await page.locator('#paceScope').selectOption('strict');
  }
  if(d.pace_partial){
   await page.locator('#paceScope').selectOption('partial');
   const partial=d.pace_partial.filter(r=>r.size===5&&matches(r));
   assert.equal(await page.locator('#paceTable tbody tr').count(),partial.length,club+' partial PACE conditions');
   await page.locator('#paceScope').selectOption('strict');
  }
  await page.locator('#excludePlayer').selectOption(on);
  assert.equal(await page.locator('#table tbody tr').count(),0);
  await page.locator('#clearConditions').click();
  assert.equal(await page.locator('#table tbody tr').count(),rows.length);
  await page.locator('#excludePlayer').selectOption(off);
  assert.equal(await page.locator('#table tbody tr').count(),rows.filter(r=>!r.players.includes(off)).length);
  await page.locator('#mode').selectOption('onoff');
  assert.equal(await page.locator('#excludePlayer').isDisabled(),true);
  checked++;
 }
 console.log(JSON.stringify({player_conditions:'pass',clubs:checked,site:base}));
}finally{await browser.close()}
