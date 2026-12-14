"""Strict aggregation of non-public, observed-stable possession samples.

Ratios use pooled event counts, never averages of game percentages.
No inference of missing values or full-exposure PACE.
"""
from collections import Counter
from itertools import combinations
from math import comb
import json
from pathlib import Path

SAMPLE_EVENT_FIELDS = ("fgm","fga","three_pm","three_pa","ftm","fta","oreb","dreb","tov")
BASE_FIELDS = ("off_poss","def_poss","pts","opp_pts")
COUNT_FIELDS = BASE_FIELDS + tuple(prefix+k for prefix in ("","opp_") for k in SAMPLE_EVENT_FIELDS)
REQUIRED_GATES = ("box_counts","exact_rotation","raw_scoring_match","normalized_scoring_match","no_chronology_repairs","club_ids")
SCOPE = "observed_stable_possessions_only"
REFERENCE_SCOPE = "near_clock_observed_stable_possessions_reference_only"
REFERENCE_GATES = ("box_counts","near_clock_rotation","raw_clock_scoring_match","normalized_clock_scoring_match","no_chronology_repairs","club_ids")
UNBALANCED_SCOPE = "unbalanced_box_observed_stable_possessions_reference_only"
UNBALANCED_GATES = ("box_counts","unbalanced_clock","raw_clock_scoring_match","normalized_clock_scoring_match","no_chronology_repairs","club_ids")
REPAIRED_SCOPE = "chronology_repaired_observed_stable_possessions_reference_only"
REPAIRED_GATES = ("box_counts","near_clock_rotation","independent_period_scoring_match","normalized_clock_scoring_match","documented_repair_conservation","club_ids")

def sample_event_metrics(row):
    """Ratios of included events only; undefined denominators remain null."""
    def ratio(n,d):
        return n/d if d else None
    def calculate(prefix,other,poss):
        x=lambda k:row[prefix+k]
        return {"fg_pct":ratio(x("fgm"),x("fga")),
                "three_pct":ratio(x("three_pm"),x("three_pa")),
                "ft_pct":ratio(x("ftm"),x("fta")),
                "efg_pct":ratio(x("fgm")+.5*x("three_pm"),x("fga")),
                "three_rate":ratio(x("three_pa"),x("fga")),
                "ft_rate":ratio(x("fta"),x("fga")),
                "tov_per_poss":ratio(x("tov"),row[poss]),
                "oreb_pct":ratio(x("oreb"),x("oreb")+row[other+"dreb"])}
    return {"offense":calculate("","opp_","off_poss"),
            "defense":calculate("opp_","","def_poss"),
            "pace":None,"pace_reason":"no_verified_sample_exposure_seconds"}


def checked_count(v):
    if type(v) is not int or v < 0:
        raise ValueError("Missing or invalid sample count")
    return v


def checked_row(row):
    players=row["players"]
    if len(players)!=5 or any(not isinstance(p,str) or not p for p in players) or len(set(players))!=5:
        raise ValueError("Invalid five-player sample")
    counts={k:checked_count(row.get(k)) for k in COUNT_FIELDS}
    if not counts["off_poss"]+counts["def_poss"]:
        raise ValueError("Empty sample lineup")
    for pre,pts,poss in (("","pts","off_poss"),("opp_","opp_pts","def_poss")):
        x=lambda k:counts[pre+k]
        if not (x("three_pm")<=x("three_pa")<=x("fga") and x("three_pm")<=x("fgm")<=x("fga")
                and x("fgm")-x("three_pm")<=x("fga")-x("three_pa") and x("ftm")<=x("fta")):
            raise ValueError("Invalid shooting counts")
        if 2*x("fgm")+x("three_pm")+x("ftm")!=counts[pts]:
            raise ValueError("Sample points disagree with shooting counts")
        if x("tov")>counts[poss]:
            raise ValueError("Sample turnovers exceed possessions")
    return tuple(sorted(players)),counts


def rate_row(counts):
    o=100*counts["pts"]/counts["off_poss"] if counts["off_poss"] else None
    d=100*counts["opp_pts"]/counts["def_poss"] if counts["def_poss"] else None
    return dict(off_rtg=o,def_rtg=d,net_rtg=o-d if o is not None and d is not None else None,
                sample_metrics=sample_event_metrics(counts))


