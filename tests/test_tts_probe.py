"""Synthetic guards for Time-to-Shot diagnostic PBP collector."""
import unittest
from scripts.tts_probe import clock_seconds, sample_intervals, verified_shots, audit_game

def e(no, code, rest, side=1, period=1):
    return {"No":no,"ActionCD1":code,"RestTime":rest,"HomeAway":side,"Period":period}

class TimeToShotProbeTests(unittest.TestCase):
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
    def test_large_inversion_rejected(self):
        with self.assertRaisesRegex(ValueError,"inversion >1 second"):
            sample_intervals([e(1,9,"08:52"),e(2,6,"08:55")])
    def test_dead_ball_breaks_transition(self):
        self.assertEqual(sample_intervals([e(1,9,"09:55"),e(2,22,"09:50"),e(3,1,"09:40")]),[])
    def test_shot_totals_must_match(self):
        fixture={"home":{"box":{"FGA":1}},"away":{"box":{"FGA":1}}}
        self.assertTrue(verified_shots([e(1,1,"09:59"),e(2,2,"09:50",2)],fixture)[0])
        self.assertFalse(verified_shots([e(1,1,"09:59")],fixture)[0])
    def test_reject_clock_reversal(self):
        with self.assertRaises(ValueError):
            sample_intervals([e(1,9,"09:48"),e(2,1,"09:50")])
    def test_reject_incorrect_game(self):
        with self.assertRaises(ValueError):
            audit_game({"game_id":"123"}, {"Game":{"ScheduleKey":124,"Year":2026}})
if __name__=="__main__":
    unittest.main()
