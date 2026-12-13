"""Rotation-only reconstruction from normalized official events; no publication."""
from collections import defaultdict, Counter

def rotation(starters, events, lengths, official_seconds):
    active={s:set(starters[s]) for s in ("home","away")}
    intervals={s:defaultdict(list) for s in active}
    totals={s:Counter() for s in active}
    period,clock=1,lengths[0]
    def accrue(end):
        if not 0<=end<=clock:
            raise ValueError("Clock regression")
        for s,players in active.items():
            if len(players)!=5:
                raise ValueError("Invalid lineup")
            for player in players:
                if clock>end:
                    start,stop=lengths[period-1]-clock,lengths[period-1]-end
                    spans=intervals[s][player]
                    if spans and spans[-1][0]==period and spans[-1][2]==start:
                        spans[-1][2]=stop
                    else:
                        spans.append([period,start,stop])
                    totals[s][player]+=stop-start
    for e in events:
        p,t=e["period"],e["clock"]
        if p==period+1 and p<=len(lengths):
            accrue(0)
            period,clock=p,lengths[p-1]
        if p!=period:
            raise ValueError("Invalid period")
        accrue(t)
        clock=t
        if e["kind"]=="sub":
            s=e["side"]
            out,inc=set(e["out"]),set(e["in"])
            if not out or len(out)!=len(inc) or not out<=active[s] or inc&active[s]:
                raise ValueError("Invalid substitution")
            active[s]=(active[s]-out)|inc
        if active["home"]&active["away"]:
            raise ValueError("Player on both teams")
    if period!=len(lengths):
        raise ValueError("Incomplete game")
    accrue(0)
    deltas={s:{p:totals[s][p]-official_seconds[s].get(p,0)
               for p in set(totals[s])|set(official_seconds[s])
               if totals[s][p]!=official_seconds[s].get(p,0)} for s in active}
    for s in active:
        if sum(totals[s].values())!=5*sum(lengths):
            raise ValueError("Team duration mismatch")
    return {"intervals":{s:dict(v) for s,v in intervals.items()},
            "seconds_delta":deltas,"exact_box_match":not any(deltas.values())}

def minute_bins(spans,lengths):
    """Seconds on court per minute, indexed by period then elapsed minute."""
    bins=[[0]*((n+59)//60) for n in lengths]
    for p,start,end in spans:
        if not 1<=p<=len(lengths) or not 0<=start<end<=lengths[p-1]:
            raise ValueError("Invalid interval")
        for i in range(start//60,(end-1)//60+1):
            bins[p-1][i]+=min(end,(i+1)*60)-max(start,i*60)
            if bins[p-1][i]>60:
                raise ValueError("Overlapping intervals")
    return bins
