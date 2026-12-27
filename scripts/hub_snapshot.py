"""Derive matched live-ball intervals and scout boxes from one league audit."""
import json
from collections import Counter, defaultdict
from tts_probe import (ROOT, clock_seconds, integer, sample_intervals, verified_shots,
                       scoring_event_reconstruction, reverse_audit)
from update_stats import now, save


def intervals(game, raw):
    pbp = raw["PlayByPlays"]
    if not verified_shots(pbp, game)[0]:
        raise ValueError("FGA mismatch")
    score = scoring_event_reconstruction(pbp, game)
    if not score.get("shot_box_matches") or not score.get("final_score_matches"):
        raise ValueError("BOX mismatch")
    forward = sample_intervals(pbp, ordering="clock")
    matched = []
    audit = reverse_audit(pbp, forward, True, matched=matched)
    for side, reasons in audit["by_side"].items():
        if sum(reasons.values()) != game[side]["box"]["FGA"]:
            raise ValueError("Unaccounted FGA")
    return matched


def player_lines(game, raw):
    lines = {}
    for side in ("home", "away"):
        sums = defaultdict(Counter)
        seen = set()
        for row in raw[side.title()+"Boxscores"]:
            pid, q = str(row.get("PlayerID") or ""), integer(row.get("PeriodCategory"))
            if not pid or q not in range(1, 15) or row.get("PlayTime") == "DNP":
                continue
            if (pid, q) in seen:
                raise ValueError("Duplicate period")
            seen.add((pid, q))
            sums[pid]["seconds"] += clock_seconds(row["PlayTime"])
            for field in ("Point","PT3M","PT3A","FTM","FTA","RB_OFF","RB_DEF","AS","TO","ST","BS"):
                value = integer(row.get(field))
                if value is None or value < 0:
                    raise ValueError("Missing "+field+" in "+str(list(row)))
                sums[pid][field] += value
            for suffix in ("M","A"):
                v = integer(row.get("PT2"+suffix))
                if v is None:
                    v = integer(row["PT"+suffix])-integer(row["PT3"+suffix])
                sums[pid]["PT2"+suffix] += v
        b = game[side]["box"]
        for field, key in (("Point","PTS"),("PT3M","3PM"),("PT3A","3PA"),("FTM","FTM"),
                           ("FTA","FTA"),("PT2M","FGM"),("PT2A","FGA")):
            expected = b[key] - (b["3P"+key[-1]] if key.startswith("FG") else 0)
            if sum(c[field] for c in sums.values()) != expected:
                raise ValueError("Player totals "+field)
        for pid, c in sums.items():
            if pid in lines or any(c[k+"M"] > c[k+"A"] for k in ("PT2","PT3","FT")):
                raise ValueError("Invalid line")
            m, s = divmod(c["seconds"], 60)
            lines[pid] = [f"{m}:{s:02}", c["Point"], c["PT2M"], c["PT2A"], c["PT3M"], c["PT3A"],
                          c["FTM"], c["FTA"], c["RB_OFF"], c["RB_OFF"]+c["RB_DEF"], c["AS"], c["TO"], c["ST"], c["BS"]]
    return lines


