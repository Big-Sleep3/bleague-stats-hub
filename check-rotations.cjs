const {rotationTable,unitStats}=require('./rotation-table.js'),assert=require('node:assert/strict');
const data=require('./substitutions/index.json'),box=require('./data/defense-games.json').games;
let sides=0,units=0,plays=0;const missing=new Set(),names=require('./contracts/profiles.json').profiles;
assert.deepEqual(data.games.map(g=>g.id).sort(),Object.keys(box).sort());
for(const game of data.games){
 if(game.scope==='blocked')continue;
 const pack=require('./substitutions/'+game.date.slice(0,7)+'.json');
 assert.equal(pack.digest,data.digest);
 const {segments,changes}=rotationTable(game,pack.records[game.id]);
 plays+=changes.length;
 for(const s of [0,1]){
  sides++;
  const [pf,pa]=s?[game.pts[1],game.pts[0]]:game.pts;
  assert.equal(pf,box[game.id][s?'away':'home'].box.PTS);
  assert.equal(changes.filter(c=>c.s===s).reduce((v,c)=>v+c.out.length,0),game.net_changes[s]);
  for(const seg of segments)for(const pid of seg.units[s])if(!names[pid]&&!['12607','32952'].includes(pid))missing.add(pid);
  const held=game.alerts?.some(a=>a.sides.includes(s));
  for(const [size,factor] of [[2,10],[3,10],[4,5],[5,1],[0,new Set(segments.flatMap(r=>r.units[s])).size]]){
   const rows=unitStats(segments,s,size,'','');units+=rows.length;
   for(const [k,v] of Object.entries({pf,pa,sec:2400+(game.periods-4)*300,pm:pf-pa})){
    if(!held||k==='sec')assert.equal(rows.reduce((n,row)=>n+row[k],0),v*factor);
    if(held&&k!=='sec'){
     const clean=segments.filter(r=>!game.alerts.some(a=>a.sides.includes(s)&&a.q===r.q));
     const expected=clean.reduce((sum,r)=>sum+(k==='pf'?r.points[s]:k==='pa'?r.points[1-s]:r.points[s]-r.points[1-s]),0);
     const sub=unitStats(clean,s,size,'','');
     assert.equal(sub.reduce((n,row)=>n+row[k],0),expected*(size?factor:new Set(clean.flatMap(r=>r.units[s])).size));
    }
   }
  }
 }
}
console.log({sides,units,plays,missing:[...missing]});
