"""Full-game RTG candidate: exact clocks, all possessions, no shifted scoring.

Possessions belong to the lineup at their end. Keep these diagnostics out of
the public reference tiers and never combine them with stable-only samples.
"""
SIDES = ("home", "away")
SCOPE = "full_game_possession_end_rtg_candidate"


def full_game_ratings(pace, verified, comparison, official_points):
    if not pace or pace.get("publishable") is not False or not verified:
        raise ValueError("Missing exact full-game exposure")
    if not all(verified.get(k) is True for k in ("exact_box_match", "exact_period_match")):
        raise ValueError("Rotation clocks not exact")
    if not comparison or comparison.get("match") is not True:
        raise ValueError("Possession ending and scoring lineups differ")
    output = {}
    for side in SIDES:
        other = "away" if side == "home" else "home"
        moved = comparison["sides"][side]["gross_redistributed_points"]
        if moved != {"pts": 0, "opp_pts": 0}:
            raise ValueError("Scoring moved between lineups")
        score = {tuple(sorted(map(str, r["players"]))): (r["pts"], r["opp_pts"])
                 for r in verified["lineups"][side]}
        if len(score) != len(verified["lineups"][side]):
            raise ValueError("Duplicate scoring lineup")
        output[side] = []
        for row in pace["lineups"][side]:
            key = tuple(sorted(map(str, row["players"])))
            if key not in score:
                raise ValueError("Possession lineup lacks scoring evidence")
            pts, opp_pts = score.pop(key)
            off, defense = row["off_poss"], row["def_poss"]
            if (pts and not off) or (opp_pts and not defense):
                raise ValueError("Points without attributed possession")
            o = 100 * pts / off if off else None
            d = 100 * opp_pts / defense if defense else None
            output[side].append(dict(players=list(key), seconds=row["seconds"], pts=pts, opp_pts=opp_pts,
                                     off_poss=off, def_poss=defense, off_rtg=o, def_rtg=d,
                                     net_rtg=o-d if o is not None and d is not None else None))
        if any(a or b for a, b in score.values()):
            raise ValueError("Unattributed scoring lineup")
        for field, expected in (
            ("pts", official_points[side]), ("opp_pts", official_points[other]),
            ("off_poss", pace["possessions"][side]), ("def_poss", pace["possessions"][other]),
            ("seconds", pace["duration_seconds"]),
        ):
            if sum(row[field] for row in output[side]) != expected:
                raise ValueError(f"Full-game {field} does not reconcile")
    return dict(game_id=pace["game_id"], clubs=pace["clubs"], scope=SCOPE, publishable=False, lineups=output)
