"""Salvage complete leading quarters only, without inventing missing substitutions.
This is a partial-game diagnostic when whole-game rotation cannot be verified.
"""
from collections import Counter
from tts_probe import integer,clock_seconds
from lineup_adapter import normalize
from rotation_core import rotation,minute_bins
from lineup_core import reconstruct
from lineup_clean_periods import clean_period_reference, SIDES

def leading_period_reference(game,raw):
    gid=str(game["game_id"])
    if str(raw["Game"]["ScheduleKey"])!=gid:raise ValueError("Game identity mismatch")
    rows=raw["PlayByPlays"]
    periods=[integer(r.get("Period")) for r in rows]
    if not periods or None in periods or periods!=sorted(periods) or set(periods)!=set(range(1,max(periods)+1)):
        raise ValueError("Unverified raw chronology")
    failed=[]
    for end in range(max(periods)-1,0,-1):
        prefix=[r for r,p in zip(rows,periods) if p<=end]
        try:
            if integer(prefix[-1].get("ActionCD1"))!=83:raise ValueError("Incomplete prefix end")
            for p in range(1,end+1):
                ends=[r for r in prefix if integer(r.get("Period"))==p and integer(r.get("ActionCD1"))==83]
                if len(ends)!=1 or clock_seconds(ends[0].get("RestTime"))!=0:raise ValueError("Missing unique period-end")
            limited=dict(raw,PlayByPlays=prefix)
            starters,events=normalize(limited)
            lengths=[600 if p<=4 else 300 for p in range(1,end+1)]
            expected={s:{} for s in SIDES};points={};actual={s:Counter() for s in SIDES}
            for side in SIDES:
                box=raw[side.title()+"Boxscores"]
                points[side]=0
                for p in range(1,end+1):
                    q=[r for r in box if integer(r.get("PeriodCategory"))==p]
                    totals=[r for r in q if integer(r.get("Category"))==3]
                    if len(totals)!=1 or integer(totals[0].get("Point")) is None:raise ValueError("Missing period score")
                    points[side]+=integer(totals[0]["Point"])
                    values={}
                    for r in q:
                        if not r.get("PlayerID"):continue
                        pid=str(r["PlayerID"])
                        seconds=0 if r.get("PlayTime")=="DNP" else clock_seconds(r.get("PlayTime"))
                        if seconds is None or pid in values:raise ValueError("Invalid period player time")
                        values[pid]=seconds
                    if not values:raise ValueError("Missing period player time")
                    expected[side][p]=values
            totals={s:{pid:sum(q.get(pid,0) for q in expected[s].values()) for pid in set().union(*expected[s].values())} for s in SIDES}
            rot=rotation(starters,events,lengths,totals)
            discrepancies={}
            for side in SIDES:
                discrepancies[side]={}
                for p in range(1,end+1):
                    times={pid:sum(b-a for q,a,b in spans if q==p) for pid,spans in rot["intervals"][side].items()}
                    exp=expected[side][p]
                    delta={pid:times.get(pid,0)-exp.get(pid,0) for pid in set(times)|set(exp)}
                    if sum(times.values())!=5*lengths[p-1] or any(abs(v)>1 for v in delta.values()):
                        raise ValueError("Prefix quarter clock reconciliation failed")
                    discrepancies[side][p]={pid:v for pid,v in delta.items() if v}
                    actual[side].update(times)
            lineups=reconstruct(starters,events,lengths,actual,points)
            ref=dict(game_id=gid,publishable=False,clock_basis="unmodified_official_pbp_integer_clock",
                     clubs={s:game[s+"_abbr"] for s in SIDES},lineups=lineups,scope="leading_period_clock_reference_only")
            prefix_game=dict(game,**{s:dict(game[s],box=dict(game[s]["box"],PTS=points[s])) for s in SIDES})
            d=clean_period_reference(prefix_game,limited,ref)
            if not d["accepted"]:raise ValueError("No complete accepted leading quarter")
            bins={s:{pid:minute_bins(spans,lengths) for pid,spans in rot["intervals"][s].items()} for s in SIDES}
            for s in SIDES:
                for q,n in enumerate(lengths):
                    if any(sum(v[q][m] for v in bins[s].values())!=300 for m in range(n//60)):
                        raise ValueError("Prefix minute occupancy mismatch")
            d["prefix_rotation"]=dict(game_id=gid,clubs=ref["clubs"],lengths=lengths,bins=bins,intervals=rot["intervals"],lineups=lineups,period_seconds_delta=discrepancies,scope="leading_period_clock_reference_only",publishable=False,clock_basis=ref["clock_basis"])
            d["prefix_clock_deltas"]=discrepancies
            d["prefix_last_period"]=end
            d["prefix_rejected_attempts"]=failed
            d["excluded"].extend(dict(period=p,reason="outside_independently_reconciled_prefix") for p in range(end+1,max(periods)+1))
            return d
        except (ValueError,KeyError,TypeError) as e:
            failed.append(dict(last_period=end,reason=str(e)))
    raise ValueError("No independently reconciled prefix: "+str(failed))

if __name__=="__main__":
    import json,sys
    from tts_probe import ROOT,fetch_v2
    gid=sys.argv[1]
    games=json.loads((ROOT/"data/defense-games.json").read_text())["games"].values()
    g=next(g for g in games if str(g["game_id"])==gid)
    d=leading_period_reference(g,fetch_v2(gid))
    from pathlib import Path
    Path("prefix-reference.json").write_text(json.dumps(d,ensure_ascii=False))
    print(json.dumps({k:v for k,v in d.items() if k!="lineups"},ensure_ascii=False))
