"""Offline Playwright smoke test for the real diagnostic artifact."""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    source=Path(sys.argv[1]).resolve()
    data=json.loads(source.read_text())
    assert data["schema_version"]==3 and data["publishable"] is False and data["lineups"]
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        context=browser.new_context(accept_downloads=True,viewport={"width":390,"height":844})
        page=context.new_page()
        errors=[]
        network=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.on("request",lambda req:network.append(req.url) if req.url.startswith(("http:","https:")) else None)
        page.goto(Path("scripts/lineup_diagnostic_viewer.html").resolve().as_uri())
        assert page.locator("#csv").is_disabled()
        page.locator("#file").set_input_files(str(source))
        page.wait_for_function("document.querySelectorAll('#table tbody tr').length > 0")
        club=page.locator("#club").input_value()
        expected=[r for r in data["lineups"] if r["club"]==club]
        assert page.locator("#table tbody tr").count()==len(expected)
        page.locator("#mode").select_option("2")
        assert page.locator("#table tbody tr").count()==sum(r["club"]==club and r["size"]==2 for r in data["groups"])
        page.locator("#mode").select_option("onoff")
        assert page.locator("#table tbody tr").count()==sum(r["club"]==club for r in data["onoff"])
        page.locator("#min").fill("999999")
        assert page.locator("#table tbody tr").count()==0 and page.locator("#csv").is_disabled()
        page.locator("#min").fill("0")
        page.locator("#mode").select_option("5")
        page.locator("#sort").select_option("net")
        page.locator("#lang").click()
        assert page.locator("html").get_attribute("lang")=="en"
        # Actual artifact player ID + synthetic name mapping, including duplicate conflict.
        pid=expected[0]["players"][0]
        mapping={"season":"2026-27","league":"B.PREMIER","players":[{"url":"https://example.invalid/?PlayerID="+pid,"name":"テスト選手","name_en":"TEST PLAYER"}]}
        page.locator("#namesFile").set_input_files({"name":"stats.json","mimeType":"application/json","buffer":json.dumps(mapping).encode()})
        page.wait_for_function("document.querySelector('#table').textContent.includes('TEST PLAYER')")
        with page.expect_download() as download:
            page.locator("#csv").click()
        assert download.value.suggested_filename=="lineup-diagnostic.csv"
        csv=Path(download.value.path()).read_text(encoding="utf-8-sig")
        assert "NET RTG" in csv and "TEST PLAYER" in csv
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth+1")
        page.set_viewport_size({"width":1280,"height":800})
        page.locator("#lang").click()
        assert page.locator("html").get_attribute("lang")=="ja"
        assert "テスト選手" in page.locator("#table").inner_text()
        page.locator("#file").set_input_files({"name":"invalid.json","mimeType":"application/json","buffer":b'{"publishable":true}'})
        page.wait_for_function("document.querySelector('#status').textContent.includes('形式') || document.querySelector('#status').textContent.includes('対応する')")
        assert page.locator("#csv").is_disabled()
        assert not errors,errors
        assert not network,network
        browser.close()
    print("Browser checks passed: real data, combinations, ON/OFF, filters, bilingual names, CSV, mobile, invalid-file guard, no network")

if __name__=="__main__":
    main()
