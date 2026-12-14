"""Attribute normalized possession endings to explicit on-court snapshots.

This is an end-of-possession convention, not fractional possession allocation.
Reject missing or ambiguous snapshots rather than guessing substitutions.
"""
from collections import Counter
if __package__:
    from .possession_core import possessions
else:
    from possession_core import possessions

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

def substitution_diagnostics(events,snapshots):
    """Identify possessions with changing lineups at normalized event boundaries.
    Requires snapshots at every event; does not infer unobserved substitutions.
    """
    ps=possessions(events)
    ends={p["end"] for p in ps}
    active=None
    changed={"home":False,"away":False}
    counts={"home":0,"away":0,"either":0,"total":len(ps)}
    for e in events:
        if e["kind"]=="start":
            active=None
            changed={"home":False,"away":False}
        if e["kind"]=="period_end" and e["id"] not in ends:
            continue
        snap=snapshots.get(e["id"])
        if not snap or set(snap)!={"home","away"}:
            raise ValueError("Missing event lineup snapshot")
        current={s:tuple(sorted(snap[s])) for s in ("home","away")}
        if any(len(v)!=5 for v in current.values()) or len(set(current["home"]+current["away"]))!=10:
            raise ValueError("Invalid event lineup snapshot")
        if active is not None:
            for s in changed:changed[s]|=current[s]!=active[s]
        active=current
        if e["id"] in ends:
            for s in changed:counts[s]+=int(changed[s])
            counts["either"]+=int(any(changed.values()))
            active=None
    return {"counts":counts,"publishable":False}

def stable_possession_totals(events,snapshots):
    """Diagnostic counts restricted to possessions with unchanged event snapshots."""
    substitution_diagnostics(events,snapshots)
    ends={p["end"]:p for p in possessions(events)}
    totals={"home":Counter(),"away":Counter()}
    seen={"home":set(),"away":set()}
    excluded=0
    for e in events:
        if e["kind"]=="start":seen={"home":set(),"away":set()}
        if e["kind"]=="period_end" and e["id"] not in ends:continue
        for side in seen:seen[side].add(tuple(sorted(snapshots[e["id"]][side])))
        if e["id"] in ends:
            p=ends[e["id"]]
            if any(len(v)!=1 for v in seen.values()):excluded+=1
            else:
                for side in seen:
                    players=next(iter(seen[side]))
                    totals[side][(players,"off" if side==p["side"] else "def")]+=1
    return totals,excluded
