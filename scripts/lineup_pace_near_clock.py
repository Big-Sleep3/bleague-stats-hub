"""Conservative, non-official PACE using unmodified near-clock exposure.

This is not exact-clock PACE. Each player's per-period clock difference
must be at most one second and the official team period totals balanced.
Both independent scoring mappings and the full BOX-count check must pass.
A possession is attributed at its end, not its start. A known zero-time
lineup may retain a made-FT ending; unknown or other zero-time endings
are rejected rather than silently discarded or reallocated.
"""
from collections import Counter
from itertools import combinations
from possession_core import possessions
from lineup_pace_reference import rate

SCOPE="near_clock_end_attribution_reference"
UNBALANCED_SCOPE="unbalanced_box_clock_end_attribution_reference"
REPAIRED_SCOPE="repaired_chronology_near_clock_end_attribution_reference"
PARTIAL_SCOPE="clean_period_end_attribution_pace_reference"
SIDES=("home","away")
REQUIRED_GATES={"box_counts","near_clock_rotation","raw_clock_scoring_match",
                "normalized_clock_scoring_match","no_chronology_repairs","club_ids"}

def near_pace(events,snap,ref,expected,gates):
    if not REQUIRED_GATES<=set(gates) or not all(gates[k] is True for k in REQUIRED_GATES):
        raise ValueError("Near-clock scoring and BOX gates failed")
    if ref.get("publishable") is not False or ref.get("clock_basis")!="unmodified_official_pbp_integer_clock" or ref.get("exact_period_match") is not False:
        raise ValueError("Invalid near-clock provenance")
    diffs=ref["period_seconds_delta"]
    if set(diffs)!=set(SIDES):raise ValueError("Missing clock deltas")
    quarters=[q for side in SIDES for q in diffs[side].values()]
    if not quarters or not all(sum(q.values())==0 and all(type(v) is int and abs(v)<=1 for v in q.values()) for q in quarters):
        raise ValueError("Unbalanced or out-of-tolerance clock")
    return clock_pace(events,snap,ref,expected,SCOPE)

def unbalanced_pace(events,snap,ref,expected,gates):
    required=(REQUIRED_GATES-{"near_clock_rotation"})|{"unbalanced_clock"}
    if not required<=set(gates) or not all(gates[k] is True for k in required):raise ValueError("Unbalanced clock scoring and BOX gates failed")
    if ref.get("publishable") is not False or ref.get("scope")!="unbalanced_official_box_clock_reference_only" or ref.get("clock_basis")!="unmodified_official_pbp_integer_clock" or ref.get("exact_period_match") is not False:raise ValueError("Invalid unbalanced provenance")
    diffs=ref["period_seconds_delta"]; diagnostics=ref["box_clock_diagnostics"]
    if set(diffs)!=set(SIDES) or set(diagnostics)!=set(SIDES):raise ValueError("Missing clock deltas")
    qs=[q for side in SIDES for q in diagnostics[side].values()]
    if not qs or not any(q["official_team_delta"]!=0 for q in qs):raise ValueError("No unbalanced BOX period")
    for side in SIDES:
        for period,q in diagnostics[side].items():
            diff=diffs[side].get(period,{})
            if not all(type(v) is int and abs(v)<=1 for v in diff.values()) or max((abs(v) for v in diff.values()),default=0)!=q["max_player_delta"] or sum(diff.values())!=-q["official_team_delta"]:raise ValueError("Unbalanced delta reconciliation failed")
    return clock_pace(events,snap,ref,expected,UNBALANCED_SCOPE)

def repaired_pace(events,snap,ref,expected,gates):
    required={"box_counts","near_clock_rotation","independent_period_scoring_match","normalized_clock_scoring_match","documented_repair_conservation","club_ids"}
    if not required<=set(gates) or not all(gates[k] is True for k in required):
        raise ValueError("Repaired chronology scoring and BOX gates failed")
    if ref.get("publishable") is not False or ref.get("clock_basis")!="unmodified_official_pbp_integer_clock" or ref.get("exact_period_match") is not False:
        raise ValueError("Invalid repaired clock provenance")
    diffs=ref["period_seconds_delta"]
    if set(diffs)!=set(SIDES):raise ValueError("Missing clock deltas")
    quarters=[q for side in SIDES for q in diffs[side].values()]
    if not quarters or not all(sum(q.values())==0 and all(type(v) is int and abs(v)<=1 for v in q.values()) for q in quarters):
        raise ValueError("Unbalanced or out-of-tolerance clock")
    return clock_pace(events,snap,ref,expected,REPAIRED_SCOPE)

