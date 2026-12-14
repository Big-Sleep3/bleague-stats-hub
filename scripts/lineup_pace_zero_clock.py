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
