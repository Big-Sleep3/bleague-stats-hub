"""Read-only cross-check of one checkout. No API calls, secrets, updates or acknowledgements."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from lineup_reference_refresh_gate import inventory
from rotation_core import minute_bins


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))


def verify_rotations(games, rotations):
    """Check exact exposure and points separately from possession attribution."""
    used = set()
    clubs = set()
    for g in rotations:
        gid = str(g["game_id"])
        require(gid not in used and gid in games, "Duplicate or unknown rotation " + gid)
        used.add(gid)
        box = games[gid]
        lengths = g["lengths"]
        require(g["exact_box_match"] is True and g["exact_period_match"] is True and
                lengths == [600] * 4 + [300] * (len(lengths) - 4), "Invalid clock " + gid)
        for side, other in (("home", "away"), ("away", "home")):
            club = box[side + "_abbr"]
            clubs.add(club)
            label = gid + " " + club
            require(g["clubs"][side] == club and g["date"] == box["date"], "Wrong fixture " + label)
            lineups = g["lineups"][side]
            require(sum(l["seconds"] for l in lineups) == sum(lengths) and
                    sum(l["pts"] for l in lineups) == box[side]["box"]["PTS"] and
                    sum(l["opp_pts"] for l in lineups) == box[other]["box"]["PTS"],
                    "Lineup duration or scoring mismatch " + label)
            seconds = Counter()
            for row in lineups:
                require(len(row["players"]) == len(set(row["players"])) == 5 and
                        row["seconds"] >= 0 and row["plus_minus"] == row["pts"] - row["opp_pts"],
                        "Invalid lineup " + label)
                for player in row["players"]:
                    seconds[str(player)] += row["seconds"]
            spans = g["intervals"][side]
            require(set(spans) == set(g["bins"][side]), "Interval inventory " + label)
            for player, intervals in spans.items():
                bins = minute_bins(intervals, lengths)
                require(g["bins"][side][player] == bins and
                        seconds.pop(player, 0) == sum(map(sum, bins)), "Exposure mismatch " + label)
            require(not any(seconds.values()), "Missing intervals " + label)
    return len(used), len(clubs)


def verify_timing(t, games, seen):
    # A league total alone cannot detect shots credited to the wrong club.
    fga = Counter()
    for gid in seen:
        g = games[gid]
        for side, other in (("home", "away"), ("away", "home")):
            attempts = g[side]["box"]["FGA"]
            fga[g[side + "_abbr"], "offense"] += attempts
            fga[g[other + "_abbr"], "defense"] += attempts
    totals = {}
    for side in ("offense", "defense"):
        totals[side] = Counter()
        for row in t["clubs"]:
            denominator = fga[row["abbr"], side]
            matched = 0
            for k in ("dreb", "oreb", "steal"):
                p = row[side][k]
                n, seconds = p["attempts"], p["total_seconds"]
                require(p["verified"] is True and p["total_attempts"] == denominator and
                        type(n) is int and type(seconds) is int and 0 <= n <= seconds <= n * (14 if k == "oreb" else 24),
                        "TTS count or time out of bounds: " + row["abbr"] + " " + side + " " + k)
                matched += n
                totals[side][k] += n
                totals[side][k + "_seconds"] += seconds
            require(0 < matched <= denominator, "TTS overlapping or empty categories")
    require(totals["offense"] == totals["defense"], "TTS category OFF / DEF mismatch")
    return sum(totals["offense"][k] for k in ("dreb", "oreb", "steal")), sum(fga.values()) // 2


def audit():
    stats = read("data/stats")
    progress = read("data/last-data-change")
    ack = read("data/notification-watermark")["last_notified_revision"]
    rev = progress["revision"]
    require(isinstance(ack, int) and isinstance(rev, int) and 0 <= ack <= rev,
            "Notification watermark ahead of data or invalid")
    require(progress["history"][-1]["revision"] == rev, "Revision history mismatch")
    yield f"Stats revision {rev} · notified through {ack} · pending {rev - ack}"
    for group in ("advanced", "basic", "players"):
        status = read("data/sync-status")["results"][group]
        yield f"{group}: {len(stats[group])} rows · last check {status.get('checked_at')} · success {status.get('success')}"
    clubs = {row["abbr"] for row in stats["basic"]}
    require(len(clubs) == len(stats["basic"]) == len(stats["advanced"]) == 26 and
            clubs == {row["abbr"] for row in stats["advanced"]} ==
            {p["club"] for p in stats["players"]}, "Incomplete team coverage")
    one = read("contracts/b-one")
    require(len({p["club"] for p in one["players"]}) == 25, "Incomplete B.ONE coverage")
    yield f"B.ONE: {len(one['players'])} players · {one['retrieved']}"
    official = read("data/defense-games")
    ids, digest = inventory(official)
    counts = Counter(g[s + "_abbr"] for g in official["games"].values() for s in ("home", "away"))
    require(set(counts) == clubs, "BOX club inventory mismatch")
    yield f"BOX: {len(ids)} games · through {max(g['date'] for g in official['games'].values())}"
    for group in ("advanced", "basic"):
        if any(counts[r["abbr"]] != r["gp"] for r in stats[group]):
            yield f"Pending: {group} and BOX game counts differ"
    for path in ("lineup-reference/manifest", "rotation-heatmap-data/manifest"):
        m = read(path)
        require(set(m["clubs"]) == clubs, path + " missing clubs")
        if m["official_game_digest"] != digest:
            yield "Pending BOX refresh: " + path
            continue
        field = "games" if path.startswith("lineup") else "attempted"
        require(all(r[field] == counts[k] for k, r in m["clubs"].items()), path + " GP mismatch")
        yield f"{path}: 26 clubs · same BOX revision"
    exact, covered = verify_rotations(official["games"], read("data/rotation-verified")["games"])
    yield f"Exact exposure: {exact}/{len(ids)} games across {covered} clubs · not a possession check"
    t = read("data/tts")
    if read("data/hub-box-digest")["digest"] != digest:
        yield "Pending BOX refresh: TTS and scout"
    else:
        seen = set(t["game_ids"])
        rejected = set(t["excluded"])
        require(not (seen & rejected) and len(seen) == len(t["game_ids"]) and seen | rejected == ids,
                "TTS inventory incomplete or duplicated")
        require(len(t["clubs"]) == 26 and {r["abbr"] for r in t["clubs"]} == clubs,
                "TTS club mismatch")
        if t["status"] == "matched_live_ball_only":
            matched, total = verify_timing(t, official["games"], seen)
            yield f"Live-ball timing: {matched}/{total} FGA ({matched / total:.1%}) in accepted games"
        yield f"TTS: {len(seen)} games · excluded {len(rejected)} · {t['status']}"


def require(ok, message):
    if not ok:
        raise ValueError(message)


if __name__ == "__main__":
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    lines = ["## STATS HUB · read-only snapshot", "", "Checked commit: " + commit, ""]
    try:
        for message in audit():
            lines.append("- " + message)
    finally:
        print("\n".join(lines))
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                print("\n".join(lines), file=f)
