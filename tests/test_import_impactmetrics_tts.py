"""Fail-closed test of published TTS table parsing (offline; no source requests)."""
import unittest
from scripts.import_impactmetrics_tts import parse_rows, check_games

NAMES={"Synthetic %02d"%i:"S%02d"%i for i in range(26)}
BASE=["1","Synthetic 00\n東地区","20","11.4\n#4","15.0\n#5",
      "50.0%","10.0\n#4","25.0%","8.0\n#4","10.0%",
      "12.7\n#4","85.0%","4.0\n#4","15.0%"]
def rows():
    out=[]
    for i in range(26):
        vals=BASE[:]
        vals[0]=str(i+1)
        vals[1]="Synthetic %02d\n東地区"%i
        out.append(vals)
    return out

class PublishedTTSParsingTests(unittest.TestCase):
    def test_26_club_complete_published_data(self):
        d=parse_rows(rows(),NAMES)
        self.assertEqual(len(d),26)
        self.assertEqual(d["S00"]["overall"],11.4)
        self.assertEqual(d["S00"]["first_share"],85.0)
    def test_does_not_accept_missing_or_duplicate_club(self):
        for r in (rows()[:25],rows()[:25]+[rows()[0]]):
            with self.assertRaises(ValueError):
                parse_rows(r,NAMES)
    def test_reject_invalid_percent_and_inconsistent_categories(self):
        bad=rows();bad[0][5]="99.0%"
        with self.assertRaises(ValueError):
            parse_rows(bad,NAMES)
    def test_reject_fabricated_overall(self):
        bad=rows();bad[0][3]="18.0"
        with self.assertRaises(ValueError):
            parse_rows(bad,NAMES)
    def test_reject_different_game_samples(self):
        teams={k:parse_rows(rows(),NAMES) for k in ("offense","defense")}
        check_games(teams)
        teams["defense"]["S01"]["gp"]-=1
        with self.assertRaisesRegex(ValueError, "game counts"):
            check_games(teams)
    def test_reject_wrong_column_number(self):
        bad=rows();bad[0]=bad[0][:-1]
        with self.assertRaises(ValueError):
            parse_rows(bad,NAMES)
if __name__=="__main__":
    unittest.main()
