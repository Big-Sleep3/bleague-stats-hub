"""Candidate official PBP adapter. No publication until independent BOX validation."""
from itertools import groupby
from tts_probe import integer, clock_seconds, team_side

def normalize(raw):
    events = raw["PlayByPlays"]
    def key(e):
        p,t,n = integer(e.get("Period")),clock_seconds(e.get("RestTime")),integer(e.get("No"))
        if None in (p,t,n):
            raise ValueError("Missing chronology")
        return p,-t,n
    ordered = sorted(events,key=key)
    active = {"home":set(),"away":set()}
    starters = {}
    output = []
    made = {1:3,3:2,4:2,7:1}
    def batches():
        for (p,neg), group in groupby(ordered,key=lambda e:key(e)[:2]):
            pending=[]
            for _, same_no in groupby(group,key=key):
                rows=list(same_no)
                if any(integer(e.get("ActionCD1")) in made for e in rows):
                    if any(integer(e.get("ActionCD1")) in (86,87) for e in rows):
                        raise ValueError("Scoring and substitution share event number")
                    if pending:
                        yield (p,neg),pending
                        pending=[]
                    yield (p,neg),rows
                else:
                    pending.extend(rows)
            if pending:
                yield (p,neg),pending
    for (p,neg), group in batches():
        n = "same-clock batch"
        t = -neg
        group = list(group)
        subs = [e for e in group if integer(e.get("ActionCD1")) in (86,87)]
        scoring = [e for e in group if integer(e.get("ActionCD1")) in made]
        if subs and scoring:
            raise ValueError("Ambiguous substitution/scoring event order")
        for s in active:
            inc,out = [],[]
            for e in subs:
                if team_side(e) not in active or not e.get("PlayerID1"):
                    raise ValueError("Missing substitution identity")
                if team_side(e)==s:
                    (inc if integer(e["ActionCD1"])==86 else out).append(str(e["PlayerID1"]))
            if not inc and not out:
                continue
            if len(set(inc))!=len(inc) or len(set(out))!=len(out):
                raise ValueError("Duplicate substitution")
            if p==1 and t==600 and not active[s] and len(inc)==5 and not out:
                active[s]=set(inc)
                starters[s]=sorted(inc)
                continue
            # Validate ordered same-clock substitutions before collapsing
            # zero-duration reversals; scoring events already split batches.
            failure=f"Unpaired substitution at {p}/{t}/{n}; side={s}; active={sorted(active[s])}; in={inc}; out={out}"
            if len(inc)!=len(out):
                raise ValueError(failure)
            previous=set(active[s])
            current=set(previous)
            for e in subs:
                if team_side(e)!=s:
                    continue
                pid=str(e["PlayerID1"])
                if integer(e["ActionCD1"])==87:
                    if pid not in current:raise ValueError(failure)
                    current.remove(pid)
                else:
                    if pid in current:raise ValueError(failure)
                    current.add(pid)
            if len(current)!=5:
                raise ValueError(failure)
            active[s]=current
            net_out=sorted(previous-current)
            net_in=sorted(current-previous)
            if net_out:
                output.append(dict(period=p,clock=t,kind="sub",side=s,out=net_out,**{"in":net_in}))
        for e in scoring:
            s=team_side(e)
            player=str(e.get("PlayerID1"))
            if s not in active or player not in active[s]:
                raise ValueError("Scorer not on court")
            output.append(dict(period=p,clock=t,kind="score",side=s,player=player,points=made[integer(e["ActionCD1"])]))
        if any(integer(e.get("ActionCD1"))==83 for e in group):
            if t!=0 or any(len(v)!=5 for v in active.values()):
                raise ValueError("Invalid period end")
            output.append(dict(period=p,clock=t,kind="marker"))
    if set(starters)!=set(active):
        raise ValueError("Missing starting five")
    return starters,output
