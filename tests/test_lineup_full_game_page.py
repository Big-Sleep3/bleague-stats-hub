import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from lineup_full_game_page import collect, render, TIERS


class FullGamePageTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.status = []
        self.summary = {}
        for n, (fname, flag, count, scope, label) in enumerate(TIERS, 1):
            clubs = {"home": "<home>", "away": "away"}
            self.status.append(dict(game_id=str(n), date="2026-12-22", clubs=clubs, **{flag: True}))
            self.summary[count] = 1
            (self.root/fname).write_text(json.dumps({
                "publishable": False, "games": [
                    dict(game_id=str(n), clubs=clubs, scope=scope, publishable=False, lineups={"home": [], "away": []})
                ]}))

    def test_render_keeps_tiers_and_escapes_club_names(self):
        page = render(collect(self.root, self.summary, self.status), 317, 26, "2026-12-24", "52", {})
        self.assertIn("Exact clock: 1試合", page)
        self.assertIn("Within one second: 1試合", page)
        self.assertIn("&lt;home&gt;", page)
        self.assertIn("317試合 / 26クラブ", page)
        self.assertNotIn("<home>", page)

    def test_refuses_same_game_in_both_tiers(self):
        fname, flag, _, _, _ = TIERS[1]
        path = self.root/fname
        obj = json.loads(path.read_text())
        obj["games"][0]["game_id"] = "1"
        path.write_text(json.dumps(obj))
        self.status[0][flag] = self.status[1].pop(flag)
        with self.assertRaisesRegex(ValueError, "overlapping"):
            collect(self.root, self.summary, self.status)

    def test_refuses_incomplete_report(self):
        self.summary[TIERS[0][2]] = 2
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            collect(self.root, self.summary, self.status)
