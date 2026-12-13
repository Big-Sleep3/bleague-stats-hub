"""Strict lineup reconstruction core. Input events must be normalized and independently verified.
Not an official feed adapter; no production statistics are published by this module.
"""
from collections import defaultdict, Counter

def reconstruct(starters, events, period_lengths, official_seconds, official_points):
    sides = ("home", "away")
    active = {s: set(starters[s]) for s in sides}
    if any(len(active[s]) != 5 for s in sides) or active["home"] & active["away"]:
        raise ValueError("Invalid starters")
    rows = {s: defaultdict(lambda: dict(seconds=0, pts=0, opp_pts=0)) for s in sides}
    minutes = {s: Counter() for s in sides}
    scores = Counter()
    def accrue(dt):
        if dt < 0:
            raise ValueError("Clock regression")
        for s in sides:
            rows[s][tuple(sorted(active[s]))]["seconds"] += dt
            for p in active[s]:
                minutes[s][p] += dt
    period = 1
    clock = period_lengths[0]
    for e in events:
        p, t = e["period"], e["clock"]
        if p == period + 1 and p <= len(period_lengths):
            accrue(clock)
            period, clock = p, period_lengths[p-1]
        if p != period or not isinstance(t, int) or not 0 <= t <= clock:
            raise ValueError("Invalid event chronology")
        accrue(clock-t)
        clock = t
        kind = e["kind"]
        if kind == "sub":
            s = e["side"]
            out, inc = set(e["out"]), set(e["in"])
            if not out or len(out) != len(inc) or not out <= active[s] or inc & active[s]:
                raise ValueError("Invalid substitution")
            active[s] = (active[s]-out)|inc
            if len(active[s]) != 5 or active["home"] & active["away"]:
                raise ValueError("Invalid on-court lineup")
        elif kind == "score":
            s, points = e["side"], e["points"]
            if points not in (1,2,3) or e["player"] not in active[s]:
                raise ValueError("Invalid scoring event")
            scores[s] += points
            for side in sides:
                rows[side][tuple(sorted(active[side]))]["pts" if side == s else "opp_pts"] += points
        elif kind != "marker":
            raise ValueError("Unknown event")
    if period != len(period_lengths):
        raise ValueError("Incomplete game")
    accrue(clock)
    failures = []
    for s in sides:
        expected = Counter({p:t for p,t in official_seconds[s].items() if t})
        if minutes[s] != expected or scores[s] != official_points[s]:
            failures.append(f"Official BOX reconciliation failed: {s}; seconds_delta={dict((p, minutes[s][p]-expected[p]) for p in sorted(set(minutes[s])|set(expected)) if minutes[s][p]!=expected[p])}; points_actual={scores[s]}; points_expected={official_points[s]}")
        if sum(x["seconds"] for x in rows[s].values()) != sum(period_lengths):
            raise ValueError("Lineup duration mismatch")
    if failures:
        raise ValueError(" | ".join(failures))
    return {s:[dict(players=list(k), **v, plus_minus=v["pts"]-v["opp_pts"])
               for k,v in rows[s].items() if v["seconds"] or v["pts"] or v["opp_pts"]] for s in sides}
