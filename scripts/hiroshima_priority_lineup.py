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


def write_scout_bundle(out, reference, stats, viewer, *, unbalanced=False, repaired=False):
    """Generate offline Hiroshima-only diagnostic exports; never publish."""
    import re
    club="広島"
    from lineup_sample_aggregate import REFERENCE_SCOPE,UNBALANCED_SCOPE,REPAIRED_SCOPE
    if unbalanced and repaired:raise ValueError("Do not mix scopes")
    scope=REPAIRED_SCOPE if repaired else UNBALANCED_SCOPE if unbalanced else REFERENCE_SCOPE
    if reference.get("publishable") is not False or reference.get("scope") != scope:
        raise ValueError("Unexpected reference scope")
    if club not in reference["clubs"]:
        return
    selected=dict(reference,clubs={club:reference["clubs"][club]},games=reference["clubs"][club]["games"])
    for key in ("lineups","groups","onoff"):
        selected[key]=[r for r in reference[key] if r["club"]==club]
    ids={p for r in selected["lineups"] for p in r["players"]}
    players=[p for p in stats["players"] if
             (m:=re.search(r"[?&]PlayerID=(\d+)(?:[&#]|$)",p.get("url",""))) and m[1] in ids]
    names=dict(season=stats["season"],league=stats["league"],players=players)
    payload=json.dumps(dict(data=selected,names=names),ensure_ascii=False).replace("<","\\u003c")
    marker='<script>\n"use strict";'
    end="\nrender();\n</script>"
    if viewer.count(marker)!=1 or viewer.count(end)!=1:
        raise ValueError("Unexpected viewer template")
    viewer=viewer.replace(marker,'<script type="application/json" id="scout-data">'+payload+'</script>\n'+marker)
    viewer=viewer.replace(end,'''
const scout=JSON.parse($("scout-data").textContent);
data=validate(scout.data);names=parseNames(scout.names);
$("club").add(new Option("広島","広島"));$("club").value="広島";
$("min").value="20";
render();
</script>''')
    filename="hiroshima-repaired-scout-offline.html" if repaired else "hiroshima-unbalanced-box-scout-offline.html" if unbalanced else "hiroshima-scout-offline.html"
    (out/filename).write_text(viewer,encoding="utf-8")
    name_map={}
    for p in players:
        pid=re.search(r"[?&]PlayerID=(\d+)(?:[&#]|$)",p["url"])[1]
        name_map.setdefault(pid,set()).add(p["name"])
    def label(pid):
        v=name_map.get(pid,set())
        return next(iter(v)) if len(v)==1 else pid
    def safe(v):
        return "'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v
    fields=("off_poss","def_poss","pts","opp_pts","off_rtg","def_rtg","net_rtg")
    metric_keys=("fg_pct","three_pct","ft_pct","efg_pct","three_rate","ft_rate","oreb_pct","tov_per_poss")
    metric_headers=[side+"_"+k for side in ("offense","defense") for k in metric_keys]
    def metrics(row):
        return [row[k] for k in fields]+[row["sample_metrics"][side][k] for side in ("offense","defense") for k in metric_keys]
    prefix="hiroshima-repaired-reference" if repaired else "hiroshima-unbalanced-box-reference" if unbalanced else "hiroshima-reference"
    with (out/(prefix+"-lineups-named.csv")).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["scope","size","players","player_ids","GP","game_ids",*fields,*metric_headers])
        for row in sorted(selected["lineups"]+selected["groups"],key=lambda r:(-len(r["players"]),-r["off_poss"]-r["def_poss"],r["players"])):
            w.writerow([scope,len(row["players"]),safe(" / ".join(map(label,row["players"])))," / ".join(row["players"]),len(row["games"])," / ".join(row["games"]),*metrics(row)])
    with (out/(prefix+"-onoff-named.csv")).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["scope","player","player_id","GP","game_ids","net_rtg_diff",*[state+"_"+k for state in ("on","off") for k in (*fields,*metric_headers)]])
        for row in selected["onoff"]:
            w.writerow([scope,safe(label(row["player"])),row["player"],len(row["games"])," / ".join(row["games"]),row["net_rtg_diff"],*metrics(row["on"]),*metrics(row["off"])])


