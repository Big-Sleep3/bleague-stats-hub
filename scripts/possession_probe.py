"""Read-only possession-ending event inventory; not a possession count."""
import json
import re
from collections import Counter
from tts_probe import ROOT,fetch_v2,integer,team_side,clock_seconds
FOUL_CODES = {20, 21, 22, 23, 24, 25, 91, 92, 93, 94}
FT_CODES = {7, 8}


def ft_sequences(rows):
    """Group by period/clock in feed order, retaining player and event identity."""
    groups = {}
    for index, row in enumerate(rows):
        key = (row.get('Period'), row.get('RestTime'))
        entry = {k: row.get(k) for k in ('No', 'ActionCD1', 'ActionCD2', 'ActionCD3', 'HomeAway', 'PlayerID1', 'PlayText', 'Score')}
        entry['source_index'] = index
        groups.setdefault(key, []).append(entry)
    result = []
    for (period, clock), events in groups.items():
        awards, attempts = Counter(), Counter()
        unknown = []
        unclassified = []
        for event in events:
            code = int(event['ActionCD1'])
            side = str(event['HomeAway'])
            m = re.search(r'フリースローオンファウル([0-3])', str(event['PlayText']))
            if m and code not in FOUL_CODES:
                unclassified.append({'no': event['No'], 'code': code, 'award_text': m.group(0)})
            if code in FOUL_CODES:
                if not m or side not in ('1', '2'):
                    unknown.append(event['No'])
                elif int(m.group(1)):
                    awards['2' if side == '1' else '1'] += int(m.group(1))
            elif code in FT_CODES:
                attempts[side] += 1
        if not awards and not attempts and not unknown and not unclassified:
            continue
        if awards == attempts and not unknown and not unclassified and not any(int(e['ActionCD1']) in (20, 21, 91, 92, 93, 94) for e in events):
            continue
        result.append({'period': period, 'clock': clock, 'awards': dict(awards),
                       'attempts': dict(attempts), 'unknown_fouls': unknown,
                       'unclassified_awards': unclassified,
                       'events': events,
                       'adjacent_rows': [dict(r, source_index=i) for i, r in enumerate(rows)
                                         if max(0, events[0]['source_index']-3) <= i <= events[-1]['source_index']+3],
                       'publishable': False})
    return result


def self_test():
    def row(code, side, player, desc='', no=0):
        return dict(ActionCD1=code, HomeAway=side, PlayerID1=player,
                    PlayText=desc, Period=2, RestTime='0:23', No=no)
    ordinary = [row(22, 2, 'f', 'フリースローオンファウル2', 1),
                row(15, 1, 's', no=2), row(7, 1, 's', no=3),
                row(8, 1, 's', no=4)]
    assert ft_sequences(ordinary) == []
    # Synthetic unknown code: do not presume its meaning or change award count.
    disputed = ordinary[:2] + [row(999, 2, None, 'フリースローオンファウル1', 5),
                               row(7, 1, 't', no=6)] + ordinary[2:]
    result = ft_sequences(disputed)[0]
    assert result['awards'] == {'1': 2} and result['attempts'] == {'1': 3}
    assert result['unclassified_awards'][0]['code'] == 999
    assert [e['source_index'] for e in result['events']] == list(range(6))
    assert result['events'][3]['PlayerID1'] == 't'
    assert len(result['adjacent_rows']) == 6 and not result['publishable']
    print('FT diagnostic self-test passed')



_check_ft_sequences = self_test


def raw_scoring_events(rows):
    """Keep scoring evidence independent of any possession reconstruction."""
    points = {1: 3, 3: 2, 4: 2, 7: 1}
    events = []
    for i, row in enumerate(rows):
        code = integer(row.get("ActionCD1"))
        if code not in points:
            continue
        side = team_side(row)
        if side not in ("home", "away"):
            raise ValueError("Missing raw scoring side")
        events.append({"id": len(events), "source_index": i, "side": side,
                       "kind": "ft_made" if code == 7 else "made",
                       "points": points[code], "source_no": row.get("No")})
    return events

def _check_raw_scoring_events():
    rows = [{"ActionCD1": 8, "HomeAway": 1},
            {"ActionCD1": 7, "HomeAway": 1, "No": 10},
            {"ActionCD1": 999, "HomeAway": 2},
            {"ActionCD1": 1, "HomeAway": 2, "No": 20}]
    ev = raw_scoring_events(rows)
    assert [e["source_index"] for e in ev] == [1, 3]
    assert [e["points"] for e in ev] == [1, 3]
    assert [e["side"] for e in ev] == ["home", "away"]
    try:
        raw_scoring_events([{"ActionCD1": 7}])
    except ValueError:
        pass
    else:
        raise AssertionError("Missing scoring side accepted")
    print("Raw scoring event tests passed")

def scoring_event_diagnostic(events, snapshots, official_points, actual=None):
    """Score each basket/FT at its own on-court snapshot, not at possession end."""
    sides = ("home", "away")
    points = {side: {} for side in sides}
    for e in events:
        kind = e["kind"]
        if kind not in ("made", "ft_made"):
            continue
        owner = e["side"]
        if owner not in sides:
            raise ValueError("Unknown scoring side")
        value = e.get("points", 2) if kind == "made" else 1
        if value not in ((2, 3) if kind == "made" else (1,)):
            raise ValueError("Invalid scoring event")
        snap = snapshots[e["id"]]
        if set(snap) != set(sides):
            raise ValueError("Missing scoring lineup")
        keys = {s: tuple(sorted(snap[s])) for s in sides}
        if any(len(k) != 5 for k in keys.values()) or len(set(keys["home"] + keys["away"])) != 10:
            raise ValueError("Invalid scoring lineup")
        for side in sides:
            bucket = points[side].setdefault(keys[side], {"pts": 0, "opp_pts": 0})
            bucket["pts" if side == owner else "opp_pts"] += value
    result = {"publishable": False, "score_conservation_match": True, "verified_lineup_comparison": None}
    for side in sides:
        other = "away" if side == "home" else "home"
        for field, owner in (("pts", side), ("opp_pts", other)):
            if sum(r[field] for r in points[side].values()) != official_points[owner]:
                raise ValueError("Scoring-event point conservation failed")
    if actual is not None:
        comparison = {}
        for side in sides:
            expected = {}
            for row in actual[side]:
                key = tuple(sorted(row["players"]))
                if key in expected:
                    raise ValueError("Duplicate verified lineup")
                expected[key] = row
            differences = []
            for key in sorted(set(expected) | set(points[side])):
                a = expected.get(key, {})
                b = points[side].get(key, {})
                delta = {k: b.get(k, 0) - a.get(k, 0) for k in ("pts", "opp_pts")}
                if any(delta.values()):
                    differences.append({"players": list(key), "delta": delta})
            comparison[side] = {"affected_lineups": len(differences), "differences": differences}
        result["verified_lineup_comparison"] = comparison
        result["verified_lineup_match"] = all(not r["differences"] for r in comparison.values())
    return result

def scoring_event_displacement(events, snap, raw_events, raw_snap, *, on_displacement=None):
    """Count scoring points shifted per event, before opposite shifts cancel."""
    from possession_core import possessions
    sides = ("home", "away")
    ends = {p["end"]: p for p in possessions(events)}
    raw_by_no = {}
    for e in raw_events:
        no = e.get("source_no")
        if no is None or str(no) in raw_by_no:
            raise ValueError("Missing or duplicate raw scoring identity")
        raw_by_no[str(no)] = e
    seen = set()
    active = []
    counts = {s: {"pts": 0, "opp_pts": 0} for s in sides}
    displaced_events = {s: 0 for s in sides}
    affected_possessions = {s: 0 for s in sides}
    def value(e):
        return 1 if e["kind"] == "ft_made" else e.get("points", 2)
    for e in events:
        if e["kind"] in ("made", "ft_made"):
            active.append(e)
        if e["id"] not in ends:
            continue
        p = ends[e["id"]]
        if sum(value(x) for x in active) != p["points"]:
            raise ValueError("Possession scoring event sum mismatch")
        shifted = set()
        for x in active:
            no = str(x.get("source_no"))
            raw = raw_by_no.get(no)
            if raw is None or no in seen:
                raise ValueError("Missing or duplicate normalized scoring identity")
            seen.add(no)
            if (raw["kind"], raw["side"], value(raw)) != (x["kind"], p["side"], value(x)) or x["side"] != p["side"]:
                raise ValueError("Normalized scoring event differs from raw")
            changed = []
            for s in sides:
                if tuple(sorted(raw_snap[raw["id"]][s])) != tuple(sorted(snap[e["id"]][s])):
                    field = "pts" if s == p["side"] else "opp_pts"
                    counts[s][field] += value(raw)
                    displaced_events[s] += 1
                    shifted.add(s)
                    changed.append(s)
            if changed and on_displacement is not None:
                on_displacement(raw, x, e, raw_snap[raw["id"]], snap[e["id"]], changed)
        for s in shifted:
            affected_possessions[s] += 1
        active = []
    if active or seen != set(raw_by_no):
        raise ValueError("Unmatched raw scoring events")
    return {s: {"gross_redistributed_points": counts[s],
                "displaced_scoring_events": displaced_events[s],
                "affected_possessions": affected_possessions[s]} for s in sides}


