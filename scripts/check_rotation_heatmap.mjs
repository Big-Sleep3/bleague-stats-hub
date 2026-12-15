import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const base=process.argv[2]||'http://127.0.0.1:8765/';
const browser=await chromium.launch({headless:true});
try{
 const p=await browser.newPage({viewport:{width:390,height:844},acceptDownloads:true});
 const errors=[];p.on('pageerror',e=>errors.push(String(e)));
 await p.goto(base+'rotation-heatmap.html?club='+encodeURIComponent('広島'));
 await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('22 / 22'));
 assert.equal(await p.locator('#heat tr').count()>2,true);
 assert.equal(await p.locator('#game option').count(),22);
 const minuteSums=await p.locator('#heat tr').evaluateAll(rows=>{const out=[];for(const row of rows.slice(2)){Array.from(row.cells).slice(3).forEach((c,i)=>{out[i]=(out[i]||0)+Number(c.textContent||0)})}return out});
 assert.ok(minuteSums.length>=40&&minuteSums.every(v=>Math.abs(v-500)<=8),'all-minute occupancy');
 for(const n of ['5','10']){await p.selectOption('#window',n);await p.waitForFunction(n=>document.querySelector('#status').textContent.includes(n+' / '+n),n);}
 await p.selectOption('#window','game');await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('1 / 1'));
 assert.ok(await p.locator('#timeline .stint').count()>10);
 await p.selectOption('#unit','sec');assert.ok(await p.locator('#heat td.cell').count()>0);
 await p.click('#lang');assert.match(await p.locator('#status').textContent(),/Included games/);
 const d=await Promise.all([p.waitForEvent('download'),p.click('#csv')]);assert.match(d[0].suggestedFilename(),/rotation-heatmap/);
 await p.selectOption('#window','all');await p.selectOption('#quality','near');await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('15 / 22'));
 await p.selectOption('#quality','unbalanced');await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('7 / 22'));
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({heatmap:'pass',hiroshima:22,near:15,unbalanced:7,mobile:true,csv:true}));
}finally{await browser.close()}
