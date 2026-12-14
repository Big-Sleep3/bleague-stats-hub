"""Independently reconstruct raw integer-clock exposure and a zero-second
offensive-foul turnover. Preserve it as separate evidence, never infer time.
"""
from collections import defaultdict
from possession_adapter import normalize
from possession_snapshots import snapshots
from possession_core import possessions
from lineup_pace_zero_clock import zero_clock_evidence
from tts_probe import clock_seconds
from lineup_pace_reference import rate

SCOPE="exact_clock_zero_second_offensive_foul_reference"

def audit(raw,verified,expected):
    rows=raw["PlayByPlays"]
    sides=("home","away")
    active={s:set() for s in sides}
    totals={s:defaultdict(lambda:dict(seconds=0,pts=0,opp_pts=0)) for s in sides}
    lengths=verified["lengths"]
    period=1;clock=lengths[0]
    # The feed event number is an identifier, not a monotone clock.
    # Require raw clock order and independent exposure/scoring equality.
    def accrue(dt):
        if dt<0:raise ValueError("Clock regression")
        if dt:
            if any(len(active[s])!=5 for s in sides) or active["home"]&active["away"]:raise ValueError("Invalid clock lineup")
            for s in sides:totals[s][tuple(sorted(active[s]))]["seconds"]+=dt
    for row in rows:
        p=int(row["Period"]);t=clock_seconds(row["RestTime"]);c=int(row["ActionCD1"])
        if p==period+1:
            accrue(clock);period=p;clock=lengths[p-1]
        if p!=period or t is None or t>clock:raise ValueError("Invalid chronology")
        accrue(clock-t);clock=t
        s={1:"home",2:"away"}.get(int(row.get("HomeAway") or 0))
        player=str(row.get("PlayerID1") or "")
        if c in (86,87):
            if not s or not player:raise ValueError("Invalid player")
            if c==86:
                if player in active[s]:raise ValueError("Duplicate entry")
                active[s].add(player)
            else:
                if player not in active[s]:raise ValueError("Invalid exit")
                active[s].remove(player)
        elif c in (1,3,4,7,13,17):
            if not s or any(len(active[x])!=5 for x in sides) or active["home"]&active["away"]:raise ValueError("Invalid event lineup")
            pts={1:3,3:2,4:2,7:1}.get(c,0)
            if pts and player not in active[s]:raise ValueError("Scorer not active")
            for x in sides:totals[x][tuple(sorted(active[x]))]["pts" if x==s else "opp_pts"]+=pts
    accrue(clock)
    if period!=len(lengths):raise ValueError("Incomplete game")
    for s in sides:
        a={k:v for k,v in totals[s].items() if any(v.values())}
        b={tuple(sorted(map(str,r["players"]))):{k:r[k] for k in ("seconds","pts","opp_pts")} for r in verified["lineups"][s] if r["seconds"] or r["pts"] or r["opp_pts"]}
        if a!=b:raise ValueError("Independent exposure or scoring mismatch")
    events=normalize(rows);snap=snapshots(rows,events)
    evidence=zero_clock_evidence(events,snap,verified,expected)
    unresolved=[(s,r) for s in sides for r in evidence["sides"][s]["unallocated_endings"]]
    if len(unresolved)!=1:raise ValueError("Requires single documented zero-clock ending")
    s,e=unresolved[0];i=e["source_index"]
    r=rows[i];prior=rows[i-1]
    if e["event_kind"]!="turnover" or e["known_zero"] or int(r["ActionCD1"])!=13 or int(prior["ActionCD1"])!=23 or str(prior.get("PlayerID1"))!=str(r.get("PlayerID1")) or int(prior["HomeAway"])!=int(r["HomeAway"]) or prior["Period"]!=r["Period"] or prior["RestTime"]!=r["RestTime"] or "オフェンスファウル" not in prior.get("PlayText",""):
        raise ValueError("Unverified offensive-foul ending")
    key=tuple(e["players"])
    if key not in totals[s] or any(totals[s][key].values()) or str(r["PlayerID1"]) not in key:
        raise ValueError("No independent zero-time event bucket")
    output={}
    for side in sides:
        b={k:dict(seconds=v["seconds"],off_poss=0,def_poss=0,zero_clock_tov_endings=0) for k,v in totals[side].items()}
        for p in possessions(events):
            k=tuple(sorted(map(str,snap[p["end"]][side])))
            if k not in b:raise ValueError("Unknown end lineup")
            row=b[k]
            row["off_poss" if side==p["side"] else "def_poss"]+=1
            if not row["seconds"]:
                if side!=s or k!=key or p["end"]!=next(ev["id"] for ev in events if ev["source_index"]==i and ev["kind"]=="turnover"):raise ValueError("Unexpected zero-time ending")
                row["zero_clock_tov_endings"]+=1
        output[side]=[dict(players=list(k),**v,pace_per40=rate(v["seconds"],v["off_poss"],v["def_poss"])) for k,v in b.items() if v["seconds"] or v["off_poss"] or v["def_poss"]]
        if sum(v["seconds"] for v in output[side])!=sum(lengths) or sum(v["off_poss"] for v in output[side])!=expected[side] or sum(v["def_poss"] for v in output[side])!=expected["away" if side=="home" else "home"]:raise ValueError("Conservation mismatch")
    return dict(scope=SCOPE,publishable=False,game_id=str(verified["game_id"]),clubs=verified["clubs"],lineups=output,zero_clock_endings=1)

def aggregate_tov_buckets(games):
    from itertools import combinations
    seen=set(); buckets={}
    for g in games:
        gid=str(g["game_id"])
        if g.get("scope")!=SCOPE or g.get("publishable") is not False or gid in seen:
            raise ValueError("Invalid TOV-bucket provenance")
        seen.add(gid)
        for side in ("home","away"):
            for row in g["lineups"][side]:
                for n in (2,3,4,5):
                    for key in combinations(row["players"],n):
                        b=buckets.setdefault((g["clubs"][side],key),dict(games=set(),seconds=0,off_poss=0,def_poss=0,zero_clock_tov_endings=0))
                        b["games"].add(gid)
                        for k in ("seconds","off_poss","def_poss","zero_clock_tov_endings"):b[k]+=row[k]
    rows=[dict(b,club=club,players=list(key),size=len(key),games=sorted(b["games"]),pace_per40=rate(b["seconds"],b["off_poss"],b["def_poss"])) for (club,key),b in sorted(buckets.items())]
    return dict(scope=SCOPE,publishable=False,games=sorted(seen),rows=rows)
