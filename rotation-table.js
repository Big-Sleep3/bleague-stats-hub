// Event order is preserved even for multiple dead-ball changes at one timestamp.
function rotationTable(game,record){
 const assert=x=>{if(!x)throw Error('Invalid substitution timeline '+game.id)};
 const active=record.starters.map(a=>new Set(a));
 const start=q=>q<=4?600:300, changes=[],segments=[],scores=[0,0];
 let q=1,t=600;
 function valid(){
  assert(active.length===2&&active.every(a=>a.size===5)&&new Set(active.flatMap(a=>[...a])).size===10);
 }
 function segment(sec,home=0,away=0){
  assert(Number.isInteger(sec)&&sec>=0);
  if(sec||home||away)segments.push({q,units:active.map(a=>[...a].sort()),sec,points:[home,away]});
 }
 valid();
 for(const row of record.events){
  const [period,clock,s,x,y]=row;
  assert(Number.isInteger(period)&&period>=q&&period<=game.periods&&(s===0||s===1));
  while(q<period){segment(t);t=start(++q)}
  assert(Number.isInteger(clock)&&clock>=0&&clock<=t);
  segment(t-clock);t=clock;
  if(row.length===5){
   assert(x.length===y.length&&x.length);
   for(const p of x)assert(active[s].delete(p));
   for(const p of y){assert(!active[s].has(p));active[s].add(p)}
   valid();
   changes.push({q,t,s,out:x,inc:y,five:[...active[s]].sort(),score:scores.join('–')});
  }else{
   assert(row.length===4&&[1,2,3].includes(x));
   scores[s]+=x;
   segment(0,s===0?x:0,s===1?x:0);
  }
 }
 while(q<=game.periods){segment(t);t=start(++q)}
 if(game.alerts?.length){
  assert(record.shots?.length&&scores.every(v=>v===0));
  for(const [period,clock,team,points,units] of record.shots){
   assert([1,2,3].includes(points)&&[0,1].includes(team));
   for(const i of [0,1]){
    if(units[i]===null){
     assert(game.alerts.some(a=>a.q===period&&a.clock===clock&&a.sides.includes(i)));

    }else assert(units[i].length===5&&new Set(units[i]).size===5);
   }
   scores[team]+=points;
   segments.push({q:period,units:units.map(u=>u||[]),sec:0,points:team?[0,points]:[points,0]});
  }
  for(const c of changes)c.score='—';
 }
 assert(scores.every((v,i)=>v===game.pts[i]));
 assert(segments.reduce((a,r)=>a+r.sec,0)===2400+300*(game.periods-4));
 return {segments,changes};
}
function unitStats(segments,side,size,include,exclude){
 const keys=new Set(segments.flatMap(r=>r.units[side])),groups=new Map();
 function add(players,mode,r){
  const key=JSON.stringify([players,mode]);
  if(!groups.has(key))groups.set(key,{players,mode,sec:0,pf:0,pa:0});
  const a=groups.get(key);a.sec+=r.sec;a.pf+=r.points[side];a.pa+=r.points[1-side];
 }
 for(const r of segments){
  const five=r.units[side];
  if(!five.length)continue;
  if((include&&!five.includes(include))||(exclude&&five.includes(exclude)))continue;
  if(!size){for(const p of keys)add([p],five.includes(p)?'ON':'OFF',r);continue}
  function pick(ids,index){
   if(ids.length===size){add(ids,'',r);return}
   for(let i=index;i<=5-size+ids.length;i++)pick([...ids,five[i]],i+1);
  }
  pick([],0);
 }
 return [...groups.values()].map(r=>({...r,pm:r.pf-r.pa}));
}
if(typeof module!=='undefined')module.exports={rotationTable,unitStats};
