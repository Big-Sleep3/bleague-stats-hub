"""Browser smoke test for ADVANCED LAB against real repo snapshot.

Run with: python -m unittest discover -s tests -p test_advanced_browser.py -v
Requires playwright + installed Chromium (run only in dedicated GitHub Action).
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class AdvancedLabBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright not installed")
        cls.sync_playwright = sync_playwright
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
        cls.server_thread = threading.Thread(
            target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_all_teams_players_translation_and_csv(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            url = "http://127.0.0.1:%s/advanced-lab.html" % self.server.server_port
            page.goto(url, wait_until="networkidle")
            self.assertEqual(page.locator("#tbody tr").count(), 26)
            self.assertIn("26", page.locator("#count").inner_text())
            page.locator("#playerBtn").click()
            self.assertGreaterEqual(page.locator("#tbody tr").count(), 300)
            page.locator("#langBtn").click()
            self.assertIn("Player Advanced Stats", page.locator("#tableTitle").inner_text())
            page.locator("#query").fill("Tominaga")
            self.assertGreaterEqual(page.locator("#tbody tr").count(), 1)
            with page.expect_download() as downloaded:
                page.locator("#csvBtn").click()
            self.assertTrue(downloaded.value.suggested_filename.endswith(".csv"))
            self.assertEqual(errors, [])
            context.close()
            browser.close()


    def test_player_shot_mix_ratios_filters_sort_and_csv(self):
        import csv
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            context=browser.new_context(accept_downloads=True)
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda err:errors.append(str(err)))
            page.goto("http://127.0.0.1:%s/advanced-lab.html" %
                      self.server.server_port,wait_until="networkidle")
            self.assertTrue(page.locator("#playerGroupWrap").is_hidden())
            page.locator("#playerBtn").click()
            self.assertTrue(page.locator("#playerGroupWrap").is_visible())
            for term in ("2P Ratio", "3P Ratio","2P得点比率", "3P得点比率", "FT得点比率"):
                self.assertIn(term,page.locator("#thead").inner_text())
            sample=page.evaluate("""() => state.players.find(p => p.labelJa==='富永 啓生')""")
            self.assertIsNotNone(sample)
            self.assertAlmostEqual(sample["threepar"], 100 * 5.9 / 16.7, places=6)
            self.assertAlmostEqual(sample["twopar"], 100 * 10.8 / 16.7, places=6)
            self.assertAlmostEqual(sample["shotmix"]["two"]+
                                   sample["shotmix"]["three"],100,places=8)
            scoring=sample["p2share"]+sample["p3share"]+sample["ftshare"]
            self.assertAlmostEqual(scoring,100,places=7)
            self.assertIsNone(page.evaluate("rate(0,0)"))
            page.locator("#playerGroup").select_option("shots")
            self.assertIn("3P Ratio",page.locator("#thead").inner_text())
            self.assertNotIn("AST/40",page.locator("#thead").inner_text())
            self.assertEqual(page.locator(".shot-mix").count(),
                             page.evaluate("state.players.filter(p=>p.shotmix!==null).length"))
            page.locator("#metric").select_option("threepar")
            self.assertTrue(page.locator('#thead th[aria-sort="descending"]')
                            .inner_text().startswith("3P Ratio"))
            ranked=page.evaluate("() => rows().filter(p=>p.threepar!==null).map(p=>p.threepar)")
            self.assertEqual(ranked,sorted(ranked,reverse=True))
            ratio_col=page.locator("#thead th").filter(has_text="3P Ratio")
            ratio_col.click()
            self.assertIn("ascending",ratio_col.get_attribute("aria-sort"))
            ascending=page.evaluate("() => rows().filter(p=>p.threepar!==null).map(p=>p.threepar)")
            self.assertEqual(ascending,sorted(ascending))
            page.locator("#query").fill("富永")
            self.assertEqual(page.locator("#tbody tr").count(),1)
            self.assertGreaterEqual(page.locator("#tbody .shot-mix").count(),1)
            with page.expect_download() as download:
                page.locator("#csvBtn").click()
            with open(download.value.path(),encoding="utf-8-sig",newline="") as fh:
                saved=list(csv.reader(fh))
            self.assertIn("3P Ratio*",saved[0])
            self.assertIn("2P Ratio*",saved[0])
            shot_mix_index=saved[0].index("2P / 3P 構成")
            self.assertIn("2P ",saved[1][shot_mix_index])
            self.assertIn("3P ",saved[1][shot_mix_index])
            page.locator("#langBtn").click()
            self.assertIn("Shot Profile",page.locator("#playerGroup").inner_text())
            self.assertIn("3P Scoring%*",page.locator("#thead").inner_text())
            page.locator("#playerGroup").select_option("other")
            self.assertIn("AST/40",page.locator("#thead").inner_text())
            self.assertNotIn("3P Ratio",page.locator("#thead").inner_text())
            self.assertEqual(errors,[])
            context.close()
            browser.close()


if __name__ == "__main__":
    unittest.main()
