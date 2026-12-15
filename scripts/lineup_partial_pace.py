"""Period-only PACE. Never fill missing plays or count rejected quarters."""
from collections import Counter
from tts_probe import integer,clock_seconds
from lineup_adapter import normalize as normalize_clock
from lineup_core import reconstruct
from rotation_core import rotation
from lineup_clean_periods import clean_period_reference,box_period_checks,SIDES
from possession_adapter import normalize,audit as audit_possessions
from possession_snapshots import snapshots
from possession_probe import raw_scoring_events,scoring_event_diagnostic
from lineup_pace_near_clock import clock_pace,aggregate_clock_pace,PARTIAL_SCOPE
from lineup_pace_reference import rate

def partial_pace(game,raw,clock_ref):
    gid=str(game["game_id"])
    if str(raw["Game"]["ScheduleKey"])!=gid:raise ValueError("Game identity mismatch")
    clean=clean_period_reference(game,raw,clock_ref)
    if clean.get("period_order_repairs"):
        from possession_probe import repair_interleaved_periods,documented_repair_conservation
        original=raw["PlayByPlays"]
        reordered,repairs=repair_interleaved_periods(original)
        if repairs!=clean["period_order_repairs"] or not documented_repair_conservation(original,reordered,repairs):
            raise ValueError("Unverified period order repair")
        raw=dict(raw,PlayByPlays=reordered)
    accepted={q["period"] for q in clean["accepted"]}
    if not accepted:raise ValueError("No accepted RTG periods")
    rows=raw["PlayByPlays"]
    periods=[integer(r.get("Period")) for r in rows]
    starters,events=normalize_clock(raw)
    lengths=[600 if p<=4 else 300 for p in range(1,max(periods)+1)]
    rot=rotation(starters,events,lengths,{s:{} for s in SIDES})
    raw_events=raw_scoring_events(rows);raw_snap=snapshots(rows,raw_events)
    active={s:set(starters[s]) for s in SIDES}
    out=[];rejected=[]
    for p,length in enumerate(lengths,1):
        ev=[e for e in events if e["period"]==p]
        initial={s:sorted(active[s]) for s in SIDES}
        for e in ev:
            if e["kind"]=="sub":
                s=e["side"];active[s]=(active[s]-set(e["out"]))|set(e["in"])
        if p not in accepted:
            rejected.append(dict(period=p,reason="Period RTG gate failed"));continue
        try:
            first=periods.index(p);last=len(periods)-1-periods[::-1].index(p)
            q=rows[first:last+1]
            scores,diffs=box_period_checks(q,raw,p)
            if diffs:raise ValueError("Period BOX mismatch")
            actual={};delta={}
            for s in SIDES:
                expected={}
                for row in raw[s.title()+"Boxscores"]:
                    if integer(row.get("PeriodCategory"))!=p or not row.get("PlayerID"):continue
                    pid=str(row["PlayerID"]);t=0 if row.get("PlayTime")=="DNP" else clock_seconds(row.get("PlayTime"))
                    if t is None or pid in expected:raise ValueError("Invalid period BOX time")
                    expected[pid]=t
                actual[s]={pid:sum(b-a for period,a,b in spans if period==p) for pid,spans in rot["intervals"][s].items()}
                delta[s]={pid:actual[s].get(pid,0)-expected.get(pid,0) for pid in set(actual[s])|set(expected)}
                if not expected or sum(actual[s].values())!=5*length or any(abs(v)>1 for v in delta[s].values()):
                    raise ValueError("Period exposure mismatch")
            refrows=reconstruct(initial,[dict(e,period=1) for e in ev],[length],actual,scores)
            result=audit_possessions(q,scores)
            normalized=normalize(q)
            for e in normalized:e["source_index"]+=first
            snap=snapshots(rows,normalized)
            independent=[e for e in raw_events if first<=e["source_index"]<=last]
            if not scoring_event_diagnostic(independent,raw_snap,scores,refrows)["verified_lineup_match"] or not scoring_event_diagnostic(normalized,snap,scores,refrows)["verified_lineup_match"]:
                raise ValueError("Period clock scoring mismatch")
            ref=dict(game_id=gid,clubs=clock_ref["clubs"],lineups=refrows,lengths=[length])
            pace=clock_pace(normalized,snap,ref,result["possessions"],PARTIAL_SCOPE)
            out.append(dict(period=p,pace=pace,box_time_delta={s:sum(delta[s].values()) for s in SIDES}))
        except (ValueError,KeyError,TypeError) as e:
            rejected.append(dict(period=p,reason=str(e)))
    pooled={s:{} for s in SIDES}
    for q in out:
        for s in SIDES:
            for row in q["pace"]["lineups"][s]:
                k=tuple(row["players"]);b=pooled[s].setdefault(k,dict(seconds=0,off_poss=0,def_poss=0,zero_clock_ft_endings=0))
                for field in b:b[field]+=row[field]
    lineups={s:[dict(b,players=list(k),pace_per40=rate(b["seconds"],b["off_poss"],b["def_poss"])) for k,b in sorted(pooled[s].items())] for s in SIDES}
    return dict(game_id=gid,clubs=clock_ref["clubs"],scope=PARTIAL_SCOPE,publishable=False,accepted=[dict(period=q["period"],box_time_delta=q["box_time_delta"],duration_seconds=q["pace"]["duration_seconds"],possessions=q["pace"]["possessions"]) for q in out],excluded=rejected,lineups=lineups)

def prefix_pace(game,raw,prefix):
    """Only independently verified leading quarters; never normalize missing later substitutions."""
    ref=prefix["prefix_rotation"]
    gid=str(game["game_id"])
    if str(ref["game_id"])!=gid or ref.get("scope")!="leading_period_clock_reference_only" or ref.get("publishable") is not False:
        raise ValueError("Invalid prefix clock provenance")
    end=prefix["prefix_last_period"]
    if end!=len(ref["lengths"]) or end<1:raise ValueError("Invalid prefix extent")
    rows=raw["PlayByPlays"]
    periods=[integer(r.get("Period")) for r in rows]
    if None in periods or not periods or end>=max(periods):raise ValueError("Not an incomplete-game prefix")
    limited=dict(raw,PlayByPlays=[r for r,p in zip(rows,periods) if p<=end])
    scores={s:0 for s in SIDES}
    for p in range(1,end+1):
        q=[r for r in limited["PlayByPlays"] if integer(r.get("Period"))==p]
        points,_=box_period_checks(q,raw,p)
        for s in SIDES:scores[s]+=points[s]
    clipped=dict(game,**{s:dict(game[s],box=dict(game[s]["box"],PTS=scores[s])) for s in SIDES})
    out=partial_pace(clipped,limited,ref)
    if not {q["period"] for q in out["accepted"]}<={q["period"] for q in prefix["accepted"]}:
        raise ValueError("PACE escaped independently accepted periods")
    out["excluded"].extend(dict(period=p,reason="outside_independently_reconciled_prefix") for p in range(end+1,max(periods)+1))
    return out

def aggregate_partial_pace(games):
    accepted=[g for g in games if g["accepted"]]
    out=aggregate_clock_pace(accepted,PARTIAL_SCOPE)
    out["periods"]={g["game_id"]:dict(accepted=g["accepted"],excluded=g["excluded"]) for g in accepted}
    return out