def ending_vs_raw_scoring(events, snap, raw_events, raw_snap, official_points, *, on_displacement=None):
    """Compare actual raw scoring snapshots with possession-end allocation.

    Independent of strict rotation BOX availability. This is a diagnostic
    comparison, not a certification of either possession or lineup accuracy.
    """
    from possession_lineups import aligned_points
    ending = aligned_points(events, snap)
    ending_rows = {s: [dict(r, players=list(players))
                       for players, r in ending[s].items()] for s in ending}
    comparison = scoring_event_diagnostic(
        raw_events, raw_snap, official_points, ending_rows)
    sides = comparison["verified_lineup_comparison"]
    gross = scoring_event_displacement(events, snap, raw_events, raw_snap, on_displacement=on_displacement)
    for side, data in sides.items():
        # Delta = raw scoring lineup points minus possession-ending points.
        # Positive and negative amounts must balance for each point category.
        moved = {}
        for field in ("pts", "opp_pts"):
            vals = [r["delta"][field] for r in data["differences"]]
            if sum(vals):
                raise ValueError("Raw versus ending score conservation failed")
            moved[field] = sum(v for v in vals if v > 0)
        data["net_redistributed_points"] = moved
        data.update(gross[side])
        if any(moved[k] > data["gross_redistributed_points"][k] for k in moved):
            raise ValueError("Net redistribution exceeds event-level displacement")
    return {"publishable": False, "delta_convention": "raw_minus_ending",
            "match": comparison["verified_lineup_match"], "sides": sides}



def scoring_displacement_row(raw, score, end, scoring_fives, ending_fives, sides, rows):
    """Preserve the feed rows needed to review a displaced scoring event.

    A substitution is evidence of a lineup change, not permission to reorder
    the source or change eligibility for full-game ratings.
    """
    first, last = score["source_index"], end["source_index"]
    if not 0 <= first <= last < len(rows):
        raise ValueError("Invalid scoring displacement source span")
    context = []
    for row in rows[first + 1:last + 1]:
        if integer(row.get("ActionCD1")) in FOUL_CODES | FT_CODES | {16, 86, 87}:
            context.append({k: row.get(k) for k in ("No", "Period", "RestTime", "ActionCD1",
                                                    "HomeAway", "PlayerID1", "PlayText")})
    def anchor(e):
        row = rows[e["source_index"]]
        return {"no": row.get("No"), "period": row.get("Period"), "clock": row.get("RestTime"),
                "kind": e["kind"], "side": e["side"]}
    return {
        "scoring_event": dict(anchor(score), points=raw["points"], and_one=bool(score.get("and_one")),
                              technical_ft=bool(score.get("technical_ft")),
                              retains_ball=bool(score.get("retains_ball"))),
        "possession_end": anchor(end),
        "changed_sides": sides,
        "scoring_fives": scoring_fives,
        "ending_fives": ending_fives,
        "intervening_fouls_ft_and_substitutions": context,
    }

def _check_scoring_event_diagnostic():
    # Made basket followed by a substitution and an and-one FT.
    h1, h2, a = list(range(5)), [0, 1, 2, 3, 10], list(range(5, 10))
    events = [{"id": 0, "kind": "made", "side": "home", "points": 2, "source_no": 100},
              {"id": 1, "kind": "ft_made", "side": "home", "source_no": 101}]
    snapshots = {0: {"home": h1, "away": a}, 1: {"home": h2, "away": a}}
    actual = {"home": [{"players": h1, "pts": 2, "opp_pts": 0},
                       {"players": h2, "pts": 1, "opp_pts": 0}],
              "away": [{"players": a, "pts": 0, "opp_pts": 3}]}
    result = scoring_event_diagnostic(events, snapshots, {"home": 3, "away": 0}, actual)
    if not result["verified_lineup_match"] or result["publishable"]:
        raise AssertionError("Scoring-event attribution regression")
    # Ending attribution puts all three points on the second lineup.
    normalized = [dict(id=0,kind="start",side="home"),
                  dict(id=1,kind="made",side="home",points=2,and_one=True,source_no=100),
                  dict(id=2,kind="ft_made",side="home",last=True,source_no=101)]
    norm_snap = {0:snapshots[0],1:snapshots[0],2:snapshots[1]}
    diag = ending_vs_raw_scoring(normalized,norm_snap,events,snapshots,{"home":3,"away":0})
    assert not diag["match"] and not diag["publishable"]
    assert diag["sides"]["home"]["net_redistributed_points"] == {"pts":2,"opp_pts":0}
    assert diag["sides"]["away"]["net_redistributed_points"] == {"pts":0,"opp_pts":0}
    assert diag["sides"]["home"]["affected_lineups"] == 2
    assert diag["sides"]["home"]["gross_redistributed_points"] == {"pts":2,"opp_pts":0}
    assert diag["sides"]["home"]["affected_possessions"] == 1
    # Reverse the shift in a second and-one: net movement cancels, gross does not.
    ev2 = normalized + [dict(e,id=e["id"]+3,**({"source_no":e["source_no"]+2} if "source_no" in e else {})) for e in normalized]
    raw2 = events + [dict(e,id=e["id"]+2,source_no=e["source_no"]+2) for e in events]
    ns2 = dict(norm_snap)
    ns2.update({3:snapshots[1],4:snapshots[1],5:snapshots[0]})
    rs2 = dict(snapshots)
    rs2.update({2:snapshots[1],3:snapshots[0]})
    cancel = ending_vs_raw_scoring(ev2,ns2,raw2,rs2,{"home":6,"away":0})
    assert cancel["match"]
    assert cancel["sides"]["home"]["net_redistributed_points"] == {"pts":0,"opp_pts":0}
    assert cancel["sides"]["home"]["gross_redistributed_points"] == {"pts":4,"opp_pts":0}
    assert cancel["sides"]["home"]["affected_possessions"] == 2
    try:
        scoring_event_displacement(normalized,norm_snap,events[:1],snapshots)
    except ValueError:
        pass
    else:
        raise AssertionError("Unmatched scoring event accepted")
    actual["home"][0]["pts"] = 1
    actual["home"][1]["pts"] = 2
    if scoring_event_diagnostic(events, snapshots, {"home": 3, "away": 0}, actual)["verified_lineup_match"]:
        raise AssertionError("Scoring-event difference not detected")
    try:
        scoring_event_diagnostic(events, snapshots, {"home": 2, "away": 0})
    except ValueError:
        pass
    else:
        raise AssertionError("Scoring-event score mismatch not detected")

from lineup_sample_aggregate import SAMPLE_EVENT_FIELDS, sample_event_metrics


