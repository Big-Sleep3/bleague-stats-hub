import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from lineup_reference_refresh_gate import inventory, needs_refresh

class RefreshGateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        (self.root/"data").mkdir()
        (self.root/"lineup-reference").mkdir()
        self.game=dict(game_id="1",date="2026-09-25",home_abbr="信州",away_abbr="広島",home={"box":{"PTS":80}},away={"box":{"PTS":75}})
        self.write_games([self.game])
        self.baseline=inventory({"games":{"1":self.game}})
        self.manifest=dict(source_run="49355327065")
        self.write_manifest()

    def tearDown(self):
        self.temp.cleanup()

    def write_games(self,rows):
        (self.root/"data/defense-games.json").write_text(json.dumps({"games":{r["game_id"]:r for r in rows}}))

    def write_manifest(self):
        (self.root/"lineup-reference/manifest.json").write_text(json.dumps(self.manifest))

    def check(self,ids,digest):
        with patch("lineup_reference_refresh_gate.published_games",return_value=(ids,digest)),patch("lineup_reference_refresh_gate.initial_snapshot_baseline",return_value=self.baseline):
            return needs_refresh(self.root)[0]

    def test_unchanged_bootstrap(self):
        self.assertFalse(self.check({"1"},None))

    def test_same_game_box_correction(self):
        self.game["home"]["box"]["PTS"]=81
        self.write_games([self.game])
        self.assertTrue(self.check({"1"},None))
        self.assertTrue(self.check({"1"},self.baseline[1]))

    def test_new_game(self):
        self.write_games([self.game,dict(self.game,game_id="2")])
        self.assertTrue(self.check({"1"},None))

    def test_lost_previously_audited_game(self):
        self.write_games([dict(self.game,game_id="2")])
        with self.assertRaises(ValueError):self.check({"1"},None)

    def test_unknown_baseline(self):
        self.manifest["source_run"]="unknown";self.write_manifest()
        with self.assertRaises(ValueError):self.check({"1"},None)

    def test_canonical_order(self):
        a=self.game;b=dict(a,game_id="2")
        self.assertEqual(inventory({"games":{"1":a,"2":b}}),inventory({"games":{"2":b,"1":a}}))

class PaceCoverageTests(unittest.TestCase):
    def test_missing_previously_audited_game(self):
        from lineup_reference_publish import assert_no_pace_regression
        with self.assertRaisesRegex(ValueError,"123"):
            assert_no_pace_regression({"pace_near":[{"games":["123","456"]}]},{"pace_partial":[{"games":["456"]}]},"信州")

    def test_migration_between_scopes_allowed(self):
        from lineup_reference_publish import assert_no_pace_regression
        assert_no_pace_regression({"pace_partial":[{"games":["123"]}]},{"pace_near":[{"games":["123","456"]}]},"信州")

    def test_legacy_snapshot_without_pace(self):
        from lineup_reference_publish import assert_no_pace_regression
        assert_no_pace_regression({},{"pace":[{"games":["123"]}]},"信州")

class PacePeriodCoverageTests(unittest.TestCase):
    def setUp(self):
        self.partial=lambda a,e: {"pace_partial":[{"games":["1"]}],"pace_partial_periods":{"1":{"accepted":[{"period":p} for p in a],"excluded":[{"period":p} for p in e]}}}
        self.full={"pace_near":[{"games":["1"]}]}

    def test_reject_loss_of_period(self):
        from lineup_reference_publish import assert_no_pace_regression
        with self.assertRaises(ValueError):
            assert_no_pace_regression(self.partial([1,2,3],[4]),self.partial([1,2],[3,4]),"信州")

    def test_reject_full_to_partial(self):
        from lineup_reference_publish import assert_no_pace_regression
        with self.assertRaises(ValueError):
            assert_no_pace_regression(self.full,self.partial([1,2,3],[4]),"信州")

    def test_accept_period_improvement(self):
        from lineup_reference_publish import assert_no_pace_regression
        assert_no_pace_regression(self.partial([1,2],[3,4]),self.partial([1,2,3],[4]),"信州")
        assert_no_pace_regression(self.partial([1,2],[3,4]),self.full,"信州")

class HeatmapCoverageTests(unittest.TestCase):
    def test_full_regression_rejected(self):
        from lineup_heatmap_export import assert_rotation_coverage
        with self.assertRaises(ValueError):
            assert_rotation_coverage({"1"},{"2"},{"3"},{"1","2"})

    def test_partial_regression_rejected(self):
        from lineup_heatmap_export import assert_rotation_coverage
        with self.assertRaises(ValueError):
            assert_rotation_coverage({"1"},{"2"},{"1","3"},set())

    def test_partial_to_full_allowed(self):
        from lineup_heatmap_export import assert_rotation_coverage
        assert_rotation_coverage({"1"},{"2"},{"1","2","3"},set())

if __name__=="__main__":
    unittest.main()
