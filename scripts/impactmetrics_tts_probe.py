#!/usr/bin/env python3
"""Diagnostics only: inspect the publicly visible ImpactMetrics team-TTS table.

This script does not persist/re-publish third-party data or call internal APIs.
It respects robots.txt if an explicit disallow directive covers the page.
"""
import json
import urllib.robotparser
from datetime import datetime, timezone
from urllib.parse import urlparse

URL="https://impactmetrics.jp/bleague/teams?tab=tts&season=2026&league=B.PREMIER&game_class=1"

def main():
    from playwright.sync_api import sync_playwright
    rp=urllib.robotparser.RobotFileParser()
    rp.set_url("https://impactmetrics.jp/robots.txt")
    try:
        rp.read()
        if not rp.can_fetch("StatsHubResearchBot/1.0",URL):
            print(json.dumps({"status":"robots_disallowed","url":URL}))
            return
    except Exception as exc:
        print("Robots check inconclusive: ",str(exc)[:150])
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(locale="ja-JP",user_agent="Mozilla/5.0 (compatible; StatsHubResearchBot/1.0)")
        errors=[]
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        try:
            resp=page.goto(URL,wait_until="domcontentloaded",timeout=45000)
            page.wait_for_timeout(3000)
            print("HTTP",resp.status if resp else "unknown","TITLE",page.title(),"URL",page.url)
            print("VISIBLE",page.locator("body").inner_text()[:850].replace("\n"," | "))
            tables=page.locator("table")
            print("TABLES",tables.count())
            for i in range(min(tables.count(),4)):
                table=tables.nth(i)
                print("TABLE",i,"ROWS",table.locator("tr").count())
                print("TABLE HTML",table.evaluate("(e) => e.outerHTML.slice(0,2500)"))
                for j in range(min(table.locator("tr").count(),4)):
                    print("ROW",i,j,json.dumps(table.locator("tr").nth(j).locator("th,td").all_inner_texts(),ensure_ascii=False))
            for sel in page.locator("select").all()[:15]:
                print("SELECT",sel.evaluate("(e)=>({outer:e.outerHTML.slice(0,1200),value:e.value})"))
            for ins in page.locator("input").all()[:18]:
                print("INPUT",ins.evaluate("(e)=>({outer:e.outerHTML.slice(0,550),value:e.value})"))
            print("BUTTONS",page.locator("button").all_inner_texts()[:55])
            print("PAGE_ERRORS",errors[:8])
        finally:
            browser.close()

if __name__=="__main__":
    main()
