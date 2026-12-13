"""Conservative normalized possession state machine. Not a raw-feed adapter."""
def possessions(events):
    result=[]
    side=None
    pending=False
    def finish(e):
        nonlocal side,pending
        if side is None: raise ValueError("Unknown possession")
        result.append({"side":side,"end":e["id"]})
        side=None
        pending=False
    for e in events:
        k=e["kind"]
        s=e.get("side")
        if k=="start":
            if side is not None or s not in ("home","away"):raise ValueError("Invalid start")
            side=s
        elif k in ("made","miss","turnover","ft_made","ft_miss","oreb"):
            if side is None or s!=side:raise ValueError("Offense mismatch")
            if k=="made":
                if e.get("and_one"):pending=True
                else:finish(e)
            elif k=="turnover":finish(e)
            elif k in ("ft_made","ft_miss"):
                if e.get("retains_ball"):continue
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
