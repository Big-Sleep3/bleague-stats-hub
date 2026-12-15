"""Minute scoring bins, independently reconciled to official period and game BOX.
Clock boundaries: 10:00..9:01 belongs to first minute, 9:00 to second;
0:00 belongs to final minute. No interpolation or missing-score imputation.
"""
import json
from pathlib import Path
from tts_probe import integer,clock_seconds,team_side
from lineup_reference_refresh_gate import official_games
SIDES=("home","away")
MADE={1:3,3:2,4:2,7:1}

def scoring_bins(game,raw):
    gid=str(game["game_id"])
    if str(raw["Game"]["ScheduleKey"])!=gid:raise ValueError("Game identity mismatch")
    rows=raw["PlayByPlays"]
    periods={integer(r.get("Period")) for r in rows}
    if not periods or None in periods or min(periods)!=1 or max(periods)<4 or periods!=set(range(1,max(periods)+1)):
        raise ValueError("Incomplete period inventory")
    lengths=[600]*4+[300]*(max(periods)-4)
    result={s:[[0]*(n//60) for n in lengths] for s in SIDES}
    seen=set()
    for r in rows:
        action=integer(r.get("ActionCD1"))
        if action not in MADE:continue
        p=integer(r.get("Period"));t=clock_seconds(r.get("RestTime"));s=team_side(r);no=integer(r.get("No"))
        if s not in SIDES or t is None or not 0<=t<=lengths[p-1] or no is None:raise ValueError("Invalid scoring clock")
        identity=(p,no,s,action,str(r.get("PlayerID1")))
        if identity in seen:raise ValueError("Duplicate scoring event")
        seen.add(identity)
        m=min((lengths[p-1]-t)//60,lengths[p-1]//60-1)
        result[s][p-1][m]+=MADE[action]
    for s in SIDES:
        for p,n in enumerate(lengths,1):
            totals=[r for r in raw[s.title()+"Boxscores"] if integer(r.get("PeriodCategory"))==p and integer(r.get("Category"))==3]
            if len(totals)!=1 or sum(result[s][p-1])!=integer(totals[0].get("Point")):raise ValueError("Period score mismatch")
            if not any(integer(r.get("Period"))==p and integer(r.get("ActionCD1"))==83 and clock_seconds(r.get("RestTime"))==0 for r in rows):raise ValueError("Missing period end")
        if sum(map(sum,result[s]))!=game[s]["box"]["PTS"]:raise ValueError("Game score mismatch")
    return dict(game_id=gid,clubs={s:game[s+"_abbr"] for s in SIDES},lengths=lengths,points=result)

def write_snapshot(root,records,dest):
    ids,digest=official_games(root)
    games={r["game_id"]:r for r in records}
    if len(games)!=len(records) or not set(games)<=ids:raise ValueError("Invalid scoring inventory")
    if dest.exists():
        old=json.loads(dest.read_text())
        if not set(old["games"])<=set(games):raise ValueError("Scoring coverage regression")
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(dict(official_game_digest=digest,games=games),ensure_ascii=False,separators=(",",":")))
    print(json.dumps(dict(scoring_games=len(games),attempted=len(ids))),flush=True)

if __name__=="__main__":
    from tts_probe import ROOT,fetch_v2
    games=json.loads((ROOT/"data/defense-games.json").read_text())["games"].values()
    records=[]
    for g in games:
        gid=str(g["game_id"])
        try:
            records.append(scoring_bins(g,fetch_v2(gid)))
            print(json.dumps(dict(game_id=gid,scoring="pass")),flush=True)
        except Exception as e:print(json.dumps(dict(game_id=gid,error=str(e))),flush=True)
    if not records:raise ValueError("No verified scores")
    write_snapshot(ROOT,records,ROOT/"rotation-heatmap-data/minute-scoring.json")
