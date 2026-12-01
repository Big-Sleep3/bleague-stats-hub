"""Browser regression for the Contract HUB's UNVERIFIED salary scenario."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import csv
from pathlib import Path
import threading
import unittest

ROOT=Path(__file__).resolve().parents[1]

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

class SalaryScenarioBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=str(ROOT)))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_model_uses_official_club_budgets_history_toggle_and_honest_missing_data(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(accept_downloads=True,viewport={"width":1366,"height":900})
            errors=[]
            page.on("pageerror",lambda err:errors.append(str(err)))
            url="http://127.0.0.1:%d/contracts/salary-estimate.html" % self.server.server_port
            page.goto(url,wait_until="networkidle")
            page.locator("#rows tr").first.wait_for()
            expected=page.evaluate("players.filter(p=>p.status==='opening_roster').length")
            self.assertGreaterEqual(expected,340)
            self.assertLessEqual(expected,350)
            self.assertEqual(page.locator("#rows tr").count(),expected)
            self.assertEqual(page.evaluate("players.length"),350)
            self.assertEqual(page.evaluate("Object.keys(history.seasons['2025-26']).length"),26)
            self.assertEqual(page.evaluate("history.seasons['2025-26']['信州'].thousandYen"),469364)
            self.assertNotIn("NaN",page.locator("body").inner_text())
            self.assertIn("未検証",page.locator("#disclaimer").inner_text())
            self.assertIn("実年俸",page.locator("#disclaimer").inner_text())
            page.locator("#club").select_option("信州")
            self.assertGreaterEqual(page.locator("#rows tr").count(),8)
            before=page.evaluate("ordered()[0].center")
            page.locator("#historical").uncheck()
            after=page.evaluate("ordered()[0].center")
            self.assertNotEqual(before,after)
            self.assertEqual(page.evaluate("useHistory"),False)
            self.assertEqual(page.locator("#impact").inner_text(),"OFF")
            page.locator("#historical").check()
            page.locator("#pool").fill("70")
            self.assertEqual(page.evaluate("assumedShare"),.70)
            # Manual test values must not replace official athlete biographies or fan counts.
            page.locator("#career").select_option("national")
            page.locator("#followers").fill("100000")
            self.assertEqual(page.evaluate("career"),"national")
            self.assertEqual(page.evaluate("followers"),"100000")
            page.locator("#sort").select_option("ppg")
            page.locator("#direction").select_option("asc")
            self.assertEqual(page.locator("#rows tr").count(),page.evaluate("ordered().length"))
            with page.expect_download() as download:
                page.locator("#export").click()
            with open(download.value.path(),"r",encoding="utf-8-sig",newline="") as fh:
                data=list(csv.reader(fh))
            self.assertIn("UNVERIFIED_NOT_ACTUAL_PAY",data[0])
            self.assertEqual(len(data)-1,page.locator("#rows tr").count())
            self.assertEqual(errors,[])
            browser.close()

    def test_budget_sums_to_a_reported_club_total_times_scenario_assumptions(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page()
            page.goto("http://127.0.0.1:%d/contracts/salary-estimate.html"
                      % self.server.server_port,wait_until="networkidle")
            checks=page.evaluate("""() => {
              const totals={};
              for(const p of compute())totals[p.club]=(totals[p.club]||0)+p.center;
              return [...new Set(players.map(p=>p.club))].map(club=>{
                const group=players.find(p=>p.club===club);
                return {club,actual:totals[club],expected:group.capThousand*1000*assumedShare*adjustment(group.abbr)};
              });
            }""")
            self.assertEqual(len(checks),26)
            for item in checks:
                self.assertAlmostEqual(item["actual"],item["expected"],delta=1)
            browser.close()

if __name__=="__main__":
    unittest.main()
