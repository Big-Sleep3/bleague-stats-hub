"""Strict first-pass raw PBP adapter with ordinary free throws.
Diagnostic only: reject unsupported events rather than publish partial counts.
"""
if __package__:
    from .possession_core import possessions
else:
    from possession_core import possessions
import re
def normalize(rows):
    events=[]
    active=None
    def emit(kind,side=None,**kw):
        events.append(dict(id=len(events),kind=kind,side=side,source_index=i,source_no=r.get('No'),period=r.get('Period'),clock=r.get('RestTime'),**kw))
    remaining=0
    ft_side=None
    retained=False
    technical=0
    technical_side=None
    for i,r in enumerate(rows):
        c=int(r["ActionCD1"])
        s={1:"home",2:"away"}.get(int(r.get("HomeAway") or 0))
        # Official PBP 506640, Q2 0:23: code 91 is a player technical,
        # awarded alongside two ordinary shooting FTs. Do not count a new POSS.
        if c in (20,21,91):
            if c==91 and "テクニカルファウル" not in str(r.get("PlayText","")):
                raise ValueError("Unverified code 91 context")
            m=re.search(r"フリースローオンファウル([0-3])",str(r.get("PlayText","")))
            if not m or m.group(1)!="1" or technical or not remaining or retained or s not in ("home","away"):
                raise ValueError("Unsupported technical FT context")
            technical_side="away" if s=="home" else "home"
            if technical_side!=ft_side:raise ValueError("Technical FT differs from pending offense")
            technical=1
            continue
        if c in (22,23,24,25,93,94):
            m=re.search(r"フリースローオンファウル([0-3])",str(r.get("PlayText","")))
            if not m:raise ValueError("Unknown foul award")
            n=int(m.group(1))
            if n:
                if c not in (22,93,94) or remaining:raise ValueError("Unsupported foul sequence")
                if s not in ('home','away'):raise ValueError('Missing foul side')
                ft_side='away' if s=='home' else 'home'
                retained=c in (93,94)
                remaining=n
            continue
        if c in (7,8) and technical:
            if s!=technical_side:raise ValueError('Technical FT shooter mismatch')
            if active is None:emit('start',s);active=s
            if active!=s:raise ValueError('Technical FT offense mismatch')
            emit('ft_made' if c==7 else 'ft_miss',s,last=False,retains_ball=True,technical_ft=True)
            technical=0
            continue
        if c in (7,8):
            if not remaining or not s:raise ValueError(f"Unpaired FT: row={r}, previous={rows[max(0,i-8):i]}")
            if s!=ft_side:raise ValueError("FT shooter side differs from foul award")
            if active is None:
                emit("start",s);active=s
            if active!=s:raise ValueError("FT offense mismatch")
            remaining-=1
            emit("ft_made" if c==7 else "ft_miss",s,last=remaining==0,retains_ball=retained)
            if c==7 and not remaining and not retained:active=None
            continue
        if remaining and c in (1,2,3,4,5,6,9,10,18,19,13,17,83):
            raise ValueError("Interrupted FT sequence")
        if c in (1,2,3,4,5,6,13,17):
            if not s:raise ValueError("Missing offense")
            if active is None:
                emit("start",s);active=s
            if active!=s:raise ValueError(f"Unexpected offense: active={active}, row={r}, previous={rows[max(0,i-5):i]}")
            if c in (1,3,4):
                following=[]
                for nxt in rows[i+1:]:
                    if nxt.get('Period')!=r.get('Period') or nxt.get('RestTime')!=r.get('RestTime'):break
                    if int(nxt['ActionCD1']) in (12,15,84,85,86,87):continue
                    following=[nxt];break
                and_one=bool(following and int(following[0]["ActionCD1"]) in (22,93,94) and following[0].get("RestTime")==r.get("RestTime") and following[0].get("Period")==r.get("Period") and int(following[0].get("HomeAway") or 0)==(2 if s=="home" else 1) and re.search(r"フリースローオンファウル1",str(following[0].get("PlayText",""))))
                emit("made",s,points=3 if c==1 else 2,and_one=and_one)
                if not and_one:active=None
            elif c in (13,17):
                emit("turnover",s);active=None
            else:emit("miss",s)
        elif c in (10,19):emit("oreb",s)
        elif c in (9,18):
            emit("dreb",s);active=None
        elif c==83:
            emit("period_end");active=None
    if remaining or technical:raise ValueError('Incomplete FT sequence')
    return events
def audit(rows,official_points):
    result=possessions(normalize(rows))
    points={s:sum(p["points"] for p in result if p["side"]==s) for s in ("home","away")}
    if points!=official_points:raise ValueError("Score reconciliation failed")
    return {"points":points,"possessions":{s:sum(p["side"]==s for p in result) for s in points},"publishable":False}
