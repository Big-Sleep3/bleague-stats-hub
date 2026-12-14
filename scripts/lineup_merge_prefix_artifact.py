"""Combine previously audited league evidence with the independently gated final game.
No feed calls, no public data writes, no change to existing full-game scopes.
"""
import argparse,json
from pathlib import Path
from lineup_sample_aggregate import checked_row,COUNT_FIELDS,SAMPLE_EVENT_FIELDS
from lineup_clean_periods import SCOPE

def merge(directory,prefix):
    def read(n):return json.loads((directory/n).read_text())
    def save(n,v):(directory/n).write_text(json.dumps(v,ensure_ascii=False))
    s=read("summary.json")
    status=read("game-status.json")
    partial=read("partial-reference.json")
    gid=str(prefix["game_id"])
    if gid!="506412" or prefix.get("scope")!=SCOPE or prefix.get("publishable") is not False or prefix.get("clock_scope")!="leading_period_clock_reference_only":
        raise ValueError("Unexpected prefix evidence")
    if prefix["clubs"]!={"home":"富山","away":"宇都宮"} or prefix["prefix_last_period"]!=2:
        raise ValueError("Unexpected prefix clubs or coverage")
    if [q["period"] for q in prefix["accepted"]]!=[1,2] or [q["period"] for q in prefix["excluded"]]!=[3,4]:
        raise ValueError("Unexpected accepted/excluded periods")
    if any(abs(v)>1 for side in prefix["prefix_clock_deltas"].values() for q in side.values() for v in q.values()):
        raise ValueError("Prefix clock discrepancies")
    if prefix["included"]!=sum(q["included"] for q in prefix["accepted"]) or prefix["total"]!=sum(q["total"] for q in prefix["accepted"]):
        raise ValueError("Prefix sample totals mismatch")
    if not 0<prefix["included"]<=prefix["total"]:raise ValueError("Empty prefix")
    totals={}
    for side in ("home","away"):
        checked=[checked_row(r) for r in prefix["lineups"][side]]
        if len({k for k,_ in checked})!=len(checked):raise ValueError("Duplicate prefix lineup")
        totals[side]={k:sum(r[k] for _,r in checked) for k in COUNT_FIELDS}
        if totals[side]["off_poss"]+totals[side]["def_poss"]!=prefix["included"]:
            raise ValueError("Prefix possession totals mismatch")
    h,a=totals["home"],totals["away"]
    if h["off_poss"]!=a["def_poss"] or h["def_poss"]!=a["off_poss"] or h["pts"]!=a["opp_pts"] or h["opp_pts"]!=a["pts"]:
        raise ValueError("Prefix side totals mismatch")
    if any(h[k]!=a["opp_"+k] or a[k]!=h["opp_"+k] for k in SAMPLE_EVENT_FIELDS):
        raise ValueError("Prefix side event totals mismatch")
    full=set()
    for tier in ("strict","near-clock","unbalanced-box","repaired"):
        d=read(tier+"-ratings.json")
        ids=set(map(str,d["games"]))
        if d["publishable"] is not False or full&ids:raise ValueError("Overlapping full-game evidence")
        full.update(ids)
    part=set(str(g["game_id"]) for g in partial["games"])
    all_ids=set(str(g["game_id"]) for g in status["games"])
    if full&part or all_ids-(full|part)!={gid} or gid in full|part or s["covered_games"]!=len(full|part):
        raise ValueError("Prefix is not the sole missing game")
    target=next(g for g in status["games"] if str(g["game_id"])==gid)
    if target["clubs"]!=prefix["clubs"] or target.get("partial_periods"):raise ValueError("Prefix/status mismatch")
    target["partial_periods"]=[1,2];target["excluded_periods"]=[3,4]
    target["prefix_artifact_run"]="49353314486"
    partial["games"].append(prefix)
    s["partial_games"]+=1;s["partial_periods"]+=2;s["partial_included"]+=prefix["included"]
    s["covered_games"]+=1
    for club in prefix["clubs"].values():s["club_coverage"][club]["partial_reference"]+=1
    assert s["covered_games"]==s["attempted"]==len(all_ids)
    s["snapshot_source_runs"]=["49351539347","49353314486"]
    save("summary.json",s);save("game-status.json",status);save("partial-reference.json",partial)
    print(json.dumps({k:v for k,v in s.items() if k!="club_coverage"},ensure_ascii=False))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);p.add_argument("prefix",type=Path)
    a=p.parse_args();merge(a.directory,json.loads(a.prefix.read_text()))
