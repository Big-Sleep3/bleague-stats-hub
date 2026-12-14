import unittest
from scripts.lineup_core import reconstruct

class LineupTests(unittest.TestCase):
    def setUp(self):
        self.starters = {"home": [1,2,3,4,5], "away": [11,12,13,14,15]}
        self.events = [
            dict(period=1,clock=480,kind="score",side="home",player=1,points=3),
            dict(period=1,clock=300,kind="sub",side="home",out=[1], **{"in":[6]}),
            dict(period=1,clock=120,kind="score",side="away",player=11,points=2)]
        self.minutes = {"home":{1:300,6:300,2:600,3:600,4:600,5:600},
                        "away":{p:600 for p in self.starters["away"]}}
        self.points = {"home":3,"away":2}
    def run_game(self):
        return reconstruct(self.starters,self.events,[600],self.minutes,self.points)
    def test_lineups(self):
        result=self.run_game()
        self.assertEqual([(r["seconds"],r["plus_minus"]) for r in result["home"]],[(300,3),(300,-2)])
        self.assertEqual(result["away"][0]["plus_minus"],-1)
    def test_wrong_box(self):
        self.minutes["home"][1]=299
        with self.assertRaises(ValueError): self.run_game()
    def test_wrong_score(self):
        self.points["home"]=4
        with self.assertRaises(ValueError): self.run_game()
    def test_invalid_sub(self):
        self.events[1]["out"]=[9]
        with self.assertRaises(ValueError): self.run_game()
    def test_off_court_scorer(self):
        self.events[2]["player"]=16
        with self.assertRaises(ValueError): self.run_game()
    def test_clock_regression(self):
        self.events[2]["clock"]=400
        with self.assertRaises(ValueError): self.run_game()
    def test_overtime(self):
        events=[dict(period=p,clock=0,kind="marker") for p in range(1,6)]
        minutes={s:{p:2700 for p in self.starters[s]} for s in self.starters}
        result=reconstruct(self.starters,events,[600]*4+[300],minutes,{"home":0,"away":0})
        self.assertEqual(result["home"][0]["seconds"],2700)

    def test_same_clock_return(self):
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        from lineup_adapter import normalize
        def r(n,c,pid,side=1,clock="10:00"):
            return dict(No=n,ActionCD1=c,PlayerID1=pid,HomeAway=side,Period=1,RestTime=clock)
        raw=[r(i,86,str(i)) for i in range(1,6)]+[r(i,86,str(i),2) for i in range(11,16)]
        swap=[r(21,87,"1",clock="00:28"),r(22,87,"2",clock="00:28"),
              r(23,86,"6",clock="00:28"),r(24,86,"7",clock="00:28"),
              r(25,87,"3",clock="00:28"),r(26,86,"1",clock="00:28")]
        _,events=normalize({"PlayByPlays":raw+swap})
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["out"],["2","3"])
        self.assertEqual(events[0]["in"],["6","7"])
        _,events=normalize({"PlayByPlays":raw+[r(21,87,"1",clock="00:20"),r(22,86,"6",clock="00:20"),
                                               r(23,87,"6",clock="00:20"),r(24,86,"1",clock="00:20")]})
        self.assertEqual(events,[])
        _,events=normalize({"PlayByPlays":raw+[r(21,87,"1",clock="00:20"),r(22,86,"6",clock="00:20"),
                                               r(23,7,"6",clock="00:20"),r(24,87,"6",clock="00:20"),r(25,86,"1",clock="00:20")]})
        self.assertEqual([e["kind"] for e in events],["sub","score","sub"])
        self.assertEqual(events[1]["player"],"6")
        with self.assertRaises(ValueError):
            normalize({"PlayByPlays":raw+[r(21,86,"1",clock="00:20"),r(22,87,"1",clock="00:20")]})

if __name__ == "__main__":
    unittest.main()
