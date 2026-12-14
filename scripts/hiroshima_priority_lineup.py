"""Hiroshima priority audit: strict RTG and separate near-clock lineup evidence.
No production files are modified. Never label near-clock rows as exact.
"""
import json
import csv
from pathlib import Path
from itertools import combinations
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from tts_probe import ROOT, fetch_v2
from lineup_validate import audit as rotation_audit
from possession_probe import audit as possession_audit
from lineup_sample_aggregate import aggregate

def main():
    out=Path("hiroshima-priority")
    out.mkdir(exist_ok=True)
    club="広島"
    games=[g for g in json.loads((ROOT/"data/defense-games.json").read_text())["games"].values()
           if club in (g.get("home_abbr"),g.get("away_abbr"))]
    games.sort(key=lambda g:(g.get("date",""),str(g["game_id"])),reverse=True)
    assert games
    existing=json.loads((ROOT/"data/rotation-verified.json").read_text())["games"]
    strict={str(g["game_id"]):g for g in existing}
    clock=[]
    records=[]
    status=[]
    for g in games:
        gid=str(g["game_id"])
        state=dict(game_id=gid,date=g.get("date"),opponent=g["away_abbr"] if g["home_abbr"]==club else g["home_abbr"])
        try:
            raw=fetch_v2(gid)
        except Exception as e:
            state["feed_error"]=str(e)
            status.append(state)
            continue
        new=[]
        buf=StringIO()
        before=len(clock)
        try:
            with redirect_stdout(buf):
                rotation_audit(g,new,raw=raw,clock_diagnostics=clock)
        except Exception as e:
            state["rotation_error"]=str(e)
        if new:
            strict[gid]=new[0]
        state["exact_rotation"]=gid in strict
        state["near_clock_candidate"]=len(clock)>before
        try:
            d=possession_audit(g,raw=raw,verified_games=list(strict.values()),
                clock_reference=clock[-1] if len(clock)>before and not clock[-1]["exact_period_match"] else None)
            record={"game_id":gid,"candidate":d["possession_candidate"],"lineup_diagnostic":d["lineup_diagnostic"]}
            records.append(record)
            state["possession_candidate"]="error" not in record["candidate"]
            state["stable_export"]=bool(record["lineup_diagnostic"].get("stable_export"))
            state["near_clock_rating_export"]=bool(record["lineup_diagnostic"].get("near_clock_export"))
            state["near_clock_rating_gates"]=record["lineup_diagnostic"].get("near_clock_export_gates",{})
            if record["lineup_diagnostic"].get("error"):state["diagnostic_error"]=record["lineup_diagnostic"]["error"]
            if not state["possession_candidate"]:state["possession_error"]=record["candidate"]["error"].split(":")[0]
        except Exception as e:
            state["possession_error"]=str(e)
        status.append(state)
        print(json.dumps(state,ensure_ascii=False),flush=True)
    pooled=aggregate(records)
    (out/"strict-stable-rating-candidates.json").write_text(json.dumps(pooled,ensure_ascii=False))
    reference=aggregate(records,reference=True)
    assert not set(reference["games"])&set(pooled["games"])
    (out/"near-clock-stable-rating-reference.json").write_text(json.dumps(reference,ensure_ascii=False))
    (out/"clock-diagnostic-games.json").write_text(json.dumps(dict(publishable=False,games=clock),ensure_ascii=False))
    # Separate exact and near-clock buckets. GP counts distinct games.
    rows={}
    for g in clock:
        tier="exact" if g["exact_box_match"] and g["exact_period_match"] else "near_clock_reference_only"
        side=next(s for s in ("home","away") if g["clubs"][s]==club)
        for r in g["lineups"][side]:
            for n in (2,3,4,5):
                for players in combinations(sorted(r["players"]),n):
                    b=rows.setdefault((tier,n,players),dict(seconds=0,pts=0,opp_pts=0,games=set()))
                    for k in ("seconds","pts","opp_pts"):b[k]+=r[k]
                    b["games"].add(str(g["game_id"]))
    with (out/"hiroshima-clock-lineups.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["scope","size","player_ids","GP","PBP_clock_seconds","PTS","OPP_PTS","plus_minus"])
        for (tier,n,players),r in sorted(rows.items(),key=lambda x:(x[0][0],x[0][1],-x[1]["seconds"],x[0][2])):
            writer.writerow([tier,n," / ".join(players),len(r["games"]),r["seconds"],r["pts"],r["opp_pts"],r["pts"]-r["opp_pts"]])
    report=dict(publishable=False,club=club,attempted=len(games),exact_rotation=sum(s.get("exact_rotation",False) for s in status),
        near_clock_reference_games=sum(not(g["exact_box_match"] and g["exact_period_match"]) for g in clock),
        stable_rating_games=len(pooled["games"]),hiroshima_five_player_rows=sum(r["club"]==club for r in pooled["lineups"]),
        near_clock_rating_games=len(reference["games"]),
        near_clock_hiroshima_five_player_rows=sum(r["club"]==club for r in reference["lineups"]),
        near_clock_hiroshima_groups=sum(r["club"]==club for r in reference["groups"]),
        near_clock_hiroshima_onoff=sum(r["club"]==club for r in reference["onoff"]),
        clock_combination_rows=len(rows),games=status)
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!="games"},ensure_ascii=False))

if __name__=="__main__":
    main()
