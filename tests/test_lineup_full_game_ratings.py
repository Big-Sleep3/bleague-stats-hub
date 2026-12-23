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


class OneSecondClockTests(FullGameRatingTests):
    def setUp(self):
        super().setUp()
        from lineup_pace_near_clock import SCOPE
        self.pace["scope"] = SCOPE
        self.rotation.update(game_id="1", clubs=self.pace["clubs"], publishable=False, lengths=[600]*4,
                             clock_basis="unmodified_official_pbp_integer_clock",
                             exact_box_match=False, exact_period_match=False,
                             period_seconds_delta={"home": {1: {"home0": 1, "home1": -1}}, "away": {}},
                             seconds_delta={"home": {"home0": 1, "home1": -1}, "away": {}})

    def run_candidate(self):
        from lineup_full_game_ratings import one_second_full_game_ratings
        return one_second_full_game_ratings(self.pace, self.rotation, self.compare, self.score)

    def test_separate_one_second_scope(self):
        from lineup_full_game_ratings import ONE_SECOND_SCOPE
        result = self.run_candidate()
        self.assertEqual(result["scope"], ONE_SECOND_SCOPE)
        self.assertEqual(result["player_clock_tolerance_seconds"], 1)

    def test_rejects_repeated_one_second_difference_if_game_difference_is_two(self):
        self.rotation["period_seconds_delta"]["home"][2] = {"home0": 1, "home1": -1}
        self.rotation["seconds_delta"]["home"] = {"home0": 2, "home1": -2}
        with self.assertRaisesRegex(ValueError, "Player/game"):
            self.run_candidate()

    def test_rejects_two_seconds_in_one_quarter_even_when_game_cancels(self):
        self.rotation["period_seconds_delta"]["home"] = {1: {"home0": 2}, 2: {"home0": -2}}
        self.rotation["seconds_delta"]["home"] = {}
        with self.assertRaisesRegex(ValueError, "Player/period"):
            self.run_candidate()

    def test_rejects_zero_clock_possession(self):
        self.pace["lineups"]["home"][0]["seconds"] = 0
        with self.assertRaisesRegex(ValueError, "zero clock"):
            self.run_candidate()
