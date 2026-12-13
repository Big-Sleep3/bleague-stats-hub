"""Diagnostic snapshots in raw feed order; reject incomplete substitutions."""
def snapshots(rows,events):
    active={"home":set(),"away":set()}
    wanted={}
    for e in events:
        wanted.setdefault(e["source_index"],[]).append(e)
    result={}
    for i,r in enumerate(rows):
        c=int(r["ActionCD1"])
        if c in (86,87):
            side={1:"home",2:"away"}.get(int(r.get("HomeAway") or 0))
            player=r.get("PlayerID1")
            if side is None or not player:raise ValueError("Missing substitution identity")
            player=str(player)
            if c==86:
                if player in active[side]:raise ValueError("Duplicate player entry")
                active[side].add(player)
            else:
                if player not in active[side]:raise ValueError("Exit without entry")
                active[side].remove(player)
        for e in wanted.get(i,[]):
            if e["kind"]=="period_end" and not all(len(v)==5 for v in active.values()):
                raise ValueError("Incomplete period-end lineup")
            if any(len(v)!=5 for v in active.values()) or len(active["home"]|active["away"])!=10:
                raise ValueError("Incomplete event lineup")
            result[e["id"]]={s:sorted(v) for s,v in active.items()}
    if len(result)!=len(events):raise ValueError("Missing source event")
    return result
