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