def clock_pace(events,snap,ref,expected,scope):
    lengths=ref["lengths"]
    if scope==PARTIAL_SCOPE:
        if lengths not in ([600],[300]):raise ValueError("Invalid single-period length")
    elif len(lengths)<4 or lengths[:4]!=[600]*4 or any(v!=300 for v in lengths[4:]):
        raise ValueError("Invalid game period lengths")
    duration=sum(lengths)
    ps=possessions(events)
    if Counter(p["side"] for p in ps)!=Counter(expected):raise ValueError("POSS reconciliation failed")
    by_id={e["id"]:e for e in events}
    if len(by_id)!=len(events):raise ValueError("Duplicate normalized event")
    output={}
    for side in SIDES:
        rows={}
        for r in ref["lineups"][side]:
            key=tuple(sorted(map(str,r["players"])))
            seconds=r["seconds"]
            if len(key)!=5 or len(set(key))!=5 or key in rows or type(seconds) is not int or seconds<0:
                raise ValueError("Invalid clock row")
            rows[key]=dict(seconds=seconds,off_poss=0,def_poss=0,zero_clock_ft_endings=0)
        if sum(r["seconds"] for r in rows.values())!=duration:raise ValueError("Exposure conservation failed")
        for p in ps:
            key=tuple(sorted(map(str,snap[p["end"]][side])))
            if key not in rows:raise ValueError("Unknown end lineup")
            r=rows[key]
            if not r["seconds"]:
                if by_id[p["end"]]["kind"]!="ft_made":raise ValueError("Non-FT zero-exposure ending")
                r["zero_clock_ft_endings"]+=1
            r["off_poss" if p["side"]==side else "def_poss"]+=1
        output[side]=[dict(r,players=list(k),pace_per40=rate(r["seconds"],r["off_poss"],r["def_poss"])) for k,r in sorted(rows.items()) if r["seconds"] or r["off_poss"] or r["def_poss"]]
        if sum(r["off_poss"] for r in output[side])!=expected[side] or sum(r["def_poss"] for r in output[side])!=expected["away" if side=="home" else "home"]:
            raise ValueError("Side possession conservation failed")
    return dict(scope=scope,publishable=False,game_id=str(ref["game_id"]),clubs=ref["clubs"],lineups=output,duration_seconds=duration,possessions=dict(expected))

def aggregate_near_pace(games):
    return aggregate_clock_pace(games,SCOPE)

def aggregate_unbalanced_pace(games):
    return aggregate_clock_pace(games,UNBALANCED_SCOPE)

def aggregate_repaired_pace(games):
    return aggregate_clock_pace(games,REPAIRED_SCOPE)

def aggregate_clock_pace(games,scope):
    seen=set();buckets={}
    for g in games:
        gid=str(g["game_id"])
        if g.get("scope")!=scope or g.get("publishable") is not False or gid in seen:
            raise ValueError("Invalid near-clock aggregate provenance")
        seen.add(gid)
        for side in SIDES:
            for row in g["lineups"][side]:
                for n in (2,3,4,5):
                    for key in combinations(row["players"],n):
                        b=buckets.setdefault((g["clubs"][side],key),dict(games=set(),seconds=0,off_poss=0,def_poss=0,zero_clock_ft_endings=0))
                        b["games"].add(gid)
                        for k in ("seconds","off_poss","def_poss","zero_clock_ft_endings"):b[k]+=row[k]
    rows=[dict(b,club=club,players=list(key),size=len(key),games=sorted(b["games"]),pace_per40=rate(b["seconds"],b["off_poss"],b["def_poss"])) for (club,key),b in sorted(buckets.items())]
    return dict(scope=scope,publishable=False,games=sorted(seen),rows=rows)
