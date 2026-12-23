import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from lineup_isolated_period import opening_five, isolated_quarters_reference


def sub(pid, event, clock, no):
    return dict(PlayerID1=pid, ActionCD1=event, RestTime=clock, No=no, HomeAway=1)


class IsolatedPeriodTests(unittest.TestCase):
    def setUp(self):
        self.box = {p: (600, 0) for p in "abcd"}
        self.box.update(e=(300, 0), f=(300, 0), g=(0, 0))

    def test_first_exit_and_full_period_players_are_opening_five(self):
        live = [sub("f", 86, "05:00", 3), sub("e", 87, "05:00", 2)]
        self.assertEqual(opening_five(live, self.box, "home", 600), list("abcde"))

    def test_missing_exit_does_not_allow_partial_minutes_without_substitution(self):
        with self.assertRaisesRegex(ValueError, "Opening five"):
            opening_five([sub("f", 86, "05:00", 3)], self.box, "home", 600)

    def test_unknown_player_and_mismatched_game_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "absent from period BOX"):
            opening_five([sub("x", 86, "05:00", 3)], self.box, "home", 600)
        with self.assertRaisesRegex(ValueError, "identity"):
            isolated_quarters_reference({"game_id": "1"}, {"Game": {"ScheduleKey": "2"}})
