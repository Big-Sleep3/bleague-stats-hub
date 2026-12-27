"""Full-game RTG candidate: exact clocks, all possessions, no shifted scoring.

Possessions belong to the lineup at their end. Keep these diagnostics out of
the public reference tiers and never combine them with stable-only samples.
"""
from collections import Counter

from lineup_pace_zero_clock import FT_SCOPE

from lineup_pace_near_clock import SCOPE as BALANCED_PACE_SCOPE, UNBALANCED_SCOPE as UNBALANCED_PACE_SCOPE

SIDES = ("home", "away")
SCOPE = "full_game_possession_end_rtg_candidate"
ONE_SECOND_SCOPE = "full_game_possession_end_rtg_one_second_clock_candidate"



def full_game_ratings(pace, verified, comparison, official_points):
    if not pace or pace.get("publishable") is not False or not verified:
        raise ValueError("Missing exact full-game exposure")
    if not all(verified.get(k) is True for k in ("exact_box_match", "exact_period_match")):
        raise ValueError("Rotation clocks not exact")
    return _build_ratings(pace, verified, comparison, official_points, SCOPE,
                          allow_zero_ft=pace.get("scope")==FT_SCOPE)


def one_second_full_game_ratings(pace, rotation, comparison, official_points):
    _validate_clock(pace, rotation)
    game = _build_ratings(pace, rotation, comparison, official_points, ONE_SECOND_SCOPE, allow_zero_ft=True)
    return dict(game, clock_evidence_scope=pace["scope"], player_clock_tolerance_seconds=1)


def _validate_clock(pace, rotation):
    """Permit only independently audited <=1s per player, per period AND game."""
    if not pace or not rotation or pace.get("publishable") is not False or rotation.get("publishable") is not False:
        raise ValueError("Missing one-second clock evidence")
    if (pace.get("scope") not in (BALANCED_PACE_SCOPE, UNBALANCED_PACE_SCOPE)
            or rotation.get("clock_basis") != "unmodified_official_pbp_integer_clock"
            or rotation.get("exact_period_match") is not False
            or pace["game_id"] != str(rotation["game_id"]) or pace["clubs"] != rotation["clubs"]):
        raise ValueError("Invalid one-second clock provenance")
    period_deltas = rotation["period_seconds_delta"]
    game_deltas = rotation["seconds_delta"]
    if set(period_deltas) != set(SIDES) or set(game_deltas) != set(SIDES):
        raise ValueError("Missing player clock deltas")
    any_delta = False
    for side in SIDES:
        totals = Counter()
        for period, deltas in period_deltas[side].items():
            if type(period) is not int or not 1 <= period <= len(rotation["lengths"]) or not deltas:
                raise ValueError("Invalid period clock deltas")
            for player, delta in deltas.items():
                if type(delta) is not int or abs(delta) != 1:
                    raise ValueError("Player/period clock difference exceeds one second")
                totals[player] += delta
                any_delta = True
        totals = {p: d for p, d in totals.items() if d}
        if any(type(d) is not int or abs(d) != 1 for d in game_deltas[side].values()) or totals != game_deltas[side]:
            raise ValueError("Player/game clock difference exceeds one second or does not reconcile")
    if not any_delta:
        raise ValueError("No one-second clock differences")



