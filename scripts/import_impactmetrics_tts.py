#!/usr/bin/env python3
"""Import the public *displayed numbers* in ImpactMetrics' B.PREMIER TTS table.

Independent third-party publisher; not official league play-by-play validation.
Only publicly visible table cells are read, with source attribution. We do not
reverse engineer private APIs, modify site scripts, or republish its page layout.
A failed/incomplete fetch never overwrites a previously complete dataset.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import sys
from urllib.robotparser import RobotFileParser

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/"data/tts-impactmetrics.json"
STATS=ROOT/"data/stats.json"
URL="https://impactmetrics.jp/bleague/teams?tab=tts&season=2026&league=B.PREMIER&game_class=1"
METHOD="https://impactmetrics.jp/methodology/teams-time-to-shot"
JST=timezone(timedelta(hours=9))
FIELDS=("overall","dead","dead_share","dreb","dreb_share","steal","steal_share","first","first_share","oreb","oreb_share")
RE_NUM=re.compile(r"^-?\d+(?:\.\d+)?")
RE_DATE=re.compile(r"(20\d\d)[./年](\d{1,2})[./月](\d{1,2})")

def number(s,percent=False):
    m=RE_NUM.match(str(s).strip())
    if not m:raise ValueError("Not a published numerical value: "+str(s)[:60])
    result=float(m.group(0))
    if percent and "%" not in s:raise ValueError("Missing % marker")
    if not percent and ("%" in s or not (0<=result<=24.0)):
        raise ValueError("Invalid TTS seconds")
    if percent and not (0<=result<=100):
        raise ValueError("Invalid shot percentage")
    return result

def parse_rows(raw, names):
    """Require every club and every metric. Reject conflicting or partial data."""
    teams={}
    for cells in raw:
        if len(cells)!=14:
            raise ValueError("Unexpected TTS table column count "+str(len(cells)))
        fullname=cells[1].splitlines()[0].strip()
        abbr=names.get(fullname)
        if abbr is None:raise ValueError("Unrecognized club "+fullname)
        if abbr in teams:raise ValueError("Duplicate club "+abbr)
        gp=int(cells[2])
        if not (1<=gp<=60):raise ValueError("Invalid GP for "+abbr)
        metrics={key:number(cells[i+3],key.endswith("_share")) for i,key in enumerate(FIELDS)}
        share_sum=sum(metrics[k] for k in ("dead_share","dreb_share","steal_share","oreb_share"))
        if abs(share_sum-100)>0.25:raise ValueError("Shot category coverage mismatch for "+abbr)
        if abs(metrics["first_share"]+metrics["oreb_share"]-100)>0.15:
            raise ValueError("1st/OREB share mismatch for "+abbr)
        if abs(metrics["first_share"]-
               (metrics["dead_share"]+metrics["dreb_share"]+metrics["steal_share"]))>0.25:
            raise ValueError("1st share mismatch for "+abbr)
        recomposed=(metrics["first"]*metrics["first_share"]+metrics["oreb"]*metrics["oreb_share"])/100
        if abs(recomposed-metrics["overall"])>0.17:
            raise ValueError("Overall TTS not consistent with displayed categories for "+abbr)
        teams[abbr]={"name":fullname,"gp":gp,**metrics}
    if len(teams)!=26 or len(names)!=26 or set(teams)!=set(names.values()):
        raise ValueError(f"Need all 26 clubs, got {len(teams)}")
    return teams

def check_games(teams):
    offense, defense = teams["offense"], teams["defense"]
    if set(offense) != set(defense) or any(row["gp"] != defense[k]["gp"] for k, row in offense.items()):
        raise ValueError("Published offense and defense game counts differ")

def verify_robots():
    rp=RobotFileParser();rp.set_url("https://impactmetrics.jp/robots.txt")
    try:
        rp.read()
        if not rp.can_fetch("StatsHubReferenceReader/1.0",URL):
            raise ValueError("Source robots.txt disallows this request")
    except ValueError:
        raise
    except Exception as exc:
        print("Robots check inconclusive; manual terms verification recommended: "+str(exc)[:150])

def table_cells(page):
    table=page.locator("table")
    if table.count()!=1:raise ValueError("Unexpected number of published tables")
    return table.evaluate("""table => Array.from(table.querySelectorAll('tbody tr')).map(
        tr => Array.from(tr.querySelectorAll('td')).map(td => td.innerText.trim()))""")

def fetch_both(page):
    page.goto(URL,wait_until="domcontentloaded",timeout=45000)
    page.wait_for_selector("table tbody tr",timeout=30000)
    page.wait_for_timeout(1600)
    body=page.locator("body").inner_text()
    dated=RE_DATE.search(body)
    if not dated:raise ValueError("Cannot verify upstream update date")
    asof="%s-%02d-%02d"%(int(dated.group(1)),int(dated.group(2)),int(dated.group(3)))
    result={"offense":table_cells(page)}
    # Side chooser is a public select button (Base UI), not a hidden API.
    # Base UI's select trigger is a <button role="combobox">, so its
    # accessible role is not necessarily 'button'.
    chooser=page.locator("button").filter(has_text="オフェンス")
    if chooser.count()==0:
        raise ValueError("Missing offense/defense chooser: "+repr(
            page.locator("button").all_inner_texts()[:48]))
    print("Chooser count",chooser.count(),"html",chooser.first.evaluate("(e)=>e.outerHTML.slice(0,900)"))
    chooser.first.click()
    # The portal's options mount asynchronously after clicking its trigger.
    # Locator.click() auto-waits; count() immediately after click can be zero.
    option=page.locator('[role="option"]').filter(has_text="ディフェンス").first
    option.click(timeout=12000)
    # A selection can auto-apply immediately. In that case "スタッツ取得"
    # remains disabled (no pending change), so do not force a click.
    query=page.locator("button").filter(has_text="スタッツ取得").first
    page.wait_for_timeout(1200)
    if query.count() and query.is_enabled():
        query.click(timeout=12000)
    page.wait_for_timeout(1800)
    # Ensure the side REALLY changed, rather than copying offense twice.
    vals=page.locator("input[aria-hidden='true']").evaluate_all(
        "(items)=>items.map(i=>i.value)")
    if "defense" not in vals:raise ValueError("Defense filter did not apply")
    result["defense"]=table_cells(page)
    # Refuse to publish offense rows twice if the side toggle was ignored.
    if result["defense"]==result["offense"]:
        raise ValueError("Defense filter yielded identical offense and defense rows")
    return asof,result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    verify_robots()
    from playwright.sync_api import sync_playwright
    stats=json.loads(STATS.read_text(encoding="utf-8"))
    names={c["name"]:c["abbr"] for c in stats["advanced"]}
    if len(names)!=26:raise ValueError("Missing 26 known clubs")
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            page=browser.new_page(locale="ja-JP",
                user_agent="Mozilla/5.0 (compatible; StatsHubReferenceReader/1.0)")
            asof,raw=fetch_both(page)
        finally:browser.close()
    teams={side:parse_rows(raw[side],names) for side in ("offense","defense")}
    check_games(teams)
    # Upstream is distinct from self-calculated PBP data; not branded official.
    payload={"schema":1,"season":"2026-27","league":"B.PREMIER",
        "source":"ImpactMetrics (independent third-party published statistics)",
        "source_url":URL,"methodology_url":METHOD,
        "source_updated_through":asof,
        "retrieved_at":datetime.now(JST).strftime("%Y-%m-%d %H:%M JST"),
        "status":"published_reference_not_independently_recomputed",
        "quality":"All 26 clubs per side; displayed site values rounded to 0.1",
        "exclusions":"ImpactMetrics excludes garbage time and heaves",
        "benchmark":"Unweighted 26-club mean only; exact shot-weighted league mean unavailable",
        "offense":teams["offense"],"defense":teams["defense"]}
    if DEST.exists():
        prev=json.loads(DEST.read_text(encoding="utf-8"))
        if prev.get("source_updated_through","")>asof:
            raise ValueError("Source data timestamp regressed")
        comparable=("source_updated_through","offense","defense")
        if all(payload.get(k)==prev.get(k) for k in comparable):
            print(json.dumps({"status":"unchanged","updated_through":asof},ensure_ascii=False))
            return
    print(json.dumps({"status":"validated","updated_through":asof,
                      "offense_clubs":len(teams["offense"]),
                      "defense_clubs":len(teams["defense"]),
                      "shinshu":{side:teams[side]["信州"]["overall"] for side in teams}},
                     ensure_ascii=False))
    if not args.dry_run:
        DEST.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("Source reference import rejected: "+str(exc),file=sys.stderr)
        sys.exit(1)