def sample_event_counts(rows, events):
    """Count observed box events only within the selected possession span.

    Shot type comes from the raw action code, never from made/miss guesswork.
    A defensive rebound belongs to the rebounding side at the possession end.
    These are partial-sample counts, not full lineup box scores.
    """
    mapping = {1:("made",("fgm","fga","three_pm","three_pa")),
               2:("miss",("fga","three_pa")),
               3:("made",("fgm","fga")),4:("made",("fgm","fga")),
               5:("miss",("fga",)),6:("miss",("fga",)),
               7:("ft_made",("ftm","fta")),8:("ft_miss",("fta",)),
               9:("dreb",("dreb",)),18:("dreb",("dreb",)),
               10:("oreb",("oreb",)),19:("oreb",("oreb",)),
               13:("turnover",("tov",)),17:("turnover",("tov",))}
    totals={s:Counter() for s in ("home","away")}
    seen=set()
    for e in events:
        if e["kind"] in ("start","period_end"):
            continue
        i=e["source_index"]
        if not 0<=i<len(rows) or i in seen:
            raise ValueError("Missing or repeated sample stat source")
        seen.add(i)
        code=integer(rows[i].get("ActionCD1"))
        if code not in mapping or mapping[code][0]!=e["kind"] or e["side"] not in totals:
            raise ValueError("Raw sample stat event mismatch")
        if rows[i].get("HomeAway") is not None and team_side(rows[i])!=e["side"]:
            raise ValueError("Raw sample stat side mismatch")
        totals[e["side"]].update(mapping[code][1])
    return totals



def stable_rating_sample(rows, events, snap):
    """Matched numerator/denominator sample; not full-game lineup ratings.

    Exclude technical-FT possessions and every observed substitution between
    the first normalized action and the end, including changes reversed
    before the next action. Earlier unobserved possession starts are unknown.
    """
    from possession_core import possessions
    ps = possessions(events)
    ends = {p["end"]: p for p in ps}
    sides = ("home", "away")
    stats = {s: {} for s in sides}
    excluded = Counter()
    included_points = Counter()
    excluded_points = Counter()
    included_by_owner = Counter()
    included_event_totals = {s:Counter() for s in sides}
    active = None
    count = 0
    for e in events:
        if e["kind"] == "start":
            if active is not None:
                raise ValueError("Overlapping sample possession")
            active = []
        if active is None:
            continue
        active.append(e)
        if e["id"] not in ends:
            continue
        p = ends[e["id"]]
        first, last = active[0]["source_index"], e["source_index"]
        if not (0 <= first <= last < len(rows)):
            raise ValueError("Invalid raw event span")
        reason = None
        if any(x.get("technical_ft") for x in active):
            reason = "technical_ft"
        elif any(integer(row.get("ActionCD1")) in (86,87) for row in rows[first:last+1]):
            reason = "raw_substitution"
        elif any(len({tuple(sorted(snap[x["id"]][s])) for x in active}) != 1 for s in sides):
            reason = "snapshot_change"
        if reason:
            excluded[reason] += 1
            excluded_points[p["side"]] += p["points"]
        else:
            count += 1
            included_by_owner[p["side"]] += 1
            included_points[p["side"]] += p["points"]
            event_counts=sample_event_counts(rows,active)
            for s in sides:
                included_event_totals[s].update(event_counts[s])
            for s in sides:
                players = tuple(sorted(snap[e["id"]][s]))
                if len(players) != 5 or len(set(players)) != 5:
                    raise ValueError("Invalid sample lineup")
                row = stats[s].setdefault(players, dict(off_poss=0,def_poss=0,pts=0,opp_pts=0,
                    **{prefix+k:0 for prefix in ("","opp_") for k in SAMPLE_EVENT_FIELDS}))
                other="away" if s=="home" else "home"
                for k in SAMPLE_EVENT_FIELDS:
                    row[k]+=event_counts[s][k]
                    row["opp_"+k]+=event_counts[other][k]
                offense = s == p["side"]
                row["off_poss" if offense else "def_poss"] += 1
                row["pts" if offense else "opp_pts"] += p["points"]
        active = None
    if active is not None or count + sum(excluded.values()) != len(ps):
        raise ValueError("Sample possession conservation failed")
    for s in sides:
        other = "away" if s == "home" else "home"
        if included_points[s] + excluded_points[s] != sum(p["points"] for p in ps if p["side"] == s):
            raise ValueError("Sample point conservation failed")
        for field, expected in (("pts", included_points[s]), ("opp_pts", included_points[other]),
                                ("off_poss", included_by_owner[s]), ("def_poss", included_by_owner[other])):
            if sum(row[field] for row in stats[s].values()) != expected:
                raise ValueError("Sample lineup conservation failed")
        for field in SAMPLE_EVENT_FIELDS:
            if (sum(r[field] for r in stats[s].values())!=included_event_totals[s][field]
                    or sum(r["opp_"+field] for r in stats[s].values())!=included_event_totals[other][field]):
                raise ValueError("Sample stat conservation failed")
        for r in stats[s].values():
            for prefix,point_field in (("","pts"),("opp_","opp_pts")):
                if 2*r[prefix+"fgm"]+r[prefix+"three_pm"]+r[prefix+"ftm"]!=r[point_field]:
                    raise ValueError("Sample shot scoring conservation failed")
    output = {}
    for s in sides:
        output[s] = []
        for players, row in sorted(stats[s].items()):
            o = 100 * row["pts"] / row["off_poss"] if row["off_poss"] else None
            d = 100 * row["opp_pts"] / row["def_poss"] if row["def_poss"] else None
            output[s].append(dict(row, players=list(players), off_rtg=o, def_rtg=d,
                                  net_rtg=o-d if o is not None and d is not None else None,
                                  sample_metrics=sample_event_metrics(row)))
    return {"publishable": False, "scope": "observed_stable_possessions_only",
            "total": len(ps), "included": count, "excluded": dict(excluded),
            "included_points": {s: included_points[s] for s in sides},
            "excluded_points": {s: excluded_points[s] for s in sides},
            "coverage": count / len(ps) if ps else None, "lineups": output,
            "included_event_totals":{s:{k:included_event_totals[s][k] for k in SAMPLE_EVENT_FIELDS} for s in sides}}

def _check_stable_rating_sample():
    # A normal basket, a possession with a hidden/reversed substitution,
    # and a technical FT followed by an ordinary made FT.
    rows = [{"ActionCD1": c} for c in (3, 5, 87, 86, 3, 7, 7)]
    specs = [(0,"start","home",{}),(0,"made","home",{}),
             (1,"start","away",{}),(1,"miss","away",{}),
             (4,"made","away",{}),
             (5,"start","home",{}),(5,"ft_made","home",{"technical_ft":True,"retains_ball":True}),
             (6,"ft_made","home",{"last":True})]
    ev = [dict(id=i,source_index=j,kind=k,side=s,**extra) for i,(j,k,s,extra) in enumerate(specs)]
    snaps = {e["id"]:{"home":list(range(5)),"away":list(range(5,10))} for e in ev}
    result = stable_rating_sample(rows,ev,snaps)
    assert result["included"] == 1 and result["total"] == 3
    assert result["excluded"] == {"raw_substitution":1,"technical_ft":1}
    assert result["included_points"] == {"home":2,"away":0}
    assert result["excluded_points"] == {"home":2,"away":2}
    assert result["lineups"]["home"][0]["off_rtg"] == 200
    assert result["lineups"]["home"][0]["def_rtg"] is None and not result["publishable"]
    # Regression for the documented code-91 sequence.
    from possession_adapter import normalize, audit
    ft = [dict(ActionCD1=c,HomeAway=s,PlayText=t) for c,s,t in
          [(22,2,"フリースローオンファウル2"),(91,2,"テクニカルファウル（カテゴリ1） フリースローオンファウル1"),
           (7,1,""),(8,1,""),(7,1,""),(83,0,"")]]
    assert sum(bool(e.get("technical_ft")) for e in normalize(ft)) == 1
    assert audit(ft,{"home":2,"away":0})["possessions"] == {"home":1,"away":0}
    # Test a three-point miss, offensive rebound, make, opponent turnover,
    # and defensive rebound with both sides' mirrored counts.
    raw=[dict(ActionCD1=c,HomeAway=s) for c,s in
         [(2,1),(10,1),(1,1),(13,2),(5,1),(9,2),(83,0)]]
    norm=normalize(raw)
    ss={e["id"]:{"home":list(range(5)),"away":list(range(5,10))} for e in norm}
    measured=stable_rating_sample(raw,norm,ss)
    h=measured["lineups"]["home"][0]
    a=measured["lineups"]["away"][0]
    assert (h["fga"],h["fgm"],h["three_pa"],h["three_pm"],h["oreb"],h["opp_tov"],h["opp_dreb"])==(3,1,2,1,1,1,1)
    assert a["dreb"]==1 and a["opp_oreb"]==1 and a["tov"]==1
    assert h["sample_metrics"]["offense"]["efg_pct"]==.5
    assert h["sample_metrics"]["offense"]["oreb_pct"]==.5
    assert h["sample_metrics"]["defense"]["tov_per_poss"]==1
    assert h["sample_metrics"]["offense"]["ft_pct"] is None and h["sample_metrics"]["pace"] is None
    try:
        sample_event_counts([dict(ActionCD1=7,HomeAway=1)],[dict(source_index=0,kind="made",side="home")])
    except ValueError:
        pass
    else:
        raise AssertionError("Mismatched sample event accepted")
    print("Stable rating sample, event metrics and code-91 regression tests passed")

