import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const base=process.argv[2]||'http://127.0.0.1:8765/';
const browser=await chromium.launch({headless:true});
try{
 const p=await browser.newPage({viewport:{width:390,height:844},acceptDownloads:true});
 const errors=[];p.on('pageerror',e=>errors.push(String(e)));
 const response=await p.request.get(base+'rotation-heatmap-data/manifest.json');assert.ok(response.ok());
 const manifest=await response.json();assert.equal(Object.keys(manifest.clubs).length,26);
 const partialResponse=await p.request.get(base+'rotation-heatmap-data/partial.json');
 const partial=partialResponse.ok()?await partialResponse.json():{games:[]};
 if(partialResponse.ok())assert.equal(partial.official_game_digest,manifest.official_game_digest);
 const scoresResponse=await p.request.get(base+'rotation-heatmap-data/minute-scoring.json');
 const scores=scoresResponse.ok()?await scoresResponse.json():null;
 if(scores)assert.equal(scores.official_game_digest,manifest.official_game_digest);
 if(process.env.HEATMAP_REQUIRE_FULL_SCORING==='1'){
  assert.ok(scores,'Required scoring snapshot missing');
  assert.equal(Object.keys(scores.games).length,Object.values(manifest.clubs).reduce((n,v)=>n+v.attempted,0)/2,'Official game scoring coverage');
  const counts={};
  for(const [id,g] of Object.entries(scores.games)){
   assert.equal(String(g.game_id),id);assert.notEqual(g.clubs.home,g.clubs.away);
   for(const side of ['home','away']){
    const club=g.clubs[side];assert.ok(manifest.clubs[club]);counts[club]=(counts[club]||0)+1;
    assert.equal(g.points[side].length,g.lengths.length);
    g.points[side].forEach((q,i)=>{assert.equal(q.length,g.lengths[i]/60);assert.ok(q.every(v=>Number.isInteger(v)&&v>=0));});
   }
  }
  for(const [club,meta] of Object.entries(manifest.clubs))assert.equal(counts[club],meta.attempted,club+' scoring coverage');
 }
 const waitCoverage=async(a,b)=>p.waitForFunction(([a,b])=>{const d=document.querySelector('#status').dataset;return d.included===String(a)&&d.attempted===String(b)},[a,b]);
 async function verifyCells(games){
  if(!games.length)return;
  const lengths=Array.from({length:Math.max(...games.map(g=>g.lengths.length))},(_,i)=>i<4?600:300),denoms=lengths.map((_,q)=>games.filter(g=>g.lengths.length>q).length),expected={};
  for(const g of games)for(const [id,bins] of Object.entries(g.bins)){
   const v=expected[id]??=lengths.map(n=>Array(n/60).fill(0));
   bins.forEach((q,i)=>q.forEach((sec,j)=>v[i][j]+=sec));
  }
  const club=await p.locator('#club').inputValue();
  const expectedPM=lengths.flatMap((n,q)=>Array.from({length:n/60},(_,m)=>{
   const eligible=games.filter(g=>g.lengths.length>q&&scores?.games[g.id]&&JSON.stringify(scores.games[g.id].lengths)===JSON.stringify(g.lengths));
   return eligible.length?eligible.reduce((v,g)=>{const s=scores.games[g.id],side=s.clubs.home===club?'home':'away',other=side==='home'?'away':'home';return v+s.points[side][q][m]-s.points[other][q][m]},0)/eligible.length:null;
  }));
  const actualPM=await p.locator('#minutePlusMinus [data-pm]').evaluateAll(c=>c.map(e=>e.dataset.pm===''?null:Number(e.dataset.pm)));
  assert.deepEqual(actualPM,expectedPM);
  const actual=await p.locator('#heat tr[data-player-id]').evaluateAll(rows=>Object.fromEntries(rows.map(row=>[row.dataset.playerId,[...row.querySelectorAll('[data-seconds]')].map(c=>Number(c.dataset.seconds))])));
  assert.deepEqual(Object.keys(actual).sort(),Object.keys(expected).sort());
  for(const [id,v] of Object.entries(expected)){
   const flat=v.flatMap((q,i)=>q.map(sec=>sec/denoms[i]));
   assert.equal(actual[id].length,flat.length);
   flat.forEach((sec,i)=>assert.ok(Math.abs(actual[id][i]-sec)<1e-8,id+' minute '+i));
  }
 }
 const clubs=process.env.HEATMAP_ALL_CLUBS==='1'?Object.keys(manifest.clubs):['広島'];
 let checked=0;
 for(const club of clubs){
  const meta=manifest.clubs[club];
  if(!meta.available){if(process.env.HEATMAP_ALL_CLUBS==='1')throw Error('No data: '+club);continue;}
  const response=await p.request.get(base+'rotation-heatmap-data/'+meta.file);assert.ok(response.ok());
  const data=await response.json();assert.equal(data.club,club);assert.equal(data.games.length,meta.available);assert.equal(data.official.length,meta.attempted);
  await p.goto(base+'rotation-heatmap.html?club='+encodeURIComponent(club));
  await waitCoverage(meta.available,meta.attempted);
  // Locale is shared across pages; restore Japanese before testing the JA→EN toggle.
  if(await p.locator('html').getAttribute('lang')==='en')await p.click('#lang');
  assert.ok(await p.locator('#heat tr').count()>2);
  assert.equal(await p.locator('#game option').count(),meta.available);
  if(process.env.HEATMAP_REQUIRE_FULL_SCORING==='1'){
   for(const g of data.official){const s=scores.games[g.id];assert.ok(s,club+' missing score '+g.id);assert.ok(Object.values(s.clubs).includes(club));}
   for(const g of data.games)assert.deepEqual(scores.games[g.id].lengths,g.lengths,club+' scoring clock mismatch '+g.id);
  }
  await verifyCells(data.games);
  await p.selectOption('#sort','name');
  const alphabetical=await p.locator('#heat tr[data-player-id] th.name').allTextContents();
  assert.deepEqual(alphabetical,await p.evaluate(values=>[...values].sort((a,b)=>a.localeCompare(b,document.documentElement.lang)),alphabetical));
  await verifyCells(data.games);
  await p.selectOption('#sort','min');
  const prefixes=partial.games.filter(g=>Object.values(g.clubs).includes(club));
  if(prefixes.length){
   assert.ok(await p.locator('#partialSection').isVisible());
   const tables=await p.locator('#partialTables table:not([data-score-only])').count();assert.equal(tables,prefixes.length);
   for(let i=0;i<prefixes.length;i++){
    const g=prefixes[i],side=Object.keys(g.clubs).find(s=>g.clubs[s]===club);
    assert.ok(!data.games.some(v=>v.id===g.game_id));
    const cells=await p.locator('#partialTables table:not([data-score-only])').nth(i).locator('tr[data-player-id]').evaluateAll(rows=>Object.fromEntries(rows.map(r=>[r.dataset.playerId,[...r.querySelectorAll('[data-seconds]')].map(c=>Number(c.dataset.seconds))])));
    assert.deepEqual(cells,Object.fromEntries(Object.entries(g.bins[side]).map(([id,v])=>[id,v.flat()])));
    const s=scores?.games[g.game_id],valid=s&&s.clubs[side]===club&&g.lengths.every((n,q)=>s.lengths[q]===n);
    const other=side==='home'?'away':'home';
    const expected=valid?s.points[side].slice(0,g.lengths.length).flatMap((q,i)=>q.map((v,j)=>v-s.points[other][i][j])):g.lengths.flatMap(n=>Array(n/60).fill(null));
    const actual=await p.locator('[data-partial-pm="'+g.game_id+'"] [data-pm]').evaluateAll(es=>es.map(e=>e.dataset.pm===''?null:Number(e.dataset.pm)));
    assert.deepEqual(actual,expected);
    const tail=valid?s.points[side].slice(g.lengths.length).flatMap((q,i)=>q.map((v,j)=>v-s.points[other][i+g.lengths.length][j])):[];
    const actualTail=await p.locator('[data-score-only="'+g.game_id+'"] [data-pm]').evaluateAll(es=>es.map(e=>Number(e.dataset.pm)));
    assert.deepEqual(actualTail,tail);

   }
  }else assert.equal(await p.locator('#partialSection').isVisible(),false);
  const minuteSums=await p.locator('#heat tr').evaluateAll(rows=>{const out=[];for(const row of rows.slice(2).filter(row=>row.id!=='minutePlusMinus')){Array.from(row.cells).slice(3).forEach((c,i)=>{out[i]=(out[i]||0)+Number(c.textContent||0)})}return out});
  assert.ok(minuteSums.length>=40&&minuteSums.every(v=>Math.abs(v-500)<=8),club+' all-minute occupancy');
  for(const n of ['5','10']){const ids=new Set(data.official.slice(0,Number(n)).map(g=>g.id));await p.selectOption('#window',n);const selected=data.games.filter(g=>ids.has(g.id));await waitCoverage(selected.length,ids.size);await verifyCells(selected)}
  await p.selectOption('#window','game');await waitCoverage(1,1);
  const awaitedGame=await p.locator('#game').inputValue();
  const current=data.games.find(g=>g.id===awaitedGame);
  await verifyCells([current]);
  const spans=await p.locator('#timeline [data-player-id]').evaluateAll(rows=>Object.fromEntries(rows.map(r=>[r.dataset.playerId,[...r.querySelectorAll('.stint')].map(e=>[Number(e.dataset.period),Number(e.dataset.start),Number(e.dataset.end)])])));
  assert.deepEqual(spans,current.intervals);
  assert.equal(await p.locator('#timeline .timeline-axis span').count(),current.lengths.length);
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
