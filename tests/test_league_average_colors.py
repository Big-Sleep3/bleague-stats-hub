"""Check that every numerical STATS HUB metric has a visible league-average fill.

No external network data is used by these regression tests. TTS uses synthetic
browser-only numbers; those values are never written to the public dataset.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
COLORED = ".metric-good,.metric-bad,.metric-above,.metric-below,.metric-equal"

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

class LeagueAverageColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright unavailable")
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:%s/" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_main_club_players_and_comparison_fills(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(self.url + "index.html#advanced", wait_until="networkidle")
            for tab in ("advanced", "basic", "players"):
                page.locator('[data-tab="%s"]' % tab).click()
                count = page.locator(
                    "#tbody td.metric-good,#tbody td.metric-bad,#tbody td.metric-above,"
                    "#tbody td.metric-below,#tbody td.metric-equal").count()
                self.assertGreater(count, 100, tab)
                self.assertEqual(page.locator("#leagueAverageFoot tr").count(), 1)
            page.locator('[data-tab="compare"]').click()
            self.assertIn("リーグ平均", page.locator(".compare-table thead").inner_text())
            self.assertGreater(page.locator(
                "#compareBody td.metric-good,#compareBody td.metric-bad,"
                "#compareBody td.metric-above,#compareBody td.metric-below,"
                "#compareBody td.metric-equal").count(), 10)
            td = page.locator("#compareBody td.metric-good,#compareBody td.metric-above").first
            self.assertEqual(td.evaluate("(e) => getComputedStyle(e).backgroundColor"),
                             "rgb(228, 243, 252)")
            self.assertFalse(errors, errors)
            browser.close()

    def test_advanced_four_factors_and_defense_fills(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            errors=[]
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(self.url+"advanced-lab.html#four",wait_until="networkidle")
            self.assertEqual(page.locator("#tbody tr").count(),26)
            self.assertGreater(page.locator(
                "#tbody td.metric-good,#tbody td.metric-bad,#tbody td.metric-above,"
                "#tbody td.metric-below,#tbody td.metric-equal").count(),100)
            page.locator("#playerBtn").click()
            self.assertGreater(page.locator(
                "#tbody td.metric-good,#tbody td.metric-bad,#tbody td.metric-above,"
                "#tbody td.metric-below,#tbody td.metric-equal").count(),100)
            page.goto(self.url+"defense.html",wait_until="networkidle")
            self.assertEqual(page.locator("#rows tr").count(),26)
            self.assertGreater(page.locator(
                "#rows td.metric-good,#rows td.metric-bad,#rows td.metric-above,"
                "#rows td.metric-below,#rows td.metric-equal").count(),100)
            self.assertEqual(page.locator("#leagueAverageFoot tr").count(),1)
            self.assertFalse(errors,errors)
            browser.close()

    def test_published_tts_sides_and_attributed_club_mean(self):
        import json
        upstream = ROOT/"data"/"tts-impactmetrics.json"
        if not upstream.exists():
            self.skipTest("No validated third-party reference snapshot")
        external=json.loads(upstream.read_text(encoding="utf-8"))
        self.assertEqual(len(external["offense"]),26)
        self.assertEqual(len(external["defense"]),26)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(self.url+"tts.html",wait_until="networkidle")
            self.assertEqual(page.evaluate("mode"),"reference")
            self.assertEqual(page.locator("#body tr").count(),26)
            self.assertIn("26クラブ単純平均",page.locator("#foot").inner_text())
            self.assertGreater(page.locator("#body td.metric-above").count(),0)
            self.assertGreater(page.locator("#body td.metric-below").count(),0)
            shinshu=page.locator("#body tr").filter(has_text="信州ブレイブウォリアーズ")
            self.assertEqual(shinshu.locator("td").nth(3).inner_text(),
                             "%.1f"%external["offense"]["信州"]["overall"])
            page.locator("#def").click()
            shinshu=page.locator("#body tr").filter(has_text="信州ブレイブウォリアーズ")
            self.assertEqual(shinshu.locator("td").nth(3).inner_text(),
                             "%.1f"%external["defense"]["信州"]["overall"])
            self.assertIn("ImpactMetrics",page.locator("#status").inner_text())
            self.assertFalse(errors,errors)
            browser.close()

    def test_tts_stays_blank_until_verified_then_colors_direction_only(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda exc: errors.append(str(exc)))
            page.goto(self.url+"tts.html",wait_until="networkidle")
            page.locator("#verifiedMode").click()
            self.assertEqual(page.locator("#body td.metric-above,#body td.metric-below").count(),0)
            page.evaluate("""() => {
                reference=null; mode='pbp';
                data={schema:1,updated_at:null,clubs:Array.from({length:26},(_,i)=>({
                    abbr:Object.keys(names)[i],name:'Synthetic '+i,
                    offense:{overall:{verified:true,total_seconds:(i+1)*10,attempts:10}},
                    defense:null
                }))};
                render();
            }""")
            self.assertEqual(page.locator("#body tr").count(),26)
            # OFF alone cannot establish a league-wide benchmark.
            def assert_no_benchmark():
                self.assertEqual(page.locator("#body td.metric-above,#body td.metric-below").count(),0)
                self.assertEqual(page.locator("#foot td").nth(2).inner_text(),"—")
            assert_no_benchmark()
            page.evaluate("""() => {
                data.clubs.forEach((row,i)=>{
                    row.defense={overall:{verified:true,total_seconds:(26-i)*10,attempts:10}};
                });
                data.clubs[0].defense.overall.total_seconds++;
                render();
            }""")
            assert_no_benchmark()
            page.evaluate("() => {data.clubs[0].defense.overall.total_seconds--;data.clubs[0].defense.overall.verified=false;render()}")
            assert_no_benchmark()
            page.evaluate("() => {data.clubs[0].defense.overall.verified=true;render()}")
            self.assertGreater(page.locator("#body td.metric-above").count(),0)
            self.assertGreater(page.locator("#body td.metric-below").count(),0)
            self.assertIn("13.5",page.locator("#foot").inner_text())
            page.locator("#def").click()
            self.assertIn("13.5",page.locator("#foot").inner_text())
            self.assertEqual(page.locator("#body td.metric-above").first.evaluate(
                "(e) => getComputedStyle(e).backgroundColor"),"rgb(228, 243, 252)")
            self.assertFalse(errors,errors)
            browser.close()

if __name__ == "__main__":
    unittest.main()