def side_stability_diagnostic(rows, events, snap):
    """Compare side-specific observed stability with a conservative gap sensitivity.

    A change by the opponent alone need not exclude this team's own five-player
    sample. The gap since the previous end is NOT a proven possession start:
    substitutions there are reported separately, not claimed as live-ball changes.
    Technical-FT possessions are excluded on both sides. Diagnostic only.
    """
    from possession_core import possessions
    sides = ("home", "away")
    ends = {p["end"]: p for p in possessions(events)}
    result = {s: {"observed": Counter(), "gap_sensitive": Counter()} for s in sides}
    stats = {s: {} for s in sides}
    points = {s: Counter() for s in sides}
    active = None
    previous_end = None
    for e in events:
        if e["kind"] == "start":
            if active is not None:
                raise ValueError("Overlapping possession in stability diagnostic")
            active = []
        if active is None:
            if e["kind"] == "period_end":
                previous_end = None
            continue
        active.append(e)
        if e["id"] not in ends:
            continue
        p = ends[e["id"]]
        first = active[0]["source_index"]
        last = e["source_index"]
        if not (0 <= first <= last < len(rows)):
            raise ValueError("Invalid possession source span")
        technical = any(x.get("technical_ft") for x in active)
        own_subs = set()
        for raw in rows[first:last+1]:
            if integer(raw.get("ActionCD1")) in (86, 87):
                side = team_side(raw)
                if side not in sides:
                    raise ValueError("Unknown substitution side")
                own_subs.add(side)
        gap_subs = set()
        gap_known = (previous_end is not None and previous_end < first
                     and rows[previous_end].get("Period") is not None
                     and rows[previous_end].get("Period") == rows[first].get("Period"))
        if gap_known:
            for raw in rows[previous_end+1:first]:
                if integer(raw.get("ActionCD1")) in (86, 87):
                    side = team_side(raw)
                    if side not in sides:
                        raise ValueError("Unknown gap substitution side")
                    gap_subs.add(side)
        for s in sides:
            direction = "off" if s == p["side"] else "def"
            field = "pts" if direction == "off" else "opp_pts"
            points[s]["total_" + field] += p["points"]
            keys = {tuple(sorted(snap[x["id"]][s])) for x in active}
            if any(len(key) != 5 or len(set(key)) != 5 for key in keys):
                raise ValueError("Invalid side stability lineup")
            reason = ("technical_ft" if technical else "own_substitution" if s in own_subs
                      else "snapshot_change" if len(keys) != 1 else None)
            if reason:
                result[s]["observed"][reason] += 1
                result[s]["gap_sensitive"][reason] += 1
                points[s]["excluded_" + field] += p["points"]
                continue
            result[s]["observed"]["included"] += 1
            points[s]["included_" + field] += p["points"]
            row = stats[s].setdefault(next(iter(keys)), dict(off_poss=0,def_poss=0,pts=0,opp_pts=0))
            row[direction + "_poss"] += 1
            row[field] += p["points"]
            gap_reason = ("unknown_gap" if not gap_known else
                          "gap_substitution" if s in gap_subs else "included")
            result[s]["gap_sensitive"][gap_reason] += 1
        previous_end = None if e["kind"] == "period_end" else last
        active = None
    if active is not None:
        raise ValueError("Unfinished stability diagnostic")
    for s in sides:
        if any(sum(counts.values()) != len(ends) for counts in result[s].values()):
            raise ValueError("Side possession conservation failed")
        if sum(r["off_poss"]+r["def_poss"] for r in stats[s].values()) != result[s]["observed"]["included"]:
            raise ValueError("Side sample lineup count mismatch")
        for field in ("pts", "opp_pts"):
            if (sum(r[field] for r in stats[s].values()) != points[s]["included_" + field]
                    or points[s]["included_" + field]+points[s]["excluded_" + field] != points[s]["total_" + field]):
                raise ValueError("Side sample point conservation failed")
    return {"publishable": False, "total": len(ends),
            "sides": {s: {**{k:dict(v) for k,v in result[s].items()},
                          "points":dict(points[s]), "lineup_count":len(stats[s])} for s in sides}}

def _check_side_stability_diagnostic():
    rows = [dict(ActionCD1=c,HomeAway=s,Period=1) for c,s in
            [(3,1),(87,2),(86,2),(5,2),(87,1),(86,1),(3,2),(3,1)]]
    specs = [(0,"start","home"),(0,"made","home"),(3,"start","away"),
             (3,"miss","away"),(6,"made","away"),(7,"start","home"),(7,"made","home")]
    ev = [dict(id=i,source_index=j,kind=k,side=s) for i,(j,k,s) in enumerate(specs)]
    h,a=list(range(5)),list(range(5,10))
    snaps={e["id"]:{"home":h,"away":a} for e in ev}
    d=side_stability_diagnostic(rows,ev,snaps)
    assert d["sides"]["home"]["observed"] == {"included":2,"own_substitution":1}
    assert d["sides"]["away"]["observed"] == {"included":3}
    assert d["sides"]["away"]["gap_sensitive"] == {"unknown_gap":1,"gap_substitution":1,"included":1}
    assert d["sides"]["home"]["points"]["excluded_opp_pts"] == 2
    assert not d["publishable"]
    print("Side-specific stability and gap sensitivity regression tests passed")

def repair_delayed_rebound(rows):
    """Diagnostic-only chronology repair for explicit retained-foul pattern.

    The original raw rows remain the scoring source of truth. Move only a
    defensive rebound explicitly linked by event No to the preceding missed
    FG, before the intervening retained-ball foul at the same clock.
    No scoring, FT, or substitution row is reordered relative to another.
    """
    result = list(rows)
    changes = []
    def c(r): return integer(r.get("ActionCD1"))
    def n(r): return integer(r.get("No"))
    def same_clock(a,b):
        return a.get("Period") is not None and a.get("Period")==b.get("Period") and a.get("RestTime") is not None and a.get("RestTime")==b.get("RestTime")
    for idx in range(len(result)):
        foul = result[idx]
        if c(foul)!=94 or idx==0 or n(foul) is None:
            continue
        shot = result[idx-1]
        if c(shot) not in (2,5,6) or n(shot) is None or shot.get("Period")!=foul.get("Period"):
            continue
        side = team_side(shot)
        if side not in ("home","away") or team_side(foul)!=side:
            continue
        other = "away" if side=="home" else "home"
        if not re.search(r"フリースローオンファウル2",str(foul.get("PlayText",""))):
            continue
        # Only intervening admin and exactly two made FT rows are permitted.
        admin={12,15,84,85,86,87,88}
        attempts=[]
        for j in range(idx+1,min(len(result),idx+40)):
            row=result[j]
            if not same_clock(foul,row):
                break
            if c(row) in (7,8):
                attempts.append(row)
                continue
            if c(row) in admin:
                continue
            if (c(row)==9 and n(row)==n(shot)+2 and n(row)<n(foul)
                    and team_side(row)==other and len(attempts)==2
                    and all(c(ft)==7 and team_side(ft)==other for ft in attempts)):
                # Exclude cases where the rebound player changes between
                # the original and proposed positions, preserving identity.
                player=row.get("PlayerID1")
                if not player or any(c(x) in (86,87) and str(x.get("PlayerID1"))==str(player)
                                     for x in result[idx:j]):
                    break
                changes.append({"rebound_no":n(row),"foul_no":n(foul),"shot_no":n(shot),
                                "period":row["Period"],"clock":row["RestTime"],"original_index":j,
                                "repaired_index":idx,"reason":"linked_delayed_dreb_before_retained_foul"})
                result.insert(idx,result.pop(j))
            break
    return result, changes