def add_counts(bucket, row):
    for k in COUNT_FIELDS:
        bucket[k]+=row[k]


def new_counts():
    return dict.fromkeys(COUNT_FIELDS,0)


def derive_groups_and_onoff(rows):
    """Groups overlap by design. ON/OFF compares the same accepted games.

    For a player, OFF is limited to games in which that player appears in an
    included five-player sample. No inactive/DNP games or inferred minutes.
    """
    groups={}
    club_totals={}
    for r in rows:
        club=r["club"]
        players=tuple(r["players"])
        add_counts(club_totals.setdefault(club,new_counts()),r)
        for size in (2,3,4):
            for group in combinations(players,size):
                bucket=groups.setdefault((club,group),dict(games=set(),**new_counts()))
                bucket["games"].update(r["games"])
                add_counts(bucket,r)
    output=[]
    for (club,group),r in sorted(groups.items()):
        output.append(dict(r,club=club,players=list(group),size=len(group),
                           games=sorted(r["games"]),**rate_row(r)))
    for club,total in club_totals.items():
        for size in (2,3,4):
            selected=[r for r in output if r["club"]==club and r["size"]==size]
            if any(sum(r[k] for r in selected)!=comb(5,size)*total[k] for k in COUNT_FIELDS):
                raise ValueError("Combination count conservation failed")
    return output


def derive_onoff(game_rows):
    """Per-player complement over that player's own sampled game set."""
    buckets={}
    for (club,gid),rows in sorted(game_rows.items()):
        total=new_counts()
        player_counts={}
        for players,r in rows.items():
            add_counts(total,r)
            for player in players:
                add_counts(player_counts.setdefault(player,new_counts()),r)
        for player,on in player_counts.items():
            off={k:total[k]-on[k] for k in COUNT_FIELDS}
            if any(v<0 for v in off.values()):
                raise ValueError("Negative ON/OFF complement")
            b=buckets.setdefault((club,player),dict(games=[],on=new_counts(),off=new_counts(),total=new_counts()))
            b["games"].append(gid)
            add_counts(b["on"],on)
            add_counts(b["off"],off)
            add_counts(b["total"],total)
    result=[]
    for (club,player),b in sorted(buckets.items()):
        if any(b["on"][k]+b["off"][k]!=b["total"][k] for k in COUNT_FIELDS):
            raise ValueError("ON/OFF count conservation failed")
        on=dict(b["on"],**rate_row(b["on"]))
        off=dict(b["off"],**rate_row(b["off"]))
        result.append(dict(club=club,player=player,games=sorted(b["games"]),on=on,off=off,
                           net_rtg_diff=on["net_rtg"]-off["net_rtg"] if on["net_rtg"] is not None and off["net_rtg"] is not None else None))
    return result


