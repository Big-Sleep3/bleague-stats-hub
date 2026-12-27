"""Independent backwards check of explicit live-ball TTS intervals.

Uses the same official feed, not an independent clock source. No inferred
inbound times, public averages or writes to data/tts.json.
"""
from collections import Counter, defaultdict
import re


def reverse_audit(pbp, forward, box_ok, *, matched=None):
    """Classify every FGA once. Only count exact endpoint and time matches."""
    sides = {1: "home", 2: "away"}
    rows = []
    for r in pbp:
        stamp = str(r.get("RestTime"))
        if not re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]", stamp):
            raise ValueError("Invalid TTS clock")
        minutes, seconds = map(int, stamp.split(":"))
        q, n = int(r["Period"]), int(r["No"])
        clock = minutes * 60 + seconds
        if q < 1 or clock > (600 if q <= 4 else 300):
            raise ValueError("Out-of-period clock")
        rows.append((q, -clock, n, int(r.get("ActionCD1") or 0),
                     sides.get(int(r.get("HomeAway") or 0))))
    rows.sort(key=lambda x: x[:3])
    ids = Counter(x[2] for x in rows)
    # Ignore only simultaneous administrative records for ambiguity checks.
    admin = {11, 12, 15, 16, 86, 87}
    groups = defaultdict(list)
    for x in rows:
        if x[3] not in admin:
            groups[x[:2]].append(x[3])
    candidates = Counter((x["side"], x["start_no"], x["shot_no"], x["seconds"], x["source"])
                         for x in forward)
    reasons = {s: Counter() for s in sides.values()}
    examples = {}
    def classify(i):
        q, t, n, code, side = rows[i]
        if not box_ok:
            return "box_mismatch"
        if ids[n] != 1:
            return "duplicate_shot_no"
        if len(groups[q, t]) != 1:
            return "same_clock_shot"
        j = i - 1
        while j >= 0 and rows[j][3] in admin:
            j -= 1
        if j < 0 or rows[j][0] != q:
            return "period_start"
        _, start, key, action, owner = rows[j]
        if action in (1, 3, 4):
            return "made_fg_inbound"
        if action in (7, 8):
            return "free_throw"
        if action in (13, 17):
            return "turnover"
        if action not in (9, 10, 14):
            return "prior_action_" + str(action)
        if side != owner or ids[key] != 1:
            return "ambiguous_start"
        # A live-ball turnover and the opponent's steal often share a clock.
        # Require both records and no other control event at this timestamp.
        if action == 14:
            if sorted(groups[q, start]) != [13, 14]:
                return "unpaired_steal"
            k = j - 1
            while k >= 0 and rows[k][3] in admin:
                k -= 1
            if (k < 0 or rows[k][:2] != (q, start) or rows[k][3] != 13
                    or not rows[k][4] or rows[k][4] == owner):
                return "ambiguous_turnover"
        elif len(groups[q, start]) != 1:
            return "same_clock_start"
        elapsed = t - start
        if not 0 < elapsed <= (14 if action == 10 else 24):
            return "invalid_interval"
        source = {9: "dreb", 10: "oreb", 14: "steal"}[action]
        if candidates[side, key, n, elapsed, source] != 1:
            return "forward_disagreement"
        if matched is not None:
            matched.append((side, source, elapsed))
        return "matched_" + source

    for i, (q, t, n, action, side) in enumerate(rows):
        if action not in (1, 2, 3, 4, 5, 6):
            continue
        if side is None:
            raise ValueError("Unknown shooting side")
        reason = classify(i)
        reasons[side][reason] += 1
        examples.setdefault(reason, {"period": q, "remaining": -t, "shot_no": n})
    return {"by_side": reasons, "examples": examples, "box_ok": box_ok, "publishable": False}


def coverage(fixtures, results):
    clubs = defaultdict(lambda: {"offense": Counter(), "defense": Counter()})
    totals = Counter()
    accepted = set()
    for game, result in zip(fixtures, results, strict=True):
        if str(game["game_id"]) != str(result["game_id"]):
            raise ValueError("TTS fixture/result mismatch")
        audit = result.get("interval_audit")
        if audit and audit["box_ok"]:
            accepted.update((game["home_abbr"], game["away_abbr"]))
        for side, opponent in (("home", "away"), ("away", "home")):
            expected = result.get("box_fga", {}).get(side, game[side]["box"]["FGA"])
            counts = audit["by_side"][side] if audit else {"rejected_game": expected}
            if sum(counts.values()) != expected:
                raise ValueError("TTS audit does not account for all FGA")
            clubs[game[side+"_abbr"]]["offense"].update(counts)
            clubs[game[opponent+"_abbr"]]["defense"].update(counts)
            totals.update(counts)
    return {"clubs": dict(clubs), "clubs_with_box_match": len(accepted),
            "fga": sum(totals.values()), "reasons": dict(totals),
            "matched": sum(v for k, v in totals.items() if k.startswith("matched_")),
            "publishable": False}
