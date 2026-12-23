"""Run a new league audit only for changed official game IDs or BOX records.

The initial snapshot uses the exact audited Git revision as its baseline.
A same-game BOX correction must trigger a refresh, even before the first
scheduled snapshot writes a digest.
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

def inventory(data):
    rows=list(data["games"].values())
    ids={str(g["game_id"]) for g in rows}
    if not rows or len(ids)!=len(rows):raise ValueError("Invalid official game inventory")
    canonical=[{k:g[k] for k in ("game_id","date","home_abbr","away_abbr","home","away")} for g in rows]
    canonical.sort(key=lambda g:str(g["game_id"]))
    digest=hashlib.sha256(json.dumps(canonical,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    return ids,digest

def full_game_rtg_revision(root):
    """Fingerprint inputs that can change full-game RTG without a BOX revision."""
    scripts=root/"scripts"
    paths=set(scripts.glob("lineup_*.py")) | set(scripts.glob("possession_*.py"))
    paths.update(scripts/name for name in ("rotation_core.py","tts_probe.py"))
    h=hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode())
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def official_games(root):
    return inventory(json.loads((root/"data/defense-games.json").read_text()))

def initial_snapshot_baseline(root):
    # 49355327065 merges 49351539347 (audited at this exact revision)
    # with the independently verified prefix for game 506412.
    revision="00d8da88311fd3377eec72dada0ab7d3907d2b24"
    raw=subprocess.check_output(["git","show",revision+":data/defense-games.json"],cwd=root,text=True)
    return inventory(json.loads(raw))

def published_games(root):
    directory=root/"lineup-reference"
    manifest=json.loads((directory/"manifest.json").read_text())
    if manifest.get("reference_only") is not True or len(manifest["clubs"])!=26:raise ValueError("Invalid reference manifest")
    ids=set()
    for club,v in manifest["clubs"].items():
        file=v["file"]
        if not re.fullmatch(r"club-\d{2}\.html",file):raise ValueError("Invalid reference path")
        html=(directory/file).read_text()
        data=json.loads(re.search(r'<script type="application/json" id="hub-data">(.*?)</script>',html,re.S).group(1))
        if data["club"]!=club:raise ValueError("Mismatched club")
        own=set()
        for e in data["entries"]:
            d=e["data"]
            part=set(map(str,d["games"]))
            if d["publishable"] is not False or own&part:raise ValueError("Invalid evidence")
            own.update(part)
        if len(own)!=v["games"]:raise ValueError("Mismatched club coverage")
        ids.update(own)
    if len(ids)!=manifest["games"]:raise ValueError("Mismatched league coverage")
    return ids,manifest.get("official_game_digest")

def needs_refresh(root):
    official,digest=official_games(root)
    published,previous=published_games(root)
    if not published<=official:
        raise ValueError("Official game inventory lost previously audited games; keep prior snapshot")
    if previous is None:
        manifest=json.loads((root/"lineup-reference/manifest.json").read_text())
        if manifest.get("source_run")!="49355327065":
            raise ValueError("No known baseline for undigested snapshot")
        baseline_ids,previous=initial_snapshot_baseline(root)
        if baseline_ids!=published:raise ValueError("Initial snapshot does not match audited inventory")
    return official!=published or previous!=digest,digest

if __name__=="__main__":
    import os
    root=Path(__file__).resolve().parents[1]
    refresh,digest=needs_refresh(root)
    directory=root/"lineup-reference"
    manifest=json.loads((directory/"manifest.json").read_text())
    # A code change can improve validated coverage even without a new game.
    refresh=refresh or not (directory/"full-game-ratings.html").is_file() or (
        manifest.get("full_game_rtg_revision")!=full_game_rtg_revision(root))
    print(json.dumps(dict(refresh=refresh,official_game_digest=digest)))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            print("refresh="+str(refresh).lower(),file=f)
            print("digest="+digest,file=f)
