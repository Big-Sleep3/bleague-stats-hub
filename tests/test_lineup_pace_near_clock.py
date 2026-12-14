import sys
import unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from lineup_pace_near_clock import near_pace,aggregate_near_pace,REQUIRED_GATES

class NearClockPaceTest(unittest.TestCase):
    def setUp(self):
        self.home=list("abcde");self.away=list("vwxyz");self.zero=list("abcdf")
        self.ref=dict(game_id="1",clubs=dict(home="H",away="A"),publishable=False,
            clock_basis="unmodified_official_pbp_integer_clock",exact_period_match=False,
            period_seconds_delta=dict(home={1:{"a":1,"b":-1}},away={}),lengths=[600]*4,
            lineups=dict(home=[dict(players=self.home,seconds=2400),dict(players=self.zero,seconds=0)],
                         away=[dict(players=self.away,seconds=2400)]))
        self.gates={k:True for k in REQUIRED_GATES}
        self.events=[dict(id=1,kind="start",side="home"),dict(id=2,kind="ft_made",side="home",last=True),
                     dict(id=3,kind="start",side="away"),dict(id=4,kind="made",side="away",points=2)]
        self.snap={2:dict(home=self.zero,away=self.away),4:dict(home=self.home,away=self.away)}
        self.expected=dict(home=1,away=1)
    def run_case(self):
        return near_pace(self.events,self.snap,self.ref,self.expected,self.gates)
    def test_zero_ft_conservation(self):
        result=self.run_case()
        home=result["lineups"]["home"]
        z=next(r for r in home if not r["seconds"])
        self.assertIsNone(z["pace_per40"])
        self.assertEqual(z["zero_clock_ft_endings"],1)
        self.assertEqual(sum(r["seconds"] for r in home),2400)
        agg=aggregate_near_pace([result])
        group=next(r for r in agg["rows"] if r["club"]=="H" and r["players"]==["a","b"])
        self.assertEqual(group["off_poss"],1)
        self.assertEqual(group["def_poss"],1)
        self.assertEqual(group["pace_per40"],1)
    def test_reject_non_ft_zero(self):
        self.events[1]=dict(id=2,kind="turnover",side="home")
        with self.assertRaisesRegex(ValueError,"Non-FT"):self.run_case()
    def test_reject_missing_lineup(self):
        self.snap[2]["home"]=list("abcfg")
        with self.assertRaisesRegex(ValueError,"Unknown end"):self.run_case()
    def test_reject_unbalanced(self):
        self.ref["period_seconds_delta"]["home"][1]["b"]=0
        with self.assertRaisesRegex(ValueError,"Unbalanced"):self.run_case()
    def test_reject_gate(self):
        self.gates["box_counts"]=False
        with self.assertRaisesRegex(ValueError,"gates"):self.run_case()
    def test_reject_duration(self):
        self.ref["lineups"]["home"][0]["seconds"]=2399
        with self.assertRaisesRegex(ValueError,"Exposure"):self.run_case()
    def test_reject_double_count(self):
        g=self.run_case()
        with self.assertRaisesRegex(ValueError,"provenance"):aggregate_near_pace([g,deepcopy(g)])
if __name__=="__main__":
    unittest.main()
