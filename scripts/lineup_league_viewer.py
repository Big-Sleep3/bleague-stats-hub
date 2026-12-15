"""Build a private, offline index and one self-contained scout per club."""
import argparse
import json
from html import escape
from pathlib import Path
from hiroshima_scout_hub import write_hub

ORDER="北海道 仙台 秋田 茨城 宇都宮 群馬 A千葉 千葉J A東京 東京SR 川崎 横浜BC 富山 信州 三遠 三河 名古屋D 滋賀 京都 大阪 神戸 島根 広島 佐賀 長崎 琉球".split()

def build(directory,stats,viewer):
    load=lambda name:json.loads((directory/name).read_text())
    summary=load("summary.json")
    status=load("game-status.json")["games"]
    refs=[load(n+"-ratings.json") for n in ("near-clock","unbalanced-box","repaired")]
    strict=load("strict-ratings.json")
    partial=load("partial-reference.json")["games"]
    clock=load("clock-reference.json")["games"]
    low=load("unbalanced-clock-reference.json")["games"]
    pace=load("exact-clock-pace-reference.json") if (directory/"exact-clock-pace-reference.json").exists() else None
    pace_ft=load("pace-ft-bucket-reference.json") if (directory/"pace-ft-bucket-reference.json").exists() else None
    pace_tov=load("pace-tov-bucket-reference.json") if (directory/"pace-tov-bucket-reference.json").exists() else None
    pace_near=load("near-clock-pace-reference.json") if (directory/"near-clock-pace-reference.json").exists() else None
    pace_low=load("unbalanced-clock-pace-reference.json") if (directory/"unbalanced-clock-pace-reference.json").exists() else None
    pace_repaired=load("repaired-clock-pace-reference.json") if (directory/"repaired-clock-pace-reference.json").exists() else None
    pace_partial=load("partial-clock-pace-reference.json") if (directory/"partial-clock-pace-reference.json").exists() else None
    out=directory/"scout";out.mkdir(exist_ok=True)
    links=[]
    for i,club in enumerate(ORDER,1):
        if club not in summary["club_coverage"]:continue
        c=summary["club_coverage"][club]
        games=[g for g in status if club in g["clubs"].values()]
        covered=sum(c.get(k,0) for k in ("stable_export","near_clock_export","unbalanced_export","repaired_export","partial_reference"))
        file=f"club-{i:02d}.html"
        if covered:
            write_hub(out,refs,partial,stats,viewer,clock,low,games,club=club,filename=file,strict=strict,pace=pace,pace_ft=pace_ft,pace_tov=pace_tov,pace_near=pace_near,pace_low=pace_low,pace_repaired=pace_repaired,pace_partial=pace_partial)
        name=escape(club)
        label=f'<a href="{file}">{name}</a>' if covered else name
        links.append(f'<tr><td>{label}</td><td>{c["attempted"]}</td><td>{covered}</td><td>{c.get("rotation_reference",0)}</td><td>{c.get("stable_export",0)}</td><td>{c.get("pace_reference",0)}</td></tr>')
    html='''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>LINEUP ANALYTICS · OFFLINE</title><style>body{margin:24px auto;padding:0 16px;max-width:1000px;font:15px/1.6 system-ui;color:#171717;background:#f7f7f7}h1{font-size:clamp(24px,5vw,42px);border-bottom:4px solid #b99b35}table{border-collapse:collapse;width:100%;background:white;white-space:nowrap}td,th{text-align:right;padding:8px;border-bottom:1px solid #ddd}td:first-child,th:first-child{text-align:left}th{background:#eee6ca}a{color:#775d0b;font-weight:bold}div{overflow:auto}p{max-width:65em}</style><h1>LINEUP ANALYTICS · OFFLINE</h1>'''
    html+=f'<p>参考値限定 / Reference only — {summary["covered_games"]}/{summary["attempted"]} games, {summary["clubs"]} clubs. 部分Qを含む。厳密照合・時計差・BOX不整合・順序補正・部分Qは別区分。PACEは別定義。</p>'
    html+='<div><table><thead><tr><th>CLUB</th><th>GP</th><th>RTG REF GP</th><th>ROTATION GP</th><th>EXACT SAMPLE GP</th><th>PACE GP</th></tr></thead><tbody>'+''.join(links)+'</tbody></table></div>'
    (out/"index.html").write_text(html,encoding="utf-8")
    print(json.dumps(dict(club_pages=len(list(out.glob("club-*.html"))),clubs_in_audit=summary["clubs"],publishable=False)))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path);p.add_argument("stats",type=Path);p.add_argument("viewer",type=Path)
    a=p.parse_args();build(a.directory,json.loads(a.stats.read_text()),a.viewer.read_text())
