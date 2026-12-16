"""Synthetic guards for Time-to-Shot diagnostic PBP collector."""
import unittest
from scripts.tts_intervals import reverse_audit, coverage
from scripts.tts_probe import clock_seconds, sample_intervals, verified_shots, audit_game, clutch_clock_audit

def e(no, code, rest, side=1, period=1):
    return {"No":no,"ActionCD1":code,"RestTime":rest,"HomeAway":side,"Period":period}

class TimeToShotProbeTests(unittest.TestCase):
    def test_reverse_seconds_and_box(self):
        rows=[e(1,9,"09:50"),e(2,1,"09:35"),e(3,5,"09:21",2)]
        forward=sample_intervals(rows)
        got=reverse_audit(rows,forward,True)
        self.assertEqual(got["by_side"]["home"],{"matched_dreb":1})
        self.assertEqual(got["by_side"]["away"],{"made_fg_inbound":1})
        self.assertFalse(got["publishable"])
        forward[0]["seconds"]+=1
        self.assertEqual(reverse_audit(rows,forward,True)["by_side"]["home"],{"forward_disagreement":1})
        self.assertEqual(reverse_audit(rows,forward,False)["by_side"]["home"],{"box_mismatch":1})

    def test_reverse_ambiguity(self):
        for rows,reason in [
            ([e(1,9,"09:50"),e(2,1,"09:50")],"same_clock_shot"),
            ([e(1,10,"09:50"),e(2,1,"09:35")],"invalid_interval"),
            ([e(1,9,"09:50"),e(1,1,"09:40")],"duplicate_shot_no"),
            ([e(1,9,"00:03"),e(2,1,"09:58",period=2)],"period_start"),
            ([e(1,9,"09:50"),e(2,22,"09:47"),e(3,1,"09:40")],"prior_action_22")]:
            self.assertEqual(reverse_audit(rows,sample_intervals(rows),True)["by_side"]["home"],{reason:1})
        with self.assertRaises(ValueError):
            reverse_audit([e(1,1,"05:01",period=5)],[],True)

    def test_defense_mirrors_offense_including_rejected_games(self):
        fixture={"game_id":"1","home_abbr":"A","away_abbr":"B","home":{"box":{"FGA":1}},"away":{"box":{"FGA":0}}}
        rows=[e(0,13,"09:50",2),e(1,14,"09:50"),e(2,1,"09:43")]
        result={"game_id":"1","interval_audit":reverse_audit(rows,sample_intervals(rows),True)}
        report=coverage([fixture],[result])
        self.assertEqual(report["clubs"]["A"]["offense"],{"matched_steal":1})
        self.assertEqual(report["clubs"]["B"]["defense"],report["clubs"]["A"]["offense"])
        self.assertEqual(coverage([fixture],[{"game_id":"1"}])["reasons"],{"rejected_game":1})
        fixture["home"]["box"]["FGA"]=2
        with self.assertRaises(ValueError):
            coverage([fixture],[result])
    def test_unpaired_or_wrong_team_steal(self):
        rows=[e(1,14,"09:50"),e(2,1,"09:43")]
        for reason in ("unpaired_steal","ambiguous_turnover"):
            self.assertEqual(reverse_audit(rows,sample_intervals(rows),True)["by_side"]["home"],{reason:1})
            rows.insert(0,e(0,13,"09:50",1))

    def test_current_attempts_replace_stale_denominator(self):
        fixture={"game_id":"1","home_abbr":"A","away_abbr":"B","home":{"box":{"FGA":2}},"away":{"box":{"FGA":0}}}
        rows=[e(1,9,"09:50"),e(2,1,"09:43")]
        result={"game_id":"1","interval_audit":reverse_audit(rows,sample_intervals(rows),True),
                "box_fga":{"home":1,"away":0}}
        self.assertEqual(coverage([fixture],[result])["fga"],1)
        self.assertEqual(fixture["home"]["box"]["FGA"],2)

    def test_clock(self):
        self.assertEqual(clock_seconds("09:48"),588)
        self.assertIsNone(clock_seconds("10:99"))
        self.assertIsNone(clock_seconds(""))
    def test_transition_intervals(self):
        pbp=[e(1000,9,"09:50"),e(2000,12,"09:48"),e(3000,2,"09:39"),
             e(4000,10,"09:36"),e(5000,1,"09:27"),
             e(6000,14,"09:20",2),e(7000,3,"09:11",2)]
        got=sample_intervals(pbp)
        self.assertEqual([(x["source"],x["seconds"]) for x in got],
                         [("dreb",11),("oreb",9),("steal",9)])
    def test_no_cross_period_or_team(self):
        got=sample_intervals([e(1,9,"00:15"),e(2,82,"10:00",period=2),
                              e(3,1,"09:54",period=2)])
        self.assertEqual(got,[])
        self.assertEqual(sample_intervals([e(1,9,"09:59"),e(2,1,"09:48",2)]),[])
    def test_one_second_clock_anomaly_is_excluded_not_adjusted(self):
        issues=[]
        # Shot at 8:53 after 8:52 is not a valid elapsed-time observation.
        rows=[e(1,9,"08:55"),e(2,1,"08:52"),e(3,6,"08:53"),
              e(4,9,"08:41"),e(5,2,"08:30")]
        got=sample_intervals(rows,issues=issues)
        self.assertEqual([(x["source"],x["seconds"]) for x in got],[("dreb",3),("dreb",11)])
        self.assertEqual(len(issues),1)
        self.assertEqual(issues[0]["seconds"],1)
    def test_large_inversion_excludes_contaminated_interval(self):
        issues=[]
        self.assertEqual(sample_intervals([e(1,9,"08:52"),e(2,6,"08:55"),
                                           e(3,9,"08:40"),e(4,3,"08:33")],issues),[
            {"side":"home","source":"dreb","seconds":7,"shot_no":4,"start_no":3}
        ])
        self.assertEqual(issues[0]["seconds"],3)
    def test_clock_sort_diagnostic_reconstructs_late_prior_period_event(self):
        # Event No 5 was appended after Q2 but belongs in Q1.
        pbp=[e(1,9,"09:50",period=1),e(2,1,"09:40",period=1),
             e(3,9,"09:55",period=2),e(4,1,"09:45",period=2),
             e(5,2,"09:48",period=1)]
        with self.assertRaisesRegex(ValueError,"Period regression"):
            sample_intervals(pbp)
        got=sample_intervals(pbp,ordering="clock")
        self.assertEqual([(x["source"],x["seconds"]) for x in got],
                         [("dreb",2),("dreb",10)])
    def test_clock_sort_reorders_without_changing_event_timestamp(self):
        pbp=[e(1,9,"08:48"),e(2,1,"08:40"),e(3,2,"08:42")]
        got=sample_intervals(pbp,ordering="clock")
        self.assertEqual([(x["shot_no"],x["seconds"]) for x in got],[(3,6)])
    def test_dead_ball_breaks_transition(self):
        self.assertEqual(sample_intervals([e(1,9,"09:55"),e(2,22,"09:50"),e(3,1,"09:40")]),[])
    def test_shot_totals_must_match(self):
        fixture={"home":{"box":{"FGA":1}},"away":{"box":{"FGA":1}}}
        self.assertTrue(verified_shots([e(1,1,"09:59"),e(2,2,"09:50",2)],fixture)[0])
        self.assertFalse(verified_shots([e(1,1,"09:59")],fixture)[0])
    def test_clock_reversal_does_not_create_negative_seconds(self):
        issues=[]
        self.assertEqual(sample_intervals([e(1,9,"09:48"),e(2,1,"09:50")],issues),[])
        self.assertEqual(issues[0]["seconds"],2)
    def test_regressing_period_is_invalid(self):
        with self.assertRaisesRegex(ValueError,"Period regression"):
            sample_intervals([e(1,9,"09:48",period=2),e(2,1,"09:40",period=1)])
    def test_reject_incorrect_game(self):
        with self.assertRaises(ValueError):
            audit_game({"game_id":"123"}, {"Game":{"ScheduleKey":124,"Year":2026}})
    def test_clutch_clock_boundary_and_overtime(self):
        rows=[e(1,1,"05:00",period=4),e(2,2,"05:01",period=4),
              e(3,3,"04:59",side=2,period=5),e(4,1,"00:01",period=3),
              e(5,1,"invalid",period=4),e(6,22,"00:00",period=4)]
        rows[0]["HomeScore"]=80
        result=clutch_clock_audit(rows)
        self.assertEqual(result["late_period_events"],3)
        self.assertEqual(result["late_period_fga"],{"home":1,"away":1})
        self.assertIn("HomeScore",result["score_field_candidates"])
        self.assertFalse(result["score_margin_verified"])
        self.assertFalse(result["possession_boundaries_verified"])
        self.assertFalse(result["publishable"])
    def test_clutch_empty_sample_is_not_verified(self):
        result=clutch_clock_audit([])
        self.assertEqual(result["late_period_events"],0)
        self.assertFalse(result["publishable"])
if __name__=="__main__":
    unittest.main()
