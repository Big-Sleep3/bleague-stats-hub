"""Audit zero-clock possession endings separately from the strict PACE product.

Do not redistribute events, assume elapsed time, or promote these rows.
A lineup can exist at a dead-ball event yet have zero integer-clock seconds.
A zero-clock bucket may also expose a reconstruction/chronology discrepancy.
"""
from collections import Counter
from possession_core import possessions

SCOPE="exact_clock_zero_exposure_possession_end_diagnostic"
SIDES=("home","away")

def zero_clock_evidence(events,snap,verified,expected):
    if not verified.get("exact_box_match") or not verified.get("exact_period_match"):
        raise ValueError("Requires exact rotation")
    ps=possessions(events)
    if Counter(p["side"] for p in ps)!=Counter(expected):
        raise ValueError("Possession count mismatch")
    by_id={e["id"]:e for e in events}
    if len(by_id)!=len(events):raise ValueError("Duplicate event ID")
    out={}
    for side in SIDES:
        time={tuple(sorted(map(str,r["players"]))):r["seconds"] for r in verified["lineups"][side]}
        if len(time)!=len(verified["lineups"][side]) or sum(time.values())!=sum(verified["lengths"]):
            raise ValueError("Clock exposure mismatch")
        excluded=[]
        positive=Counter()
        for p in ps:
            key=tuple(sorted(map(str,snap[p["end"]][side])))
            if len(key)!=5 or len(set(key))!=5:raise ValueError("Invalid lineup identity")
            if time.get(key,0)>0:
                positive[p["side"]]+=1
                continue
            event=by_id[p["end"]]
            excluded.append(dict(players=list(key),possession_side=p["side"],event_kind=event["kind"],
                source_index=event.get("source_index"),period=event.get("period"),clock=event.get("clock"),
                points=p["points"],known_zero=key in time))
        if sum(positive.values())+len(excluded)!=len(ps):raise ValueError("Ending count mismatch")
        out[side]=dict(positive_endings=dict(positive),unallocated_endings=excluded,
            unallocated_count=len(excluded),zero_clock_count=sum(x["known_zero"] for x in excluded),
            absent_lineup_count=sum(not x["known_zero"] for x in excluded))
    return dict(game_id=str(verified["game_id"]),scope=SCOPE,publishable=False,clubs=verified["clubs"],
        total=len(ps),sides=out)


FT_SCOPE="exact_clock_end_attribution_with_zero_second_ft_buckets_reference"

def ft_bucket_reference(events,snap,verified,expected):
    """Keep verified FT endings with zero elapsed integer-clock exposure.
    Reject unknown lineups and all other zero-clock endings. Rates are null
    when exposure is zero, not zero or infinite. Group rates use raw counts.
    """
    evidence=zero_clock_evidence(events,snap,verified,expected)
    for side in SIDES:
        for row in evidence["sides"][side]["unallocated_endings"]:
            if not row["known_zero"] or row["event_kind"]!="ft_made":
                raise ValueError("Unresolved non-FT or unknown zero-clock ending")
    ps=possessions(events)
    output={}
    for side in SIDES:
        rows={tuple(sorted(map(str,r["players"]))):dict(seconds=r["seconds"],off_poss=0,def_poss=0,zero_clock_ft_endings=0) for r in verified["lineups"][side]}
        for p in ps:
            key=tuple(sorted(map(str,snap[p["end"]][side])))
            if key not in rows:raise ValueError("Unknown end lineup")
            row=rows[key]
            row["off_poss" if p["side"]==side else "def_poss"]+=1
            if not row["seconds"]:row["zero_clock_ft_endings"]+=1
        output[side]=[]
        for key,row in sorted(rows.items()):
            n=row["off_poss"]+row["def_poss"]
            if not row["seconds"] and not n:continue
            output[side].append(dict(players=list(key),**row,pace_per40=1200*n/row["seconds"] if row["seconds"] else None))
        if sum(r["seconds"] for r in output[side])!=sum(verified["lengths"]):
            raise ValueError("Exposure conservation failed")
        if sum(r["off_poss"] for r in output[side])!=expected[side] or sum(r["def_poss"] for r in output[side])!=expected["away" if side=="home" else "home"]:
            raise ValueError("Possession conservation failed")
        if sum(r["zero_clock_ft_endings"] for r in output[side])!=evidence["sides"][side]["unallocated_count"]:
            raise ValueError("Zero-clock conservation failed")
    return dict(scope=FT_SCOPE,publishable=False,game_id=evidence["game_id"],clubs=evidence["clubs"],
                lineups=output,duration_seconds=sum(verified["lengths"]),possessions=dict(expected))

def aggregate_ft_buckets(games):
    from itertools import combinations
    buckets={}
    seen=set()
    for g in games:
        gid=str(g["game_id"])
        if g.get("scope")!=FT_SCOPE or g.get("publishable") is not False or gid in seen:
            raise ValueError("Invalid FT-bucket provenance")
        seen.add(gid)
        for side in SIDES:
            for row in g["lineups"][side]:
                for n in (2,3,4,5):
                    for key in combinations(row["players"],n):
                        b=buckets.setdefault((g["clubs"][side],key),dict(games=set(),seconds=0,off_poss=0,def_poss=0,zero_clock_ft_endings=0))
                        b["games"].add(gid)
                        for k in ("seconds","off_poss","def_poss","zero_clock_ft_endings"):b[k]+=row[k]
    rows=[]
    for (club,key),b in sorted(buckets.items()):
        seconds=b["seconds"];n=b["off_poss"]+b["def_poss"]
        rows.append(dict(b,club=club,players=list(key),size=len(key),games=sorted(b["games"]),
                         pace_per40=1200*n/seconds if seconds else None))
    return dict(scope=FT_SCOPE,publishable=False,games=sorted(seen),rows=rows)