def repair_linked_late_oreb(rows):
    """506492 Q2: adjacent same-clock putback and linked late OREB.
    Diagnostic only. Do not move any scoring/substitution row relative to
    another; never modify clocks. Retain repair evidence and export gates.
    """
    result=list(rows)
    changes=[]
    def c(r):return integer(r.get("ActionCD1"))
    def n(r):return integer(r.get("No"))
    for i in range(1,len(result)-1):
        miss,made,reb=result[i-1:i+2]
        if (c(miss) not in (2,5,6) or c(made) not in (3,4) or c(reb)!=10
                or n(miss) is None or n(reb)!=n(miss)+2 or n(made) is None
                or n(made)<=n(reb)):
            continue
        if (miss.get("Period") is None or miss["Period"]!=made.get("Period")
                or made["Period"]!=reb.get("Period")
                or made.get("RestTime") is None or made["RestTime"]!=reb.get("RestTime")
                or team_side(miss) is None or team_side(miss)!=team_side(made)
                or team_side(made)!=team_side(reb)
                or not reb.get("PlayerID1") or reb["PlayerID1"]!=made.get("PlayerID1")
                or "セカンドチャンス" not in str(made.get("PlayText",""))):
            continue
        changes.append(dict(reason="linked_late_oreb_before_same_clock_putback",
                            rebound_no=n(reb),shot_no=n(miss),made_no=n(made),
                            period=reb["Period"],clock=reb["RestTime"],
                            original_index=i+1,repaired_index=i))
        result[i],result[i+1]=reb,made
    return result,changes


def repair_interleaved_periods(rows):
    """Diagnostic only: separate interleaved regulation/OT PBP periods.
    Retain original order within each period, every clock and event identity.
    Require a complete set of explicit period-end markers and descending clocks.
    """
    periods=[integer(r.get("Period")) for r in rows]
    clocks=[clock_seconds(r.get("RestTime")) for r in rows]
    if not periods or any(p is None or p<1 or p>14 for p in periods) or any(t is None for t in clocks):
        return list(rows),[]
    if max(periods)<=4 or set(periods)!=set(range(1,max(periods)+1)):
        return list(rows),[]
    if periods==sorted(periods):
        return list(rows),[]
    regulation=[p for p in periods if p<=4]
    overtime=[p for p in periods if p>4]
    if regulation!=sorted(regulation) or overtime!=sorted(overtime):
        return list(rows),[]
    for p in sorted(set(periods)):
        idx=[i for i,q in enumerate(periods) if p==q]
        ts=[clocks[i] for i in idx]
        if ts!=sorted(ts,reverse=True) or max(ts)>(600 if p<=4 else 300):
            return list(rows),[]
        ends=[i for i in idx if integer(rows[i].get("ActionCD1"))==83]
        if len(ends)!=1 or clocks[ends[0]]!=0:
            return list(rows),[]
    order=sorted(range(len(rows)),key=lambda i:periods[i])
    return [rows[i] for i in order],[dict(reason="interleaved_regulation_and_overtime_periods",
        moved_rows=sum(i!=j for i,j in enumerate(order)),periods=sorted(set(periods)),
        source_indices=order)]


def repair_linked_buzzer_dreb(rows):
    """506451 Q3: linked defensive rebound recorded after opponent heave.
    Require zero clock, same period, explicit event-number link to the miss,
    and only clock administration between the heave and the rebound.
    Diagnostic only; do not change any clock or invent an event.
    """
    result=list(rows)
    changes=[]
    def code(r):return integer(r.get("ActionCD1"))
    def no(r):return integer(r.get("No"))
    for i in range(1,len(result)-1):
        miss,heave=result[i-1:i+1]
        if code(miss) not in (2,5,6) or code(heave) not in (2,5,6):
            continue
        p=miss.get("Period")
        side=team_side(heave)
        if (p is None or p!=heave.get("Period") or side is None
                or team_side(miss) not in ("home","away") or team_side(miss)==side
                or clock_seconds(heave.get("RestTime"))!=0
                or clock_seconds(miss.get("RestTime")) is None
                or not 0<clock_seconds(miss.get("RestTime"))<=5
                or no(miss) is None or no(heave) is None):
            continue
        j=i+1
        while j<len(result) and code(result[j]) in (84,85):
            if result[j].get("Period")!=p or clock_seconds(result[j].get("RestTime"))!=0:
                break
            j+=1
        if j>=len(result):continue
        reb=result[j]
        if (code(reb)!=9 or reb.get("Period")!=p or clock_seconds(reb.get("RestTime"))!=0
                or team_side(reb)!=side or no(reb)!=no(miss)+2 or no(reb)>=no(heave)
                or not reb.get("PlayerID1")):
            continue
        changes.append(dict(reason="linked_buzzer_dreb_before_opponent_heave",rebound_no=no(reb),
                            shot_no=no(miss),heave_no=no(heave),period=p,
                            original_index=j,repaired_index=i))
        result.insert(i,result.pop(j))
    return result,changes

def _check_delayed_rebound_repair():
    def row(code,side,no,clock="0:07",player=None,desc=""):
        return dict(ActionCD1=code,HomeAway=side,No=no,Period=2,RestTime=clock,PlayerID1=player,PlayText=desc)
    original=[row(5,1,358000,"0:12"),row(94,1,358500,desc="フリースローオンファウル2"),
              row(87,1,371000,player="a"),row(86,1,375000,player="b"),
              row(7,2,379000),row(7,2,380000),row(84,0,381000),
              row(9,2,358002,player="r"),row(2,2,397000,"0:00"),row(83,0,400000,"0:00")]
    repaired,changes=repair_delayed_rebound(original)
    assert len(changes)==1 and repaired[1]["No"]==358002 and original[7]["No"]==358002
    assert [r["No"] for r in repaired if r["No"]!=358002]==[r["No"] for r in original if r["No"]!=358002]
    from possession_adapter import audit,normalize
    assert audit(repaired,{"home":0,"away":2})["possessions"]=={"home":1,"away":1}
    for bad in (dict(original[7],No=358003),dict(original[7],HomeAway=1),dict(original[7],RestTime="0:06")):
        variant=original[:7]+[bad]+original[8:]
        assert repair_delayed_rebound(variant)[1]==[]
    # Prior verified standalone technical sequence must not gain an extra possession.
    tech=[row(6,1,1,"5:22"),row(9,2,3,"5:19"),row(22,1,4,"5:12",desc="フリースローオンファウル0"),
          row(91,1,5,"5:12",desc="テクニカルファウル（カテゴリ1） フリースローオンファウル1"),
          row(8,2,6,"5:12"),row(3,2,7,"5:10"),row(83,0,8,"0:00")]
    assert audit(tech,{"home":0,"away":2})["possessions"]=={"home":1,"away":1}
    assert sum(bool(e.get("technical_ft")) for e in normalize(tech))==1
    # 506492 Q2: the official rebound event number links it to the miss.
    late=[row(2,1,386000,"0:04",player="shooter"),
          row(4,1,394000,"0:02",player="rebounder",desc="セカンドチャンス"),
          row(10,1,386002,"0:02",player="rebounder"),
          row(83,0,400000,"0:00")]
    ordered,changes=repair_linked_late_oreb(late)
    assert len(changes)==1 and ordered[1]["No"]==386002 and late[2]["No"]==386002
    assert audit(ordered,{"home":2,"away":0})["possessions"]=={"home":1,"away":0}
    for bad in (dict(late[2],No=386003),dict(late[2],PlayerID1="other"),dict(late[2],RestTime="0:01")):
        assert repair_linked_late_oreb(late[:2]+[bad]+late[3:])[1]==[]
    # Interleave an explicit Q5 event into Q1, preserving each period's order.
    regulation=[]
    for p in range(1,5):
        regulation.extend([dict(row(3,1,p*100,"3:00"),Period=p),
                           dict(row(83,0,p*100+1,"0:00"),Period=p)])
    ot=[dict(row(3,2,501,"3:55"),Period=5),dict(row(83,0,502,"0:00"),Period=5)]
    mixed=regulation[:1]+ot[:1]+regulation[1:]+ot[1:]
    recovered,changes=repair_interleaved_periods(mixed)
    assert recovered==regulation+ot and len(changes)==1
    assert audit(recovered,{"home":8,"away":2})["possessions"]=={"home":4,"away":1}
    assert repair_interleaved_periods(mixed[:-1])[1]==[]
    assert repair_interleaved_periods(regulation+ot)[1]==[]
    # 506451 Q3, explicit miss-linked DREB at the buzzer.
    buzzer=[row(6,1,479000,"0:05",player="a"),
            row(2,2,484000,"0:00",player="b"),
            row(84,0,485000,"0:00"),
            row(9,2,479002,"0:00",player="c"),
            row(83,0,487000,"0:00")]
    fixed,changes=repair_linked_buzzer_dreb(buzzer)
    assert len(changes)==1 and fixed[1]["No"]==479002
    assert audit(fixed,{"home":0,"away":0})["possessions"]=={"home":1,"away":1}
    for bad in (dict(buzzer[3],No=479003),dict(buzzer[3],HomeAway=1),dict(buzzer[3],RestTime="0:01")):
        assert repair_linked_buzzer_dreb(buzzer[:3]+[bad]+buzzer[4:])[1]==[]
    print("Delayed rebound, period interleaving, buzzer DREB and technical FT regression tests passed")



