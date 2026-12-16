"""Smoke-test the shared STATS HUB page switcher on desktop and mobile."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        return


class HubNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("playwright not installed")
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def base(self):
        return "http://127.0.0.1:%d/" % self.server.server_port

    def test_desktop_all_hub_pages_and_nested_routes(self):
        from playwright.sync_api import sync_playwright
        cases = [
            ("index.html#advanced", "advanced"),
            ("index.html#basic", "basic"),
            ("index.html#players", "players"),
            ("index.html#compare", "compare"),
            ("defense.html", "defense"),
            ("opponent-scout.html", "opponent"),
            ("win-loss.html", "winloss"),
            ("lineup-preview.html", "lineup"),
            ("tts.html", "tts"),
            ("advanced-lab.html", "lab"),
            ("contracts/index.html", "contracts"),
            ("recruiting/index.html", "recruiting"),
            ("recruiting/sources.html", "recruiting"),
            ("recruiting/staff.html", "recruiting"),
        ]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1450, "height": 900})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            for route, active in cases:
                with self.subTest(route=route):
                    page.goto(self.base() + route, wait_until="domcontentloaded")
                    nav = page.locator("#hubGlobalNav")
                    nav.wait_for(state="visible")
                    expected = ["advanced", "basic", "players", "compare", "lab", "defense",
                                "tts", "winloss", "lineup", "opponent", "contracts", "recruiting"]
                    self.assertEqual(page.locator("#hubGlobalNav .hub-nav-links a").evaluate_all(
                        "(links) => links.map(a => a.dataset.hubPage)"), expected)
                    self.assertEqual(page.locator("#hubNavSelect option").evaluate_all(
                        "(opts) => opts.map(o => o.value)"), expected)
                    self.assertTrue(page.locator(
                        "#hubGlobalNav .hub-nav-links a[data-hub-page='%s']" % active
                    ).get_attribute("aria-current") == "page")
                    self.assertEqual(page.locator("#hubNavSelect").input_value(), active)
                    self.assertTrue(page.locator(
                        "#hubGlobalNav .hub-nav-brand").get_attribute("href").endswith(
                            "/index.html#advanced"))
            self.assertFalse(errors, errors)
            browser.close()

    def test_contract_language_persists_and_labels_follow_filters(self):
        from playwright.sync_api import sync_playwright, expect
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1450, "height": 900})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(self.base() + "contracts/index.html")
            page.locator("#results .name").first.wait_for(timeout=20000)
            page.locator("#club").select_option("レバンガ北海道")
            page.locator("#en").click()
            expect(page.locator("#heading")).to_have_text("Player Contract Database")
            expect(page.locator("#club option:checked")).to_have_text("Levanga Hokkaido")
            self.assertEqual(page.locator("#club").input_value(), "レバンガ北海道")
            expect(page.locator("#term option[value='2027']")).to_have_text("Ends 2026-27")
            # Search is language-independent, and verified English names are primary.
            page.locator("#query").fill("Keisei Tominaga")
            expect(page.locator("#results .name")).to_have_text("Keisei Tominaga")
            page.locator("#results .name").click()
            expect(page.locator("#detail h2")).to_have_text("Keisei Tominaga")
            expect(page.locator("#detail .drawer-head")).to_contain_text("Levanga Hokkaido")
            page.locator("#close").click()
            page.locator("#ja").click()
            expect(page.locator("#results .name")).to_have_text("富永 啓生")
            page.locator("#en").click()
            page.goto(self.base() + "contracts/salary.html")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#rows")).to_contain_text("Shinshu Brave Warriors")
            expect(page.locator("#scenarioLink")).to_have_text("Player Salary Scenario Lab")
            page.goto(self.base() + "contracts/salary-estimate.html")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#rows")).to_contain_text("Keisei Tominaga")
            page.goto(self.base() + "index.html#advanced")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            page.goto(self.base() + "recruiting/sources.html")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("h1")).to_have_text("Official leagues, statistics and film sources")
            self.assertFalse(errors, errors)
            browser.close()

    def test_win_loss_takeaways_render(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(self.base() + "win-loss.html", wait_until="domcontentloaded")
            page.locator("#takeaways p").first.wait_for(timeout=20000)
            self.assertIn("W", page.locator("#takeaways").inner_text())
            clubs = page.locator("#club option").evaluate_all("(opts) => opts.map(o => o.value)")
            self.assertEqual(len(clubs), 26)
            for club in clubs:
                page.locator("#club").select_option(club)
                self.assertGreaterEqual(page.locator("#takeaways p").count(), 2)
            page.locator("#from").fill("2099-01-01")
            page.locator("#from").dispatch_event("change")
            self.assertIn("標本不足", page.locator("#takeaways").inner_text())
            page.locator("#resetFilters").click()
            page.locator("#lang").click()
            self.assertIn("Sample", page.locator("#takeaways").inner_text())
            self.assertFalse(errors, errors)
            browser.close()

    def test_main_page_deep_links_and_browser_history(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(self.base() + "index.html#players", wait_until="domcontentloaded")
            page.locator("#hubGlobalNav").wait_for()
            self.assertEqual(page.locator('[data-tab="players"]').get_attribute("aria-selected"), "true")
            self.assertEqual(page.locator("#hubNavSelect").input_value(), "players")
            page.locator('[data-tab="basic"]').click()
            self.assertTrue(page.url.endswith("#basic"))
            self.assertEqual(page.locator("#hubNavSelect").input_value(), "basic")
            page.go_back(wait_until="domcontentloaded")
            self.assertEqual(page.locator('[data-tab="players"]').get_attribute("aria-selected"), "true")
            self.assertEqual(page.locator("#hubNavSelect").input_value(), "players")
            # Direct links work without reloading the main app.
            page.locator("#hubGlobalNav .hub-nav-links a[data-hub-page='compare']").click()
            self.assertTrue(page.url.endswith("#compare"))
            self.assertEqual(page.locator('[data-tab="compare"]').get_attribute("aria-selected"), "true")
            browser.close()

    def test_mobile_page_selector_is_usable_and_language_aware(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.goto(self.base() + "index.html#advanced", wait_until="domcontentloaded")
            page.locator("#hubNavSelect").wait_for(state="visible")
            self.assertFalse(page.locator("#hubGlobalNav .hub-nav-links").is_visible())
            self.assertTrue(page.locator("#hubGlobalNav .hub-nav-quick").is_visible())
            page.locator("#langEn").click()
            self.assertIn("Player Stats", page.locator("#hubNavSelect").inner_text())
            self.assertIn("Lineup Analytics", page.locator("#hubNavSelect").inner_text())
            page.locator("#hubNavSelect").select_option("players")
            page.wait_for_url("**/index.html#players")
            self.assertEqual(page.locator('[data-tab="players"]').get_attribute("aria-selected"), "true")
            page.locator("#hubNavSelect").select_option("defense")
            page.wait_for_url("**/defense.html")
            self.assertEqual(page.locator("#hubNavSelect").input_value(), "defense")
            page.locator("#hubNavSelect").select_option("contracts")
            page.wait_for_url("**/contracts/index.html")
            self.assertEqual(page.locator("#hubNavSelect").input_value(), "contracts")
            page.locator("#hubNavSelect").select_option("lineup")
            page.wait_for_url("**/lineup-preview.html")
            self.assertEqual(page.locator("#hubNavSelect").input_value(), "lineup")
            self.assertLessEqual(page.locator("#hubGlobalNav").evaluate(
                "(el) => el.scrollWidth - el.clientWidth"), 2)
            browser.close()


if __name__ == "__main__":
    unittest.main()
