"""Official historical payroll provenance and coverage assertions."""
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class HistoricalPayrollTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=ROOT/"contracts/historical-payroll.json"
        if not path.exists():raise AssertionError("Official historical payroll importer must run first")
        cls.data=json.loads(path.read_text(encoding="utf-8"))
        cls.official=json.loads((ROOT/"contracts/official-2026-27.json").read_text(encoding="utf-8"))

    def test_full_latest_historical_coverage(self):
        d=self.data
        self.assertEqual(len(d["seasons"]["2025-26"]),26)
        self.assertGreaterEqual(len(d["seasons"]["2024-25"]),18)
        self.assertGreaterEqual(len(d["seasons"]["2023-24"]),16)
        self.assertEqual(set(d["seasons"]["2025-26"]),set(
            x["club"] for x in self.official["salary"] if x["category"]=="B.PREMIER"
        ) if False else set(json.loads((ROOT/"data/stats.json").read_text(encoding="utf-8"))["advanced"][i]["abbr"] for i in range(26)))
        self.assertEqual(d["valuesUnit"],"thousand JPY")
        self.assertIn("coaches/staff",d["caveats"][0])
        for season, entries in d["seasons"].items():
            self.assertEqual(len(d["pdfSha256"][season]),64)
            for club,item in entries.items():
                self.assertGreater(item["thousandYen"],30000)
                self.assertLess(item["thousandYen"],4000000)
                self.assertIn(item["sourcePage"],(1,2))
                self.assertEqual(item["metric"],"トップチーム人件費")

    def test_source_backed_anchor_and_distinct_reporting_definitions(self):
        d=self.data
        # The 2025-26 B2 league table shows Shinshu 469,364 thousand JPY.
        self.assertEqual(d["seasons"]["2025-26"]["信州"]["thousandYen"],469364)
        self.assertEqual(d["seasons"]["2025-26"]["信州"]["sourcePage"],2)
        self.assertNotEqual(d["seasons"]["2025-26"]["信州"]["thousandYen"],
                            next(x["amountThousandYen"] for x in self.official["salary"]
                                 if x["club"]=="信州ブレイブウォリアーズ"))
        self.assertIn("NOT the same",d["caveats"][2])


if __name__=="__main__":
    unittest.main()
