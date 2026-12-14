"""Partial-game reference for games with independently identified missing TOV.
Do not reconstruct missing plays. Exclude whole failed quarters and preserve
the existing full-game gates. No production publication.
"""
from collections import Counter
from tts_probe import integer, team_side
from possession_adapter import normalize, audit as possession_audit
from possession_snapshots import snapshots
from possession_probe import raw_scoring_events, scoring_event_diagnostic, stable_rating_sample
from lineup_sample_aggregate import COUNT_FIELDS, checked_row, add_counts, new_counts, rate_row
from itertools import combinations

SIDES=("home","away")
SCOPE="clean_period_only_incomplete_game_reference"
FIELDS={"PT3M":(1,), "PT3A":(1,2), "PT2M":(3,4), "PT2A":(3,4,5,6),
        "FTM":(7,), "FTA":(7,8), "RB_OFF":(10,19), "RB_DEF":(9,18), "TO":(13,17)}

def box_period_checks(rows, raw, p):
    points={}
    differences=[]
    for side in SIDES:
        box=[r for r in raw[side.title()+"Boxscores"] if integer(r.get("PeriodCategory"))==p]
        totals=[r for r in box if integer(r.get("Category"))==3]
        if len(totals)!=1:raise ValueError("Missing unique period BOX total")
        total=totals[0]
        points[side]=integer(total.get("Point"))
        if points[side] is None:raise ValueError("Missing period points")
        own=[r for r in rows if team_side(r)==side]
        counts=Counter(integer(r.get("ActionCD1")) for r in own)
        for field,codes in FIELDS.items():
            expected=integer(total.get(field))
            observed=sum(counts[c] for c in codes)
            if expected is None or expected!=observed:
                differences.append(dict(side=side,field=field,box=expected,pbp=observed))
        observed=3*counts[1]+2*(counts[3]+counts[4])+counts[7]
        if observed!=points[side]:differences.append(dict(side=side,field="Point",box=points[side],pbp=observed))
        # Check turnover identity as well as total. Team turnovers use category 2.
        expected=Counter()
        seen=set()
        for r in box:
            cat=integer(r.get("Category"))
            if cat not in (1,2):continue
            key=str(r.get("PlayerID") or "TEAM")
            if (cat==1 and key=="TEAM") or (cat==2 and key!="TEAM") or key in seen:
                raise ValueError("Invalid period turnover identity")
            seen.add(key)
            val=integer(r.get("TO"))
            if val is None:raise ValueError("Missing player/team turnover BOX")
            if val:expected[key]=val
        observed=Counter(str(r.get("PlayerID1") or "TEAM") for r in own if integer(r.get("ActionCD1")) in (13,17))
        if expected!=observed:
            differences.append(dict(side=side,field="TO_identity",box=dict(expected),pbp=dict(observed)))
    return points,differences

