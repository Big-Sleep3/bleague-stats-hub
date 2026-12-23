"""Recover reference-only quarters without carrying forward a broken rotation."""
from collections import Counter
import re

from lineup_adapter import normalize
from lineup_clean_periods import SIDES, SCOPE, box_period_checks, clean_period_reference
from lineup_core import reconstruct
from lineup_sample_aggregate import add_counts, checked_row, new_counts, rate_row
from rotation_core import rotation
from tts_probe import clock_seconds, integer, team_side


def opening_five(live, box, side, length):
    """Use each player's first IN/OUT and the independent BOX minutes."""
    first = {}
    for row in sorted(live, key=lambda r: (-clock_seconds(r["RestTime"]), integer(r["No"]))):
        code = integer(row["ActionCD1"])
        if code not in (86, 87) or team_side(row) != side:
            continue
        pid = str(row.get("PlayerID1") or "")
        if pid not in box:
            raise ValueError("Substitution absent from period BOX")
        first.setdefault(pid, code)
    required = {p for p, code in first.items() if code == 87}
    required |= {p for p, (secs, _) in box.items() if p not in first and abs(secs-length) <= 1}
    optional = {p for p, (secs, _) in box.items() if p not in first and 1 < secs < length-1}
    if optional or len(required) != 5:
        raise ValueError("Opening five not independently identified")
    return sorted(required)


def isolated_quarter(game, raw, period):
    length = 600 if period <= 4 else 300
    rows = [r for r in raw["PlayByPlays"] if integer(r["Period"]) == period]
    starts = [i for i, r in enumerate(rows) if integer(r["ActionCD1"]) == 82]
    if len(starts) != 1:
        raise ValueError("Missing unique period start")
    start = starts[0]
    if clock_seconds(rows[start]["RestTime"]) != length or any(
        integer(r["ActionCD1"]) not in (86, 87) or clock_seconds(r["RestTime"]) != length
        for r in rows[:start]
    ):
        raise ValueError("Unexpected events before period start")
    box = {}
    starters = {}
    for side in SIDES:
        players = {}
        for r in raw[side.title()+"Boxscores"]:
            if integer(r["PeriodCategory"]) != period or integer(r["Category"]) != 1:
                continue
            pid = str(r.get("PlayerID") or "")
            seconds = 0 if r["PlayTime"] == "DNP" else clock_seconds(r["PlayTime"])
            raw_pm = r["PLUSMINUS"]
            if not re.fullmatch(r"-?\d+", str(raw_pm)):
                raise ValueError("Missing signed period BOX plus/minus")
            pm = int(raw_pm)
            if not pid or pid in players or seconds is None or not 0 <= seconds <= length:
                raise ValueError("Invalid period BOX player time")
            players[pid] = (seconds, pm)
        if not players or abs(sum(sec for sec, _ in players.values())-5*length) > len(players):
            raise ValueError("Invalid team period time")
        box[side] = players
        starters[side] = opening_five(rows[start:], players, side, length)
        # Documented period-opening substitutions must agree with the inferred five.
        before = [r for r in rows[:start] if team_side(r) == side]
        ids = [str(r.get("PlayerID1") or "") for r in before]
        if len(ids) != len(set(ids)) or any(
            pid not in players or (pid in starters[side]) != (integer(r["ActionCD1"]) == 86)
            for pid, r in zip(ids, before)
        ):
            raise ValueError("Period-opening substitutions disagree with BOX")
    if any(team_side(r) not in SIDES for r in rows[:start]):
        raise ValueError("Unknown period-opening substitution side")
    # Normalize this regulation quarter independently. Synthetic opening rows
    # represent the identified starters, never a repair to the original feed.
    if length != 600:
        raise ValueError("Isolated overtime is not supported")
    points, differences = box_period_checks(rows, raw, period)
    if differences:
        raise ValueError("Quarter BOX event mismatch: "+str(differences))
    live = [dict(r, Period=1) for r in rows[start:]]
    first = integer(live[0]["No"]) - 1
    initial = [dict(Period=1, No=first, RestTime="10:00", ActionCD1=86, HomeAway=n, PlayerID1=p)
               for n, side in enumerate(SIDES, 1) for p in starters[side]]
    local = dict(raw, PlayByPlays=initial+live)
    for side in SIDES:
        key = side.title()+"Boxscores"
        local[key] = [dict(r, PeriodCategory=1) for r in raw[key] if integer(r["PeriodCategory"]) == period]
    ordered_starters, events = normalize(local)
    expected = {s: {pid: sec for pid, (sec, _) in box[s].items()} for s in SIDES}
    rot = rotation(ordered_starters, events, [length], expected)
    if any(abs(v) > 1 for deltas in rot["seconds_delta"].values() for v in deltas.values()):
        raise ValueError("Isolated quarter player clock mismatch")
    actual = {s: {pid: sum(b-a for _, a, b in spans) for pid, spans in rot["intervals"][s].items()} for s in SIDES}
    lineups = reconstruct(ordered_starters, events, [length], actual, points)
    for side in SIDES:
        pm = Counter()
        for row in lineups[side]:
            for pid in row["players"]:
                pm[pid] += row["plus_minus"]
        if any(pm[pid] != val for pid, (_, val) in box[side].items()):
            raise ValueError("Isolated quarter player plus/minus mismatch")
    clubs = {s: game[s+"_abbr"] for s in SIDES}
    gid = str(game["game_id"])
    local_game = dict(game, **{s: dict(game[s], box=dict(game[s]["box"], PTS=points[s])) for s in SIDES})
    ref = dict(game_id=gid, clubs=clubs, lineups=lineups, publishable=False,
               clock_basis="unmodified_official_pbp_integer_clock", scope="isolated_quarter_box_clock_reference")
    result = clean_period_reference(local_game, local, ref)
    if len(result["accepted"]) != 1:
        raise ValueError("Isolated quarter possessions not reconciled: "+str(result["excluded"]))
    return result, rot["seconds_delta"], lineups


def isolated_quarters_reference(game, raw):
    gid = str(game["game_id"])
    if str(raw["Game"]["ScheduleKey"]) != gid:
        raise ValueError("Game identity mismatch")
    periods = [integer(r["Period"]) for r in raw["PlayByPlays"]]
    if not periods or None in periods or periods != sorted(periods) or set(periods) != set(range(1, max(periods)+1)):
        raise ValueError("Invalid game period inventory")
    accepted, excluded = [], [dict(period=1, reason="outside_isolated_later_quarter_scope")]
    counts = {side: {} for side in SIDES}
    for period in range(2, max(periods)+1):
        try:
            result, deltas, _ = isolated_quarter(game, raw, period)
            checked = {side: [checked_row(row) for row in result["lineups"][side]] for side in SIDES}
        except (ValueError, KeyError, TypeError) as err:
            excluded.append(dict(period=period, reason=str(err)))
            continue
        accepted.append(dict(result["accepted"][0], period=period, clock_delta_seconds=deltas))
        for side in SIDES:
            for players, values in checked[side]:
                add_counts(counts[side].setdefault(players, new_counts()), values)
    lineups = {s: [dict(players=list(p), **c, **rate_row(c)) for p, c in sorted(counts[s].items())] for s in SIDES}
    return dict(game_id=gid, clubs={s: game[s+"_abbr"] for s in SIDES}, publishable=False,
                scope=SCOPE, clock_scope="isolated_quarter_box_clock_reference", accepted=accepted, excluded=excluded,
                lineups=lineups, total=sum(q["total"] for q in accepted), included=sum(q["included"] for q in accepted))
