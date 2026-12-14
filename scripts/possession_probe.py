"""Read-only possession-ending event inventory; not a possession count."""
import json
import re
from collections import Counter
from tts_probe import ROOT,fetch_v2,integer,team_side,clock_seconds
FOUL_CODES = {20, 21, 22, 23, 24, 25, 93, 94}
FT_CODES = {7, 8}


def ft_sequences(rows):
    """Group by period/clock in feed order, retaining player and event identity."""
    groups = {}
    for index, row in enumerate(rows):
        code = int(row['ActionCD1'])
        if code not in FOUL_CODES | FT_CODES | {1, 2, 3, 4, 5, 6, 9, 10, 13, 15, 16, 17, 18, 19, 83, 84, 85, 86, 87, 88}:
            continue
        key = (row.get('Period'), row.get('RestTime'))  # preserve original feed clock
        entry = {k: row.get(k) for k in ('No', 'ActionCD1', 'ActionCD2', 'ActionCD3', 'HomeAway', 'PlayerID1', 'PlayText', 'Score')}
        entry['source_index'] = index
        groups.setdefault(key, []).append(entry)
    result = []
    for (period, clock), events in groups.items():
        awards, attempts = Counter(), Counter()
        unknown = []
        for event in events:
            code = int(event['ActionCD1'])
            side = str(event['HomeAway'])
            if code in FOUL_CODES:
                m = re.search(r'フリースローオンファウル([0-3])', str(event['PlayText']))
                if not m or side not in ('1', '2'):
                    unknown.append(event['No'])
                elif int(m.group(1)):
                    awards['2' if side == '1' else '1'] += int(m.group(1))
            elif code in FT_CODES:
                attempts[side] += 1
        if not awards and not attempts and not unknown:
            continue
        if awards == attempts and not unknown and not any(int(e['ActionCD1']) in (20, 21, 93, 94) for e in events):
            continue
        result.append({'period': period, 'clock': clock, 'awards': dict(awards),
                       'attempts': dict(attempts), 'unknown_fouls': unknown,
                       'events': events, 'publishable': False})
    return result


def _check_ft_sequences():
    def row(code, side, player, text='', clock='0:23', period=2):
        return dict(ActionCD1=code, HomeAway=side, PlayerID1=player,
                    PlayText=text, Period=period, RestTime=clock)
    ordinary = [row(22, 2, 'f', 'フリースローオンファウル2'),
                row(7, 1, 's'), row(8, 1, 's')]
    assert ft_sequences(ordinary) == []
    combined = ordinary[:1] + [row(21, 2, None, 'フリースローオンファウル1'),
                               row(7, 1, 't'), row(87, 2, 'f')] + ordinary[1:]
    result = ft_sequences(combined)
    assert len(result) == 1 and result[0]['awards'] == {'1': 3}
    assert result[0]['attempts'] == {'1': 3}
    assert result[0]['events'][2]['PlayerID1'] == 't'
    assert not result[0]['publishable']
    assert ft_sequences(ordinary + [row(7, 1, 's')])[0]['attempts'] == {'1': 3}
    assert len(ft_sequences([row(7, 1, 's', period=1), row(7, 1, 's', period=2)])) == 2
    print('FT sequence diagnostic self-tests passed')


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

def _check_scoring_event_diagnostic():
    # Made basket followed by a substitution and an and-one FT.
    h1, h2, a = list(range(5)), [0, 1, 2, 3, 10], list(range(5, 10))
    events = [{"id": 0, "kind": "made", "side": "home", "points": 2},
              {"id": 1, "kind": "ft_made", "side": "home"}]
    snapshots = {0: {"home": h1, "away": a}, 1: {"home": h2, "away": a}}
    actual = {"home": [{"players": h1, "pts": 2, "opp_pts": 0},
                       {"players": h2, "pts": 1, "opp_pts": 0}],
              "away": [{"players": a, "pts": 0, "opp_pts": 3}]}
    result = scoring_event_diagnostic(events, snapshots, {"home": 3, "away": 0}, actual)
    if not result["verified_lineup_match"] or result["publishable"]:
        raise AssertionError("Scoring-event attribution regression")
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

def audit(g):
    raw=fetch_v2(g["game_id"])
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
        if integer(r.get("ActionCD1")) not in (20,21,23,24,25,93,94):continue
        fields=("No","Period","RestTime","HomeAway","ActionCD1","ActionCD2","ActionCD3","PlayText","Score")
        special_sequences.append({"foul_no":r.get("No"),"events":[{k:x.get(k) for k in fields} for x in rows[max(0,i-25):i+35]]})
    ft_awards=Counter()
    for r in rows:
        if integer(r.get("ActionCD1")) in {20,21,22,23,24,25,93,94}:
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
    try:
        from possession_adapter import audit as audit_possessions
        candidate=audit_possessions(rows,{s:g[s]["box"]["PTS"] for s in ("home","away")})
    except Exception as e:
        candidate={"error":str(e),"publishable":False}
    lineup_diagnostic={"publishable":False}
    if "error" not in candidate:
        try:
            from possession_adapter import normalize
            from possession_snapshots import snapshots
            from possession_lineups import stable_possession_totals
            events=normalize(rows)
            snap=snapshots(rows,events)
            totals,excluded=stable_possession_totals(events,snap)
            from possession_lineups import reconcile,substitution_diagnostics
            reconcile(events,snap,{s:g[s]['box']['PTS'] for s in ('home','away')})
            lineup_diagnostic['changes']=substitution_diagnostics(events,snap)['counts']
            lineup_diagnostic['conservation_match']=True
            verified=json.loads((ROOT/'data/rotation-verified.json').read_text())['games']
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
        except Exception as e:lineup_diagnostic["error"]=str(e)
    return {"lineup_diagnostic":lineup_diagnostic,"possession_candidate":candidate,"team_events":team_events,"special_sequences":special_sequences,"game_id":g["game_id"],"checks":checks,"examples":examples,"box_schema":box_schema,"ft_sequences":ft_sequences(rows),"ft_award_inventory":{"|".join(k):v for k,v in ft_awards.items()},"publishable":False}
if __name__=="__main__":
    _check_scoring_event_diagnostic()
    _check_ft_sequences()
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
                report={"game_id":g["game_id"],"candidate":c,"checks":d["checks"],"lineup_diagnostic":d["lineup_diagnostic"]}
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
