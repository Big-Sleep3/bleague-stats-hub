"""Non-public possession-ending pace with full, exactly reconciled exposure.
A possession that crosses substitutions belongs to the lineup at its end.
This differs from stable-sample RTG and must never share its numerator.
"""
from collections import Counter
from itertools import combinations
from possession_core import possessions

SCOPE="possession_end_attributed_per40_exact_clock_reference"
SIDES=("home","away")

def rate(seconds,off,defense):
    return 1200*(off+defense)/seconds if seconds else None

def pace_reference(events,snap,verified,expected):
    if verified.get("exact_box_match") is not True or verified.get("exact_period_match") is not True:
        raise ValueError("PACE requires exact exposure")
    lengths=verified["lengths"]
    if not lengths or any(type(t) is not int or t<=0 for t in lengths):
        raise ValueError("Invalid period length")
    duration=sum(lengths)
    ps=possessions(events)
    if Counter(p["side"] for p in ps)!=Counter(expected):
        raise ValueError("PACE possession reconciliation failed")
    output={}
    for s in SIDES:
        time={}
        for r in verified["lineups"][s]:
            key=tuple(sorted(map(str,r["players"])))
            seconds=r["seconds"]
            if len(key)!=5 or len(set(key))!=5 or key in time or type(seconds) is not int or seconds<0:
                raise ValueError("Invalid PACE exposure row")
            time[key]=seconds
        if sum(time.values())!=duration:raise ValueError("PACE duration mismatch")
        counts={}
        for p in ps:
            key=tuple(sorted(map(str,snap[p["end"]][s])))
            if len(key)!=5 or len(set(key))!=5:raise ValueError("Invalid end lineup")
            if key not in time or not time[key]:
                raise ValueError("Possession end assigned to zero or unavailable exposure")
            b=counts.setdefault(key,Counter())
            b["off_poss" if p["side"]==s else "def_poss"]+=1
        output[s]=[]
        for key,seconds in sorted(time.items()):
            if not seconds:continue
            b=counts.get(key,Counter())
            o,d=b["off_poss"],b["def_poss"]
            output[s].append(dict(players=list(key),seconds=seconds,off_poss=o,def_poss=d,
                                  pace_per40=rate(seconds,o,d)))
        if sum(r["off_poss"] for r in output[s])!=expected[s] or sum(r["def_poss"] for r in output[s])!=expected["away" if s=="home" else "home"]:
            raise ValueError("PACE side conservation failed")
    return dict(scope=SCOPE,publishable=False,game_id=str(verified["game_id"]),clubs=verified["clubs"],lineups=output,
                duration_seconds=duration,possessions=dict(expected))

def aggregate_pace(games):
    buckets={}
    seen=set()
    for g in games:
        gid=str(g["game_id"])
        if gid in seen or g.get("scope")!=SCOPE or g.get("publishable") is not False:raise ValueError("Invalid PACE provenance")
        seen.add(gid)
        for s in SIDES:
            for r in g["lineups"][s]:
                for n in (2,3,4,5):
                    for key in combinations(r["players"],n):
                        b=buckets.setdefault((g["clubs"][s],key),dict(games=set(),seconds=0,off_poss=0,def_poss=0))
                        b["games"].add(gid)
                        for k in ("seconds","off_poss","def_poss"):b[k]+=r[k]
    rows=[]
    for (club,key),b in sorted(buckets.items()):
        rows.append(dict(b,club=club,players=list(key),size=len(key),games=sorted(b["games"]),
                         pace_per40=rate(b["seconds"],b["off_poss"],b["def_poss"])))
    return dict(publishable=False,scope=SCOPE,games=sorted(seen),rows=rows)
