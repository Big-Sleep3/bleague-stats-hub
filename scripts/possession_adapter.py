"""Strict first-pass raw PBP adapter with ordinary free throws.
Diagnostic only: reject unsupported events rather than publish partial counts.
"""
if __package__:
    from .possession_core import possessions
else:
    from possession_core import possessions
import re
def _standalone_technical_context(rows, i, fouling_side, active):
    """Only accept observed same-team rebound, technical FT and resumption.

    Official examples: 506658 Q3 (miss), 506653 Q3 (player tech made),
    506647 Q2 (coach tech then shooting foul), Q3 (bench/coach tech
    after OREB, including offensive foul/turnover resumption).
    Points are included in the diagnostic possession, never a new one.
    """
    r=rows[i]
    period,clock=r.get("Period"),r.get("RestTime")
    if period is None or clock is None or "テクニカルファウル" not in str(r.get("PlayText","")):
        return False
    def code(x): return int(x["ActionCD1"])
    def side(x): return int(x.get("HomeAway") or 0)
    def same_period(x): return x.get("Period")==period
    def award(x):
        m=re.search(r"フリースローオンファウル([0-3])",str(x.get("PlayText","")))
        return int(m.group(1)) if m else None
    recipient=3-fouling_side
    team="home" if recipient==1 else "away"
    expected_rebounds=(9,18) if active is None else (10,19) if active==team else ()
    admin={11,12,14,15,16,84,85,86,87,88}
    before=None
    same_clock_retention_foul=False
    for x in reversed(rows[:i]):
        if not same_period(x):return False
        if code(x) in admin:continue
        # Allow a documented zero-FT foul against the rebound team.
        if code(x)==22 and side(x)==fouling_side and award(x)==0:
            same_clock_retention_foul |= x.get("RestTime")==clock
            continue
        before=x
        break
    # 506620 Q3: made FG by the fouling team, technical FT to the
    # inbounding opponent, then that opponent resumes with a shot.
    rebound_context=bool(before and code(before) in expected_rebounds and side(before)==recipient)
    made_context=bool(before and active is None and code(before) in (1,3,4)
                      and side(before)==fouling_side)
    # 506616 Q3: the made basket and a separate zero-FT foul drawn by
    # the scoring team are at the same clock. Require that team to resume.
    same_clock_retention = bool(before and active is None and same_clock_retention_foul
                                and code(before) in (1,3,4) and side(before)==recipient
                                and before.get("RestTime")==clock)
    # 506720 Q2: a zero-award offensive foul and the recorded turnover
    # end the fouling team's possession before the technical. Only recognize
    # this context if the FT recipient then demonstrably resumes play.
    post_offensive_foul_turnover = False
    if (before and active is None and code(before) in (13,17)
            and side(before)==fouling_side and before.get("RestTime")==clock):
        # The immediately preceding substantive event must be the matching foul.
        before_turnover = next((x for x in reversed(rows[:i])
                                if code(x) not in admin and x is not before), None)
        post_offensive_foul_turnover = bool(
            before_turnover and same_period(before_turnover)
            and code(before_turnover)==23 and side(before_turnover)==fouling_side
            and award(before_turnover)==0 and before_turnover.get("RestTime")==clock)
    if not (rebound_context or made_context or same_clock_retention or post_offensive_foul_turnover):
        return False
    following=(x for x in rows[i+1:] if code(x) not in admin)
    attempt=next(following,None)
    resume=next(following,None)
    if not (attempt and same_period(attempt) and attempt.get("RestTime")==clock
            and code(attempt) in (7,8) and side(attempt)==recipient
            and resume and same_period(resume)):
        return False
    if code(resume) in (1,2,3,4,5,6,13,17):
        return side(resume)==recipient
    if code(resume)==22 and side(resume)==fouling_side and award(resume) in (1,2,3):
        # Subsequent attempts remain subject to ordinary FT sequence checks.
        return True
    if code(resume)==23 and side(resume)==recipient and award(resume)==0:
        turnover=next(following,None)
        return bool(turnover and same_period(turnover) and code(turnover) in (13,17)
                    and side(turnover)==recipient and turnover.get("RestTime")==resume.get("RestTime"))
    return False

def _period_start_technical_context(rows, i, fouling_side, active):
    """506629 Q4: technical FT before period start, same recipient resumes.
    Require explicit adjacent period-end/start markers and the next live shot
    or turnover by the FT recipient. Do not guess the possession arrow.
    """
    r=rows[i]
    p,clock=r.get("Period"),r.get("RestTime")
    if active is not None or p not in (2,3,4) or clock not in ("10:00","10:0"):
        return False
    if "テクニカルファウル" not in str(r.get("PlayText","")):
        return False
    def code(x): return int(x["ActionCD1"])
    def side(x): return int(x.get("HomeAway") or 0)
    admin={11,12,14,15,16,84,85,86,87,88}
    before=next((x for x in reversed(rows[:i]) if code(x) not in admin),None)
    if not before or code(before)!=83 or before.get("Period")!=p-1:
        return False
    follow=(x for x in rows[i+1:] if code(x) not in admin)
    ft,marker,live=(next(follow,None) for _ in range(3))
    recipient=3-fouling_side
    return bool(ft and marker and live
        and all(x.get("Period")==p for x in (ft,marker,live))
        and code(ft) in (7,8) and side(ft)==recipient and ft.get("RestTime")==clock
        and code(marker)==82 and marker.get("RestTime")==clock
        and code(live) in (1,2,3,4,5,6,13,17) and side(live)==recipient)



