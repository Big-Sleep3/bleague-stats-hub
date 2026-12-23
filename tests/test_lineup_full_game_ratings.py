import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lineup_full_game_ratings import full_game_ratings


class FullGameRatingTests(unittest.TestCase):
    def setUp(self):
        sides = ("home", "away")
        p = {s: [f"{s}{n}" for n in range(5)] for s in sides}
        self.score = {"home": 70, "away": 60}
        self.rotation = dict(exact_box_match=True, exact_period_match=True, lineups={
            s: [dict(players=p[s], pts=x, opp_pts=y)]
            for s, x, y in (("home", 70, 60), ("away", 60, 70))})
        self.pace = dict(publishable=False, game_id="1", clubs={"home": "a", "away": "b"}, duration_seconds=2400,
                         possessions={"home": 60, "away": 61}, lineups={
            s: [dict(players=p[s], seconds=2400, off_poss=o, def_poss=d)]
            for s, o, d in (("home", 60, 61), ("away", 61, 60))})
        self.compare = dict(match=True, sides={s: dict(gross_redistributed_points=dict(pts=0, opp_pts=0)) for s in sides})

    def run_candidate(self):
        return full_game_ratings(self.pace, self.rotation, self.compare, self.score)

    def test_uses_separate_denominators_and_mirrored_points(self):
        r = self.run_candidate()
        self.assertFalse(r["publishable"])
        h, a = (r["lineups"][s][0] for s in ("home", "away"))
        self.assertAlmostEqual(h["off_rtg"], 100*70/60)
        self.assertAlmostEqual(h["def_rtg"], 100*60/61)
        self.assertEqual(h["net_rtg"], -a["net_rtg"])

    def test_rejects_scoring_shifts_even_if_net_totals_match(self):
        self.compare["sides"]["home"]["gross_redistributed_points"]["pts"] = 2
        with self.assertRaisesRegex(ValueError, "Scoring moved"):
            self.run_candidate()

    def test_rejects_missing_exposure_possessions_or_total_score(self):
        for field, val in (("seconds", 2399), ("off_poss", 59)):
            with self.subTest(field=field):
                row = self.pace["lineups"]["home"][0]
                prior, row[field] = row[field], val
                with self.assertRaisesRegex(ValueError, field):
                    self.run_candidate()
                row[field] = prior
        self.score["home"] += 1
        with self.assertRaisesRegex(ValueError, "pts"):
            self.run_candidate()