def failure_context(raw, game, diagnostic):
    """Replay rejected PBP without modifying clocks or event order."""
    from possession_adapter import audit as raw_audit
    rows=raw["PlayByPlays"]
    fields=("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2",
            "ActionCD3","PlayerID1","PlayText","Score")
    result=dict(game_id=str(game["game_id"]),publishable=False,
                original_error=diagnostic["possession_candidate"]["error"],
                ft_sequences=diagnostic["ft_sequences"],box_checks=diagnostic["checks"],
                attempted_trace=diagnostic["lineup_diagnostic"].get("failure_trace"))
    try:
        raw_audit(rows,{s:game[s]["box"]["PTS"] for s in ("home","away")})
    except Exception as exc:
        result["replay_error"]=str(exc)
        trace=exc.__traceback__
        index=None
        while trace is not None:
            frame=trace.tb_frame
            local=frame.f_locals
            if frame.f_code.co_name=="normalize" and type(local.get("i")) is int:
                index=local["i"]
                result["state"]={k:local.get(k) for k in
                    ("active","remaining","ft_side","retained","technical","technical_side")}
                emitted=local.get("events",[])
                result["recent_normalized_events"]=emitted[-16:]
            elif frame.f_code.co_name=="possessions":
                event=local.get("e",{})
                if type(event.get("source_index")) is int:
                    index=event["source_index"]
                    result["state"]={k:local.get(k) for k in ("side","pending","points")}
                    result["normalized_event"]=event
            trace=trace.tb_next
        if index is not None and 0<=index<len(rows):
            result["source_index"]=index
            result["window"]=[dict(source_index=j,**{k:rows[j].get(k) for k in fields})
                              for j in range(max(0,index-30),min(len(rows),index+31))]
    return result


def write_clock_scout(out, clock, stats, *, filename="hiroshima-clock-game-lineups-named.csv"):
    """Named per-game rotation rows, separate from the POSS rating sample."""
    import re
    names={}
    for p in stats["players"]:
        m=re.search(r"[?&]PlayerID=(\d+)(?:[&#]|$)",p.get("url",""))
        if m and p.get("name"):
            names.setdefault(m[1],set()).add(p["name"])
    def name(pid):
        values=names.get(str(pid),set())
        return next(iter(values)) if len(values)==1 else str(pid)
    def safe(v):
        return "'"+v if v.startswith(("=","+","-","@","\t","\r")) else v
    with (out/filename).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["scope","game_id","opponent","players","player_ids","PBP_clock_seconds","PTS","OPP_PTS","plus_minus"])
        for g in clock:
            side=next(s for s in ("home","away") if g["clubs"][s]=="広島")
            other="away" if side=="home" else "home"
            scope=g.get("scope") or ("exact" if g["exact_box_match"] and g["exact_period_match"] else "near_clock_reference_only")
            for row in sorted(g["lineups"][side],key=lambda r:(-r["seconds"],r["players"])):
                w.writerow([scope,g["game_id"],g["clubs"][other],safe(" / ".join(map(name,row["players"]))),
                            " / ".join(map(str,row["players"])),row["seconds"],row["pts"],row["opp_pts"],row["pts"]-row["opp_pts"]])


def turnover_evidence(raw, game):
    """Inventory original BOX and PBP, never infer a missing turnover."""
    from tts_probe import integer,team_side
    rows=raw["PlayByPlays"]
    fields=("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2","ActionCD3","PlayerID1","PlayerNameJ1","PlayText","Score")
    result=dict(game_id=str(game["game_id"]),publishable=False,sides={})
    for s in ("home","away"):
        box=raw.get(s.title()+"Boxscores",[])
        keys=sorted({k for r in box for k in r if "turnover" in k.lower() or k.upper() in ("TO","TOV","TURN_OVER","TURNOVER","TURN_OVERS")})
        box_rows=[{k:r.get(k) for k in ("Category","PeriodCategory","PlayerID","PlayerNameJ","PlayerNo",*keys)}
                  for r in box]
        events=[{k:r.get(k) for k in fields} for r in rows if team_side(r)==s and
                (integer(r.get("ActionCD1")) in (13,17,23) or "ターンオーバー" in str(r.get("PlayText","")))]
        official=game[s]["box"].get("TOV")
        counts=Counter((str(r.get("Period")),str(r.get("PlayerID1") or "TEAM")) for r in events
                       if integer(r.get("ActionCD1")) in (13,17))
        result["sides"][s]=dict(official_game_tov=official,raw_box_fields=keys,raw_box_rows=box_rows,
            pbp_turnover_count=sum(counts.values()),pbp_by_period_player=[dict(period=p,player_id=pid,count=n) for (p,pid),n in sorted(counts.items())],
            events=events)
    return result