class Snapshot:
    def __init__(self):
        self.boxes = []
        self.shots = defaultdict(Counter)
        self.games = []
        self.latest = set()
        self.rejected = {}
        self.errors = Counter()

    def add(self, game, raw):
        header = raw.get("Game", {})
        if str(header.get("ScheduleKey")) != str(game["game_id"]) or integer(header.get("Year")) != 2026:
            return
        clubs = {game["home_abbr"], game["away_abbr"]}
        if clubs - self.latest:
            self.latest.update(clubs)
            box = dict(game, players={})
            try:
                box["players"] = player_lines(game, raw)
            except (KeyError, TypeError, ValueError) as exc:
                self.errors[str(exc)] += 1
            self.boxes.append(box)
            if not box["players"]:
                print("BOX fields", self.errors.most_common(1), flush=True)
        try:
            matched = intervals(game, raw)
        except (KeyError, ValueError, TypeError) as exc:
            self.errors[str(exc)] += 1
            self.rejected[str(game["game_id"])] = str(exc)
            return
        self.games.append(str(game["game_id"]))
        for side, opp in (("home","away"), ("away","home")):
            for club, direction in ((game[side+"_abbr"], "offense"), (game[opp+"_abbr"], "defense")):
                counts = self.shots[club, direction]
                counts["fga"] += game[side]["box"]["FGA"]
                for owner, source, seconds in matched:
                    if owner == side:
                        counts[source] += 1
                        counts[source+"_seconds"] += seconds

    def publish(self, games, strict):
        folder = ROOT/"data"
        print("Snapshot checks", len(self.games), self.errors.most_common(3))
        if len(self.latest) == 26 and len(self.games) >= .95 * len(games):
            t = json.loads((folder/"tts.json").read_text())
            if len(t.get("game_ids", [])) <= len(self.games):
                for row in t["clubs"]:
                    for side in ("offense","defense"):
                        c = self.shots[row["abbr"], side]
                        if c["fga"] <= 0 or not 0 < sum(c[k] for k in ("dreb","steal","oreb")) <= c["fga"]:
                            return
                        row[side] = {k:dict(verified=True, attempts=c[k], total_seconds=c[k+"_seconds"],
                                            total_attempts=c["fga"]) for k in ("dreb","steal","oreb")}
                t.update(game_ids=self.games, excluded=self.rejected, status="matched_live_ball_only", updated_at=now(),
                         notes="Forward/reverse matched DREB, OREB and steal to FGA only. Shares use all FGA in accepted games.")
                previous = json.loads((folder/"tts.json").read_text())
                if dict(t, updated_at=previous.get("updated_at")) != previous:
                    save(folder/"tts.json", t)
        if len(self.latest) == 26 and all(b["players"] for b in self.boxes):
            scout = json.loads((folder/"scout-game-boxes.json").read_text())
            seen = {str(b["game_id"]) for b in self.boxes}
            scout["games"] = self.boxes + [b for b in scout["games"] if str(b["game_id"]) not in seen]
            save(folder/"scout-game-boxes.json", scout)
        path = folder/"rotation-verified.json"
        old = json.loads(path.read_text())
        rows = {str(g["game_id"]):g for g in old["games"]}
        for g in strict:
            if g.get("exact_box_match") and g.get("exact_period_match") and g.get("lineups") and g.get("intervals"):
                rows[str(g["game_id"])] = g
        if len(rows) > len(old["games"]):
            old["games"] = [rows[k] for k in sorted(rows)]
            path.write_text(json.dumps(old, ensure_ascii=False, separators=(",",":"))+"\n")


def run():
    from concurrent.futures import ThreadPoolExecutor
    import contextlib
    import io
    from lineup_validate import audit
    from tts_probe import fetch_v2
    from lineup_reference_refresh_gate import inventory
    data = json.loads((ROOT/"data/defense-games.json").read_text())
    games = sorted(data["games"].values(), key=lambda g:(g["date"], str(g["game_id"])), reverse=True)
    snapshot = Snapshot()
    strict = []

    def read(game):
        try:
            return fetch_v2(game["game_id"])
        except Exception as exc:
            print(game["game_id"], str(exc), flush=True)
            return {}

    with ThreadPoolExecutor(max_workers=3) as pool:
        for game, raw in zip(games, pool.map(read, games)):
            snapshot.add(game, raw)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    audit(game, strict, raw=raw)
            except (KeyError, TypeError, ValueError, IndexError):
                continue
    snapshot.publish(games, strict)
    print("Strict", len(strict), "games", len(games))
    saved = json.loads((ROOT/"data/tts.json").read_text())
    accounted = set(snapshot.games) | set(snapshot.rejected)
    ids, digest = inventory(data)
    if (accounted != ids or not set(snapshot.rejected.values()) <= {"FGA mismatch", "BOX mismatch"}
            or saved.get("game_ids") != snapshot.games or len(snapshot.latest) != 26
            or not all(b["players"] for b in snapshot.boxes)):
        raise ValueError("Incomplete data retrieval or export, retry required")
    save(ROOT/"data/hub-box-digest.json", {"digest":digest, "excluded":snapshot.rejected})


if __name__ == "__main__":
    run()
