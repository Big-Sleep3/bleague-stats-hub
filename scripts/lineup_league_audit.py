"""League-wide read-only audit. Each game fetched once, scopes never pooled."""
import argparse
import json
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tts_probe import ROOT,fetch_v2
from lineup_validate import audit as rotation_audit
from lineup_minute_scoring import scoring_bins
from lineup_full_game_ratings import full_game_ratings, one_second_full_game_ratings
from possession_probe import audit as possession_audit
from lineup_clean_periods import clean_period_reference
from lineup_partial_pace import partial_pace,prefix_pace,aggregate_partial_pace
from lineup_sample_aggregate import aggregate
from lineup_pace_reference import aggregate_pace
from lineup_pace_zero_clock import aggregate_ft_buckets
from lineup_zero_tov_reference import aggregate_tov_buckets
from lineup_pace_near_clock import aggregate_near_pace,aggregate_unbalanced_pace,aggregate_repaired_pace

def fetch_games(games):
    # Bound in-flight downloads and preserve the original audit order.
    from concurrent.futures import ThreadPoolExecutor
    from collections import deque
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = deque()
        for g in games:
            pending.append((g, pool.submit(fetch_v2, str(g["game_id"]))))
            if len(pending) == 3:
                yield pending.popleft()
        yield from pending


