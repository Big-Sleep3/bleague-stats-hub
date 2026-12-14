"""Read-only targeted rotation audit for clubs lacking exact game coverage."""
import argparse
import json
from pathlib import Path
from collections import Counter
from lineup_validate import audit
from tts_probe import ROOT

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--per-club",type=int,default=6)
    parser.add_argument("--output",required=True)
    args=parser.parse_args()
    if not 1<=args.per_club<=20:raise ValueError("Invalid audit budget")
    old=json.loads((ROOT/"data/rotation-verified.json").read_text())["games"]
    games=list(json.loads((ROOT/"data/defense-games.json").read_text())["games"].values())
    def clubs(g):return {g.get(s+"_abbr") for s in ("home","away")}-{None,""}
    covered={c for g in old if g.get("exact_box_match") is True and g.get("exact_period_match") is True for c in g["clubs"].values()}
    all_clubs=set().union(*(clubs(g) for g in games))
    missing=all_clubs-covered
    remaining=set(missing)
    attempts=Counter()
    visited={str(g["game_id"]) for g in old}
    verified=[]
    errors=[]
    while remaining:
        eligible=[g for g in games if str(g["game_id"]) not in visited and any(c in remaining and attempts[c]<args.per_club for c in clubs(g))]
        if not eligible:break
        g=max(eligible,key=lambda x:(len({c for c in clubs(x)&remaining if attempts[c]<args.per_club}),x.get("date",""),str(x["game_id"])))
        gid=str(g["game_id"])
        visited.add(gid)
        for c in clubs(g)&remaining:attempts[c]+=1
        before=len(verified)
        try:
            audit(g,verified)
            if len(verified)>before:remaining-=clubs(g)
            else:errors.append({"game_id":gid,"error":"period BOX mismatch"})
        except Exception as e:
            errors.append({"game_id":gid,"error":str(e)})
    report={"publishable":False,"existing_clubs":sorted(covered),"initial_missing":sorted(missing),"remaining":sorted(remaining),"attempts":dict(attempts),"games":verified,"errors":errors}
    Path(args.output).write_text(json.dumps(report,ensure_ascii=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("games","errors")},ensure_ascii=False))
    print("new exact games:",len(verified))

if __name__=="__main__":
    main()
