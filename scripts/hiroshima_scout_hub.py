"""Build a self-contained scouting hub from independently gated references.
Each selection is a separate data scope; no cross-tier pooling.
"""
import json
import re
from pathlib import Path
from lineup_clean_periods import group_rows,onoff_rows,SCOPE
from lineup_sample_aggregate import REFERENCE_SCOPE,UNBALANCED_SCOPE,REPAIRED_SCOPE,SCOPE as STRICT_SCOPE

CLUB="広島"

def partial_dataset(game, club=CLUB):
    gid=str(game["game_id"])
    side=next(s for s in ("home","away") if game["clubs"][s]==club)
    rows=group_rows(game["lineups"][side])
    lineups=[]; groups=[]
    for row in rows:
        r=dict(row,club=club,games=[gid],size=len(row["players"]))
        (lineups if r["size"]==5 else groups).append(r)
    onoff=[]
    for row in onoff_rows(game["lineups"][side]):
        a,b=row["on"]["net_rtg"],row["off"]["net_rtg"]
        onoff.append(dict(row,club=club,games=[gid],net_rtg_diff=a-b if a is not None and b is not None else None))
    return dict(schema_version=3,publishable=False,scope=SCOPE,games=[gid],
        clubs={club:dict(games=[gid],included=game["included"],total=game["total"])},
        lineups=lineups,groups=groups,onoff=onoff,onoff_scope="player_present_in_included_sample_games")

