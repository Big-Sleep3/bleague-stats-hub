"""Attribute normalized possession endings to explicit on-court snapshots.

This is an end-of-possession convention, not fractional possession allocation.
Reject missing or ambiguous snapshots rather than guessing substitutions.
"""
from collections import Counter
from scripts.possession_core import possessions

def attribute(events, snapshots):
    totals={"home":Counter(),"away":Counter()}
    for p in possessions(events):
        snap=snapshots.get(p["end"])
        if not snap or set(snap)!={"home","away"}:
            raise ValueError("Missing ending lineup")
        h,a=(tuple(sorted(snap[s])) for s in ("home","away"))
        if len(h)!=5 or len(a)!=5 or len(set(h+a))!=10:
            raise ValueError("Invalid ending lineup")
        for side,players in (("home",h),("away",a)):
            totals[side][(players,"off" if side==p["side"] else "def")]+=1
    return totals