def write_partial_period_scout(out, records, stats):
    """Per-game clean-period samples only. Never pool with full-game tiers."""
    import re
    from lineup_clean_periods import group_rows,onoff_rows,SCOPE
    names={}
    for p in stats["players"]:
        m=re.search(r"[?&]PlayerID=(\d+)(?:[&#]|$)",p.get("url",""))
        if m and p.get("name"):names.setdefault(m[1],set()).add(p["name"])
    def name(pid):
        values=names.get(str(pid),set())
        return next(iter(values)) if len(values)==1 else str(pid)
    def safe(v):return "'"+v if v.startswith(("=","+","-","@","\t","\r")) else v
    fields=("off_poss","def_poss","pts","opp_pts","off_rtg","def_rtg","net_rtg")
    metrics=("fg_pct","three_pct","ft_pct","efg_pct","three_rate","ft_rate","oreb_pct","tov_per_poss")
    metric_headers=[s+"_"+k for s in ("offense","defense") for k in metrics]
    def vals(row):return [row[k] for k in fields]+[row["sample_metrics"][s][k] for s in ("offense","defense") for k in metrics]
    common=["scope","game_id","opponent","accepted_periods","excluded_periods","included_poss","observed_poss"]
    with (out/"hiroshima-clean-period-reference-lineups-named.csv").open("w",encoding="utf-8-sig",newline="") as lf, \
         (out/"hiroshima-clean-period-reference-onoff-named.csv").open("w",encoding="utf-8-sig",newline="") as of:
        lw,ow=csv.writer(lf),csv.writer(of)
        lw.writerow([*common,"size","players","player_ids",*fields,*metric_headers])
        ow.writerow([*common,"player","player_id",*[state+"_"+k for state in ("on","off") for k in (*fields,*metric_headers)]])
        for g in records:
            if not g.get("accepted"):continue
            side=next(s for s in ("home","away") if g["clubs"][s]=="広島")
            other="away" if side=="home" else "home"
            prefix=[SCOPE,g["game_id"],g["clubs"][other],
                    " / ".join(str(q["period"]) for q in g["accepted"]),
                    " / ".join(str(q["period"]) for q in g["excluded"]),g["included"],g["total"]]
            for row in group_rows(g["lineups"][side]):
                lw.writerow([*prefix,len(row["players"]),safe(" / ".join(map(name,row["players"]))),
                             " / ".join(row["players"]),*vals(row)])
            for row in onoff_rows(g["lineups"][side]):
                ow.writerow([*prefix,safe(name(row["player"])),row["player"],*vals(row["on"]),*vals(row["off"])])

