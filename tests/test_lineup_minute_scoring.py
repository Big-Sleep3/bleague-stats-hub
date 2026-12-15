import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from lineup_minute_scoring import scoring_bins

class MinuteScoringTests(unittest.TestCase):
    def fixture(self):
        game=dict(game_id="123",home_abbr="信州",away_abbr="広島",home={"box":{"PTS":6}},away={"box":{"PTS":2}})
        rows=[dict(Period=1,RestTime=t,HomeAway=s,ActionCD1=a,No=i,PlayerID1=i) for i,(t,s,a) in enumerate([("10:00",1,3),("9:00",2,3),("0:00",1,7),("9:01",1,1)],1)]
        rows.extend(dict(Period=p,RestTime="0:00",ActionCD1=83,No=100+p) for p in range(1,5))
        raw=dict(Game={"ScheduleKey":"123"},PlayByPlays=rows)
        for side,total in (("Home",6),("Away",2)):
            raw[side+"Boxscores"]=[dict(PeriodCategory=p,Category=3,Point=total if p==1 else 0) for p in range(1,5)]
        return game,raw
    def test_boundary_and_margin(self):
        g,r=self.fixture();d=scoring_bins(g,r)
        self.assertEqual(d["points"]["home"][0],[5,0,0,0,0,0,0,0,0,1])
        self.assertEqual(d["points"]["away"][0],[0,2,0,0,0,0,0,0,0,0])
        self.assertEqual(sum(map(sum,d["points"]["home"]))-sum(map(sum,d["points"]["away"])),4)
    def test_bad_quarter_total(self):
        g,r=self.fixture();r["HomeBoxscores"][0]["Point"]=7
        with self.assertRaises(ValueError):scoring_bins(g,r)
    def test_bad_final_total(self):
        g,r=self.fixture();g["home"]["box"]["PTS"]=7
        with self.assertRaises(ValueError):scoring_bins(g,r)
    def test_duplicate_score(self):
        g,r=self.fixture();r["PlayByPlays"].append(r["PlayByPlays"][0].copy())
        with self.assertRaises(ValueError):scoring_bins(g,r)
    def test_overtime(self):
        g,r=self.fixture()
        r["PlayByPlays"].extend([dict(Period=5,RestTime="0:00",HomeAway=2,ActionCD1=1,No=200,PlayerID1=2),dict(Period=5,RestTime="0:00",ActionCD1=83,No=201)])
        r["HomeBoxscores"].append(dict(PeriodCategory=5,Category=3,Point=0))
        r["AwayBoxscores"].append(dict(PeriodCategory=5,Category=3,Point=3))
        g["away"]["box"]["PTS"]=5
        d=scoring_bins(g,r);self.assertEqual(d["lengths"],[600,600,600,600,300]);self.assertEqual(d["points"]["away"][-1],[0,0,0,0,3])
if __name__=="__main__":unittest.main()