def aggregate(records, *, reference=False, unbalanced=False, repaired=False):
    if sum((reference,unbalanced,repaired))>1:
        raise ValueError("Do not mix reference scopes")
    scope=REPAIRED_SCOPE if repaired else UNBALANCED_SCOPE if unbalanced else REFERENCE_SCOPE if reference else SCOPE
    export_key='repaired_export' if repaired else 'unbalanced_export' if unbalanced else 'near_clock_export' if reference else 'stable_export'
    required=REPAIRED_GATES if repaired else UNBALANCED_GATES if unbalanced else REFERENCE_GATES if reference else REQUIRED_GATES
    clubs={}
    lineups={}
    game_rows={}
    accepted=[]
    rejected=Counter()
    seen=set()
    total_games=0
    for record in records:
        if "candidate" not in record:
            continue
        gid=str(record["game_id"])
        if not gid or gid in seen:
            raise ValueError("Missing or duplicate game ID")
        seen.add(gid)
        total_games+=1
        d=record.get("lineup_diagnostic",{})
        export=d.get(export_key)
        if not export:
            rejected["no_eligible_export"]+=1
            continue
        gates=d.get(export_key+"_gates",{})
        if any(gates.get(k) is not True for k in required) or d.get("error") or "error" in record["candidate"]:
            raise ValueError("Export failed an eligibility gate")
        if export.get("publishable") is not False or export.get("scope")!=scope:
            raise ValueError("Invalid export scope")
        included,total=checked_count(export.get("included")),checked_count(export.get("total"))
        if included>total:
            raise ValueError("Invalid sample coverage")
        sides=("home","away")
        if set(export["clubs"])!=set(sides) or set(export["lineups"])!=set(sides):
            raise ValueError("Missing side")
        if any(not isinstance(export["clubs"][s],str) or not export["clubs"][s] for s in sides) or export["clubs"]["home"]==export["clubs"]["away"]:
            raise ValueError("Invalid club identity")
        counts_by_side={}
        rows_by_side={}
        for s in sides:
            side_rows={}
            for row in export["lineups"][s]:
                key,counts=checked_row(row)
                if key in side_rows:
                    raise ValueError("Duplicate game lineup")
                side_rows[key]=counts
            rows_by_side[s]=side_rows
            totals={k:sum(r[k] for r in side_rows.values()) for k in COUNT_FIELDS}
            if totals["off_poss"]+totals["def_poss"]!=included:
                raise ValueError("Sample possession total mismatch")
            counts_by_side[s]=totals
        home,away=(counts_by_side[s] for s in sides)
        if home["off_poss"]!=away["def_poss"] or home["def_poss"]!=away["off_poss"] or home["pts"]!=away["opp_pts"] or home["opp_pts"]!=away["pts"]:
            raise ValueError("Sample side totals mismatch")
        if any(home[k]!=away["opp_"+k] or away[k]!=home["opp_"+k] for k in SAMPLE_EVENT_FIELDS):
            raise ValueError("Sample event side totals mismatch")
        if not included:
            rejected["empty_sample"]+=1
            continue
        accepted.append(gid)
        for s in sides:
            club=export["clubs"][s]
            game_rows[(club,gid)]=rows_by_side[s]
            cv=clubs.setdefault(club,dict(games=[],included=0,total=0))
            cv["games"].append(gid)
            cv["included"]+=included
            cv["total"]+=total
            for players,counts in rows_by_side[s].items():
                bucket=lineups.setdefault((club,players),dict(games=[],**{k:0 for k in COUNT_FIELDS}))
                bucket["games"].append(gid)
                for k in COUNT_FIELDS:
                    bucket[k]+=counts[k]
    rows=[]
    for (club,players),r in sorted(lineups.items()):
        o=100*r["pts"]/r["off_poss"] if r["off_poss"] else None
        de=100*r["opp_pts"]/r["def_poss"] if r["def_poss"] else None
        rows.append(dict(r,club=club,players=list(players),games=sorted(r["games"]),
                         off_rtg=o,def_rtg=de,net_rtg=o-de if o is not None and de is not None else None,
                         sample_metrics=sample_event_metrics(r)))
    for club,cv in clubs.items():
        cv["games"].sort()
        cv["coverage"]=cv["included"]/cv["total"] if cv["total"] else None
        if sum(r["off_poss"]+r["def_poss"] for r in rows if r["club"]==club)!=cv["included"]:
            raise ValueError("Aggregated club possession mismatch")
    groups=derive_groups_and_onoff(rows)
    onoff=derive_onoff(game_rows)
    return dict(schema_version=3,publishable=False,scope=scope,diagnostic_game_records=total_games,
                games=sorted(accepted),rejected=dict(rejected),clubs=clubs,lineups=rows,
                groups=groups,onoff=onoff,onoff_scope="player_present_in_included_sample_games")


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("log")
    parser.add_argument("output")
    args=parser.parse_args()
    records=[json.loads(l) for l in Path(args.log).read_text().splitlines() if l.startswith("{")]
    result=aggregate(records)
    Path(args.output).write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("lineups","clubs","groups","onoff")},ensure_ascii=False))
    print("gated clubs:",len(result["clubs"]),"gated lineups:",len(result["lineups"]),
          "groups:",len(result["groups"]),"onoff players:",len(result["onoff"]))


if __name__=="__main__":
    main()
