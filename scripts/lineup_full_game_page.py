"""Render the validated full-game RTG tiers without mixing them."""
import json
from html import escape

from lineup_full_game_ratings import ONE_SECOND_SCOPE, SCOPE, SIDES

PAGE = "full-game-ratings.html"
TIERS = (
    ("full-game-rtg-candidates.json", "full_game_rtg_candidate", "full_game_rtg_candidates", SCOPE, "厳密一致 / Exact clock"),
    ("one-second-full-game-rtg-candidates.json", "one_second_full_game_rtg_candidate",
     "one_second_full_game_rtg_candidates", ONE_SECOND_SCOPE, "最大1秒差 / Within one second"),
)


def collect(source, summary, status):
    indexed = {str(g["game_id"]): g for g in status}
    seen = set()
    output = []
    for filename, flag, count_key, scope, label in TIERS:
        report = json.loads((source / filename).read_text())
        if report.get("publishable") is not False:
            raise ValueError("Unexpected rating report provenance")
        expected = {gid for gid, g in indexed.items() if g.get(flag) is True}
        rows = []
        for g in report["games"]:
            gid = str(g["game_id"])
            if (gid not in expected or gid in seen or g.get("scope") != scope
                    or g.get("publishable") is not False or g["clubs"] != indexed[gid]["clubs"]):
                raise ValueError("Invalid or overlapping full-game rating evidence")
            seen.add(gid)
            rows.append((g, indexed[gid]["date"]))
        if len(rows) != len(expected) or len(rows) != summary[count_key]:
            raise ValueError("Incomplete full-game rating evidence")
        output.append((label, rows))
    return output


def single_tiers(source, status):
    indexed = {str(s["game_id"]):s for s in status if s.get("single_club_side")}
    groups = {"single_club_exact":[], "single_club_one_second":[]}
    for g in json.loads((source/"single-club.json").read_text()):
        s = indexed.pop(str(g["game_id"]))
        if (s.get("full_game_rtg_candidate") or s.get("one_second_full_game_rtg_candidate")
                or g["publishable"] is not False or s["clubs"] != g["clubs"]
                or list(g["lineups"]) != [s["single_club_side"]]):
            raise ValueError("Single-club evidence mismatch")
        groups[g["scope"]].append((g,s["date"]))
    if indexed:
        raise ValueError("Missing single-club evidence")
    return [("片側のみ・厳密一致 / One team · Exact",groups["single_club_exact"]),
            ("片側のみ・最大1秒差 / One team · Within 1s",groups["single_club_one_second"])]


def render(tiers, audited, clubs, timestamp, run_id, names, single=None):
    def span(s):
        return f"{s//60}:{s%60:02d}"

    def fmt(x):
        return "—" if x is None else f"{x:.1f}"

    pieces = ['''<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>5人組 試合別RTG β · STATS HUB</title>
<style>
body{background:#f5f6f8;color:#211f1a;font:15px/1.6 system-ui,sans-serif;margin:0}
main{max-width:1000px;margin:auto;padding:1.2rem}h1{border-bottom:4px solid #c5a231}
section,details{background:#fff;border:1px solid #ddd;border-radius:.6rem;padding:1rem;margin:.7rem 0}
summary{cursor:pointer;font-weight:700}a{color:#624c0a}.scroll{overflow:auto}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:.35rem .5rem;text-align:right;border-bottom:1px solid #dedbd4;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{background:#f1e9d6}
</style><main><a href="../lineup-preview.html">← LINEUP ANALYTICS</a>
<h1>5人組 試合別RTG β</h1>
<p>検証を通った試合のみ。B.LEAGUEの公式値やシーズン全体のRTGではありません。各ポゼッションは終了時の5人組に割り当て、得点時と組み合わせが一致することも確認しています。2区分は合算しません。</p>
<p>Audited games only. Not official or season-wide ratings. Possessions are assigned to ending lineups and checked against scoring lineups. The two tiers are not pooled.</p>
<p>0:00・FTは、時計が進まない間の照合済みフリースロー。得点・POSSは表示し、RTGは出しません。 / Verified stopped-clock free throws show counts only, not RTG.</p>''']
    pieces.append(f'<p><strong>{audited}試合 / {clubs}クラブを検証</strong> · {escape(timestamp)} JST · '
                  f'<a href="https://github.com/Big-Sleep3/bleague-stats-hub/actions/runs/{int(run_id)}">検証ログ / Audit</a></p>')
    for index,(label, rows) in enumerate(list(tiers)+list(single or [])):
        if index == len(tiers):
            pieces.append('<h2>片側のみの参考値 / Single-team reference</h2><p>相手側のみ得点時と攻撃終了時の5人組が異なる試合。全得点・失点の帰属が一致した側だけを表示。上の試合数には含みません。<br>Only the team with matching lineups for every point scored and allowed is shown. Excluded from the two counts above.</p>')
        pieces.append(f'<section><h2>{escape(label)}: {len(rows)}試合</h2>')
        if not rows:
            pieces.append('<p>この区分で検証を通った試合はありません。 / No qualifying games.</p>')
        for g, date in sorted(rows, key=lambda r: (str(r[1]), str(r[0]["game_id"])), reverse=True):
            gid = int(g["game_id"])
            title = " vs ".join(escape(g["clubs"][s]) for s in SIDES)
            if index >= len(tiers):
                title = escape(g["clubs"][next(iter(g["lineups"]))]) + " のみ / only · " + title
            pieces.append(f'<details><summary>{escape(str(date))} · {title}</summary>'
                          f'<a href="https://www.bleague.jp/game_detail/?ScheduleKey={gid}&amp;tab=4">公式BOX</a>')
            for side in SIDES:
                if side not in g["lineups"] and index >= len(tiers):continue
                pieces.append(f'<h3>{escape(g["clubs"][side])}</h3><div class="scroll"><table><thead><tr>')
                pieces.extend(f'<th scope="col">{h}</th>' for h in (
                    "5人組 / Lineup", "MIN", "PTS", "OPP PTS", "OFF POSS", "DEF POSS", "OFF RTG", "DEF RTG", "NET RTG"))
                pieces.append('</tr></thead><tbody>')
                for r in sorted(g["lineups"][side], key=lambda row: -row["seconds"]):
                    players = " / ".join(escape(names.get(p) or p) for p in r["players"])
                    clock = "0:00 · FT" if r.get("zero_clock_ft_endings") else span(r["seconds"])
                    cells = [players, clock, r["pts"], r["opp_pts"], r["off_poss"], r["def_poss"],
                             fmt(r["off_rtg"]), fmt(r["def_rtg"]), fmt(r["net_rtg"])]
                    pieces.append('<tr>' + ''.join(f'<td>{v}</td>' for v in cells) + '</tr>')
                pieces.append('</tbody></table></div>')
            pieces.append('</details>')
        pieces.append('</section>')
    return "\n".join([*pieces, "</main></html>"])