def documented_repair_conservation(rows, repaired_rows, repairs):
    """Permit only documented rebound moves and period grouping, no edits.
    All non-rebound events must preserve within-period identity/order.
    """
    allowed={"linked_late_oreb_before_same_clock_putback",
             "interleaved_regulation_and_overtime_periods",
             "linked_buzzer_dreb_before_opponent_heave"}
    if not repairs or any(r.get("reason") not in allowed for r in repairs):
        return False
    if Counter(map(id,rows))!=Counter(map(id,repaired_rows)):
        return False
    periods={r.get("Period") for r in rows}
    if None in periods:return False
    for p in periods:
        a=[id(r) for r in rows if r.get("Period")==p and integer(r.get("ActionCD1")) not in (9,10,18,19)]
        b=[id(r) for r in repaired_rows if r.get("Period")==p and integer(r.get("ActionCD1")) not in (9,10,18,19)]
        if a!=b:return False
    return True

def failure_trace(exc, candidate_rows):
    """Capture the failing *attempted* chronology, including after a repair."""
    fields=("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2","ActionCD3",
            "PlayerID1","PlayText","Score")
    result={}
    trace=exc.__traceback__
    index=None
    while trace is not None:
        frame=trace.tb_frame
        local=frame.f_locals
        if frame.f_code.co_name=="normalize" and type(local.get("i")) is int:
            index=local["i"]
            result["state"]={k:local.get(k) for k in
                ("active","remaining","ft_side","retained","technical","technical_side")}
            result["recent_normalized_events"]=local.get("events",[])[-12:]
        elif frame.f_code.co_name=="possessions":
            event=local.get("e",{})
            if type(event.get("source_index")) is int:
                index=event["source_index"]
                result["state"]={k:local.get(k) for k in ("side","pending","points")}
                result["normalized_event"]=event
        trace=trace.tb_next
    if index is not None and 0<=index<len(candidate_rows):
        result["source_index"]=index
        result["window"]=[dict(source_index=j,**{k:candidate_rows[j].get(k) for k in fields})
                          for j in range(max(0,index-18),min(len(candidate_rows),index+19))]
    return result

