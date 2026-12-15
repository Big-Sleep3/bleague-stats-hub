"""Export clock-only rotation heatmaps without promoting reference clocks to strict."""
import json
from pathlib import Path
from collections import Counter
from lineup_reference_refresh_gate import official_games
from rotation_core import minute_bins
SIDES=("home","away")
SCOPES=("exact","near","unbalanced")

def checked_game(g, ref):
    gid=str(g["game_id"])
    if str(ref["game_id"])!=gid or ref["clubs"]!={s:g[s+"_abbr"] for s in SIDES}:raise ValueError("Game or club mismatch")
    lengths=ref["lengths"]
    prefix=ref.get("scope")=="leading_period_clock_reference_only"
    if prefix:
        if not lengths or lengths!=([600]*min(4,len(lengths))+[300]*max(0,len(lengths)-4)):raise ValueError("Invalid prefix lengths")
    elif len(lengths)<4 or lengths[:4]!=[600]*4 or any(n!=300 for n in lengths[4:]):raise ValueError("Invalid lengths")
    exact=ref.get("exact_period_match") is True and ref.get("exact_box_match") is True
    scope="partial" if prefix else "exact" if exact else "unbalanced" if ref.get("scope")=="unbalanced_official_box_clock_reference_only" else "near"
    if scope!="exact":
        if ref.get("publishable") is not False or ref.get("clock_basis")!="unmodified_official_pbp_integer_clock":raise ValueError("Unverified reference")
        d=ref["period_seconds_delta"]
        if any(abs(v)>1 for qs in d.values() for q in qs.values() for v in q.values()):raise ValueError("Clock difference too large")
        if scope=="near" and any(sum(q.values()) for qs in d.values() for q in qs.values()):raise ValueError("Unbalanced near-clock scope")
    for s in SIDES:
        bins=ref["bins"][s]; intervals=ref["intervals"][s]
        if set(bins)!=set(intervals):raise ValueError("Player inventory mismatch")
        for pid,spans in intervals.items():
            if minute_bins(spans,lengths)!=bins[pid]:raise ValueError("Interval and minute-bin mismatch")
        for q,n in enumerate(lengths):
            for m in range(n//60):
                if sum(b[q][m] for b in bins.values())!=300:raise ValueError("Minute occupancy mismatch")
            # Verify exactly five active players at every interval boundary.
            events=Counter()
            for spans in intervals.values():
                for period,start,end in spans:
                    if period==q+1:
                        events[start]+=1;events[end]-=1
            active=0
            if min(events)!=0 or max(events)!=n:raise ValueError("Incomplete period exposure")
            for t,delta in sorted(events.items()):
                active+=delta
                if active!=(5 if t<n else 0):raise ValueError("Invalid active player count")
        mins=Counter()
        for row in ref["lineups"][s]:
            for pid in row["players"]:mins[str(pid)]+=row["seconds"]
        if any(mins[pid]!=sum(map(sum,b)) for pid,b in bins.items()) or any(v and pid not in bins for pid,v in mins.items()):raise ValueError("Lineup duration mismatch")
    return dict(game_id=gid,date=g["date"],clubs=ref["clubs"],lengths=lengths,bins=ref["bins"],intervals=ref["intervals"],scope=scope)

def build(games, refs, digest, dest):
    byid={str(g["game_id"]):g for g in games}
    if len(byid)!=len(games):raise ValueError("Duplicate official game")
    if len({r["game_id"] for r in refs})!=len(refs):raise ValueError("Duplicate reference")
    clubs=sorted({g[s+"_abbr"] for g in games for s in SIDES})
    dest.mkdir(parents=True,exist_ok=True)
    manifest=dict(official_game_digest=digest,clubs={})
    for i,club in enumerate(clubs,1):
        ids={gid for gid,g in byid.items() if club in (g["home_abbr"],g["away_abbr"])}
        matches=[]
        for r in refs:
            if r["game_id"] not in ids:continue
            s=next(s for s in SIDES if r["clubs"][s]==club)
            matches.append(dict(id=r["game_id"],date=r["date"],opponent=r["clubs"]["away" if s=="home" else "home"],scope=r["scope"],lengths=r["lengths"],bins=r["bins"][s],intervals=r["intervals"][s]))
        matches.sort(key=lambda g:(g["date"],g["id"]),reverse=True)
        official=[dict(id=gid,date=byid[gid]["date"],opponent=byid[gid]["away_abbr" if byid[gid]["home_abbr"]==club else "home_abbr"]) for gid in ids]
        official.sort(key=lambda g:(g["date"],g["id"]),reverse=True)
        filename=f"club-{i:02d}.json"
        (dest/filename).write_text(json.dumps(dict(club=club,games=matches,official=official),ensure_ascii=False,separators=(",",":")))
        manifest["clubs"][club]=dict(file=filename,attempted=len(ids),available=len(matches),scopes=dict(Counter(g["scope"] for g in matches)))
    (dest/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    return manifest

def write_partial(games,refs,digest,dest):
    byid={str(g["game_id"]):g for g in games}
    out={}
    for r in refs:
        gid=str(r["game_id"])
        if gid in out or gid not in byid:raise ValueError("Duplicate or unknown partial game")
        checked=checked_game(byid[gid],r)
        if checked["scope"]!="partial":raise ValueError("Expected prefix evidence")
        out[gid]=checked
    dest.mkdir(parents=True,exist_ok=True)
    (dest/"partial.json").write_text(json.dumps(dict(official_game_digest=digest,games=list(out.values())),ensure_ascii=False,separators=(",",":")))
    return out

def assert_rotation_coverage(old_full,old_partial,new_full,new_partial):
    missing_full=set(old_full)-set(new_full)
    missing_partial=set(old_partial)-(set(new_full)|set(new_partial))
    if missing_full or missing_partial:
        raise ValueError("Previously audited rotation coverage lost: full="+str(sorted(missing_full))+" partial="+str(sorted(missing_partial)))

def existing_coverage(dest):
    if not (dest/"manifest.json").exists():return set(),set()
    manifest=json.loads((dest/"manifest.json").read_text())
    full=set()
    for club,v in manifest["clubs"].items():
        data=json.loads((dest/v["file"]).read_text())
        if data["club"]!=club or len(data["games"])!=v["available"]:raise ValueError("Invalid prior heatmap snapshot")
        full.update(str(g["id"]) for g in data["games"])
    partial=set()
    if (dest/"partial.json").exists():
        data=json.loads((dest/"partial.json").read_text())
        if data["official_game_digest"]!=manifest["official_game_digest"]:raise ValueError("Prior partial heatmap digest mismatch")
        partial={str(g["game_id"]) for g in data["games"]}
    return full,partial

def build_from_audit(root,source,dest):
    _,digest=official_games(root)
    games=list(json.loads((root/"data/defense-games.json").read_text())["games"].values())
    byid={str(g["game_id"]):g for g in games}
    refs={}
    for filename in ("strict-rotation.json","clock-reference.json","unbalanced-clock-reference.json"):
        rows=json.loads((source/filename).read_text())["games"]
        for ref in rows:
            gid=str(ref["game_id"])
            if gid not in byid:raise ValueError("Unknown audited game")
            checked=checked_game(byid[gid],ref)
            if gid in refs:
                if checked!=refs[gid]:raise ValueError("Conflicting clock evidence")
            else:refs[gid]=checked
    if not refs:raise ValueError("No validated audited rotations")
    partial=json.loads((source/"partial-reference.json").read_text())["games"]
    prefixes=[g["prefix_rotation"] for g in partial if g.get("prefix_rotation") and str(g["game_id"]) not in refs]
    old_full,old_partial=existing_coverage(dest)
    assert_rotation_coverage(old_full,old_partial,refs,{str(p["game_id"]) for p in prefixes})
    m=build(games,list(refs.values()),digest,dest)
    write_partial(games,prefixes,digest,dest)
    return m

if __name__=="__main__":
    import argparse
    from contextlib import redirect_stdout
    from io import StringIO
    from tts_probe import fetch_v2
    from lineup_validate import audit
    p=argparse.ArgumentParser();p.add_argument("--club");p.add_argument("--audit-dir",type=Path);p.add_argument("--out",type=Path,default=Path("rotation-heatmap-data"));a=p.parse_args()
    root=Path(__file__).resolve().parents[1];_,digest=official_games(root)
    if a.audit_dir:
        if a.club:raise ValueError("Use a full league audit directory")
        m=build_from_audit(root,a.audit_dir,a.out)
        print(json.dumps(dict(clubs=len(m["clubs"]),accepted=sum(c["available"] for c in m["clubs"].values())//2),ensure_ascii=False))
        raise SystemExit(0)
    all_games=list(json.loads((root/"data/defense-games.json").read_text())["games"].values())
    selected=[g for g in all_games if not a.club or a.club in (g["home_abbr"],g["away_abbr"])]
    refs=[]
    for g in selected:
        gid=str(g["game_id"]);exact=[];near=[];low=[]
        try:
            raw=fetch_v2(gid)
            with redirect_stdout(StringIO()):
                try:audit(g,exact,raw=raw,clock_diagnostics=near,unbalanced_clock_diagnostics=low)
                except ValueError:pass
            ref=checked_game(g,(exact+near+low)[0]) if exact or near or low else None
            if ref is not None:refs.append(ref)
            print(json.dumps(dict(game_id=gid,scope=ref["scope"] if ref else None)),flush=True)
        except Exception as e:print(json.dumps(dict(game_id=gid,error=str(e))),flush=True)
    if not refs:raise ValueError("No validated rotations")
    m=build(all_games,refs,digest,a.out)
    print(json.dumps(dict(attempted=len(selected),accepted=len(refs),hiroshima=m["clubs"].get("広島"),scopes=dict(Counter(g["scope"] for g in refs))),ensure_ascii=False))
