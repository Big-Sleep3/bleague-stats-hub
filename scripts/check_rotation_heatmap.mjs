import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const base=process.argv[2]||'http://127.0.0.1:8765/';
const browser=await chromium.launch({headless:true});
try{
 const p=await browser.newPage({viewport:{width:390,height:844},acceptDownloads:true});
 const errors=[];p.on('pageerror',e=>errors.push(String(e)));
 const response=await p.request.get(base+'rotation-heatmap-data/manifest.json');assert.ok(response.ok());
 const manifest=await response.json();assert.equal(Object.keys(manifest.clubs).length,26);
 const waitCoverage=async(a,b)=>p.waitForFunction(([a,b])=>document.querySelector('#status').textContent.includes(a+' / '+b),[a,b]);
 const clubs=process.env.HEATMAP_ALL_CLUBS==='1'?Object.keys(manifest.clubs):['広島'];
 let checked=0;
 for(const club of clubs){
  const meta=manifest.clubs[club];
  if(!meta.available){if(process.env.HEATMAP_ALL_CLUBS==='1')throw Error('No data: '+club);continue;}
  const response=await p.request.get(base+'rotation-heatmap-data/'+meta.file);assert.ok(response.ok());
  const data=await response.json();assert.equal(data.club,club);assert.equal(data.games.length,meta.available);assert.equal(data.official.length,meta.attempted);
  await p.goto(base+'rotation-heatmap.html?club='+encodeURIComponent(club));
  await waitCoverage(meta.available,meta.attempted);
  assert.ok(await p.locator('#heat tr').count()>2);
  assert.equal(await p.locator('#game option').count(),meta.available);
  const minuteSums=await p.locator('#heat tr').evaluateAll(rows=>{const out=[];for(const row of rows.slice(2)){Array.from(row.cells).slice(3).forEach((c,i)=>{out[i]=(out[i]||0)+Number(c.textContent||0)})}return out});
  assert.ok(minuteSums.length>=40&&minuteSums.every(v=>Math.abs(v-500)<=8),club+' all-minute occupancy');
  for(const n of ['5','10']){const ids=new Set(data.official.slice(0,Number(n)).map(g=>g.id));await p.selectOption('#window',n);await waitCoverage(data.games.filter(g=>ids.has(g.id)).length,ids.size)}
  await p.selectOption('#window','game');await waitCoverage(1,1);
  assert.ok(await p.locator('#timeline .stint').count()>=5);
  await p.selectOption('#unit','sec');assert.ok(await p.locator('#heat td.cell').count()>0);
  await p.click('#lang');assert.match(await p.locator('#status').textContent(),/Included games/);
  const d=await Promise.all([p.waitForEvent('download'),p.click('#csv')]);assert.match(d[0].suggestedFilename(),/rotation-heatmap/);
  await p.selectOption('#window','all');
  for(const scope of ['exact','near','unbalanced']){await p.selectOption('#quality',scope);await waitCoverage(meta.scopes[scope]||0,meta.attempted)}
  checked++;
 }
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({heatmap:'pass',clubs:checked,hiroshima:manifest.clubs['広島'],mobile:true,csv:true}));
}finally{await browser.close()}