def main():
    out=Path("hiroshima-priority")
    out.mkdir(exist_ok=True)
    club="広島"
    # The fixed official scout BOX can arrive before the defense cache.
    # Prefer the defense cache when both contain the same game.
    game_cache=json.loads((ROOT/"data/defense-games.json").read_text())["games"]
    scout_path=ROOT/"data/scout-game-boxes.json"
    if scout_path.exists():
        scout=json.loads(scout_path.read_text())
        if scout.get("season")=="2026-27":
            for g in scout.get("games",[]):
                if club in (g.get("home_abbr"),g.get("away_abbr")) and g.get("game_id") and all(
                    isinstance(g.get(s,{}).get("box",{}).get("PTS"),int)
                    and g[s]["box"]["PTS"]==g.get(s+"_score") for s in ("home","away")):
                    game_cache.setdefault(str(g["game_id"]),g)
    games=[g for g in game_cache.values()
           if club in (g.get("home_abbr"),g.get("away_abbr"))]
    games.sort(key=lambda g:(g.get("date",""),str(g["game_id"])),reverse=True)
    assert games
    existing=json.loads((ROOT/"data/rotation-verified.json").read_text())["games"]
    strict={str(g["game_id"]):g for g in existing}
    clock=[]
    unbalanced_clock=[]
    records=[]
    status=[]
    failures=[]
    turnover_reports=[]
    partial_periods=[]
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
                rotation_audit(g,new,raw=raw,clock_diagnostics=clock,unbalanced_clock_diagnostics=unbalanced_clock)
        except Exception as e:
            state["rotation_error"]=str(e)
        if new:
            strict[gid]=new[0]
        # Keep all observed official quarter time discrepancies.
        rotation_reports=[]
        for line in buf.getvalue().splitlines():
            if not line.startswith("{"):continue
            try:rotation_reports.append(json.loads(line))
            except ValueError:continue
        for report_key in ("box_clock_diagnostics","period_seconds_delta","rotation_boundary_candidates"):
            state[report_key]=next((r[report_key] for r in rotation_reports if report_key in r),None)
        state["exact_rotation"]=gid in strict
        state["near_clock_candidate"]=len(clock)>before
        state["unbalanced_clock_candidate"]=any(str(v["game_id"])==gid for v in unbalanced_clock)
        try:
            d=possession_audit(g,raw=raw,verified_games=list(strict.values()),
                clock_reference=clock[-1] if len(clock)>before and not clock[-1]["exact_period_match"] else None,
                unbalanced_clock_reference=next((v for v in unbalanced_clock if str(v["game_id"])==gid),None))
            record={"game_id":gid,"candidate":d["possession_candidate"],"lineup_diagnostic":d["lineup_diagnostic"]}
            records.append(record)
            state["possession_candidate"]="error" not in record["candidate"]
            state["stable_export"]=bool(record["lineup_diagnostic"].get("stable_export"))
            state["near_clock_rating_export"]=bool(record["lineup_diagnostic"].get("near_clock_export"))
            state["near_clock_rating_gates"]=record["lineup_diagnostic"].get("near_clock_export_gates",{})
            state["repaired_rating_export"]=bool(record["lineup_diagnostic"].get("repaired_export"))
            state["repaired_rating_gates"]=record["lineup_diagnostic"].get("repaired_export_gates",{})
            state["unbalanced_rating_export"]=bool(record["lineup_diagnostic"].get("unbalanced_export"))
            state["unbalanced_rating_gates"]=record["lineup_diagnostic"].get("unbalanced_export_gates",{})
            state["box_checks"]=d["checks"]
            state["chronology_repair_reasons"]=[r["reason"] for r in record["lineup_diagnostic"].get("chronology_repairs",[])]
            state["box_mismatch_fields"]=[f"{side}:{field}" for side,checks in d["checks"].items()
                for field,check in checks.items() if check.get("matches") is False or check.get("raw_box_matches") is False]
            if any(x.endswith(":TOV") for x in state["box_mismatch_fields"]):
                turnover_reports.append(turnover_evidence(raw,g))
                from lineup_clean_periods import clean_period_reference
                cref=next((v for v in clock+unbalanced_clock if str(v["game_id"])==gid),None)
                try:
                    partial=clean_period_reference(g,raw,cref)
                    partial_periods.append(partial)
                    state["clean_periods_accepted"]=[q["period"] for q in partial["accepted"]]
                    state["clean_periods_excluded"]=[q["period"] for q in partial["excluded"]]
                except Exception as exc:
                    state["clean_period_error"]=str(exc)
                    partial_periods.append(dict(game_id=gid,publishable=False,error=str(exc)))
            if record["lineup_diagnostic"].get("error"):state["diagnostic_error"]=record["lineup_diagnostic"]["error"]
            if not state["possession_candidate"]:
                state["possession_error"]=record["candidate"]["error"].split(":")[0]
                evidence=failure_context(raw,g,d)
                failures.append(evidence)
                print("FAILURE_CONTEXT "+json.dumps({k:v for k,v in evidence.items() if k!="ft_sequences"},ensure_ascii=False),flush=True)
        except Exception as e:
            state["possession_error"]=str(e)
        status.append(state)
        print(json.dumps({k:v for k,v in state.items() if k not in ("box_clock_diagnostics","period_seconds_delta","rotation_boundary_candidates","box_checks")},ensure_ascii=False),flush=True)
    pooled=aggregate(records)
    (out/"strict-stable-rating-candidates.json").write_text(json.dumps(pooled,ensure_ascii=False))
    reference=aggregate(records,reference=True)
    unbalanced_reference=aggregate(records,unbalanced=True)
    repaired_reference=aggregate(records,repaired=True)
    assert not set(repaired_reference["games"])&(set(pooled["games"])|set(reference["games"])|set(unbalanced_reference["games"]))
    (out/"chronology-repaired-stable-rating-reference.json").write_text(json.dumps(repaired_reference,ensure_ascii=False))
    assert not set(reference["games"])&set(pooled["games"])
    assert not set(unbalanced_reference["games"])&(set(reference["games"])|set(pooled["games"]))
    (out/"unbalanced-box-stable-rating-reference.json").write_text(json.dumps(unbalanced_reference,ensure_ascii=False))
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
    stats=json.loads((ROOT/"data/stats.json").read_text())
    viewer=(ROOT/"scripts/lineup_diagnostic_viewer.html").read_text()
    write_scout_bundle(out,reference,stats,viewer)
    write_scout_bundle(out,unbalanced_reference,stats,viewer,unbalanced=True)
    write_scout_bundle(out,repaired_reference,stats,viewer,repaired=True)
    write_clock_scout(out,clock,stats)
    write_partial_period_scout(out,partial_periods,stats)
    (out/"clean-period-reference.json").write_text(json.dumps(dict(publishable=False,games=partial_periods),ensure_ascii=False,indent=2))
    assert not ({str(g["game_id"]) for g in clock}&{str(g["game_id"]) for g in unbalanced_clock})
    write_clock_scout(out,unbalanced_clock,stats,filename="hiroshima-unbalanced-box-clock-only-named.csv")
    (out/"unbalanced-box-clock-only.json").write_text(json.dumps(dict(publishable=False,scope="unbalanced_official_box_clock_reference_only",games=unbalanced_clock),ensure_ascii=False))
    (out/"turnover-box-reconciliation.json").write_text(json.dumps(dict(publishable=False,games=turnover_reports),ensure_ascii=False,indent=2))
    (out/"possession-failure-context.json").write_text(json.dumps(dict(publishable=False,games=failures),ensure_ascii=False,indent=2))
    with (out/"hiroshima-audit-gates.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["game_id","date","opponent","exact_rotation","near_clock_candidate","possession_candidate","reference_rtg","unbalanced_reference_rtg","repaired_reference_rtg","box_mismatches","repair_reasons","max_period_player_delta_seconds","unbalanced_official_periods"])
        for s in status:
            quarters=[q for side in (s.get("box_clock_diagnostics") or {}).values() for q in side.values()]
            w.writerow([s["game_id"],s["date"],s["opponent"],s.get("exact_rotation"),s.get("near_clock_candidate"),
                s.get("possession_candidate"),s.get("near_clock_rating_export"),s.get("unbalanced_rating_export"),s.get("repaired_rating_export")," / ".join(s.get("box_mismatch_fields",[])),
                " / ".join(s.get("chronology_repair_reasons",[])),max((q["max_player_delta"] for q in quarters),default=None),
                sum(q["official_team_delta"]!=0 for q in quarters) if quarters else None])
    report=dict(publishable=False,club=club,attempted=len(games),exact_rotation=sum(s.get("exact_rotation",False) for s in status),
        near_clock_reference_games=sum(not(g["exact_box_match"] and g["exact_period_match"]) for g in clock),
        unbalanced_box_clock_only_games=len(unbalanced_clock),
        unbalanced_box_rating_reference_games=len(unbalanced_reference["games"]),
        repaired_rating_reference_games=len(repaired_reference["games"]),
        clean_period_reference_games=sum(bool(g.get("accepted")) for g in partial_periods),
        clean_period_reference_periods=sum(len(g.get("accepted",[])) for g in partial_periods),
        clean_period_reference_included_possessions=sum(g.get("included",0) for g in partial_periods),
        unbalanced_box_rating_hiroshima_five_player_rows=sum(r["club"]==club for r in unbalanced_reference["lineups"]),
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