def _nonpossession_technical_miss(rows,i,fouling_side,active):
    """506384 Q4: missed bench technical FT, opponent retains inbound.
    Restrict to a missed attempt; made technicals require separate point
    accounting and remain unsupported. Never invent a possession.
    """
    r=rows[i]
    p,clock=r.get("Period"),r.get("RestTime")
    if active is not None or p is None or clock is None or int(r["ActionCD1"])!=21:
        return False
    if "ベンチテクニカルファウル" not in str(r.get("PlayText","")):
        return False
    admin={11,12,14,15,16,84,85,86,87,88}
    def code(x):return int(x["ActionCD1"])
    def side(x):return int(x.get("HomeAway") or 0)
    recipient=3-fouling_side
    prev=next((x for x in reversed(rows[:i]) if code(x) not in admin),None)
    seq=(x for x in rows[i+1:] if code(x) not in admin)
    ft,resume=next(seq,None),next(seq,None)
    return bool(prev and ft and resume
                and all(x.get("Period")==p for x in (prev,ft,resume))
                and code(prev) in (1,3,4) and side(prev)==recipient
                and code(ft)==8 and side(ft)==recipient and ft.get("RestTime")==clock
                and code(resume) in (1,2,3,4,5,6,13,17) and side(resume)==fouling_side)

def _offsetting_player_technicals(rows, i):
    """506462 Q2: both opponents receive player technicals with zero FTs."""
    a=rows[i]
    if (int(a["ActionCD1"])!=91 or a.get("Period") is None or a.get("RestTime") is None
            or not a.get("PlayerID1") or int(a.get("HomeAway") or 0) not in (1,2)):
        return False
    def is_zero_tech(x):
        text=str(x.get("PlayText",""))
        return ("テクニカルファウル" in text
                and re.search(r"フリースローオンファウル0(?![0-9])",text) is not None)
    if not is_zero_tech(a) or i+1==len(rows):
        return False
    b=rows[i+1]
    return bool(int(b["ActionCD1"])==91 and b.get("Period")==a["Period"]
                and b.get("RestTime")==a["RestTime"]
                and int(b.get("HomeAway") or 0)==3-int(a["HomeAway"])
                and b.get("PlayerID1") and str(b["PlayerID1"])!=str(a["PlayerID1"])
                and is_zero_tech(b))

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
    nonpossession_technical=False
    paired_technical_index=None
    for i,r in enumerate(rows):
        if i==paired_technical_index:continue
        c=int(r["ActionCD1"])
        s={1:"home",2:"away"}.get(int(r.get("HomeAway") or 0))
        # Official PBP 506640, Q2 0:23: code 91 is a player technical,
        # awarded alongside two ordinary shooting FTs. Do not count a new POSS.
        if c in (20,21,91,92):
            if c==91 and not remaining and not technical and _offsetting_player_technicals(rows,i):
                paired_technical_index=i+1
                continue
            if c in (91,92) and "テクニカルファウル" not in str(r.get("PlayText","")):
                raise ValueError("Unverified player technical context")
            m=re.search(r"フリースローオンファウル([0-3])",str(r.get("PlayText","")))
            if not m or m.group(1)!="1" or technical or s not in ("home","away"):
                raise ValueError("Unsupported technical FT context")
            technical_side="away" if s=="home" else "home"
            if remaining:
                if retained:raise ValueError("Unsupported technical FT context")
                if technical_side!=ft_side:raise ValueError("Technical FT differs from pending offense")
            elif _nonpossession_technical_miss(rows,i,1 if s=="home" else 2,active):
                nonpossession_technical=True
            elif not (_standalone_technical_context(rows,i,1 if s=="home" else 2,active)
                      or _period_start_technical_context(rows,i,1 if s=="home" else 2,active)):
                raise ValueError("Unsupported technical FT context")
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
            if nonpossession_technical:
                if c!=8 or active is not None:raise ValueError("Invalid deadball technical miss")
                emit("deadball_technical_miss",s,technical_ft=True)
                nonpossession_technical=False
                technical=0
                continue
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
        # 506587 Q3: offensive flagrant foul is recorded before the
        # associated turnover, followed by two retained FTs to the opponent.
        # Do not interrupt/consume the pending FT award with that turnover.
        if remaining and retained and not technical and c==13 and s and s!=ft_side and i>0:
            prev=rows[i-1]
            if (int(prev["ActionCD1"])==93
                    and "フレグラントファウル" in str(prev.get("PlayText",""))
                    and re.search(r"フリースローオンファウル2",str(prev.get("PlayText","")))
                    and remaining==2
                    and prev.get("Period") is not None and prev.get("RestTime") is not None
                    and prev.get("Period")==r.get("Period") and prev.get("RestTime")==r.get("RestTime")
                    and int(prev.get("HomeAway") or 0)==int(r.get("HomeAway") or 0)
                    and prev.get("PlayerID1") and str(prev["PlayerID1"])==str(r.get("PlayerID1"))
                    and active in (None,s)):
                if active is None:emit("start",s)
                emit("turnover",s)
                active=None
                continue
        if (remaining or technical) and c in (1,2,3,4,5,6,9,10,18,19,13,17,83):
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
