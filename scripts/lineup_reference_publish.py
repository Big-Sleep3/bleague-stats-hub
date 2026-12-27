"""Prepare validated reference-only club pages for a non-force site update."""
import argparse
import json
import re
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from lineup_full_game_page import PAGE, collect, render, single_tiers
from lineup_reference_refresh_gate import official_games,published_games,full_game_rtg_revision

ORDER="北海道 仙台 秋田 茨城 宇都宮 群馬 A千葉 千葉J A東京 東京SR 川崎 横浜BC 富山 信州 三遠 三河 名古屋D 滋賀 京都 大阪 神戸 島根 広島 佐賀 長崎 琉球".split()
ALLOWED={"observed_stable_possessions_only","near_clock_observed_stable_possessions_reference_only","unbalanced_box_observed_stable_possessions_reference_only","chronology_repaired_observed_stable_possessions_reference_only","clean_period_only_incomplete_game_reference"}

PACE_KEYS=("pace","pace_ft","pace_tov","pace_near","pace_low","pace_repaired","pace_partial")

def pace_game_ids(data):
    return {str(g) for key in PACE_KEYS for row in data.get(key,[]) for g in row["games"]}

def assert_no_pace_regression(previous,current,club):
    missing=pace_game_ids(previous)-pace_game_ids(current)
    if missing:
        raise ValueError("Previously audited PACE games missing for "+club+": "+",".join(sorted(missing)))
    # A full-game scope is stronger than a period-only scope. A change in
    # method must not silently remove previously accepted periods.
    old_periods=previous.get("pace_partial_periods",{})
    new_periods=current.get("pace_partial_periods",{})
    for gid,v in new_periods.items():
        if gid in pace_game_ids(previous) and gid not in old_periods:
            if v.get("excluded"):
                raise ValueError("Full-game PACE downgraded to incomplete periods for "+club+": "+gid)
        if gid in old_periods:
            old_q={q["period"] for q in old_periods[gid]["accepted"]}
            new_q={q["period"] for q in v["accepted"]}
            if not old_q<=new_q:
                raise ValueError("Previously audited PACE periods missing for "+club+": "+gid)

