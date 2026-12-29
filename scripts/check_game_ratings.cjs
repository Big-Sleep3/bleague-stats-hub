const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:390,height:844}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const base=process.argv[2];
  await page.goto(base+'lineup-game.html?club='+encodeURIComponent('信州'),{waitUntil:'networkidle'});
  assert.equal(await page.evaluate(()=>ready),true,await page.innerText('#status'));
  assert.equal(await page.inputValue('#game'),'all');
  const report=await page.evaluate(()=>{
   let players=0,groups=0;
   for(const g of fixtures){
    const total=sum(g.rows),onoff=compute(g,0,'','');
    for(let i=0;i<onoff.length;i+=2){
     players++;
     [1,2,3,5,6].forEach((col,k)=>check(onoff[i][col]+onoff[i+1][col]===total[k]));
    }
    for(const [n,factor] of [[5,1],[4,5],[3,10],[2,10]]){
     const combos=compute(g,n,'','');groups+=combos.length;
     [1,2,3,5,6].forEach((col,k)=>check(combos.reduce((s,r)=>s+r[col],0)===total[k]*factor));
     for(const r of combos){
      if(!r[1])check(r.slice(7,11).every(x=>x===null));
      check(r[11]===1); // GP is a count, not a time-normalized rating.
      if(!r[5]||!r[6])check(r[9]===null);
     }
    }
   }
   for(const c of Object.keys(manifest.clubs)){
    $('club').value=c;setup(true);
    check(current()?.club===c||(!current()&&!visible.length&&$('csv').disabled));
   }
   return {clubs:new Set(fixtures.map(g=>g.club)).size,games:new Set(fixtures.map(g=>g.id)).size,sides:fixtures.length,players,groups};
  });
  console.log('GAME_RATINGS_VERIFIED',JSON.stringify(report));
  const club=await page.evaluate(()=>fixtures.find(f=>fixtures.filter(g=>f.club===g.club).length>1).club);
  await page.selectOption('#club',club);
  const id=await page.locator('#game option').nth(1).getAttribute('value');
  await page.selectOption('#game',id);
  await page.selectOption('#size','2');await page.click('#lang');
  assert.equal(await page.inputValue('#game'),id);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.selectOption('#inc',{index:1});await page.selectOption('#exc',{index:1});
  assert.ok(await page.isDisabled('#csv'));
  await page.selectOption('#inc','');await page.selectOption('#exc','');
  await page.fill('#min','1');
  assert.ok(await page.evaluate(()=>visible.length&&visible.every(r=>r[5]>=1&&r[6]>=1)));
  await page.selectOption('#size','0');
  const dl=page.waitForEvent('download');await page.click('#csv');
  const csv=fs.readFileSync(await (await dl).path(),'utf8').trim().split(/\r?\n/);
  assert.equal(csv.length,1+await page.locator('#rows tr').count());
  assert.ok(csv[1].includes(id)&&csv[1].includes('ON/OFF'));
  assert.deepEqual(errors,[]);
  await page.route('**/full-game-ratings.html*',async route=>{
   const r=await route.fetch();
   await route.fulfill({response:r,body:(await r.text()).replace(/ScheduleKey=\d+/,'ScheduleKey=0')});
  });
  await page.reload({waitUntil:'networkidle'});
  assert.match(await page.innerText('#status'),/Data mismatch/);
  assert.ok(await page.isDisabled('#csv'));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