def clean_period_reference(game, raw, clock_reference):
    gid=str(game["game_id"])
    out=dict(game_id=gid,publishable=False,scope=SCOPE,accepted=[],excluded=[],lineups={s:[] for s in SIDES})
    if (not clock_reference or str(clock_reference.get("game_id"))!=gid or
            clock_reference.get("publishable") is not False or
            clock_reference.get("clock_basis")!="unmodified_official_pbp_integer_clock" or
            clock_reference.get("clubs")!={s:game[s+"_abbr"] for s in SIDES}):
        raise ValueError("Missing independent clock reference")
    rows=raw["PlayByPlays"]
    periods=[integer(r.get("Period")) for r in rows]
    out["period_order_repairs"]=[]
    if periods!=sorted(periods,key=lambda p:p if p is not None else -1):
        # Only use the already documented, guarded regulation/OT grouping.
        # Preserve source order within each period, all clocks and all rows.
        from possession_probe import repair_interleaved_periods,documented_repair_conservation
        reordered,repairs=repair_interleaved_periods(rows)
        if not documented_repair_conservation(rows,reordered,repairs):
            raise ValueError("Unresolved period interleaving")
        out["period_order_repairs"]=repairs
        rows=reordered
        periods=[integer(r.get("Period")) for r in rows]
    if not periods or None in periods or periods!=sorted(periods) or set(periods)!=set(range(1,max(periods)+1)):
        raise ValueError("Non-contiguous raw periods")
    raw_events=raw_scoring_events(rows)
    raw_snap=snapshots(rows,raw_events)
    full_scores={s:game[s]["box"]["PTS"] for s in SIDES}
    ref={s:[dict(r,players=list(map(str,r["players"]))) for r in clock_reference["lineups"][s]] for s in SIDES}
    if not scoring_event_diagnostic(raw_events,raw_snap,full_scores,ref).get("verified_lineup_match"):
        raise ValueError("Independent full-game scoring lineup mismatch")
    pooled={s:{} for s in SIDES}
    for p in sorted(set(periods)):
        first=periods.index(p)
        last=len(periods)-1-periods[::-1].index(p)
        q=rows[first:last+1]
        try:
            scores,differences=box_period_checks(q,raw,p)
            if differences:
                out["excluded"].append(dict(period=p,reason="period_box_mismatch",differences=differences))
                continue
            # A completed game's feed may append an explicit game-end marker
            # after the final period-end. Never allow live events after it.
            ends=[i for i,r in enumerate(q) if integer(r.get("ActionCD1"))==83]
            if len(ends)!=1:
                raise ValueError("Missing unique period-end marker")
            tail=q[ends[0]+1:]
            if tail and not (p==max(periods) and len(tail)==1
                    and integer(tail[0].get("ActionCD1"))==81
                    and team_side(tail[0]) is None
                    and (str(tail[0].get("PlayText","")).strip() in ("ゲームエンド","試合終了") or tail[0].get("GameEndRowFlg") is True)):
                raise ValueError("Unexpected events after period-end: "+str([(r.get("ActionCD1"),r.get("PlayText")) for r in tail]))
            result=possession_audit(q,scores)
            events=normalize(q)
            for e in events:e["source_index"]+=first
            snap=snapshots(rows,events)
            # Require an exact scoring event identity and lineup match, not just score totals.
            expected={e["source_index"]:(e["kind"],e["side"],e["points"],raw_snap[e["id"]])
                      for e in raw_events if first<=e["source_index"]<=last}
            observed={e["source_index"]:(e["kind"],e["side"],1 if e["kind"]=="ft_made" else e["points"],snap[e["id"]])
                      for e in events if e["kind"] in ("made","ft_made")}
            if expected!=observed:raise ValueError("Period scoring identity/lineup mismatch")
            sample=stable_rating_sample(rows,events,snap)
            if sample["total"]!=sum(result["possessions"].values()) or not sample["included"]:
                raise ValueError("Incomplete stable period sample")
            # Validate the entire quarter before mutating pooled totals.
            checked={s:[checked_row(row) for row in sample["lineups"][s]] for s in SIDES}
            for s in SIDES:
                for key,counts in checked[s]:
                    add_counts(pooled[s].setdefault(key,new_counts()),counts)
            out["accepted"].append(dict(period=p,total=sample["total"],included=sample["included"],points=scores))
        except (ValueError,KeyError,TypeError) as e:
            out["excluded"].append(dict(period=p,reason=str(e)))
    out["clubs"]={s:game[s+"_abbr"] for s in SIDES}
    out["clock_scope"]=clock_reference.get("scope","near_clock_reference_only")
    out["total"]=sum(q["total"] for q in out["accepted"])
    out["included"]=sum(q["included"] for q in out["accepted"])
    for s in SIDES:
        for key,counts in sorted(pooled[s].items()):
            out["lineups"][s].append(dict(players=list(key),**counts,**rate_row(counts)))
        if sum(r["off_poss"]+r["def_poss"] for r in out["lineups"][s])!=out["included"]:
            raise ValueError("Partial period sample count mismatch")
    return out

def group_rows(rows):
    """Group overlap is intentional; do not combine with full-game tiers."""
    pooled={}
    for row in rows:
        for n in (2,3,4,5):
            for key in combinations(sorted(row["players"]),n):
                add_counts(pooled.setdefault(key,new_counts()),row)
    return [dict(players=list(key),**counts,**rate_row(counts)) for key,counts in sorted(pooled.items())]

def onoff_rows(rows):
    total=new_counts()
    on={}
    for row in rows:
        add_counts(total,row)
        for p in row["players"]:add_counts(on.setdefault(p,new_counts()),row)
    result=[]
    for p,counts in sorted(on.items()):
        off={k:total[k]-counts[k] for k in COUNT_FIELDS}
        if any(v<0 for v in off.values()):raise ValueError("Invalid partial ON/OFF complement")
        result.append(dict(player=p,on=dict(counts,**rate_row(counts)),off=dict(off,**rate_row(off))))
    return result
