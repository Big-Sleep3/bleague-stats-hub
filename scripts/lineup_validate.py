import json
import argparse
from collections import defaultdict
from tts_probe import ROOT, fetch_v2, clock_seconds
from lineup_adapter import normalize
from lineup_core import reconstruct
from rotation_core import rotation, minute_bins

def audit(game, verified=None, *, raw=None, clock_diagnostics=None, unbalanced_clock_diagnostics=None):
    if raw is None:raw=fetch_v2(game["game_id"])
    if str(raw["Game"]["ScheduleKey"]) != str(game["game_id"]):
        raise ValueError("Game identity mismatch")
    starters, events=normalize(raw)
    periods=max(e["period"] for e in events)
    if periods<4:
        raise ValueError("Incomplete game")
    seconds={}
    period_seconds={}
    for side in ("home","away"):
        rows=raw[side.title()+"Boxscores"]
        per=defaultdict(dict)
        for r in rows:
            p=r.get("PeriodCategory")
            if p not in range(1,periods+1) or not r.get("PlayerID"):
                continue
            pid=str(r["PlayerID"])
            t=0 if r["PlayTime"]=="DNP" else clock_seconds(r["PlayTime"])
            if t is None or pid in per[p]:
                raise ValueError("Invalid period BOX")
            per[p][pid]=t
        if set(per)!=set(range(1,periods+1)):
            raise ValueError("Missing period BOX")
        period_seconds[side]=per
        seconds[side]={pid:sum(x.get(pid,0) for x in per.values()) for pid in set().union(*per.values())}
    lengths=[600]*4+[300]*(periods-4)
    rot=rotation(starters,events,lengths,seconds)
    bins={s:{p:minute_bins(spans,lengths) for p,spans in players.items()} for s,players in rot["intervals"].items()}
    for side,players in bins.items():
        for q,n in enumerate(lengths):
            for m in range(n//60):
                if sum(b[q][m] for b in players.values())!=300:
                    raise ValueError("Heatmap team minute coverage mismatch")
    period_delta={}
    for side,players in bins.items():
        period_delta[side]={}
        for q in range(periods):
            expected=period_seconds[side][q+1]
            actual={p:sum(b[q]) for p,b in players.items()}
            diff={p:actual.get(p,0)-expected.get(p,0) for p in set(actual)|set(expected) if actual.get(p,0)!=expected.get(p,0)}
            if diff:
                period_delta[side][q+1]=diff
    diagnostics={}
    for side,quarters in period_seconds.items():
        diagnostics[side]={}
        for q,expected in quarters.items():
            diff=period_delta[side].get(q,{})
            diagnostics[side][q]={
                "official_team_seconds":sum(expected.values()),
                "required_team_seconds":5*lengths[q-1],
                "official_team_delta":sum(expected.values())-5*lengths[q-1],
                "max_player_delta":max((abs(v) for v in diff.values()),default=0),
                "affected_players":len(diff),
                "net_player_delta":sum(diff.values())
            }
    print(json.dumps({"game_id":game["game_id"],"box_clock_diagnostics":diagnostics,"publishable":False},ensure_ascii=False))
    boundary_candidates=[]
    for side,quarters in period_delta.items():
        for q,diff in quarters.items():
            for e in events:
                if e["kind"]=="sub" and e["side"]==side and e["period"]==q and set(e["out"]+e["in"])&set(diff):
                    boundary_candidates.append({"side":side,"period":q,"clock":e["clock"],"out":e["out"],"in":e["in"]})
    print(json.dumps({"game_id":game["game_id"],"rotation_boundary_candidates":boundary_candidates,"publishable":False},ensure_ascii=False))
    print(json.dumps({"game_id":game["game_id"],"period_seconds_delta":period_delta,"publishable":False},ensure_ascii=False))
    print(json.dumps({"game_id":game["game_id"],"rotation_candidate":True,"exact_box_match":rot["exact_box_match"],"seconds_delta":rot["seconds_delta"],"heatmap_players":{s:len(v) for s,v in bins.items()},"publishable":False},ensure_ascii=False))
    if not any(period_delta.values()) and rot["exact_box_match"]:
        print(json.dumps({"game_id":game["game_id"],"rotation_exact_candidate":True,"clubs":{s:game.get(s+"_abbr") for s in seconds},"lengths":lengths,"bins":bins,"intervals":rot["intervals"],"publishable":False},ensure_ascii=False))
    if clock_diagnostics is not None:
        # Separate raw-PBP clock candidate. Never adjust timestamps to fit BOX.
        # Require balanced official quarter totals and <=1s discrepancy per
        # player/quarter; also require team game score conservation.
        qs=[q for side in diagnostics.values() for q in side.values()]
        if all(q["official_team_delta"]==0 and q["max_player_delta"]<=1 for q in qs):
            observed={s:{pid:sum(sum(q) for q in b) for pid,b in players.items()} for s,players in bins.items()}
            candidate=reconstruct(starters,events,lengths,observed,{s:game[s]["box"]["PTS"] for s in seconds})
            clock_diagnostics.append(dict(game_id=game["game_id"],date=game.get("date"),
                clubs={s:game.get(s+"_abbr") for s in seconds},lineups=candidate,lengths=lengths,bins=bins,intervals=rot["intervals"],
                exact_box_match=rot["exact_box_match"],exact_period_match=not any(period_delta.values()),
                period_seconds_delta=period_delta,seconds_delta=rot["seconds_delta"],
                clock_basis="unmodified_official_pbp_integer_clock",publishable=False))
    if unbalanced_clock_diagnostics is not None:
        # Separate, lower-confidence clock-only evidence. Never modify PBP or
        # classify an unbalanced official quarter as verified or near-clock.
        qs=[q for side in diagnostics.values() for q in side.values()]
        if all(q["max_player_delta"]<=1 for q in qs) and any(q["official_team_delta"]!=0 for q in qs):
            observed={s:{pid:sum(sum(q) for q in b) for pid,b in players.items()} for s,players in bins.items()}
            candidate=reconstruct(starters,events,lengths,observed,{s:game[s]["box"]["PTS"] for s in seconds})
            unbalanced_clock_diagnostics.append(dict(game_id=game["game_id"],date=game.get("date"),
                clubs={s:game.get(s+"_abbr") for s in seconds},lineups=candidate,lengths=lengths,bins=bins,intervals=rot["intervals"],
                exact_box_match=False,exact_period_match=False,
                period_seconds_delta=period_delta,seconds_delta=rot["seconds_delta"],
                box_clock_diagnostics=diagnostics,
                clock_basis="unmodified_official_pbp_integer_clock",
                scope="unbalanced_official_box_clock_reference_only",publishable=False))
    result=reconstruct(starters,events,lengths,seconds,{s:game[s]["box"]["PTS"] for s in seconds})
    if not any(period_delta.values()):
        print(json.dumps({"game_id":game["game_id"],"lineup_exact_candidate":True,"clubs":{s:game.get(s+"_abbr") for s in seconds},"lineup_rows":result,"publishable":False},ensure_ascii=False))
    if verified is not None and not any(period_delta.values()) and rot["exact_box_match"]:
        verified.append({"game_id":game["game_id"],"date":game.get("date"),"clubs":{s:game.get(s+"_abbr") for s in seconds},"lengths":lengths,"bins":bins,"intervals":rot["intervals"],"lineups":result,"exact_box_match":True,"exact_period_match":True})
    return {"game_id":game["game_id"],"lineups":{s:len(v) for s,v in result.items()},"candidate_box_match":True,"publishable":False}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--game-id")
    parser.add_argument("--all",action="store_true")
    parser.add_argument("--output")
    args=parser.parse_args()
    games=json.loads((ROOT/"data/defense-games.json").read_text())["games"].values()
    ordered=sorted(games,key=lambda g:(g.get("date",""),str(g["game_id"])),reverse=True)
    selected=[]
    covered=set()
    for g in ordered:
        clubs={g.get("home_abbr"),g.get("away_abbr")}-{None,""}
        if clubs-covered:
            selected.append(g)
            covered.update(clubs)
    for g in [g for g in ordered if "信州" in (g.get("home_abbr"),g.get("away_abbr"))][:5]:
        if g not in selected:
            selected.append(g)
    if args.all:
        selected=ordered
        covered={g.get(s+"_abbr") for g in selected for s in ("home","away")}-{None,""}
    if args.game_id:
        selected=[g for g in ordered if str(g["game_id"])==args.game_id]
        if not selected:
            raise SystemExit("Unknown game ID")
        covered={g.get(s+"_abbr") for g in selected for s in ("home","away")}
    print(json.dumps({"audit_games":len(selected),"clubs":sorted(covered),"publishable":False},ensure_ascii=False))
    verified=[]
    for g in selected:
        try:
            print(json.dumps(audit(g,verified),ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"game_id":g["game_id"],"rejected":str(e),"publishable":False},ensure_ascii=False))

    if args.output:
        from pathlib import Path
        target=Path(args.output)
        target.write_text(json.dumps({"games":verified,"attempted":len(selected),"verified":len(verified)},ensure_ascii=False))