def run(games,out, *, trace_scoring=False):
    out.mkdir(parents=True,exist_ok=True)
    records=[]; statuses=[]; clock=[]; unbalanced=[]; partial=[]; strict=[]; pace=[]; pace_ft=[]; pace_tov=[]; pace_near=[]; pace_low=[]; pace_repaired=[]; pace_partial=[]
    scoring=[]; full_rtg=[]; clock_rtg=[]
    single=[]
    for g, future in fetch_games(games):
        gid=str(g["game_id"])
        s=dict(game_id=gid,date=g.get("date"),clubs={k:g[k+"_abbr"] for k in ("home","away")})
        fresh=[]; near=[]; low=[]
        try:
            raw=future.result()
            try:scoring.append(scoring_bins(g,raw));s['minute_scoring']=True
            except ValueError as e:s['minute_scoring_error']=str(e)
            try:
                with redirect_stdout(StringIO()):
                    rotation_audit(g,fresh,raw=raw,clock_diagnostics=near,unbalanced_clock_diagnostics=low)
            except Exception as e:s["rotation_error"]=str(e)
            strict.extend(fresh);clock.extend(near);unbalanced.extend(low)
            s.update(exact_rotation=bool(fresh),clock_reference=bool(near),unbalanced_clock_reference=bool(low))
            d=possession_audit(g,raw=raw,verified_games=fresh,
                clock_reference=near[0] if near and not near[0]["exact_period_match"] else None,
                unbalanced_clock_reference=low[0] if low else None, trace_scoring=trace_scoring)
            diag=d["lineup_diagnostic"]
            records.append(dict(game_id=gid,candidate=d["possession_candidate"],lineup_diagnostic=diag))
            s["possession_candidate"]="error" not in d["possession_candidate"]
            if not s["possession_candidate"]:s["possession_error"]=d["possession_candidate"]["error"].split(":")[0]
            s["box_mismatches"]=[f"{side}:{k}" for side,checks in d["checks"].items() for k,v in checks.items()
                                 if v.get("matches") is False or v.get("raw_box_matches") is False]
            for k in ("stable_export","near_clock_export","unbalanced_export","repaired_export"):
                s[k]=bool(diag.get(k))
            if diag.get("error"):s["diagnostic_error"]=diag["error"]
            if diag.get("pace_reference"):pace.append(diag["pace_reference"])
            s["pace_reference"]=bool(diag.get("pace_reference"))
            try:
                if not s["stable_export"]:
                    raise ValueError("Strict lineup evidence unavailable")
                full_rtg.append(full_game_ratings(
                    diag.get("pace_reference") or diag.get("pace_ft_bucket_reference"), fresh[0] if fresh else None,
                    diag.get("raw_vs_ending_points"),
                    {side:g[side]["box"]["PTS"] for side in ("home","away")}))
                s["full_game_rtg_candidate"]=True
                s["full_game_rtg_zero_clock_ft"]=full_rtg[-1]["has_zero_clock_ft"]
            except (ValueError, KeyError, TypeError) as err:
                s["full_game_rtg_candidate"]=False
                s["full_game_rtg_blocker"]=str(err)
            if not s["full_game_rtg_candidate"] and not s["stable_export"]:
                try:
                    near_pace=diag.get("pace_near_reference")
                    low_pace=diag.get("pace_low_reference")
                    evidence=near_pace or low_pace
                    ref=(near[0] if near else None) if near_pace else (low[0] if low else None)
                    if diag.get("error") or ("error" in d["possession_candidate"]):
                        raise ValueError("Unresolved possession or lineup evidence")
                    clock_rtg.append(one_second_full_game_ratings(
                        evidence, ref, diag.get("raw_vs_ending_points"),
                        {side:g[side]["box"]["PTS"] for side in ("home","away")}))
                    s["one_second_full_game_rtg_candidate"]=True
                    s["full_game_rtg_zero_clock_ft"]=clock_rtg[-1]["has_zero_clock_ft"]
                except (ValueError, KeyError, TypeError) as err:
                    s["one_second_full_game_rtg_candidate"]=False
                    s["one_second_full_game_rtg_blocker"]=str(err)

            if (not s.get("full_game_rtg_candidate") and not s.get("one_second_full_game_rtg_candidate")
                    and not diag.get("error") and s["possession_candidate"] and not s["box_mismatches"]
                    and (diag.get("raw_vs_ending_points") or {}).get("match") is False):
                from lineup_full_game_ratings import single_club_ratings
                try:
                    pace_input=(diag.get("pace_reference") or diag.get("pace_ft_bucket_reference")) if fresh else (
                        diag.get("pace_near_reference") or diag.get("pace_low_reference"))
                    rotation_input=fresh or (near if diag.get("pace_near_reference") else low)
                    result=single_club_ratings(pace_input, rotation_input[0] if rotation_input else None,
                        diag["raw_vs_ending_points"], {k:g[k]["box"]["PTS"] for k in ("home","away")})
                    s["single_club_side"]=next(iter(result["lineups"]))
                    single.append(result)
                except (ValueError,KeyError,TypeError) as err:
                    s["single_club_blocker"]=str(err)
            if diag.get("pace_ft_bucket_reference"):pace_ft.append(diag["pace_ft_bucket_reference"])
            s["pace_ft_reference"]=bool(diag.get("pace_ft_bucket_reference"))
            if diag.get("pace_tov_bucket_reference"):pace_tov.append(diag["pace_tov_bucket_reference"])
            s["pace_tov_reference"]=bool(diag.get("pace_tov_bucket_reference"))
            if diag.get("pace_near_reference"):pace_near.append(diag["pace_near_reference"])
            s["pace_near_reference"]=bool(diag.get("pace_near_reference"))
            if diag.get("pace_low_reference"):pace_low.append(diag["pace_low_reference"])
            s["pace_low_reference"]=bool(diag.get("pace_low_reference"))
            if diag.get("pace_repaired_reference"):pace_repaired.append(diag["pace_repaired_reference"])
            s["pace_repaired_reference"]=bool(diag.get("pace_repaired_reference"))
            if diag.get("pace_reference_error"):s["pace_reference_error"]=diag["pace_reference_error"]
            for k in ("pace_near_error","pace_low_error","pace_repaired_error"):
                if diag.get(k):s[k]=diag[k]
            if any(s[k] for k in ("stable_export","near_clock_export","unbalanced_export","repaired_export")) and not any(s[k] for k in ("pace_reference","pace_ft_reference","pace_tov_reference","pace_near_reference","pace_low_reference","pace_repaired_reference")) and (near or low):
                try:
                    pp=partial_pace(g,raw,(near+low)[0])
                    if pp["accepted"]:pace_partial.append(pp)
                    s["pace_partial_reference"]=bool(pp["accepted"])
                except (ValueError,KeyError,TypeError) as err:s["pace_partial_error"]=str(err)
            if not any(s[k] for k in ("stable_export","near_clock_export","unbalanced_export","repaired_export")):
                try:
                    if near or low:
                        p=clean_period_reference(g,raw,(near+low)[0])
                    else:
                        from lineup_prefix_reference import leading_period_reference
                        try:
                            p=leading_period_reference(g,raw)
                        except (ValueError, KeyError, TypeError) as err:
                            from lineup_isolated_period import isolated_quarters_reference
                            s["prefix_error"]=str(err)
                            p=isolated_quarters_reference(g,raw)
                    if p.get("accepted"):partial.append(p)
                    if p.get("accepted") and (near or low or p.get("prefix_rotation")):
                        try:
                            pp=partial_pace(g,raw,(near+low)[0]) if near or low else prefix_pace(g,raw,p)
                            if pp["accepted"]:pace_partial.append(pp)
                            s["pace_partial_reference"]=bool(pp["accepted"])
                        except (ValueError,KeyError,TypeError) as err:s["pace_partial_error"]=str(err)
                    s["partial_periods"]=[q["period"] for q in p["accepted"]]
                    s["excluded_periods"]=[q["period"] for q in p["excluded"]]
                except Exception as e:s["partial_error"]=str(e)
        except Exception as e:s["audit_error"]=str(e)
        statuses.append(s)
        print(json.dumps(s,ensure_ascii=False),flush=True)
    if trace_scoring:
        audited = {r["game_id"]: r["lineup_diagnostic"] for r in records}
        traces = []
        for status in statuses:
            diagnostic = audited.get(status["game_id"], {})
            traces.append({
                "game_id": status["game_id"], "clubs": status["clubs"],
                "displaced_events": diagnostic.get("scoring_displacement_trace"),
                "comparison_error": (diagnostic.get("raw_vs_ending_error") or
                                     diagnostic.get("raw_scoring_error") or diagnostic.get("error") or
                                     status.get("possession_error") or status.get("audit_error")),
            })
        (out/"scoring-displacement-trace.json").write_text(
            json.dumps(dict(publishable=False, games=traces),ensure_ascii=False,indent=2))
    scopes=[("strict",{}),("near-clock",{"reference":True}),("unbalanced-box",{"unbalanced":True}),("repaired",{"repaired":True})]
    seen=set(); report={}
    for label,opts in scopes:
        data=aggregate(records,**opts)
        ids=set(data["games"])
        if seen&ids:raise ValueError("Duplicate game across reference scopes")
        seen.update(ids)
        (out/(label+"-ratings.json")).write_text(json.dumps(data,ensure_ascii=False))
        report[label]=dict(games=len(ids),clubs=len(data["clubs"]),lineups=len(data["lineups"]),
                          included=sum(c["included"] for c in data["clubs"].values())//2)
    partial_ids={g["game_id"] for g in partial}
    if partial_ids&seen or len(partial_ids)!=len(partial):raise ValueError("Overlapping partial games")
    club_coverage={}
    for s in statuses:
        for c in s["clubs"].values():
            b=club_coverage.setdefault(c,Counter())
            b["attempted"]+=1
            b["exact_rotation"]+=bool(s.get("exact_rotation"))
            b["rotation_reference"]+=bool(s.get("clock_reference") or s.get("unbalanced_clock_reference"))
            b["possession_candidate"]+=bool(s.get("possession_candidate"))
            for k in ("stable_export","near_clock_export","unbalanced_export","repaired_export"):
                b[k]+=bool(s.get(k))
            b["partial_reference"]+=bool(s.get("partial_periods"))
            b["pace_reference"]+=bool(s.get("pace_reference"))
            b["pace_ft_reference"]+=bool(s.get("pace_ft_reference"))
            b["pace_tov_reference"]+=bool(s.get("pace_tov_reference"))
            b["pace_near_reference"]+=bool(s.get("pace_near_reference"))
            b["pace_low_reference"]+=bool(s.get("pace_low_reference"))
            b["pace_repaired_reference"]+=bool(s.get("pace_repaired_reference"))
            b["pace_partial_reference"]+=bool(s.get("pace_partial_reference"))
    for name,data in (("clock-reference",clock),("unbalanced-clock-reference",unbalanced),
                      ("strict-rotation",strict),("partial-reference",partial),("game-status",statuses)):
        (out/(name+".json")).write_text(json.dumps(dict(publishable=False,games=data),ensure_ascii=False))
    pace_data=aggregate_pace(pace)
    (out/"exact-clock-pace-reference.json").write_text(json.dumps(pace_data,ensure_ascii=False))
    ft_data=aggregate_ft_buckets(pace_ft)
    if set(ft_data["games"])&set(pace_data["games"]):raise ValueError("Overlapping PACE scopes")
    (out/"pace-ft-bucket-reference.json").write_text(json.dumps(ft_data,ensure_ascii=False))
    tov_data=aggregate_tov_buckets(pace_tov)
    if set(tov_data["games"])&(set(ft_data["games"])|set(pace_data["games"])):raise ValueError("Overlapping TOV PACE scope")
    (out/"pace-tov-bucket-reference.json").write_text(json.dumps(tov_data,ensure_ascii=False))
    near_data=aggregate_near_pace(pace_near)
    if set(near_data["games"])&(set(tov_data["games"])|set(ft_data["games"])|set(pace_data["games"])):raise ValueError("Overlapping near-clock PACE scope")
    (out/"near-clock-pace-reference.json").write_text(json.dumps(near_data,ensure_ascii=False))
    low_data=aggregate_unbalanced_pace(pace_low)
    if set(low_data["games"])&set().union(*[set(d["games"]) for d in (pace_data,ft_data,tov_data,near_data)]):raise ValueError("Overlapping unbalanced PACE scope")
    (out/"unbalanced-clock-pace-reference.json").write_text(json.dumps(low_data,ensure_ascii=False))
    repaired_data=aggregate_repaired_pace(pace_repaired)
    if set(repaired_data["games"])&set().union(*[set(d["games"]) for d in (pace_data,ft_data,tov_data,near_data,low_data)]):raise ValueError("Overlapping repaired PACE scope")
    (out/"repaired-clock-pace-reference.json").write_text(json.dumps(repaired_data,ensure_ascii=False))
    partial_data=aggregate_partial_pace(pace_partial)
    if set(partial_data["games"])&set().union(*[set(d["games"]) for d in (pace_data,ft_data,tov_data,near_data,low_data,repaired_data)]):raise ValueError("Overlapping partial PACE scope")
    (out/"partial-clock-pace-reference.json").write_text(json.dumps(partial_data,ensure_ascii=False))
    summary=dict(publishable=False,pace_partial_reference_games=len(partial_data["games"]),pace_repaired_reference_games=len(repaired_data["games"]),pace_low_reference_games=len(low_data["games"]),pace_near_reference_games=len(near_data["games"]),pace_tov_reference_games=len(tov_data["games"]),pace_ft_reference_games=len(ft_data["games"]),pace_reference_games=len(pace_data["games"]),pace_reference_clubs=len({r["club"] for r in pace_data["rows"]}),pace_reference_rows=len(pace_data["rows"]),attempted=len(games),clubs=len(club_coverage),scopes=report,
                 partial_games=len(partial),partial_periods=sum(len(g["accepted"]) for g in partial),
                 partial_included=sum(g["included"] for g in partial),
                 covered_games=len(seen|partial_ids),club_coverage=club_coverage)
    summary["full_game_rtg_candidates"]=len(full_rtg)
    summary["full_game_rtg_blockers"]=dict(Counter(
        s.get("full_game_rtg_blocker", "Audit unavailable") for s in statuses if not s.get("full_game_rtg_candidate")))
    summary["one_second_full_game_rtg_candidates"]=len(clock_rtg)
    summary["full_game_rtg_verified_zero_clock_ft_games"]=sum(g["has_zero_clock_ft"] for g in full_rtg+clock_rtg)
    summary["one_second_full_game_rtg_clubs"]=len({c for g in clock_rtg for c in g["clubs"].values()})
    summary["one_second_full_game_rtg_blockers"]=dict(Counter(
        s["one_second_full_game_rtg_blocker"] for s in statuses if "one_second_full_game_rtg_blocker" in s))
    (out/"one-second-full-game-rtg-candidates.json").write_text(
        json.dumps(dict(publishable=False,games=clock_rtg),ensure_ascii=False))
    (out/"full-game-rtg-candidates.json").write_text(
        json.dumps(dict(publishable=False,games=full_rtg),ensure_ascii=False))
    (out/"minute-scoring.json").write_text(json.dumps(scoring,ensure_ascii=False))
    summary["single_club_candidates"]=len(single)
    (out/"single-club.json").write_text(json.dumps(single,ensure_ascii=False))
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--club");p.add_argument("--game-id",action="append",default=[])
    p.add_argument("--trace-scoring",action="store_true",help="Write a non-publishable per-event comparison trace")
    p.add_argument("--output",type=Path,default=Path("lineup-league-audit"))
    a=p.parse_args()
    games=list(json.loads((ROOT/"data/defense-games.json").read_text())["games"].values())
    games=[g for g in games if (not a.club or a.club in (g["home_abbr"],g["away_abbr"])) and
           (not a.game_id or str(g["game_id"]) in a.game_id)]
    if not games or (a.game_id and set(a.game_id)!={str(g["game_id"]) for g in games}):raise ValueError("No matching games")
    games.sort(key=lambda g:(g.get("date",""),str(g["game_id"])),reverse=True)
    if len({str(g["game_id"]) for g in games})!=len(games):raise ValueError("Duplicate game")
    run(games,a.output,trace_scoring=a.trace_scoring)
