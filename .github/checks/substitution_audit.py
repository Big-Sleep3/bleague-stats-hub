"""Full-season substitution trace from official PBP. No imputed changes or POSS."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
import json,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
from tts_probe import fetch_v2,clock_seconds,integer,team_side
from lineup_adapter import normalize
from lineup_core import reconstruct
from rotation_core import rotation
from lineup_reference_refresh_gate import inventory

SIDES=('home','away')
DEST=ROOT/'substitutions'
def check(ok,msg):
    if not ok:raise ValueError(msg)

def inspect_game(g,raw):
    check(str(raw['Game']['ScheduleKey'])==str(g['game_id']),'identity')
    rows=raw['PlayByPlays']
    starters,events=normalize(raw)
    periods=max(integer(r['Period']) for r in rows)
    lengths=[600]*4+[300]*(periods-4)
    check(periods>=4 and {e['period'] for e in events if e['kind']=='marker'}==set(range(1,periods+1)),'period coverage')
    rot=rotation(starters,events,lengths,{s:{} for s in SIDES})
    # Raw exposure and scoreboard must conserve independently of BOX clock rounding.
    observed={s:{pid:sum(b-a for _,a,b in spans) for pid,spans in rot['intervals'][s].items()} for s in SIDES}
    reconstruct(starters,events,lengths,observed,{s:g[s]['box']['PTS'] for s in SIDES})
    trace=[]
    for e in events:
        if e['kind']=='marker':continue
        trace.append([e['period'],e['clock'],SIDES.index(e['side']),e['out'],e['in']] if e['kind']=='sub'
                     else [e['period'],e['clock'],SIDES.index(e['side']),e['points']])
    deltas=[];counts=[];batch=[]
    for i,s in enumerate(SIDES):
        box=defaultdict(dict)
        for r in raw[s.title()+'Boxscores']:
            q=r.get('PeriodCategory')
            if q not in range(1,periods+1) or not r.get('PlayerID'):continue
            pid=str(r['PlayerID'])
            t=0 if r['PlayTime']=='DNP' else clock_seconds(r['PlayTime'])
            check(t is not None and pid not in box[q],'period BOX')
            box[q][pid]=t
        check(set(box)==set(range(1,periods+1)),'missing BOX period')
        for q,target in sorted(box.items()):
            actual=Counter()
            for pid,spans in rot['intervals'][s].items():
                for period,a,b in spans:
                    if period==q:actual[pid]+=b-a
            diff={pid:actual[pid]-target.get(pid,0) for pid in sorted(set(target)|set(actual)) if actual[pid]!=target.get(pid,0)}
            if diff:deltas.append([i,q,diff])
        incoming=sum(team_side(r)==s and integer(r['ActionCD1'])==86 for r in rows)
        outgoing=sum(team_side(r)==s and integer(r['ActionCD1'])==87 for r in rows)
        check(incoming==outgoing+5 and incoming>=5,'unpaired substitutions')
        counts.append(outgoing)
        batch.append(sum(len(e[3]) for e in trace if e[2]==i and len(e)==5))
    maximum=max((abs(v) for _,_,d in deltas for v in d.values()),default=0)
    scope='review' if maximum>1 else 'unbalanced' if any(sum(d.values()) for _,_,d in deltas) else 'near' if maximum else 'exact'
    return dict(scope=scope,counts=counts,net_changes=batch,starters=[starters[s] for s in SIDES],events=trace,periods=periods,deltas=deltas)

def process(g):
    gid=str(g['game_id'])
    result=dict(id=gid,date=g['date'],teams=[g[s+'_abbr'] for s in SIDES],pts=[g[s]['box']['PTS'] for s in SIDES])
    for attempt in range(3):
        try:
            raw=fetch_v2(gid)
            break
        except Exception:
            if attempt==2:raise
            time.sleep(2+attempt*3)
    try:result.update(inspect_game(g,raw))
    except Exception as e:
        # Log the exact failed event and substitution rows separately from transport failures.
        result.update(scope='blocked',reason=str(e)[:500])
        changes=[[r.get('Period'),r.get('RestTime'),r.get('No'),team_side(r),r.get('ActionCD1'),r.get('PlayerID1')] for r in raw['PlayByPlays'] if integer(r.get('ActionCD1')) in (86,87)]
        print('BLOCKED',gid,str(e)[:500],json.dumps(changes,separators=(',',':')),flush=True)
    if result['scope']=='review':
        print('REVIEW',gid,result['teams'],result['deltas'],[e for e in result['events'] if len(e)==5 and any(side==e[2] and q==e[0] and any(abs(d.get(pid,0))>1 for pid in e[3]+e[4]) for side,q,d in result['deltas'])],flush=True)
    return result

def main():
    data=json.loads((ROOT/'data/defense-games.json').read_text())
    ids,digest=inventory(data)
    file=DEST/'index.json'
    prior=json.loads(file.read_text()) if file.exists() else {}
    if '--changed-only' in sys.argv and prior.get('digest')==digest:
        print('Unchanged BOX inventory');return
    DEST.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        games=list(pool.map(process,sorted(data['games'].values(),key=lambda g:(g['date'],str(g['game_id'])),reverse=True)))
    check({g['id'] for g in games}==ids and len(games)==len(ids),'game inventory')
    previous={g['id'] for g in prior.get('games',[]) if g['scope']!='blocked'}
    check(previous<={g['id'] for g in games if g['scope']!='blocked'},'coverage regression')
    counts=Counter(g['scope'] for g in games)
    print('SUBSTITUTION_AUDIT',len(games),dict(counts),'OUT',sum(sum(g.get('counts',[])) for g in games))
    check(counts['blocked']<len(games)*.1,'excessive blocked games')
    def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n')
    groups=defaultdict(dict)
    for g in games:
        if 'events' in g:
            groups[g['date'][:7]][g['id']]=dict(events=g.pop('events'),starters=g.pop('starters'))
    for month,group in groups.items():write(DEST/(month+'.json'),dict(digest=digest,records=group))
    write(file,dict(digest=digest,games=games))
if __name__=='__main__':main()
