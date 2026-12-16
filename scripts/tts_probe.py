#!/usr/bin/env python3
"""Conservative diagnostic for verified B.LEAGUE Time-to-Shot starts.

This is an audit/probe, NOT a full league TTS importer. It checks the original
v2 Genius PBP against the game's verified shot-attempt totals, then samples
only rebound/steal-to-next-FGA intervals. No public TTS numbers are published.
"""
from __future__ import annotations
import argparse
import gzip
import json
import re
import time
import urllib.request
from collections import Counter
from pathlib import Path
if __package__:
    from .tts_intervals import reverse_audit, coverage
else:
    from tts_intervals import reverse_audit, coverage

ROOT = Path(__file__).resolve().parents[1]
FGA_CODES = {1, 2, 3, 4, 5, 6}
START_CODES = {9: "dreb", 10: "oreb", 14: "steal"}
TURNOVER_CODES = {13, 17}
PERIOD_CODES = {80, 81, 82, 83}
STOP_CODES = TURNOVER_CODES | PERIOD_CODES | {7, 8, 22, 23, 24, 25, 85, 88}
BASE = "https://b-league.s3.amazonaws.com/web_json/v2_genius_contexts"
CLOCK = re.compile(r"^(\d{1,2}):(\d{2})$")
def integer(x):
    try:
        if x is None or isinstance(x, bool) or not str(x).isdigit():
            return None
        return int(x)
    except (ValueError, TypeError):
        return None

def clock_seconds(s):
    m = CLOCK.fullmatch(str(s or ""))
    if not m or int(m.group(2)) >= 60:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))

def team_side(event):
    side = integer(event.get("HomeAway"))
    return {1: "home", 2: "away"}.get(side)

def verified_shots(pbp, fixture):
    """Require same shot counts as full-game official box before event timing."""
    total = Counter()
    for row in pbp:
        if integer(row.get("ActionCD1")) in FGA_CODES:
            side = team_side(row)
            if side is None:
                return False, dict(total)
            total[side] += 1
    return all(total.get(s, 0) == fixture[s]["box"]["FGA"] for s in ("home", "away")), dict(total)

def sample_intervals(pbp, issues=None, ordering="event"):
    """Never infer a full possession clock, only explicit dated transition events.

    Each starter matches at most the next FGA by its team, within the same
    quarter and a conservative 24s (14s for offensive rebound).
    """
    output = []
    pending = None
    last_period, last_clock = None, None
    if issues is None:
        issues = []
    if ordering not in ("event", "clock"):
        raise ValueError("Unknown event ordering")
    if not pbp or any(integer(x.get("No")) is None for x in pbp):
        raise ValueError("Missing event ordering")
    if ordering == "event":
        ordered = sorted(pbp, key=lambda r: integer(r["No"]))
    else:
        # Purely diagnostic alternate ordering. Original timestamps are kept.
        # The feed can append late corrections (including prior periods).
        # Same-second events retain their original event-number sequence.
        if any(integer(r.get("Period")) is None or
               clock_seconds(r.get("RestTime")) is None for r in pbp):
            raise ValueError("Cannot reconstruct chronology with missing clock")
        ordered = sorted(pbp, key=lambda r: (
            integer(r["Period"]), -clock_seconds(r["RestTime"]),
            integer(r["No"])))
    # v2 may reuse the same No for substitution or simultaneous events.
    # Preserve their feed order; they are not unique shot identifiers.
    for row in ordered:
        period = integer(row.get("Period"))
        clock = clock_seconds(row.get("RestTime"))
        action = integer(row.get("ActionCD1"))
        side = team_side(row)
        if period is None or clock is None or action is None:
            pending = None
            continue
        if last_period is not None and period < last_period:
            raise ValueError(f"Period regression at No={row.get('No')}: {last_period} -> {period}")
        if last_period == period and clock > last_clock:
            shift = clock - last_clock
            issues.append({"event_no": integer(row.get("No")), "period": period,
                           "seconds": shift, "action": action,
                           "prior_remaining": last_clock, "current_remaining": clock})
            # Some official records have timestamps out of sequence, even by
            # multiple seconds. Never shift/rewrite these clocks. The event
            # and any pending rebound/steal possession are excluded. This is a
            # diagnostic-only sample, never a complete-coverage TTS result.
            pending = None
            last_period, last_clock = period, clock
            continue
        if period != last_period:
            pending = None
        last_period, last_clock = period, clock
        if action in STOP_CODES:
            pending = None
        elif action in START_CODES:
            if not side:
                pending = None
                continue
            pending = dict(period=period, clock=clock, side=side, source=START_CODES[action],
                           event_no=integer(row["No"]))
        elif action in FGA_CODES:
            if pending and pending["period"] == period and pending["side"] == side:
                elapsed = pending["clock"] - clock
                maximum = 14 if pending["source"] == "oreb" else 24
                if 0 <= elapsed <= maximum:
                    output.append(dict(side=side, source=pending["source"], seconds=elapsed,
                                       shot_no=integer(row["No"]), start_no=pending["event_no"]))
            pending = None
    return output

