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


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))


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
            totals = []
            for side in ("offense", "defense"):
                parts = [r[side][k] for r in t["clubs"] for k in ("dreb", "steal", "oreb")]
                require(all(p["verified"] is True for p in parts), "Unverified live-ball row")
                totals.append(tuple(sum(p[k] for p in parts) for k in ("attempts", "total_seconds")))
            require(totals[0] == totals[1], "TTS OFF / DEF mismatch")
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
