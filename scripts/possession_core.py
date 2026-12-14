"""Conservative normalized possession state machine. Not a raw-feed adapter."""
def possessions(events):
    result=[]
    side=None
    pending=False
    points=0
    def finish(e):
        nonlocal side,pending,points
        if side is None: raise ValueError("Unknown possession")
        result.append({"side":side,"end":e["id"],"points":points})
        side=None
        pending=False
        points=0
    for e in events:
        k=e["kind"]
        s=e.get("side")
        if k=="deadball_technical_miss":
            # A missed technical FT without a change in the other team's
            # inbound entitlement is not a possession and is not a rebound.
            if side is not None or s not in ("home","away") or e.get("technical_ft") is not True:
                raise ValueError("Invalid deadball technical miss")
            continue
        if k=="start":
            if side is not None or s not in ("home","away"):raise ValueError("Invalid start")
            side=s
        elif k in ("made","miss","turnover","ft_made","ft_miss","oreb"):
            if side is None or s!=side:raise ValueError("Offense mismatch")
            if k=="made":
                value=e.get("points",2)
                if value not in (2,3):raise ValueError("Invalid FG points")
                points+=value
                if e.get("and_one"):pending=True
                else:finish(e)
            elif k=="turnover":finish(e)
            elif k in ("ft_made","ft_miss"):
                if e.get("retains_ball"):
                    if k=="ft_made":points+=1
                    pending=False
                    continue
                if k=="ft_made":points+=1
                if e.get("last") and k=="ft_made":finish(e)
                elif e.get("last"):pending=True
            elif k=="miss":pending=True
            elif k=="oreb":
                if not pending:raise ValueError("Rebound without miss")
                pending=False
        elif k=="dreb":
            if not pending or side is None or s not in ("home","away") or s==side:raise ValueError("Invalid defensive rebound")
            finish(e)
        elif k=="period_end":
            if side is not None:finish(e)
        else:raise ValueError("Unknown event")
    if side is not None:raise ValueError("Incomplete possession")
    return result
