"""Strict first-pass raw PBP adapter for games without free throws.
Diagnostic only: reject unsupported events rather than publish partial counts.
"""
from scripts.possession_core import possessions
def normalize(rows):
    events=[]
    active=None
    def emit(kind,side=None,**kw):
        events.append(dict(id=len(events),kind=kind,side=side,**kw))
    for r in rows:
        c=int(r["ActionCD1"])
        s={1:"home",2:"away"}.get(int(r.get("HomeAway") or 0))
        if c in (7,8):raise ValueError("FT sequence not supported yet")
        if c in (1,2,3,4,5,6,13,17):
            if not s:raise ValueError("Missing offense")
            if active is None:
                emit("start",s);active=s
            if active!=s:raise ValueError("Unexpected offense")
            if c in (1,3,4):
                emit("made",s,points=3 if c==1 else 2);active=None
            elif c in (13,17):
                emit("turnover",s);active=None
            else:emit("miss",s)
        elif c==10:emit("oreb",s)
        elif c==9:
            emit("dreb",s);active=None
        elif c==83:
            emit("period_end");active=None
    return events
def audit(rows,official_points):
    result=possessions(normalize(rows))
    points={s:sum(p["points"] for p in result if p["side"]==s) for s in ("home","away")}
    if points!=official_points:raise ValueError("Score reconciliation failed")
    return {"points":points,"possessions":{s:sum(p["side"]==s for p in result) for s in points},"publishable":False}
