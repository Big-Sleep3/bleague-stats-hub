import unittest
from scripts.possession_core import possessions
class PossessionTests(unittest.TestCase):
    def run_events(self,*events):
        return possessions([dict(e,id=i) for i,e in enumerate(events)])
    def test_and_one(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="made",side="home",and_one=True),dict(kind="ft_made",side="home",last=True))),1)
    def test_offensive_rebound(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="miss",side="home"),dict(kind="oreb",side="home"),dict(kind="made",side="home"))),1)
    def test_defensive_rebound(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="miss",side="home"),dict(kind="dreb",side="away"))),1)
    def test_incomplete(self):
        with self.assertRaises(ValueError):self.run_events(dict(kind="start",side="home"))
