import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from rotation_core import rotation, minute_bins

class RotationTests(unittest.TestCase):
    def test_substitution(self):
        starters={"home":list("abcde"),"away":list("vwxyz")}
        events=[dict(period=1,clock=90,kind="sub",side="home",out=["a"],**{"in":["f"]})]
        box={"home":dict(a=30,b=120,c=120,d=120,e=120,f=90),"away":dict.fromkeys("vwxyz",120)}
        r=rotation(starters,events,[120],box)
        self.assertTrue(r["exact_box_match"])
        self.assertEqual(minute_bins(r["intervals"]["home"]["f"],[120]),[[30,60]])
        box["home"]["a"]=31
        self.assertEqual(rotation(starters,events,[120],box)["seconds_delta"]["home"],{"a":-1})
    def test_overtime_bins(self):
        self.assertEqual(minute_bins([[2,30,300]],[600,300]),[[0]*10,[30,60,60,60,60]])
    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            minute_bins([[1,0,61]],[60])