def fetch_v2(game_id):
    base = f"{BASE}/{game_id}"
    headers = {"User-Agent": "BPREMIER-StatsHub-Audit/1.0"}
    def read(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as response:
            payload = response.read()
            if payload.startswith(b"\x1f\x8b"):
                payload = gzip.decompress(payload)
            return payload.decode("utf-8")
    latest = read(base + "/latestid").strip()
    if not re.fullmatch(r"\d{1,9}", latest):
        raise ValueError("Unexpected official latestid")
    time.sleep(1.1)
    return json.loads(read(f"{base}/{latest}.json"))

def scoring_event_reconstruction(pbp, fixture):
    """Diagnostic only: reconstruct from scoring actions, not snapshot scores."""
    made = {1: 3, 3: 2, 4: 2, 7: 1}
    totals = {"home": 0, "away": 0}
    counts = {"home": Counter(), "away": Counter()}
    errors = Counter()
    if any(integer(r.get("No")) is None or integer(r.get("Period")) is None
           or clock_seconds(r.get("RestTime")) is None for r in pbp):
        return {"verified": False, "errors": {"missing_order": 1}, "publishable": False}
    ordered = sorted(pbp, key=lambda r: (integer(r["Period"]), -clock_seconds(r["RestTime"]), integer(r["No"])))
    for r in ordered:
        action = integer(r.get("ActionCD1"))
        side = team_side(r)
        if action not in FGA_CODES | {7, 8}:
            continue
        if side not in totals:
            errors["missing_team"] += 1
            continue
        if integer(r["Period"]) >= 4 and clock_seconds(r["RestTime"]) <= 300 and abs(totals["home"]-totals["away"]) <= 5:
            counts[side][str(action)] += 1
        totals[side] += made.get(action, 0)
    # Compare alternative same-clock ordering; never publish ambiguous candidates.
    alternate = sorted(pbp, key=lambda r: (integer(r["Period"]), -clock_seconds(r["RestTime"]), -integer(r["No"])))
    alt_totals = {"home": 0, "away": 0}
    alt_counts = {"home": Counter(), "away": Counter()}
    for r in alternate:
        action = integer(r.get("ActionCD1"))
        side = team_side(r)
        if action not in FGA_CODES | {7, 8} or side not in alt_totals:
            continue
        if integer(r["Period"]) >= 4 and clock_seconds(r["RestTime"]) <= 300 and abs(alt_totals["home"]-alt_totals["away"]) <= 5:
            alt_counts[side][str(action)] += 1
        alt_totals[side] += made.get(action, 0)
    order_sensitive = counts != alt_counts
    # Identify clock groups where an alternative order can change eligibility.
    groups = {}
    for r in ordered:
        action = integer(r.get("ActionCD1"))
        if action in FGA_CODES | {7, 8} and team_side(r) in totals:
            groups.setdefault((integer(r["Period"]), clock_seconds(r["RestTime"])), []).append(r)
    running = {"home": 0, "away": 0}
    ambiguous_groups = []
    for (period, clock), events in groups.items():
        before = running["home"] - running["away"]
        positive = sum(made.get(integer(r["ActionCD1"]), 0) for r in events if team_side(r) == "home")
        negative = sum(made.get(integer(r["ActionCD1"]), 0) for r in events if team_side(r) == "away")
        # For each event, enumerate reachable margins before that event,
        # excluding its own points. This avoids flagging impossible margins.
        uncertain = []
        for i, event in enumerate(events):
            reachable = {before}
            for j, other in enumerate(events):
                if i == j:
                    continue
                delta = made.get(integer(other["ActionCD1"]), 0) * (1 if team_side(other) == "home" else -1)
                reachable |= {m + delta for m in reachable}
            eligibility = {abs(m) <= 5 for m in reachable}
            if len(eligibility) > 1:
                uncertain.append({"no": event["No"], "action": event["ActionCD1"], "side": team_side(event),
                                  "possible_pre_event_margins": sorted(reachable)})
        if period >= 4 and clock <= 300 and uncertain:
            ambiguous_groups.append({"period": period, "clock_seconds": clock, "margin_before": before,
                                     "possible_margin_range": [before-negative, before+positive],
                                     "events": uncertain})
        running["home"] += positive
        running["away"] += negative

    expected = {side: fixture[side]["box"]["PTS"] for side in totals}
    shot_box_checks = {}
    for side in totals:
        actions = Counter(integer(r.get("ActionCD1")) for r in pbp if team_side(r) == side)
        actual = {"FGM": actions[1]+actions[3]+actions[4], "FGA": sum(actions[k] for k in FGA_CODES),
                  "3PM": actions[1], "3PA": actions[1]+actions[2], "FTM": actions[7], "FTA": actions[7]+actions[8]}
        box = fixture[side]["box"]
        shot_box_checks[side] = {k: {"reconstructed": v, "official": box.get(k), "matches": v == box.get(k)} for k,v in actual.items()}
    shot_box_matches = all(check["matches"] for checks in shot_box_checks.values() for check in checks.values())
    candidate_quality = ("box_mismatch" if not shot_box_matches else
                         "ambiguous_clock_boundary" if ambiguous_groups or order_sensitive else
                         "passes_current_diagnostics")
    candidate_efficiency = {}
    for side, c in counts.items():
        three_m, three_a = c["1"], c["1"] + c["2"]
        two_m, two_a = c["3"] + c["4"], sum(c[str(k)] for k in (3,4,5,6))
        ft_m, ft_a = c["7"], c["7"] + c["8"]
        candidate_efficiency[side] = {"2PM": two_m, "2PA": two_a, "3PM": three_m, "3PA": three_a,
                                      "FTM": ft_m, "FTA": ft_a,
                                      "eFG%": 100*(two_m+1.5*three_m)/(two_a+three_a) if two_a+three_a else None,
                                      "2P%": 100*two_m/two_a if two_a else None,
                                      "3P%": 100*three_m/three_a if three_a else None,
                                      "FT%": 100*ft_m/ft_a if ft_a else None}
    if totals != expected:
        errors["final_score_mismatch"] += 1
    return {"final_score": totals, "expected_final": expected, "errors": dict(errors),
            "final_score_matches": not errors, "same_clock_order_sensitive": order_sensitive, "potential_boundary_groups": ambiguous_groups, "shot_box_checks": shot_box_checks, "shot_box_matches": shot_box_matches, "candidate_quality": candidate_quality, "candidate_efficiency": candidate_efficiency if not errors and candidate_quality == "passes_current_diagnostics" else None, "alternate_clutch_actions": {s: dict(c) for s,c in alt_counts.items()}, "candidate_clutch_actions": {s: dict(c) for s,c in counts.items()} if not errors else None,
            "verified": False, "publishable": False}

def score_progression_audit(pbp, fixture):
    """Strict diagnostic: require every scoring delta to match the action and side."""
    made = {1: 3, 3: 2, 4: 2, 7: 1}
    prior = (0, 0)
    errors = Counter()
    eligible = Counter()
    missing_by_action = Counter()
    mismatch_examples = []
    if any(integer(r.get("No")) is None or integer(r.get("Period")) is None
           or clock_seconds(r.get("RestTime")) is None for r in pbp):
        return {"verified": False, "errors": {"missing_order": 1}}
    ordered = sorted(pbp, key=lambda r: (integer(r["Period"]), -clock_seconds(r["RestTime"]), integer(r["No"])))
    for r in ordered:
        m = re.fullmatch(r"(\d+)-(\d+)", str(r.get("Score") or ""))
        if not m:
            errors["missing_score"] += 1
            missing_by_action[str(r.get("ActionCD1"))] += 1
            continue
        current = tuple(map(int, m.groups()))
        action = integer(r.get("ActionCD1"))
        side = team_side(r)
        delta = tuple(b-a for a,b in zip(prior,current))
        expected = (made.get(action,0) if side=="home" else 0,
                    made.get(action,0) if side=="away" else 0)
        if delta != expected or (action in made and side is None):
            errors["score_action_mismatch"] += 1
            if len(mismatch_examples) < 12:
                mismatch_examples.append({"no": r.get("No"), "period": r.get("Period"), "clock": r.get("RestTime"), "action": action, "side": side, "before": prior, "after": current, "expected_delta": expected})
        if integer(r["Period"]) >= 4 and clock_seconds(r["RestTime"]) <= 300 and abs(prior[0]-prior[1]) <= 5:
            if action in FGA_CODES:
                eligible[side or "unknown"] += 1
        prior = current
    final = tuple(fixture[s]["box"]["PTS"] for s in ("home","away"))
    if prior != final:
        errors["final_score_mismatch"] += 1
    return {"verified": not errors, "errors": dict(errors), "final_score": prior,
            "expected_final": final, "missing_by_action": dict(missing_by_action),
            "mismatch_examples": mismatch_examples, "candidate_clutch_fga": dict(eligible) if not errors else None,
            "publishable": False}

def clutch_clock_audit(pbp):
    """Coverage diagnostic only; never infer score or possession boundaries."""
    candidate = [r for r in pbp if (integer(r.get("Period")) or 0) >= 4
                 and clock_seconds(r.get("RestTime")) is not None
                 and clock_seconds(r.get("RestTime")) <= 300]
    shots = Counter(team_side(r) or "unknown" for r in candidate
                    if integer(r.get("ActionCD1")) in FGA_CODES)
    fields = sorted({k for r in candidate for k in r
                     if any(t in k.lower() for t in ("score", "point", "home", "away"))})
    return {"late_period_events": len(candidate), "late_period_fga": dict(shots),
            "score_field_candidates": fields,
            "score_examples": [{"action": integer(r.get("ActionCD1")), "side": team_side(r),
                                "period": integer(r.get("Period")), "clock": r.get("RestTime"),
                                "score": r.get("Score")} for r in candidate if r.get("Score") is not None][:12],
            "score_values_by_action": {str(code): dict(Counter(str(r.get("Score")) for r in pbp if integer(r.get("ActionCD1")) == code).most_common(8)) for code in sorted(FGA_CODES | {7, 8})},
            "score_margin_verified": False, "possession_boundaries_verified": False,
            "publishable": False}

def audit_game(fixture, raw):
    gid = str(fixture["game_id"])
    header = raw.get("Game") or {}
    if str(integer(header.get("ScheduleKey"))) != gid or integer(header.get("Year")) != 2026:
        raise ValueError("Wrong game identity or season")
    pbp = raw.get("PlayByPlays")
    if not isinstance(pbp, list) or len(pbp) < 10:
        raise ValueError("Missing play-by-play")
    ok, shots = verified_shots(pbp, fixture)
    if not ok:
        raise ValueError(f"Shot FGA mismatch: {shots} vs verified box")
    issues = []
    try:
        event_order_sample = sample_intervals(pbp, issues=issues)
        raw_order_error = None
    except ValueError as exc:
        event_order_sample = []
        raw_order_error = str(exc)
    # Running both strategies on the SAME verified event set distinguishes
    # late-inserted PBP rows from actual possession-clock discontinuities.
    # Neither version is published as a league metric without fuller audit.
    chronological_sample = sample_intervals(pbp, ordering="clock")
    sample = chronological_sample
    score = scoring_event_reconstruction(pbp, fixture)
    box_ok = score.get("shot_box_matches") and score.get("final_score_matches")
    intervals = reverse_audit(pbp, sample, bool(box_ok))
    return {"game_id": gid, "date": fixture["date"], "events": len(pbp),
            "verified_fga": shots, "clutch_clock_audit": {**clutch_clock_audit(pbp), "score_progression": score_progression_audit(pbp, fixture), "scoring_reconstruction": score}, "interval_audit": intervals, "sample_count": len(sample),
            "raw_order_sample_count": len(event_order_sample),
            "raw_order_error": raw_order_error,
            "source_event_clock_order": "quarter / clock desc / event No",
            "clock_sorted_diagnostic": True,
            "by_start": dict(Counter(x["source"] for x in sample)),
            "excluded_clock_anomalies": len(issues),
            "largest_clock_inversion_s": max((i["seconds"] for i in issues), default=0),
            "clock_anomaly_examples": issues[:8],
            "chronologically_complete": len(issues) == 0 and raw_order_error is None,
            "mean_by_start": {
                c: round(sum(x["seconds"] for x in sample if x["source"] == c) /
                         sum(x["source"] == c for x in sample), 2)
                for c in ("dreb", "steal", "oreb") if any(x["source"] == c for x in sample)},
            "status": "diagnostic_reordered" if raw_order_error else ("diagnostic_clock_gaps" if issues else "diagnostic_only"),
            "publishable": False}

def audit_snapshot(game, raw):
    """Recheck the latest fixed BOX without modifying the defense cache."""
    from scripts.update_defense import normalize_game, now_jst
    latest = normalize_game(raw, game, now_jst())
    changes = {}
    for side in ("home", "away"):
        if latest[side+"_id"] != game[side+"_id"]:
            raise ValueError("Official team ID changed")
        for key in ("FGA", "FGM", "3PA", "3PM", "FTA", "FTM", "PTS"):
            before, after = game[side]["box"][key], latest[side]["box"][key]
            if before != after:
                changes[side+"_"+key] = [before, after]
    if changes:
        print("Official BOX revisions", game["game_id"], changes, flush=True)
    result = audit_game(latest, raw)
    result["box_revisions"] = changes
    result["box_fga"] = {side: latest[side]["box"]["FGA"] for side in ("home", "away")}
    if not result["interval_audit"]["box_ok"]:
        print("PBP/BOX mismatch", game["game_id"], result["clutch_clock_audit"]["scoring_reconstruction"]["shot_box_checks"], flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-games", type=int, default=3)
    parser.add_argument("--season", action="store_true", help="Audit every cached finished fixture")
    parser.add_argument("--output", default="data/tts-diagnostics.json")
    parser.add_argument("--current-box", action="store_true", help="Validate the fixed BOX from the same revision as the PBP")
    args = parser.parse_args()
    cache = json.loads((ROOT / "data/defense-games.json").read_text(encoding="utf-8"))
    # Prioritize the latest official finished games on each daily audit,
    # while covering all 26 clubs when possible. Prefer unseen clubs first.
    available = sorted(cache["games"].values(), key=lambda g: (g.get("date", ""), g["game_id"]), reverse=True)
    fixtures, seen = [], set()
    cap = len(available) if args.season else max(0, min(args.max_games, 26))
    while available and len(fixtures) < cap:
        best = max(range(len(available)), key=lambda i: (
            len({available[i]["home_abbr"], available[i]["away_abbr"]} - seen),
            -i))
        game = available.pop(best)
        fixtures.append(game)
        seen.update((game["home_abbr"], game["away_abbr"]))
    results = []
    for i, game in enumerate(fixtures):
        try:
            raw = fetch_v2(game["game_id"])
            if i == 0:
                for code in (84, 85, 14):
                    examples = [str(x.get("PlayText", ""))[:70] for x in raw["PlayByPlays"] if integer(x.get("ActionCD1")) == code]
                    print("PBP action", code, examples[:3], flush=True)
            results.append(audit_snapshot(game, raw) if args.current_box else audit_game(game, raw))
        except Exception as exc:
            print("Rejected", game["game_id"], str(exc)[:250], flush=True)
            results.append({"game_id": game["game_id"], "status": "rejected",
                            "error": str(exc)[:250], "publishable": False})
        if (i+1) % 16 == 0 or i+1 == len(fixtures):
            progress = coverage(fixtures[:i+1], results)
            print("TTS coverage", i+1, json.dumps({k:v for k,v in progress.items() if k != "clubs"}), flush=True)
        if i < len(fixtures) - 1:
            time.sleep(1.1)
    summary = coverage(fixtures, results)
    output = {"interval_coverage": summary, "schema": 1, "purpose": "non_publication_validation",
              "description": "Event-clock experimental sample only. Does not cover all shots or official impactmetrics TTS.",
              "sampled_clubs": sorted(seen),
              "games": results}
    target = ROOT / args.output
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("TTS clubs", json.dumps(summary["clubs"], ensure_ascii=False))
    print(json.dumps({"games": len(results), "rejected": sum(x["status"] == "rejected" for x in results),
                      "sampled_clubs": len(seen),
                      "clutch_clock_audits": [{"game_id": x["game_id"], **x["clutch_clock_audit"]}
                          for x in results[:16] if "clutch_clock_audit" in x]}, ensure_ascii=False))
    if any(x["status"] == "rejected" for x in results) or summary["reasons"].get("box_mismatch") or not results:
        raise SystemExit("Incomplete TTS audit. See diagnostics.")
if __name__ == "__main__":
    main()
