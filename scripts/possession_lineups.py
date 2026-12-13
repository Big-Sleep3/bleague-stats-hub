"""Attribute normalized possession endings to explicit on-court snapshots.

This is an end-of-possession convention, not fractional possession allocation.
Reject missing or ambiguous snapshots rather than guessing substitutions.
"""
from collections import Counter
from scripts.possession_core import possessions

def attribute(events, snapshots):
    totals={"home":Counter(),"away":Counter()}
    for p in possessions(events):
        snap=snapshots.get(p["end"])
        if not snap or set(snap)!={"home","away"}:
            raise ValueError("Missing ending lineup")
        h,a=(tuple(sorted(snap[s])) for s in ("home","away"))
        if len(h)!=5 or len(a)!=5 or len(set(h+a))!=10:
            raise ValueError("Invalid ending lineup")
        for side,players in (("home",h),("away",a)):
            totals[side][(players,"off" if side==p["side"] else "def")]+=1
    return totals

def ratings(totals, points):
    """Points must use the same ending-lineup convention as possessions."""
    result={}
    for side in ("home","away"):
        result[side]={}
        for players in {key[0] for key in totals[side]}:
            off=totals[side].get((players,"off"),0)
            defense=totals[side].get((players,"def"),0)
            p=points[side].get(players)
            if p is None:raise ValueError("Missing aligned points")
            o=100*p["pts"]/off if off else None
            d=100*p["opp_pts"]/defense if defense else None
            result[side][players]={"off_poss":off,"def_poss":defense,"off_rtg":o,"def_rtg":d,"net_rtg":o-d if o is not None and d is not None else None}
    return result

def aligned_points(events,snapshots):
    result={"home":{},"away":{}}
    attribute(events,snapshots)  # validate all ending snapshots
    for p in possessions(events):
        for side in ("home","away"):
            players=tuple(sorted(snapshots[p["end"]][side]))
            row=result[side].setdefault(players,{"pts":0,"opp_pts":0})
            row["pts" if side==p["side"] else "opp_pts"]+=p["points"]
    return result

def reconcile(events,snapshots,official_points):
    """Check conservation under ending-lineup attribution; diagnostic only."""
    ps=possessions(events)
    totals=attribute(events,snapshots)
    points=aligned_points(events,snapshots)
    for side in ("home","away"):
        other="away" if side=="home" else "home"
        for kind,owner in (("off",side),("def",other)):
            actual=sum(v for (_,k),v in totals[side].items() if k==kind)
            expected=sum(p["side"]==owner for p in ps)
            if actual!=expected:raise ValueError("Possession conservation failed")
        for field,owner in (("pts",side),("opp_pts",other)):
            if sum(r[field] for r in points[side].values())!=official_points[owner]:
                raise ValueError("Point conservation failed")
    return ratings(totals,points)

def attribution_diagnostics(events,snapshots,actual_lineups):
    """Compare ending-lineup points with actual on-court scoring, without publishing."""
    aligned=aligned_points(events,snapshots)
    result={}
    for side in ("home","away"):
        actual={tuple(sorted(r["players"])):r for r in actual_lineups[side]}
        rows=[]
        for players in sorted(set(actual)|set(aligned[side])):
            a=actual.get(players,{})
            b=aligned[side].get(players,{})
            delta={k:b.get(k,0)-a.get(k,0) for k in ("pts","opp_pts")}
            if any(delta.values()):
                rows.append({"players":list(players),"delta":delta})
        result[side]={"affected_lineups":len(rows),"differences":rows,
                      "net_delta":{k:sum(r["delta"][k] for r in rows) for k in ("pts","opp_pts")}}
    return {"sides":result,"publishable":False}
