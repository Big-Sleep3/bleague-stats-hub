"""Read-only official feed discovery. Never publishes lineup statistics."""
import argparse
import json
from collections import Counter
from tts_probe import ROOT, fetch_v2, integer

def inspect(raw):
    events = raw.get("PlayByPlays", [])
    groups = {}
    for e in events:
        code = str(e.get("ActionCD1"))
        g = groups.setdefault(code, {"count": 0, "examples": []})
        g["count"] += 1
        if len(g["examples"]) < 3:
            g["examples"].append(e)
    return {"top_level": {k: {"type": type(v).__name__, "sample": v[:2] if isinstance(v,list) else v if isinstance(v,dict) else None} for k,v in raw.items() if k != "PlayByPlays"},
            "event_fields": dict(Counter(k for e in events for k in e)),
            "actions": groups, "publishable": False}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--game-id")
    args = p.parse_args()
    games = json.loads((ROOT/"data/defense-games.json").read_text())["games"]
    game = next((g for g in games.values() if str(g["game_id"]) == args.game_id), None) if args.game_id else max(games.values(), key=lambda g:(g.get("date",""),str(g["game_id"])))
    if not game:
        raise ValueError("Unknown game")
    raw = fetch_v2(game["game_id"])
    if integer((raw.get("Game") or {}).get("ScheduleKey")) != int(game["game_id"]):
        raise ValueError("Game identity mismatch")
    print(json.dumps({"game_id":game["game_id"], **inspect(raw)},ensure_ascii=False,indent=2))
if __name__ == "__main__":
    main()