def single_club_ratings(pace, rotation, comparison, official_points):
    """Separate reference when only the opponent changed at a scoring event."""
    from lineup_pace_reference import SCOPE as EXACT_PACE
    if (not pace or not rotation or not comparison or comparison.get("publishable") is not False
            or comparison.get("match") is not False or pace.get("publishable") is not False
            or str(rotation["game_id"]) != pace["game_id"] or rotation["clubs"] != pace["clubs"]):
        raise ValueError("Missing single-club provenance")
    exact = pace["scope"] in (EXACT_PACE, FT_SCOPE)
    if exact:
        if rotation.get("exact_box_match") is not True or rotation.get("exact_period_match") is not True:
            raise ValueError("Invalid exact exposure")
    else:
        _validate_clock(pace, rotation)
    sides = comparison["sides"]
    clean = [s for s in SIDES if sides[s]["differences"] == [] and sides[s]["affected_lineups"] == 0
             and sides[s]["displaced_scoring_events"] == sides[s]["affected_possessions"] == 0
             and sides[s]["gross_redistributed_points"] == {"pts":0,"opp_pts":0}]
    if len(clean) != 1:
        raise ValueError("No unique unaffected side")
    other = sides["away" if clean[0]=="home" else "home"]
    if not other["differences"] or not other["displaced_scoring_events"]:
        raise ValueError("Missing opponent displacement")
    return _build_ratings(pace, rotation, comparison, official_points,
                          "single_club_exact" if exact else "single_club_one_second",
                          allow_zero_ft=pace["scope"] != EXACT_PACE, only=clean[0])


def _build_ratings(pace, verified, comparison, official_points, scope, *, allow_zero_ft=False, only=None):
    if only is None and (not comparison or comparison.get("match") is not True):
        raise ValueError("Possession ending and scoring lineups differ")
    output = {}
    for side in ((only,) if only else SIDES):
        other = "away" if side == "home" else "home"
        moved = comparison["sides"][side]["gross_redistributed_points"]
        if moved != {"pts": 0, "opp_pts": 0}:
            raise ValueError("Scoring moved between lineups")
        score = {tuple(sorted(map(str, r["players"]))): (r["pts"], r["opp_pts"], r["seconds"])
                 for r in verified["lineups"][side]}
        if len(score) != len(verified["lineups"][side]):
            raise ValueError("Duplicate scoring lineup")
        output[side] = []
        used = set()
        for row in pace["lineups"][side]:
            key = tuple(sorted(map(str, row["players"])))
            if len(set(key)) != 5 or len(key) != 5 or key in used:
                raise ValueError("Duplicate or invalid five")
            used.add(key)
            if key not in score:
                raise ValueError("Possession lineup lacks scoring evidence")
            pts, opp_pts, seconds = score.pop(key)
            if seconds != row["seconds"]:
                raise ValueError("Clock exposure mismatch for lineup")
            off, defense = row["off_poss"], row["def_poss"]
            zero_ft = row.get("zero_clock_ft_endings", 0)
            if seconds == 0:
                if not allow_zero_ft or type(zero_ft) is not int or zero_ft <= 0 or zero_ft != off+defense:
                    raise ValueError("Unverified zero clock possession")
            elif zero_ft:
                raise ValueError("Zero-clock FT bucket has positive elapsed time")
            if (pts and not off) or (opp_pts and not defense):
                raise ValueError("Points without attributed possession")
            o = 100 * pts / off if off and seconds else None
            d = 100 * opp_pts / defense if defense and seconds else None
            output[side].append(dict(players=list(key), seconds=row["seconds"], pts=pts, opp_pts=opp_pts,
                                     off_poss=off, def_poss=defense, zero_clock_ft_endings=zero_ft,
                                     off_rtg=o, def_rtg=d,
                                     net_rtg=o-d if o is not None and d is not None else None))
        if any(a or b or c for a, b, c in score.values()):
            raise ValueError("Unattributed scoring lineup")
        for field, expected in (
            ("pts", official_points[side]), ("opp_pts", official_points[other]),
            ("off_poss", pace["possessions"][side]), ("def_poss", pace["possessions"][other]),
            ("seconds", pace["duration_seconds"]),
        ):
            if sum(row[field] for row in output[side]) != expected:
                raise ValueError(f"Full-game {field} does not reconcile")
    return dict(game_id=pace["game_id"], clubs=pace["clubs"], scope=scope, publishable=False, lineups=output,
                has_zero_clock_ft=any(r["zero_clock_ft_endings"] for rows in output.values() for r in rows))
