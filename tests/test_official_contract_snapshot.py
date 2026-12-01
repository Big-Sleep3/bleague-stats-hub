"""Validate B.LEAGUE's official 2026-27 PDF snapshot (not inferred contracts)."""
import json
import os
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.getenv("BLEAGUE_OFFICIAL_SNAPSHOT",ROOT/"contracts/official-2026-27.json"))

class OfficialLeagueContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not OUT.exists():
            raise unittest.SkipTest("Official PDF snapshot not present; run scripts/import_league_contract_pdfs.py")
        cls.data=json.loads(OUT.read_text(encoding="utf-8"))

    def test_club_and_roster_coverage(self):
        d=self.data
        self.assertEqual(len(d["players"]),719)
        self.assertEqual(len(d["salary"]),51)
        self.assertEqual(d["counts"]["B.PREMIER"],350)
        self.assertEqual(d["counts"]["B.ONE"],320)
        self.assertEqual(d["counts"]["B.NEXT"],49)
        self.assertEqual(len({x["club"] for x in d["players"]}),55)
        self.assertEqual(len({x["club"] for x in d["salary"]}),51)
        self.assertEqual(len([x for x in d["salary"] if x["category"]=="B.PREMIER"]),26)

    def test_contract_marks_preserve_options_and_deregistrations(self):
        d=self.data
        keys=set()
        for player in d["players"]:
            key=(player["club"],player["name"],player["number"])
            self.assertNotIn(key,keys)
            keys.add(key)
            self.assertEqual(len(player["marks"]),4)
            self.assertGreaterEqual(player["sourcePage"],1)
            self.assertLessEqual(player["sourcePage"],11)
            if player["status"] in ("terminated","expired"):
                self.assertIsNone(player["totalYears"])
                self.assertIsNone(player["endYear"])
                self.assertIn(player["marks"][0],("契約解除","契約満了"))
                continue
            self.assertGreaterEqual(player["totalYears"],1)
            self.assertEqual(player["endYear"],2026+player["totalYears"])
            self.assertEqual(player["startYear"],2026)
            opts={v["year"]:v["kind"] for v in player["options"]}
            for year,mark in zip(range(2026,2030),player["marks"]):
                if mark in ("選手","クラブ","双方"):
                    self.assertEqual(opts[year],{"選手":"PO","クラブ":"TO","双方":"BOTH"}[mark])
        self.assertEqual(sum(x["status"]!="opening_roster" for x in d["players"]),5)
        self.assertGreaterEqual(sum(x["options"] for x in d["players"],[]).__len__(),100)

    def test_salary_is_team_aggregate_not_player_level(self):
        d=self.data
        self.assertFalse(d["salaryNotes"]["individualCompensationPublished"])
        for player in d["players"]:
            for forbidden in ("salary","salaryYen","pay","contractValue"):
                self.assertNotIn(forbidden,player)
        for row in d["salary"]:
            self.assertGreater(row["amountThousandYen"],0)
            self.assertGreater(row["capThousandYen"],0)
            self.assertIn(row["license"],("B.PREMIER","B.ONE","B.NEXT"))
            self.assertIn(row["page"],(6,8))
        self.assertEqual(sum(x["players"] for x in d["salaryBandsPremier"]),350)
        shinshu=next(x for x in d["salary"] if x["club"]=="信州ブレイブウォリアーズ")
        self.assertEqual(shinshu["amountThousandYen"],519617)
        self.assertEqual(shinshu["capThousandYen"],800000)
        self.assertEqual(shinshu["floorThousandYen"],500000)

    def test_named_examples_match_official_annex(self):
        d=self.data
        found=lambda name:next(x for x in d["players"] if x["name"]==name)
        tomo=found("富永 啓生")
        self.assertEqual(tomo["marks"],["●","●","●",""])
        self.assertEqual(tomo["totalYears"],3)
        chile=found("河田 チリジ")
        self.assertEqual(chile["options"],[{"year":2027,"kind":"PO"}])
        daniel=found("加藤 ダニエル")
        self.assertEqual(daniel["options"],[{"year":2027,"kind":"TO"}])
        aqu=found("アレックス・デイビス")
        self.assertEqual(aqu["options"],[{"year":2026,"kind":"BOTH"}])
        self.assertEqual(found("平尾 充庸")["status"],"expired")

if __name__=="__main__":
    unittest.main()
