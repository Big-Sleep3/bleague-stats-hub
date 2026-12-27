import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lineup_full_game_ratings import full_game_ratings


class RatingFixture:
    def setUp(self):
        sides = ("home", "away")
        p = {s: [f"{s}{n}" for n in range(5)] for s in sides}
        self.score = {"home": 70, "away": 60}
        self.rotation = dict(exact_box_match=True, exact_period_match=True, lineups={
            s: [dict(players=p[s], pts=x, opp_pts=y, seconds=2400)]
            for s, x, y in (("home", 70, 60), ("away", 60, 70))})
        self.pace = dict(publishable=False, game_id="1", clubs={"home": "a", "away": "b"}, duration_seconds=2400,
                         possessions={"home": 60, "away": 61}, lineups={
            s: [dict(players=p[s], seconds=2400, off_poss=o, def_poss=d)]
            for s, o, d in (("home", 60, 61), ("away", 61, 60))})
        self.compare = dict(match=True, sides={s: dict(gross_redistributed_points=dict(pts=0, opp_pts=0)) for s in sides})

    def run_candidate(self):
        return full_game_ratings(self.pace, self.rotation, self.compare, self.score)


class FullGameRatingTests(RatingFixture, unittest.TestCase):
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
                with self.assertRaisesRegex(ValueError, field if field!="seconds" else "Clock exposure"):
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
        self.rotation["lineups"]["home"][0]["seconds"] = 0
        with self.assertRaisesRegex(ValueError, "zero clock"):
            self.run_candidate()


class ZeroClockFreeThrowTests(RatingFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        from lineup_pace_zero_clock import FT_SCOPE
        self.pace["scope"] = FT_SCOPE
        lineup = ["home0", "home1", "home2", "home3", "sub"]
        self.pace["lineups"]["home"][0]["off_poss"] -= 1
        self.rotation["lineups"]["home"][0]["pts"] -= 2
        self.pace["lineups"]["home"].append(dict(
            players=lineup, seconds=0, off_poss=1, def_poss=0, zero_clock_ft_endings=1))
        self.rotation["lineups"]["home"].append(dict(players=lineup, seconds=0, pts=2, opp_pts=0))

    def test_certified_ft_preserves_counts_but_has_no_ratings(self):
        result = self.run_candidate()
        row = result["lineups"]["home"][-1]
        self.assertTrue(result["has_zero_clock_ft"])
        self.assertEqual((row["pts"], row["off_poss"]), (2, 1))
        self.assertIsNone(row["off_rtg"])
        self.assertIsNone(row["net_rtg"])

    def test_rejects_zero_clock_ending_without_ft_evidence(self):
        self.pace["lineups"]["home"][-1]["zero_clock_ft_endings"] = 0
        with self.assertRaisesRegex(ValueError, "Unverified zero clock"):
            self.run_candidate()

    def test_strict_pace_scope_does_not_accept_zero_ft(self):
        self.pace["scope"] = "possession_end_attributed_per40_exact_clock_reference"
        with self.assertRaisesRegex(ValueError, "Unverified zero clock"):
            self.run_candidate()


class SingleClubTests(RatingFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        from lineup_pace_reference import SCOPE
        self.pace["scope"]=SCOPE
        self.rotation.update(game_id="1",clubs=self.pace["clubs"])
        self.compare.update(match=False,publishable=False)
        for side in self.compare["sides"].values():
            side.update(displaced_scoring_events=0,affected_possessions=0,affected_lineups=0,differences=[])
        self.compare["sides"]["away"].update(displaced_scoring_events=1,affected_possessions=1,
            affected_lineups=2,differences=[1,-1],gross_redistributed_points={"pts":1,"opp_pts":0})

    def single(self):
        from lineup_full_game_ratings import single_club_ratings
        return single_club_ratings(self.pace,self.rotation,self.compare,self.score)

    def test_opponent_only(self):
        self.assertEqual(list(self.single()["lineups"]),["home"])
        with self.assertRaises(ValueError):
            self.run_candidate()

    def test_opposite_shifts_do_not_cancel(self):
        self.compare["sides"]["home"]["gross_redistributed_points"]["pts"]=2
        with self.assertRaises(ValueError):
            self.single()

    def test_opponent_score_still_checked(self):
        self.score["away"]+=1
        with self.assertRaises(ValueError):
            self.single()