def write_hub(out, refs, partial, stats, viewer, clock, unbalanced_clock, status, *, club=CLUB, filename="hiroshima-scout-hub.html", strict=None, pace=None, pace_ft=None, pace_tov=None, pace_near=None, pace_low=None, pace_repaired=None, pace_partial=None):
    entries=[]
    seen=set()
    tiers=list(zip(refs,("基本参考値","BOX時間不整合","PBP順序補正"),("Near-clock reference","Unbalanced BOX","Repaired chronology"),(REFERENCE_SCOPE,UNBALANCED_SCOPE,REPAIRED_SCOPE),strict=True))
    if strict is not None:tiers.insert(0,(strict,"厳密照合・安定POSS","Exact-clock stable sample",STRICT_SCOPE))
    for ref,ja,en,scope in tiers:
        if ref["publishable"] is not False or ref["scope"]!=scope:raise ValueError("Unexpected reference scope")
        if club not in ref["clubs"]:continue
        club_info=ref["clubs"][club]
        ids=set(club_info["games"])
        if seen&ids:raise ValueError("Overlapping scopes")
        seen.update(ids)
        d=dict(ref,clubs={club:club_info},games=club_info["games"])
        for key in ("lineups","groups","onoff"):d[key]=[r for r in ref[key] if r["club"]==club]
        entries.append(dict(ja=ja,en=en,data=d))
    dates={str(g["game_id"]):g for g in status}
    for g in partial:
        if not g.get("accepted") or club not in g["clubs"].values():continue
        gid=str(g["game_id"])
        if gid in seen:raise ValueError("Overlapping partial scope")
        seen.add(gid)
        other=next(v for v in g["clubs"].values() if v!=club)
        accepted=" / ".join("Q"+str(q["period"]) for q in g["accepted"])
        excluded=" / ".join("Q"+str(q["period"]) for q in g["excluded"])
        entries.append(dict(ja=f'{dates[gid]["date"]} {other}（一部Q）',en=f'{dates[gid]["date"]} {other} (partial)',data=partial_dataset(g,club),
                            accepted=accepted,excluded=excluded))
    if not entries:raise ValueError("No eligible scouting datasets")
    rotations=[]
    for g in clock+unbalanced_clock:
        if club not in g["clubs"].values():continue
        gid=str(g["game_id"]); side=next(s for s in ("home","away") if g["clubs"][s]==club)
        rotations.append(dict(id=gid,date=dates[gid]["date"],opponent=g["clubs"]["away" if side=="home" else "home"],
            scope=g.get("scope") or "near_clock_reference_only",rows=g["lineups"][side]))
    rotations.sort(key=lambda g:(g["date"],g["id"]),reverse=True)
    if len({g["id"] for g in rotations})!=len(rotations):raise ValueError("Duplicate rotation game")
    ids={p for e in entries for r in e["data"]["lineups"] for p in r["players"]}
    ids.update(str(p) for g in rotations for r in g["rows"] for p in r["players"])
    players=[p for p in stats["players"] if (m:=re.search(r"[?&]PlayerID=(\d+)(?:[&#]|$)",p.get("url",""))) and m[1] in ids]
    pace_rows=[r for r in (pace or {}).get("rows",[]) if r["club"]==club]
    if pace_ft is not None:
        from lineup_pace_zero_clock import FT_SCOPE
        if pace_ft.get("scope")!=FT_SCOPE or pace_ft.get("publishable") is not False or set(pace_ft["games"])&set((pace or {}).get("games",[])):
            raise ValueError("Invalid or overlapping PACE scopes")
    ft_rows=[r for r in (pace_ft or {}).get("rows",[]) if r["club"]==club]
    if pace_tov is not None:
        from lineup_zero_tov_reference import SCOPE as TOV_SCOPE
        if pace_tov.get("scope")!=TOV_SCOPE or pace_tov.get("publishable") is not False or set(pace_tov["games"])&(set((pace or {}).get("games",[]))|set((pace_ft or {}).get("games",[]))):
            raise ValueError("Invalid or overlapping TOV PACE scope")
    tov_rows=[r for r in (pace_tov or {}).get("rows",[]) if r["club"]==club]
    if pace_near is not None:
        from lineup_pace_near_clock import SCOPE as NEAR_SCOPE
        if pace_near.get("scope")!=NEAR_SCOPE or pace_near.get("publishable") is not False or set(pace_near["games"])&set().union(*[set((p or {}).get("games",[])) for p in (pace,pace_ft,pace_tov)]):
            raise ValueError("Invalid or overlapping near-clock PACE")
    near_rows=[r for r in (pace_near or {}).get("rows",[]) if r["club"]==club]
    if pace_low is not None:
        from lineup_pace_near_clock import UNBALANCED_SCOPE as LOW_PACE_SCOPE
        if pace_low.get("scope")!=LOW_PACE_SCOPE or pace_low.get("publishable") is not False or set(pace_low["games"])&set().union(*[set((p or {}).get("games",[])) for p in (pace,pace_ft,pace_tov,pace_near)]):
            raise ValueError("Invalid or overlapping unbalanced BOX PACE")
    low_rows=[r for r in (pace_low or {}).get("rows",[]) if r["club"]==club]
    if pace_repaired is not None:
        from lineup_pace_near_clock import REPAIRED_SCOPE as REPAIRED_PACE_SCOPE
        if pace_repaired.get("scope")!=REPAIRED_PACE_SCOPE or pace_repaired.get("publishable") is not False or set(pace_repaired["games"])&set().union(*[set((p or {}).get("games",[])) for p in (pace,pace_ft,pace_tov,pace_near,pace_low)]):
            raise ValueError("Invalid or overlapping repaired PACE")
    repaired_rows=[r for r in (pace_repaired or {}).get("rows",[]) if r["club"]==club]
    if pace_partial is not None:
        from lineup_pace_near_clock import PARTIAL_SCOPE
        if pace_partial.get("scope")!=PARTIAL_SCOPE or pace_partial.get("publishable") is not False or set(pace_partial["games"])&set().union(*[set((p or {}).get("games",[])) for p in (pace,pace_ft,pace_tov,pace_near,pace_low,pace_repaired)]):
            raise ValueError("Invalid or overlapping partial PACE")
    partial_rows=[r for r in (pace_partial or {}).get("rows",[]) if r["club"]==club]
    partial_periods={gid:v for gid,v in (pace_partial or {}).get("periods",{}).items() if any(gid in r["games"] for r in partial_rows)}
    payload=json.dumps(dict(club=club,entries=entries,rotations=rotations,pace=pace_rows,pace_ft=ft_rows,pace_tov=tov_rows,pace_near=near_rows,pace_low=low_rows,pace_repaired=repaired_rows,pace_partial=partial_rows,pace_partial_periods=partial_periods,attempted=len(status),covered=len(seen),
        names=dict(season=stats["season"],league=stats["league"],players=players)),ensure_ascii=False).replace("<","\\u003c")
    def replace(a,b):
        nonlocal viewer
        if viewer.count(a)!=1:raise ValueError("Unexpected viewer anchor "+a[:60])
        viewer=viewer.replace(a,b)
    replace('<title>LINEUP · Diagnostic Viewer</title>','<title>LINEUP SCOUT</title>')
    replace('<h1>LINEUP ANALYTICS</h1>','<h1 id="hubTitle">LINEUP SCOUT</h1>')
    replace('<a id="back" href="../lineup-preview.html">ラインナップに戻る</a>','<span id="back" hidden></span>')
    replace('<section><label><span id="fileLabel">','<section id="manual" hidden><label><span id="fileLabel">')
    replace('<section><label><span id="clubLabel">','''<section><label><span id="tierLabel"></span> <select id="tier"></select></label><p id="overview"></p><p id="periodInfo"></p></section>
<section><label><span id="clubLabel">''')
    replace('</section></main>','''</section><section><h2 id="rotationTitle"></h2><label><span id="gameLabel"></span> <select id="rotationGame"></select></label><p id="rotationScope"></p><div class="scroll"><table id="rotationTable"></table></div><button id="rotationCsv">CSV</button></section><section id="paceSection"><h2>PACE · END ATTRIBUTION</h2><p id="paceNote"></p><label><span id="paceScopeLabel">PACE scope</span> <select id="paceScope"><option value="strict">Exact clock</option><option value="ft">Zero-second FT</option><option value="tov">Zero-second TOV</option><option value="near">Near-clock reference</option><option value="low">Unbalanced BOX reference</option><option value="repaired">Repaired chronology reference</option><option value="partial">Accepted periods only</option></select></label><label>Size <select id="paceSize"><option>5</option><option>4</option><option>3</option><option>2</option></select></label><label>MIN ≥ <input type="number" id="paceMin" min="0" value="5"></label><div class="scroll"><table id="paceTable"></table></div><button id="paceCsv">CSV</button></section></main>''')
    replace('<script>\n"use strict";','<script type="application/json" id="hub-data">'+payload+'</script>\n<script>\n"use strict";')
    replace('"chronology_repaired_observed_stable_possessions_reference_only"].includes(d.scope)','"chronology_repaired_observed_stable_possessions_reference_only","clean_period_only_incomplete_game_reference"].includes(d.scope)')
    replace(' const club=$("club").value,c=data.clubs[club];',' if(data.scope==="clean_period_only_incomplete_game_reference")$("warning").textContent=en?"PARTIAL GAME: only reconciled periods; excluded quarters are not represented. Never combine with full-game references.":"一部Q限定：照合済みQのみ。除外Qは集計に含まない。全試合ベース参考値と混ぜないでください。";\n const club=$("club").value,c=data.clubs[club];')
    replace('tableRows=[headers,...rows];','tableRows=[["SCOPE","GAME IDS",...headers],...rows.map(r=>[data.scope,data.games.join(" / "),...r])];')
    replace('?"lineup-repaired-reference.csv":"lineup-diagnostic.csv"','?"lineup-repaired-reference.csv":data?.scope==="clean_period_only_incomplete_game_reference"?"lineup-partial-"+data.games[0]+".csv":"lineup-diagnostic.csv"')
    replace('\nrender();\n</script>',r'''
const hub=JSON.parse($("hub-data").textContent);
names=parseNames(hub.names);
$("hubTitle").textContent=hub.club+" · LINEUP SCOUT";
$("club").add(new Option(hub.club,hub.club));$("club").value=hub.club;
$("min").value="20";
function tierOptions(){
 const current=$("tier").value;
 $("tier").replaceChildren();
 hub.entries.forEach((e,i)=>$("tier").add(new Option((en?e.en:e.ja)+" · "+e.data.games.length+" GP",String(i))));
 $("tier").value=current||"0";
}
function selectTier(){
 const e=hub.entries[Number($("tier").value)];
 data=validate(e.data);
 $("periodInfo").textContent=e.accepted?(en?"Included: ":"採用: ")+e.accepted+" / "+(en?"Excluded: ":"除外: ")+e.excluded:"";
 $("overview").textContent=(en?"Reference data available: ":"参考データ取得: ")+hub.covered+" / "+hub.attempted+(en?" games. Separate scopes; not a pooled season rating.":" 試合。区分別集計であり、シーズン一括RTGではありません。");
 $("tierLabel").textContent=en?"Evidence scope":"参考データ区分";
 render();
}
function activeConditions(){
 if($("mode").value==="onoff")return [[],[]];
 return [[...new Set([$("includePlayer").value,...extraOn].filter(Boolean))],[...new Set([$("excludePlayer").value,...extraOff].filter(Boolean))]];
}
function conditionNames(ids){return ids.map(playerName).join(" / ")}
let rotationRows=[];
function rotationRender(){
 $("rotationTitle").textContent=en?"GAME ROTATION · FIVE PLAYER LINEUPS":"試合別ローテーション・5人組";
 $("gameLabel").textContent=en?"Game":"試合";
 const g=hub.rotations.find(x=>x.id===$("rotationGame").value);
 const table=$("rotationTable");table.replaceChildren();rotationRows=[];
 $("rotationCsv").disabled=!g;
 if(!g)return;
 $("rotationScope").textContent=(g.scope==="unbalanced_official_box_clock_reference_only"?(en?"Unbalanced BOX clock-only reference":"BOX時間不整合あり・時計参考値"):(en?"Near-clock reference":"各Q最大1秒差・時計参考値"))+" — "+(en?"Not verified exposure or PACE":"厳密な出場時間・PACEではありません");
 const headers=["LINEUP","PBP MIN","PTS","OPP PTS","+/-"];
 const head=table.createTHead().insertRow(),body=table.createTBody();
 for(const h of headers){const th=document.createElement("th");th.textContent=h;head.append(th)}
 const [on,off]=activeConditions(),selected=filterConditions(g.rows.map(r=>({...r,players:r.players.map(String)})),on,off);
 rotationRows=[["SCOPE","GAME ID","ON REQUIRED","OFF REQUIRED",...headers]];
 for(const r of selected.sort((a,b)=>b.seconds-a.seconds)){
  const cells=[r.players.map(x=>playerName(String(x))).join(" / "),fmt(r.seconds/60),r.pts,r.opp_pts,r.pts-r.opp_pts];
  const tr=body.insertRow();for(const v of cells)tr.insertCell().textContent=v;
  rotationRows.push([g.scope,g.id,conditionNames(on),conditionNames(off),...cells]);
 }
 $("rotationCsv").disabled=rotationRows.length<2;
 if(on.length||off.length)$("rotationScope").textContent+=" · ON: "+(conditionNames(on)||"—")+" · OFF: "+(conditionNames(off)||"—")+" · "+fmt(selected.reduce((n,r)=>n+r.seconds,0)/60)+" MIN";
}
for(const g of hub.rotations)$("rotationGame").add(new Option(g.date+" "+g.opponent,g.id));
$("rotationGame").onchange=rotationRender;
$("rotationCsv").onclick=()=>{
 const safe=v=>{let s=String(v);if(/^[=+@\-\t\r]/.test(s)&&!/^[-+]?\d+(\.\d+)?$/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 const url=URL.createObjectURL(new Blob(["\uFEFF",rotationRows.map(r=>r.map(safe).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));
 const a=document.createElement("a");a.href=url;a.download="lineup-rotation-"+$("rotationGame").value+".csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
let paceRows=[];
function paceRender(){
 const partial=$("paceScope").value==="partial",repaired=$("paceScope").value==="repaired",low=$("paceScope").value==="low",near=$("paceScope").value==="near",ft=$("paceScope").value==="ft",tov=$("paceScope").value==="tov",rows=(partial?hub.pace_partial:repaired?hub.pace_repaired:low?hub.pace_low:near?hub.pace_near:tov?hub.pace_tov:ft?hub.pace_ft:hub.pace)||[],size=Number($("paceSize").value),min=Math.max(0,Number($("paceMin").value)||0);
 $("paceScopeLabel").textContent=en?"PACE scope":"PACE区分";
 $("paceScope").options[0].textContent=en?"Exact clock · positive exposure":"厳密時計・正の出場時間";
 $("paceScope").options[1].textContent=en?"Exact clock · zero-second FT buckets":"厳密時計・0秒FT別区分";
 $("paceScope").options[2].textContent=en?"Exact clock · zero-second offensive foul":"厳密時計・0秒オフェンスファウル別区分";
 $("paceScope").options[3].textContent=en?"Near-clock reference · ≤1s/player/period":"時計差参考値・各選手各Q最大1秒";
 $("paceScope").options[4].textContent=en?"Unbalanced BOX clock reference":"公式BOX時間合計不整合・時計参考値";
 $("paceScope").options[5].textContent=en?"Repaired PBP chronology reference":"PBP順序補正・時計参考値";
 $("paceScope").options[6].textContent=en?"Accepted quarters only (partial games)":"検証済みQ限定・一部試合参考値";
 const [on,off]=activeConditions(),conditioned=on.length||off.length;
 let selected=rows.filter(r=>r.size===size);
 if(conditioned){
  const groups=new Map();
  for(const r of filterConditions(rows.filter(r=>r.size===5),on,off))for(const players of combinationsForCondition(r.players,size)){
   const key=JSON.stringify(players);
   if(!groups.has(key))groups.set(key,{players,size,seconds:0,off_poss:0,def_poss:0,zero_clock_ft_endings:0,zero_clock_tov_endings:0,games:new Set()});
   const t=groups.get(key);for(const k of ["seconds","off_poss","def_poss","zero_clock_ft_endings","zero_clock_tov_endings"])t[k]+=r[k]||0;for(const g of r.games)t.games.add(g);
  }
  selected=[...groups.values()].map(r=>({...r,games:[...r.games].sort(),pace_per40:r.seconds?1200*(r.off_poss+r.def_poss)/r.seconds:null}));
 }
 $("paceNote").textContent=en?"Exact clock only; possession-end attribution, separate from stable-sample RTG. No estimate for missing games.":"厳密出場時間照合済みの試合のみ。POSS終了時帰属。安定POSSのRTGとは別指標。未採用試合の推計なし。";
 if(ft)$("paceNote").textContent=en?"Separate FT-bucket reference. Zero-second FT endings retained; PACE undefined when exposure is zero. Never pool with positive-exposure scope.":"0秒FT帰属を保持する別区分。出場0秒のPACEは算出不可。従来区分と合算しない。";
 if(tov)$("paceNote").textContent=en?"Separate offensive-foul reference. Independently reconstructed zero-second TOV; undefined PACE at zero exposure. Never pool with other scopes.":"0秒オフェンスファウルの独立照合済み参考値。出場0秒のPACEは算出不可。他区分とは合算しない。";
 if(near)$("paceNote").textContent=en?"Near-clock reference only: unmodified PBP clock, balanced official period totals, ≤1s difference per player/period. Known zero-second FT endings retained. Do not pool with exact-clock scopes.":"時計差参考値限定：未補正PBP時計、公式各Qチーム合計一致、各選手各Q最大1秒差。0秒FT保持。厳密時計区分と合算しない。";
 if(low)$("paceNote").textContent=en?"Unbalanced official BOX period totals; unmodified PBP clock, ≤1s difference per player/period, independently reconciled scores and POSS. Lower-confidence reference only; never pool with other scopes.":"公式BOXの各Qチーム時間合計に不整合あり。未補正PBP時計・各選手各Q最大1秒差。得点とPOSSを独立照合した低信頼度参考値。他区分と合算しない。";
 if(repaired)$("paceNote").textContent=en?"Documented PBP sequence repair, independently reconciled scoring and near-clock exposure. Reference only; never pool with other scopes.":"記録根拠のあるPBP順序補正・独立得点照合・各選手各Q最大1秒の時計差参考値。他区分と合算しない。";
 if(partial){$("paceNote").textContent=en?"Independently audited periods only, including some games with all quarters accepted. Not pooled with full-game evidence. Listed quarters are eligible, not necessarily played by each lineup.":"独立照合済みQのみ（全Q採用の試合も含む）。全試合単位の区分とは合算しない。記載Qは採用範囲であり、各組合せが全Qに出場した意味ではない。";for(const [gid,v] of Object.entries(hub.pace_partial_periods||{})){$("paceNote").textContent+=" · "+gid+": "+v.accepted.map(q=>"Q"+q.period).join("/")+" ("+(en?"excluded ":"除外 ")+(v.excluded.map(q=>"Q"+q.period).join("/")||(en?"none":"なし"))+")";}}
 const t=$("paceTable");t.replaceChildren();
 const headers=["LINEUP","GP","MIN","OFF POSS","DEF POSS",...((ft||near||low||repaired||partial)?["ZERO-SEC FT"]:tov?["ZERO-SEC TOV"]:[]),"PACE /40"];
 const head=t.createTHead().insertRow(),body=t.createTBody();
 for(const h of headers){const th=document.createElement("th");th.textContent=h;head.append(th)}
 if(conditioned)$("paceNote").textContent+=" · ON: "+(conditionNames(on)||"—")+" · OFF: "+(conditionNames(off)||"—");
 paceRows=[["SCOPE","GAME IDS","ON REQUIRED","OFF REQUIRED",...(partial?["ELIGIBLE PERIODS"]:[]),...headers]];
 for(const r of selected.filter(r=>r.seconds>=min*60).sort((a,b)=>b.seconds-a.seconds)){
  const cells=[r.players.map(playerName).join(" / "),r.games.length,fmt(r.seconds/60),r.off_poss,r.def_poss,...((ft||near||low||repaired||partial)?[r.zero_clock_ft_endings||0]:tov?[r.zero_clock_tov_endings||0]:[]),fmt(r.pace_per40)];
  const tr=body.insertRow();for(const v of cells)tr.insertCell().textContent=v;
  paceRows.push([partial?"clean_period_end_attribution_pace_reference":repaired?"repaired_chronology_near_clock_end_attribution_reference":low?"unbalanced_box_clock_end_attribution_reference":near?"near_clock_end_attribution_reference":tov?"exact_clock_zero_second_offensive_foul_reference":ft?"exact_clock_end_attribution_with_zero_second_ft_buckets_reference":"possession_end_attributed_per40_exact_clock_reference",r.games.join(" / "),conditionNames(on),conditionNames(off),...(partial?[r.games.map(g=>g+":"+(hub.pace_partial_periods[g]?.accepted||[]).map(q=>"Q"+q.period).join("/")).join(" | ")]:[]),...cells]);
 }
 $("paceCsv").disabled=paceRows.length<2;
}
$("paceScope").onchange=paceRender;$("paceSize").onchange=paceRender;$("paceMin").oninput=paceRender;
$("paceCsv").onclick=()=>{
 const safe=v=>{let s=String(v);if(/^[=+@\-\t\r]/.test(s)&&!/^[-+]?\d+(\.\d+)?$/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 const url=URL.createObjectURL(new Blob(["\uFEFF",paceRows.map(r=>r.map(safe).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));
 const a=document.createElement("a");a.href=url;a.download=$("paceScope").value==="partial"?"lineup-partial-period-pace-reference.csv":$("paceScope").value==="repaired"?"lineup-repaired-clock-pace-reference.csv":$("paceScope").value==="low"?"lineup-unbalanced-clock-pace-reference.csv":$("paceScope").value==="near"?"lineup-near-clock-pace-reference.csv":$("paceScope").value==="tov"?"lineup-tov-bucket-pace-reference.csv":$("paceScope").value==="ft"?"lineup-ft-bucket-pace-reference.csv":"lineup-exact-clock-pace-reference.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$("tier").onchange=selectTier;
$("lang").onclick=()=>{en=!en;tierOptions();selectTier();rotationRender();paceRender()};
if(!hub.pace.length){for(const [v,k] of [["ft","pace_ft"],["tov","pace_tov"],["near","pace_near"],["low","pace_low"],["repaired","pace_repaired"],["partial","pace_partial"]])if(hub[k]?.length){$("paceScope").value=v;break}}
tierOptions();selectTier();rotationRender();paceRender();
$("playerConditions").addEventListener("change",()=>{rotationRender();paceRender()});
$("clearConditions").addEventListener("click",()=>{rotationRender();paceRender()});
$("mode").addEventListener("input",()=>{rotationRender();paceRender()});
</script>''')
    (out/filename).write_text(viewer,encoding="utf-8")

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);p.add_argument("stats",type=Path);p.add_argument("viewer",type=Path);a=p.parse_args()
    load=lambda n:json.loads((a.directory/n).read_text())
    write_hub(a.directory,[load("near-clock-stable-rating-reference.json"),load("unbalanced-box-stable-rating-reference.json"),load("chronology-repaired-stable-rating-reference.json")],load("clean-period-reference.json")["games"],json.loads(a.stats.read_text()),a.viewer.read_text(),load("clock-diagnostic-games.json")["games"],load("unbalanced-box-clock-only.json")["games"],load("summary.json")["games"])
