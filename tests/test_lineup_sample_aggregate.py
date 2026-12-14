import unittest
from copy import deepcopy
from scripts.lineup_sample_aggregate import aggregate, COUNT_FIELDS, REQUIRED_GATES, SCOPE


def fixture(gid, fga=2, fgm=1):
    h=dict.fromkeys(COUNT_FIELDS,0)
    h.update(off_poss=fga,def_poss=1,pts=2*fgm,fgm=fgm,fga=fga)
    a=dict.fromkeys(COUNT_FIELDS,0)
    a.update(off_poss=1,def_poss=fga,opp_pts=2*fgm,opp_fgm=fgm,opp_fga=fga)
    return {"game_id":gid,"candidate":{},"lineup_diagnostic":{
        "stable_export_gates":dict.fromkeys(REQUIRED_GATES,True),
        "stable_export":{"publishable":False,"scope":SCOPE,"included":fga+1,"total":fga+2,
        "clubs":{"home":"信州","away":"広島"},"lineups":{
            "home":[dict(h,players=list("abcde"))],"away":[dict(a,players=list("fghij"))]}}}}


class AggregateTests(unittest.TestCase):
    def test_weighted_counts_and_null(self):
        d=aggregate([fixture("1",2,1),fixture("2",8,1)])
        h=next(r for r in d["lineups"] if r["club"]=="信州")
        self.assertEqual(h["off_poss"],10)
        self.assertEqual(h["off_rtg"],40)
        self.assertAlmostEqual(h["sample_metrics"]["offense"]["fg_pct"],.2)
        self.assertIsNone(h["sample_metrics"]["offense"]["ft_pct"])
        self.assertIsNone(h["sample_metrics"]["pace"])
        self.assertEqual(h["games"],["1","2"])
        self.assertFalse(d["publishable"])
        self.assertEqual(d["clubs"]["信州"]["included"],12)

    def test_reject_missing_counts_gate_duplicate_and_mirror(self):
        original=fixture("1")
        bad=deepcopy(original)
        del bad["lineup_diagnostic"]["stable_export"]["lineups"]["home"][0]["fga"]
        with self.assertRaises(ValueError): aggregate([bad])
        bad=deepcopy(original)
        del bad["lineup_diagnostic"]["stable_export_gates"]["exact_rotation"]
        with self.assertRaises(ValueError): aggregate([bad])
        with self.assertRaises(ValueError): aggregate([original,original])
        bad=deepcopy(original)
        bad["lineup_diagnostic"]["stable_export"]["lineups"]["away"][0]["opp_fga"]=3
        with self.assertRaises(ValueError): aggregate([bad])

    def test_reject_public_or_unverified_scope(self):
        bad=fixture("1")
        bad["lineup_diagnostic"]["stable_export"]["publishable"]=True
        with self.assertRaises(ValueError): aggregate([bad])
        d=aggregate([{"game_id":"2","candidate":{"error":"unresolved"}}])
        self.assertEqual(d["games"],[])
        self.assertEqual(d["rejected"],{"no_eligible_export":1})

    def test_overlapping_groups_and_player_game_scope(self):
        g1=fixture("1",2,1)
        g2=fixture("2",8,1)
        g2["lineup_diagnostic"]["stable_export"]["lineups"]["home"][0]["players"]=list("bcdef")
        d=aggregate([g1,g2])
        pair=next(r for r in d["groups"] if r["club"]=="信州" and r["players"]==["b","c"])
        self.assertEqual(pair["games"],["1","2"])
        self.assertEqual(pair["off_poss"],10)
        self.assertEqual(pair["off_rtg"],40)
        a=next(r for r in d["onoff"] if r["club"]=="信州" and r["player"]=="a")
        self.assertEqual(a["games"],["1"])
        self.assertEqual(a["on"]["off_poss"],2)
        self.assertEqual(a["off"]["off_poss"],0)
        self.assertIsNone(a["off"]["off_rtg"])
        self.assertIsNone(a["net_rtg_diff"])
        # Add another lineup in the same game: OFF is now observed, not inferred.
        g=fixture("3",2,1)
        e=g["lineup_diagnostic"]["stable_export"]
        r=deepcopy(e["lineups"]["home"][0])
        r["players"]=list("bcdef")
        e["lineups"]["home"].append(r)
        for k in COUNT_FIELDS:
            e["lineups"]["away"][0][k]*=2
        e["included"]*=2
        e["total"]*=2
        d=aggregate([g])
        a=next(r for r in d["onoff"] if r["club"]=="信州" and r["player"]=="a")
        self.assertEqual(a["off"]["off_poss"],2)
        self.assertEqual(a["net_rtg_diff"],0)

    def test_reference_scope_is_separate(self):
        from scripts.lineup_sample_aggregate import REFERENCE_SCOPE, REFERENCE_GATES
        record=fixture("1")
        d=record["lineup_diagnostic"]
        d["near_clock_export"]=d.pop("stable_export")
        d["near_clock_export"]["scope"]=REFERENCE_SCOPE
        d["near_clock_export_gates"]=dict.fromkeys(REFERENCE_GATES,True)
        self.assertEqual(aggregate([record])["games"],[])
        result=aggregate([record],reference=True)
        self.assertEqual(result["games"],["1"])
        self.assertEqual(result["scope"],REFERENCE_SCOPE)
        self.assertFalse(result["publishable"])
        d["near_clock_export_gates"]["raw_clock_scoring_match"]=False
        with self.assertRaises(ValueError):aggregate([record],reference=True)

    def test_unbalanced_box_scope_never_mixes(self):
        from scripts.lineup_sample_aggregate import UNBALANCED_SCOPE,UNBALANCED_GATES
        record=fixture("1")
        d=record["lineup_diagnostic"]
        d["unbalanced_export"]=d.pop("stable_export")
        d["unbalanced_export"]["scope"]=UNBALANCED_SCOPE
        d["unbalanced_export_gates"]=dict.fromkeys(UNBALANCED_GATES,True)
        self.assertEqual(aggregate([record])["games"],[])
        self.assertEqual(aggregate([record],reference=True)["games"],[])
        result=aggregate([record],unbalanced=True)
        self.assertEqual(result["games"],["1"])
        self.assertEqual(result["scope"],UNBALANCED_SCOPE)
        self.assertFalse(result["publishable"])
        with self.assertRaises(ValueError):aggregate([record],reference=True,unbalanced=True)
        d["unbalanced_export_gates"]["raw_clock_scoring_match"]=False
        with self.assertRaises(ValueError):aggregate([record],unbalanced=True)

    def test_repaired_scope_separation_and_conservation(self):
        from scripts.lineup_sample_aggregate import REPAIRED_SCOPE,REPAIRED_GATES
        record=fixture("1")
        d=record["lineup_diagnostic"]
        d["repaired_export"]=d.pop("stable_export")
        d["repaired_export"]["scope"]=REPAIRED_SCOPE
        d["repaired_export_gates"]=dict.fromkeys(REPAIRED_GATES,True)
        for options in ({},{"reference":True},{"unbalanced":True}):
            self.assertEqual(aggregate([record],**options)["games"],[])
        self.assertEqual(aggregate([record],repaired=True)["games"],["1"])
        d["repaired_export_gates"]["documented_repair_conservation"]=False
        with self.assertRaises(ValueError):aggregate([record],repaired=True)
        with self.assertRaises(ValueError):aggregate([record],repaired=True,reference=True)

    def test_clean_period_reference_excludes_missing_turnover(self):
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from lineup_clean_periods import clean_period_reference,group_rows,onoff_rows,FIELDS
            sides={"home":["11","12","13","14","15"],"away":["21","22","23","24","25"]}
            raw={"PlayByPlays":[],"HomeBoxscores":[],"AwayBoxscores":[]}
            rows=raw["PlayByPlays"]
            def row(p,c,side=None,pid=None,clock="0:00"):
                return dict(Period=p,ActionCD1=c,HomeAway={"home":1,"away":2}.get(side),
                            PlayerID1=pid,No=len(rows)*1000+1000,RestTime=clock,PlayText="")
            for side in sides:
                for pid in sides[side]:rows.append(row(1,86,side,pid,"10:00"))
            for p in (1,2):
                rows.append(row(p,3,"home","11","9:00"))
                rows.append(row(p,3,"away","21","8:00"))
                rows.append(row(p,83))
                for side in sides:
                    box=raw[side.title()+"Boxscores"]
                    totals=dict.fromkeys(FIELDS,0)
                    totals.update(PT2M=1,PT2A=1,Point=2,TO=int(side=="home" and p==2))
                    box.append(dict(totals,Category=3,PeriodCategory=p))
                    for pid in sides[side]:
                        box.append(dict(Category=1,PeriodCategory=p,PlayerID=pid,TO=int(pid=="11" and p==2)))
                    box.append(dict(Category=2,PeriodCategory=p,PlayerID="",TO=0))
            game=dict(game_id="1",home_abbr="広島",away_abbr="相手",
                      home={"box":{"PTS":4}},away={"box":{"PTS":4}})
            ref=dict(game_id="1",publishable=False,clock_basis="unmodified_official_pbp_integer_clock",
                     clubs={"home":"広島","away":"相手"},lineups={s:[dict(players=ids,pts=4,opp_pts=4)] for s,ids in sides.items()})
            d=clean_period_reference(game,raw,ref)
            self.assertEqual([q["period"] for q in d["accepted"]],[1])
            self.assertEqual(d["excluded"][0]["period"],2)
            self.assertEqual(d["included"],2)
            self.assertEqual(d["lineups"]["home"][0]["pts"],2)
            self.assertEqual(len(group_rows(d["lineups"]["home"])),26)
            self.assertEqual(len(onoff_rows(d["lineups"]["home"])),5)
            # A valid final period can be followed by the explicit game-end
            # marker, but a live play after a period end is never accepted.
            clean=deepcopy(raw)
            for box in (clean["HomeBoxscores"],clean["AwayBoxscores"]):
                for r in box:r["TO"]=0
            clean["PlayByPlays"].append(dict(row(2,81),GameEndRowFlg=True,PlayText="ゲームエンド"))
            self.assertEqual([q["period"] for q in clean_period_reference(game,clean,ref)["accepted"]],[1,2])
            clean["PlayByPlays"][-1].update(ActionCD1=85,GameEndRowFlg=False,PlayText="タイムストップ")
            self.assertEqual([q["period"] for q in clean_period_reference(game,clean,ref)["accepted"]],[1])
            bad=deepcopy(ref)
            bad["lineups"]["home"][0]["pts"]=3
            with self.assertRaises(ValueError):clean_period_reference(game,raw,bad)
        finally:
            sys.path.pop(0)

    def test_clean_period_reference_preserves_interleaved_overtime_evidence(self):
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from lineup_clean_periods import clean_period_reference,FIELDS
            sides={"home":["11","12","13","14","15"],"away":["21","22","23","24","25"]}
            raw={"PlayByPlays":[],"HomeBoxscores":[],"AwayBoxscores":[]}
            buckets={p:[] for p in range(1,6)}
            def row(p,c,side=None,pid=None,clock="0:00"):
                return dict(Period=p,ActionCD1=c,HomeAway={"home":1,"away":2}.get(side),
                            PlayerID1=pid,RestTime=clock,PlayText="")
            for side in sides:
                for pid in sides[side]:buckets[1].append(row(1,86,side,pid,"10:00"))
            for p in range(1,6):
                buckets[p].extend([row(p,3,"home","11","4:30" if p==5 else "9:00"),
                                   row(p,3,"away","21","4:00" if p==5 else "8:00"),row(p,83)])
                for side in sides:
                    box=raw[side.title()+"Boxscores"]
                    totals=dict.fromkeys(FIELDS,0)
                    totals.update(PT2M=1,PT2A=1,Point=2)
                    box.append(dict(totals,Category=3,PeriodCategory=p))
                    for pid in sides[side]:box.append(dict(Category=1,PeriodCategory=p,PlayerID=pid,TO=0))
                    box.append(dict(Category=2,PeriodCategory=p,PlayerID="",TO=0))
            raw["PlayByPlays"]=buckets[1][:-1]+buckets[5][:1]+buckets[1][-1:]+buckets[2]+buckets[3]+buckets[4]+buckets[5][1:]
            for i,r in enumerate(raw["PlayByPlays"]):r["No"]=(i+1)*1000
            original=deepcopy(raw)
            game=dict(game_id="2",home_abbr="広島",away_abbr="相手",
                      home={"box":{"PTS":10}},away={"box":{"PTS":10}})
            ref=dict(game_id="2",publishable=False,clock_basis="unmodified_official_pbp_integer_clock",
                     clubs={"home":"広島","away":"相手"},lineups={s:[dict(players=ids,pts=10,opp_pts=10)] for s,ids in sides.items()})
            d=clean_period_reference(game,raw,ref)
            self.assertEqual(raw,original)
            self.assertEqual([q["period"] for q in d["accepted"]],[1,2,3,4,5])
            self.assertEqual(d["included"],10)
            self.assertEqual(d["period_order_repairs"][0]["reason"],"interleaved_regulation_and_overtime_periods")
            bad=deepcopy(raw)
            next(r for r in bad["PlayByPlays"] if r["Period"]==5 and r["HomeAway"]==2)["RestTime"]="4:59"
            with self.assertRaises(ValueError):clean_period_reference(game,bad,ref)
        finally:
            sys.path.pop(0)

    def test_pace_end_attribution_and_exact_exposure(self):
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        try:
            from lineup_pace_reference import pace_reference,aggregate_pace
            h=list("abcde"); a=list("fghij"); h2=list("abcdf")
            h2[-1]="k"
            events=[dict(id=0,kind="start",side="home"),dict(id=1,kind="made",side="home",points=2),
                    dict(id=2,kind="start",side="away"),dict(id=3,kind="turnover",side="away")]
            snap={1:{"home":h,"away":a},3:{"home":h2,"away":a}}
            v=dict(game_id="1",clubs={"home":"信州","away":"広島"},exact_box_match=True,
                   exact_period_match=True,lengths=[600],lineups={"home":[dict(players=h,seconds=300),dict(players=h2,seconds=300)],
                   "away":[dict(players=a,seconds=600)]})
            d=pace_reference(events,snap,v,{"home":1,"away":1})
            self.assertEqual(d["lineups"]["away"][0]["pace_per40"],4)
            self.assertEqual(sum(r["seconds"] for r in d["lineups"]["home"]),600)
            pooled=aggregate_pace([d])
            pair=next(r for r in pooled["rows"] if r["club"]=="信州" and r["players"]==["a","b"])
            self.assertEqual(pair["pace_per40"],4)
            bad=deepcopy(v);bad["exact_period_match"]=False
            with self.assertRaises(ValueError):pace_reference(events,snap,bad,{"home":1,"away":1})
            bad=deepcopy(v);bad["lineups"]["home"][0]["seconds"]=0;bad["lineups"]["home"][1]["seconds"]=600
            with self.assertRaises(ValueError):pace_reference(events,snap,bad,{"home":1,"away":1})
            with self.assertRaises(ValueError):aggregate_pace([d,d])
        finally:
            sys.path.pop(0)