def prepare(root,src,digest,run_id):
    official,current=official_games(root)
    old,_=published_games(root)
    if current!=digest or not old<=official:raise ValueError("Official input changed or regressed during audit")
    summary=json.loads((src/"summary.json").read_text())
    if summary.get("publishable") is not False or summary["clubs"]!=26 or summary["attempted"]!=len(official) or summary["covered_games"]!=len(official):
        raise ValueError("Incomplete audit; preserve last successful site snapshot")
    status=json.loads((src/"game-status.json").read_text())["games"]
    if {str(g["game_id"]) for g in status}!=official or len(status)!=len(official):raise ValueError("Game inventory mismatch")
    expected={c:{str(g["game_id"]) for g in status if c in g["clubs"].values()} for c in ORDER}
    manifest=dict(reference_only=True,source_run=str(run_id),generated_at=datetime.now(timezone.utc).isoformat(),games=len(official),official_game_digest=digest,clubs={})
    dest=root/"lineup-reference"
    tiers=collect(src,summary,status)
    stats=json.loads((root/"data/stats.json").read_text())
    names={m[1]:p["name"] for p in stats["players"] if p.get("name")
           and (m:=re.search(r"[?&]PlayerID=(\d+)(?:[&#]|$)",p.get("url","")))}
    jst=datetime.fromisoformat(manifest["generated_at"]).astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d %H:%M")
    single=single_tiers(src,status)
    manifest["single_club_counts"]={"exact":len(single[0][1]),"one_second":len(single[1][1])}
    page=render(tiers,len(official),summary["clubs"],jst,run_id,names,single)
    manifest["full_game_rtg_page"]=PAGE
    manifest["full_game_rtg_revision"]=full_game_rtg_revision(root)
    manifest["full_game_rtg_counts"]={"exact":len(tiers[0][1]),"one_second":len(tiers[1][1])}
    staged=[(dest/PAGE,page)]
    for i,club in enumerate(ORDER,1):
        file=f"club-{i:02d}.html"
        h=(src/"scout"/file).read_text()
        if 'name="robots" content="noindex"' not in h or "connect-src 'none'" not in h:raise ValueError("Unsafe viewer template")
        d=json.loads(re.search(r'<script type="application/json" id="hub-data">(.*?)</script>',h,re.S).group(1))
        if d["club"]!=club or d["covered"]!=d["attempted"] or d["covered"]!=len(expected[club]):raise ValueError("Incomplete club snapshot")
        seen=set()
        for entry in d["entries"]:
            v=entry["data"];ids=set(map(str,v["games"]))
            if v.get("publishable") is not False or v.get("scope") not in ALLOWED or set(v["clubs"])!={club} or seen&ids:
                raise ValueError("Mixed or invalid reference scopes")
            if set(map(str,v["clubs"][club]["games"]))!=ids:raise ValueError("Scope inventory mismatch")
            seen.update(ids)
        if seen!=expected[club] or any(r["club"]!=club for r in d["pace"]+d.get("pace_ft",[])+d.get("pace_tov",[])+d.get("pace_near",[])+d.get("pace_low",[])+d.get("pace_repaired",[])+d.get("pace_partial",[])):raise ValueError("Incorrect club evidence")
        pace_ids={str(g) for r in d["pace"] for g in r["games"]}
        ft_ids={str(g) for r in d.get("pace_ft",[]) for g in r["games"]}
        tov_ids={str(g) for r in d.get("pace_tov",[]) for g in r["games"]}
        near_ids={str(g) for r in d.get("pace_near",[]) for g in r["games"]}
        low_ids={str(g) for r in d.get("pace_low",[]) for g in r["games"]}
        repaired_ids={str(g) for r in d.get("pace_repaired",[]) for g in r["games"]}
        partial_ids={str(g) for r in d.get("pace_partial",[]) for g in r["games"]}
        periods=d.get("pace_partial_periods",{})
        if set(periods)!=partial_ids:raise ValueError("Invalid period PACE game inventory")
        for gid,v in periods.items():
            accepted=[q["period"] for q in v["accepted"]];excluded=[q["period"] for q in v["excluded"]];all_periods=accepted+excluded
            if not accepted or any(type(p) is not int or p<1 for p in all_periods) or len(set(all_periods))!=len(all_periods) or set(all_periods)!=set(range(1,max(all_periods)+1)) or max(all_periods)<4:
                raise ValueError("Invalid period PACE inventory: "+gid)
            if any(q["duration_seconds"]!=(600 if q["period"]<=4 else 300) for q in v["accepted"]):raise ValueError("Invalid period PACE duration")
        scopes=[pace_ids,ft_ids,tov_ids,near_ids,low_ids,repaired_ids,partial_ids]
        if sum(map(len,scopes))!=len(set().union(*scopes)) or not set().union(*scopes)<=expected[club]:raise ValueError("Incorrect PACE scope inventory")
        if any((r["pace_per40"] is None)!=(r["seconds"]==0) for r in d.get("pace_ft",[])+d.get("pace_tov",[])+d.get("pace_near",[])+d.get("pace_low",[])+d.get("pace_repaired",[])+d.get("pace_partial",[])):raise ValueError("Invalid zero-exposure PACE")
        prior=json.loads(re.search(r'<script type="application/json" id="hub-data">(.*?)</script>',(dest/file).read_text(),re.S).group(1))
        if prior["club"]!=club:raise ValueError("Prior club mismatch")
        assert_no_pace_regression(prior,d,club)
        staged.append((dest/file,h))
        manifest["clubs"][club]=dict(file=file,games=len(seen),rotation_games=len(d["rotations"]),pace_games=len(pace_ids),pace_ft_games=len(ft_ids),pace_tov_games=len(tov_ids),pace_near_games=len(near_ids),pace_low_games=len(low_ids),pace_repaired_games=len(repaired_ids),pace_partial_games=len(partial_ids),pace_partial_periods=sum(len(v["accepted"]) for v in periods.values()))
    for file,h in staged:file.write_text(h)
    (dest/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print("Validated reference beta snapshot:",len(official),"games,",len(manifest["clubs"]),"clubs")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path);p.add_argument("digest");p.add_argument("run_id")
    a=p.parse_args();prepare(Path(__file__).resolve().parents[1],a.directory,a.digest,a.run_id)