def audit(g, *, raw=None, verified_games=None, clock_reference=None,
          unbalanced_clock_reference=None, trace_scoring=False):
    if raw is None:raw=fetch_v2(g["game_id"])
    verified=verified_games if verified_games is not None else json.loads((ROOT/'data/rotation-verified.json').read_text())['games']
    if str(raw["Game"]["ScheduleKey"])!=str(g["game_id"]):raise ValueError("Wrong game")
    rows=raw["PlayByPlays"]
    codes={1,2,3,4,5,6,7,8,9,10,13,14,17,22,23,24,25,83}
    examples={}
    for r in rows:
        c=integer(r.get("ActionCD1"))
        if c in codes:
            examples.setdefault(c,[])
            if len(examples[c])<4:examples[c].append({k:r.get(k) for k in ("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2","ActionCD3","PlayText","Score")})
    team_events=[{k:r.get(k) for k in ("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2","PlayText","PlayerID1")} for r in rows if ("リバウンド" in str(r.get("PlayText","")) and integer(r.get("ActionCD1")) not in (9,10)) or integer(r.get("ActionCD1"))==94]
    special_sequences=[]
    for i,r in enumerate(rows):
        if integer(r.get("ActionCD1")) not in (20,21,23,24,25,91,92,93,94):continue
        fields=("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2","ActionCD3","PlayText","Score")
        special_sequences.append({"foul_no":r.get("No"),"events":[{k:x.get(k) for k in fields} for x in rows[max(0,i-25):i+35]]})
    ft_awards=Counter()
    for r in rows:
        if integer(r.get("ActionCD1")) in {20,21,22,23,24,25,91,92,93,94}:
            m=re.search(r"フリースローオンファウル([0-3])",str(r.get("PlayText","")))
            ft_awards[(str(r.get("ActionCD1")),m.group(1) if m else "unknown")]+=1
    # Inventory full-game BOX schema before choosing rebound fields.
    box_schema={}
    for side in ("home","away"):
        box_rows=raw.get(side.title()+"Boxscores",[])
        box_schema[side]={"period_categories":dict(Counter(str(r.get("PeriodCategory")) for r in box_rows)),
                          "rebound_fields":sorted({k for r in box_rows for k in r if "reb" in k.lower() or k.startswith("RB_")}),
                          "sample_total_rows":[r for r in box_rows if not r.get("PlayerID")][:2]}
    checks={}
    for side in ("home","away"):
        c=Counter(integer(r.get("ActionCD1")) for r in rows if team_side(r)==side)
        actual={"FGA":sum(c[k] for k in range(1,7)),"FTA":c[7]+c[8],"ORB":c[10]+c[19],"DRB":c[9]+c[18],"TOV":c[13]+c[17]}
        checks[side]={k:{"pbp":v,"box":g[side]["box"].get({"ORB":"OREB"}.get(k,k))} for k,v in actual.items()}
        totals=[r for r in raw.get(side.title()+"Boxscores",[]) if integer(r.get("Category"))==3 and integer(r.get("PeriodCategory")) in range(1,15)]
        periods=[integer(r.get("PeriodCategory")) for r in totals]
        expected={integer(r.get("Period")) for r in rows if integer(r.get("ActionCD1"))==83}
        if len(periods)==len(set(periods)) and set(periods)==expected and sum(integer(r.get("Point")) or 0 for r in totals)==g[side]["box"]["PTS"]:
            for k,field in (("ORB","RB_OFF"),("DRB","RB_DEF")):
                vals=[integer(r.get(field)) for r in totals]
                if all(v is not None for v in vals):
                    checks[side][k]["raw_box"]=sum(vals)
                    checks[side][k]["raw_box_matches"]=checks[side][k]["pbp"]==sum(vals)
        for k,v in checks[side].items():
            v["matches"]=None if v["box"] is None else v["pbp"]==v["box"]
    candidate_rows=rows
    repairs=[]
    failed_trace=None
    try:
        from possession_adapter import audit as audit_possessions
        try:
            candidate=audit_possessions(rows,{s:g[s]["box"]["PTS"] for s in ("home","away")})
        except ValueError as original_error:
            if str(original_error)=="FT offense mismatch":
                candidate_rows,repairs=repair_delayed_rebound(rows)
            elif str(original_error)=="Offense mismatch":
                candidate_rows,repairs=repair_linked_late_oreb(rows)
            elif str(original_error).startswith("Unexpected offense:"):
                candidate_rows,repairs=repair_interleaved_periods(rows)
                candidate_rows,buzzer_repairs=repair_linked_buzzer_dreb(candidate_rows)
                repairs.extend(buzzer_repairs)
            else:raise
            if not repairs:raise
            candidate=audit_possessions(candidate_rows,{s:g[s]["box"]["PTS"] for s in ("home","away")})
    except Exception as e:
        candidate={"error":str(e),"publishable":False}
        failed_trace=failure_trace(e,candidate_rows)
    lineup_diagnostic={"publishable":False,"chronology_repairs":repairs}
    if failed_trace is not None:lineup_diagnostic["failure_trace"]=failed_trace
    box_pass=all(v.get("matches") is not False and v.get("raw_box_matches") is not False and (v.get("matches") is True or v.get("raw_box_matches") is True) for side in checks.values() for v in side.values())
    # Never treat unavailable original-order scoring snapshots as a match.
    raw_events=raw_snap=None
    # Even if FT ownership is unresolved, scoring and lineup evidence can be audited.
    try:
        from possession_snapshots import snapshots
        raw_events=raw_scoring_events(rows)
        raw_snap=snapshots(rows,raw_events)
        match=next((v for v in verified if str(v['game_id'])==str(g['game_id'])),None)
        actual=None
        if match:
            actual={side:[dict(r,players=[str(p) for p in r['players']]) for r in match['lineups'][side]] for side in ('home','away')}
        lineup_diagnostic['raw_scoring_attribution']=scoring_event_diagnostic(raw_events,raw_snap,{s:g[s]['box']['PTS'] for s in ('home','away')},actual)
    except Exception as e:
        lineup_diagnostic['raw_scoring_error']=str(e)
    if "error" not in candidate:
        try:
            from possession_adapter import normalize
            from possession_snapshots import snapshots
            from possession_lineups import stable_possession_totals
            events=normalize(candidate_rows)
            lineup_diagnostic["deadball_technical_misses"]=sum(e["kind"]=="deadball_technical_miss" for e in events)
            snap=snapshots(candidate_rows,events)
            totals,excluded=stable_possession_totals(events,snap)
            from possession_lineups import reconcile,substitution_diagnostics
            reconcile(events,snap,{s:g[s]['box']['PTS'] for s in ('home','away')})
            lineup_diagnostic['changes']=substitution_diagnostics(events,snap)['counts']
            lineup_diagnostic['conservation_match']=True
            if 'raw_scoring_attribution' in lineup_diagnostic:
                try:
                    displacement = []
                    lineup_diagnostic['raw_vs_ending_points'] = ending_vs_raw_scoring(
                        events,snap,raw_events,raw_snap,
                        {s:g[s]["box"]["PTS"] for s in ("home","away")},
                        on_displacement=(lambda *args: displacement.append(args)) if trace_scoring else None)
                    if trace_scoring:
                        lineup_diagnostic["scoring_displacement_trace"] = [
                            scoring_displacement_row(*args, candidate_rows) for args in displacement]
                except Exception as exc:
                    lineup_diagnostic['raw_vs_ending_error'] = str(exc)
            match=next((v for v in verified if str(v['game_id'])==str(g['game_id'])),None)
            actual=None
            if match:
                from possession_lineups import attribution_diagnostics
                actual={side:[dict(r,players=[str(p) for p in r['players']]) for r in match['lineups'][side]] for side in ('home','away')}
                lineup_diagnostic['attribution']=attribution_diagnostics(events,snap,actual)
            else:lineup_diagnostic['attribution']=None
            lineup_diagnostic['scoring_event_attribution']=scoring_event_diagnostic(events,snap,{s:g[s]['box']['PTS'] for s in ('home','away')},actual)
            stable={side:sum(v.values()) for side,v in totals.items()}
            if any(v+excluded!=sum(candidate['possessions'].values()) for v in stable.values()):raise ValueError('Stable possession conservation failed')
            lineup_diagnostic.update(excluded=excluded,stable=stable)
            sample=stable_rating_sample(candidate_rows,events,snap)
            if sample['included']>min(stable.values()):raise ValueError('Stable sample exceeds snapshot coverage')
            lineup_diagnostic['stable_rating_sample']={k:v for k,v in sample.items() if k!='lineups'}
            lineup_diagnostic['stable_rating_sample']['lineup_counts']={s:len(v) for s,v in sample['lineups'].items()}
            side_sample=side_stability_diagnostic(candidate_rows,events,snap)
            if any(v['observed'].get('included',0)<sample['included'] for v in side_sample['sides'].values()):raise ValueError('Side sample smaller than shared sample')
            lineup_diagnostic['side_stability_sample']=side_sample
            # Diagnostic-only export: require strict rotation and independent scoring reconciliation.
            gates = {"box_counts":box_pass,
                     "exact_rotation":bool(match and match.get("exact_box_match") and match.get("exact_period_match")),
                     "raw_scoring_match":lineup_diagnostic.get("raw_scoring_attribution",{}).get("verified_lineup_match") is True,
                     "normalized_scoring_match":lineup_diagnostic.get("scoring_event_attribution",{}).get("verified_lineup_match") is True,
                     "no_chronology_repairs":not repairs,
                     "club_ids":all(g.get(s+"_abbr") for s in ("home","away"))}
            lineup_diagnostic["stable_export_gates"]=gates
            if all(gates.values()):
                lineup_diagnostic["stable_export"]={"publishable":False,"scope":sample["scope"],
                    "clubs":{s:g[s+"_abbr"] for s in ("home","away")},
                    "lineups":sample["lineups"],"total":sample["total"],"included":sample["included"]}
            # Separate full-exposure PACE, only for strictly reconciled games.
            # A failure here must not invalidate the stable-sample RTG export.
            if all(gates.values()):
                try:
                    from lineup_pace_reference import pace_reference
                    lineup_diagnostic["pace_reference"]=pace_reference(events,snap,match,candidate["possessions"])
                except (ValueError,KeyError,TypeError) as exc:
                    lineup_diagnostic["pace_reference_error"]=str(exc)
                    if str(exc)=="Possession end assigned to zero or unavailable exposure":
                        from lineup_pace_zero_clock import zero_clock_evidence
                        try:
                            lineup_diagnostic["pace_zero_clock_diagnostic"]=zero_clock_evidence(events,snap,match,candidate["possessions"])
                            from lineup_pace_zero_clock import ft_bucket_reference
                            try:
                                lineup_diagnostic["pace_ft_bucket_reference"]=ft_bucket_reference(events,snap,match,candidate["possessions"])
                            except (ValueError,KeyError,TypeError) as bucket_err:
                                lineup_diagnostic["pace_ft_bucket_error"]=str(bucket_err)
                                from lineup_zero_tov_reference import audit as audit_zero_tov
                                try:
                                    lineup_diagnostic["pace_tov_bucket_reference"]=audit_zero_tov(raw,match,candidate["possessions"])
                                except (ValueError,KeyError,TypeError) as tov_err:
                                    lineup_diagnostic["pace_tov_bucket_error"]=str(tov_err)
                        except (ValueError,KeyError,TypeError) as err:
                            lineup_diagnostic["pace_zero_clock_error"]=str(err)
            # Separate reference only: clock discrepancies are retained, not corrected.
            # Both scoring adapters must match the unmodified clock reconstruction.
            if clock_reference is not None:
                from lineup_sample_aggregate import REFERENCE_SCOPE
                ref=clock_reference
                if (str(ref.get("game_id"))!=str(g["game_id"]) or ref.get("publishable") is not False
                        or ref.get("clock_basis")!="unmodified_official_pbp_integer_clock"
                        or ref.get("clubs")!={s:g[s+"_abbr"] for s in ("home","away")}):
                    raise ValueError("Invalid clock reference provenance")
                deltas=[v for side in ref["period_seconds_delta"].values()
                        for q in side.values() for v in q.values()]
                near=(bool(deltas) and all(abs(v)<=1 for v in deltas)
                      and all(sum(q.values())==0 for side in ref["period_seconds_delta"].values() for q in side.values())
                      and not ref["exact_period_match"])
                reference_rows={s:[dict(r,players=[str(x) for x in r["players"]]) for r in ref["lineups"][s]]
                                for s in ("home","away")}
                scores={s:g[s]["box"]["PTS"] for s in ("home","away")}
                raw_match=scoring_event_diagnostic(raw_events,raw_snap,scores,reference_rows) if raw_events is not None and raw_snap is not None else {}
                norm_match=scoring_event_diagnostic(events,snap,scores,reference_rows)
                rg={"box_counts":box_pass,"near_clock_rotation":near,
                    "raw_clock_scoring_match":raw_match.get("verified_lineup_match") is True,
                    "normalized_clock_scoring_match":norm_match.get("verified_lineup_match") is True,
                    "no_chronology_repairs":not repairs,"club_ids":gates["club_ids"]}
                if repairs:
                    from lineup_sample_aggregate import REPAIRED_SCOPE
                    # Independent score attribution: only group raw rows by period.
                    # Never use the repaired rebound order to establish score lineups.
                    independent_rows=sorted(rows,key=lambda row:integer(row.get("Period")))
                    independent_events=raw_scoring_events(independent_rows)
                    try:
                        independent_snap=snapshots(independent_rows,independent_events)
                        im=scoring_event_diagnostic(independent_events,independent_snap,scores,reference_rows)
                    except ValueError:
                        im={}
                    repair_gates={"box_counts":box_pass,"near_clock_rotation":near,
                        "independent_period_scoring_match":im.get("verified_lineup_match") is True,
                        "normalized_clock_scoring_match":norm_match.get("verified_lineup_match") is True,
                        "documented_repair_conservation":documented_repair_conservation(rows,candidate_rows,repairs),
                        "club_ids":gates["club_ids"]}
                    lineup_diagnostic["repaired_export_gates"]=repair_gates
                    if all(repair_gates.values()):
                        lineup_diagnostic["repaired_export"]={"publishable":False,"scope":REPAIRED_SCOPE,
                            "clubs":ref["clubs"],"lineups":sample["lineups"],"total":sample["total"],"included":sample["included"]}
                        from lineup_pace_near_clock import repaired_pace
                        try:
                            lineup_diagnostic["pace_repaired_reference"]=repaired_pace(events,snap,ref,candidate["possessions"],repair_gates)
                        except (ValueError,KeyError,TypeError) as repaired_err:
                            lineup_diagnostic["pace_repaired_error"]=str(repaired_err)
                lineup_diagnostic["near_clock_export_gates"]=rg
                if all(rg.values()) and not gates["exact_rotation"]:
                    lineup_diagnostic["near_clock_export"]={"publishable":False,"scope":REFERENCE_SCOPE,
                        "clubs":ref["clubs"],"lineups":sample["lineups"],"total":sample["total"],"included":sample["included"]}
                    from lineup_pace_near_clock import near_pace
                    try:
                        lineup_diagnostic["pace_near_reference"]=near_pace(events,snap,ref,candidate["possessions"],rg)
                    except (ValueError,KeyError,TypeError) as near_err:
                        lineup_diagnostic["pace_near_error"]=str(near_err)
            # Additional audit-only tiers. Do not mix these with the existing
            # near-clock sample or weaken any established gate.
            if unbalanced_clock_reference is not None:
                from lineup_sample_aggregate import UNBALANCED_SCOPE
                ref=unbalanced_clock_reference
                if (str(ref.get("game_id"))!=str(g["game_id"]) or ref.get("publishable") is not False
                        or ref.get("scope")!="unbalanced_official_box_clock_reference_only"
                        or ref.get("clock_basis")!="unmodified_official_pbp_integer_clock"
                        or ref.get("clubs")!={s:g[s+"_abbr"] for s in ("home","away")}):
                    raise ValueError("Invalid unbalanced clock reference provenance")
                qs=[q for side in ref["box_clock_diagnostics"].values() for q in side.values()]
                refrows={s:[dict(r,players=[str(x) for x in r["players"]]) for r in ref["lineups"][s]]
                         for s in ("home","away")}
                scores={s:g[s]["box"]["PTS"] for s in ("home","away")}
                rm=scoring_event_diagnostic(raw_events,raw_snap,scores,refrows) if raw_events is not None and raw_snap is not None else {}
                nm=scoring_event_diagnostic(events,snap,scores,refrows)
                ug={"box_counts":box_pass,"unbalanced_clock":bool(qs) and all(q["max_player_delta"]<=1 for q in qs) and any(q["official_team_delta"]!=0 for q in qs),
                    "raw_clock_scoring_match":rm.get("verified_lineup_match") is True,
                    "normalized_clock_scoring_match":nm.get("verified_lineup_match") is True,
                    "no_chronology_repairs":not repairs,"club_ids":gates["club_ids"]}
                lineup_diagnostic["unbalanced_export_gates"]=ug
                if all(ug.values()):
                    lineup_diagnostic["unbalanced_export"]={"publishable":False,"scope":UNBALANCED_SCOPE,
                        "clubs":ref["clubs"],"lineups":sample["lineups"],"total":sample["total"],"included":sample["included"]}
                    from lineup_pace_near_clock import unbalanced_pace
                    try:
                        lineup_diagnostic["pace_low_reference"]=unbalanced_pace(events,snap,ref,candidate["possessions"],ug)
                    except (ValueError,KeyError,TypeError) as low_err:
                        lineup_diagnostic["pace_low_error"]=str(low_err)
        except Exception as e:lineup_diagnostic["error"]=str(e)
    return {"lineup_diagnostic":lineup_diagnostic,"possession_candidate":candidate,"team_events":team_events,"special_sequences":special_sequences,"game_id":g["game_id"],"checks":checks,"examples":examples,"box_schema":box_schema,"ft_sequences":ft_sequences(rows),"ft_award_inventory":{"|".join(k):v for k,v in ft_awards.items()},"publishable":False}
if __name__=="__main__":
    _check_scoring_event_diagnostic()
    _check_ft_sequences()
    _check_raw_scoring_events()
    _check_stable_rating_sample()
    _check_side_stability_diagnostic()
    _check_delayed_rebound_repair()
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--all",action="store_true")
    parser.add_argument("--game-id",action="append",default=[])
    args=parser.parse_args()
    games=json.loads((ROOT/"data/defense-games.json").read_text())["games"].values()
    ordered=sorted(games,key=lambda x:(x.get("date",""),str(x["game_id"])),reverse=True)
    if args.game_id:
        ordered=[g for g in ordered if str(g["game_id"]) in args.game_id]
        if len(ordered)!=len(set(args.game_id)):raise ValueError("Unknown game ID")
    if args.all or args.game_id:
        passed=0
        failures=Counter()
        samples={}
        for g in ordered:
            try:
                d=audit(g); c=d["possession_candidate"]
                if "error" in c:
                    reason=c["error"].split(":")[0]
                    failures[reason]+=1
                    bucket=samples.setdefault(reason,[])
                    if len(bucket)<3:
                        bucket.append({"game_id":g["game_id"],"error":c["error"],"special_sequences":d["special_sequences"],"ft_awards":d["ft_award_inventory"],"ft_sequences":d["ft_sequences"]})
                elif all(v.get("matches") is not False and v.get("raw_box_matches") is not False and (v.get("matches") is True or v.get("raw_box_matches") is True) for side in d["checks"].values() for v in side.values()):passed+=1
                else:failures["BOX mismatch or missing"]+=1
                report={"game_id":g["game_id"],"candidate":c,"checks":d["checks"],"lineup_diagnostic":d["lineup_diagnostic"],"ft_award_inventory":d["ft_award_inventory"]}
                if args.game_id and "error" in c:
                    report["ft_sequences"]=d["ft_sequences"]
                print(json.dumps(report,ensure_ascii=False))
            except Exception as e:failures[type(e).__name__]+=1
        (ROOT/"possession-failure-samples.json").write_text(json.dumps(samples,ensure_ascii=False))
        print(json.dumps({"attempted":len(ordered),"candidate_passed":passed,"failures":dict(failures),"publishable":False}))
        raise SystemExit(0)
    for g in sorted(games,key=lambda x:(x.get("date",""),str(x["game_id"])),reverse=True)[:3]:
        try:print(json.dumps(audit(g),ensure_ascii=False))
        except Exception as e:print(json.dumps({"game_id":g["game_id"],"error":str(e),"publishable":False}))
