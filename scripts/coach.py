#!/usr/bin/env python3
"""Adaptive Dale: read your practice history and tell Dale what to lean on next.

  coach.py plan [--dir .lowballer] [--top 3] [--preset startup-founder]
                                               # tactics Dale should use next + your progress line
  coach.py history [--dir .lowballer]          # every finished run
  coach.py reset --yes [--dir .lowballer]      # delete the history only (not the current session)

Reads only .lowballer/history.json, which holds finished runs. It never opens
session.json, so it can't print the budget or walk-away of a run in progress.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402


def tactic_stats(hist):
    stats = {t: {"id": t, "faced": 0, "countered": 0, "worked": 0} for t in lb.TACTICS}
    for e in lb.scored_runs(hist):
        for t in e.get("tactics", []):
            if t.get("id") not in stats:
                continue
            for k in ("faced", "countered", "worked"):
                stats[t["id"]][k] += int(t.get(k, 0) or 0)
    return stats


def recommend(hist, top=3):
    """Tactics that worked on the user most, then ones never faced, then the rest."""
    stats = tactic_stats(hist)
    order = {t: i for i, t in enumerate(lb.TACTICS)}

    def key(t):
        s = stats[t]
        if s["worked"]:
            return (0, -s["worked"] / max(s["faced"], 1), -s["worked"], order[t])
        if not s["faced"]:
            return (1, 0, 0, order[t])
        return (2, s["countered"] / max(s["faced"], 1), s["faced"], order[t])

    picks = sorted(lb.TACTICS, key=key)[:top]
    return [(t, stats[t]) for t in picks]


def why(s):
    if s["worked"]:
        return f"worked on you {s['worked']} of {s['faced']} time{'s' if s['faced'] != 1 else ''}"
    if not s["faced"]:
        return "never faced"
    return f"it didn't stop you {s['countered']} of {s['faced']}; least practiced lately"


def persona_leans(preset):
    """The tactics a preset's persona favours (tone only; never reads hidden numbers out)."""
    if not preset:
        return []
    import json
    p = lb.SKILL_DIR / "scenarios" / f"{preset}.json"
    if not p.exists():
        names = sorted(x.stem for x in (lb.SKILL_DIR / "scenarios").glob("*.json"))
        raise lb.LowballerError(f"No preset called {preset!r}. Presets: {', '.join(names)}.")
    leans = json.loads(p.read_text(encoding="utf-8")).get("leans_on") or []
    return [t for t in leans if t in lb.TACTICS]


def cmd_plan(a):
    leans = persona_leans(a.preset)
    if leans:
        print(f"Persona for {a.preset} also leans on: {', '.join(leans)} (mix with the plan below; still vary them).")
    hist = lb.load_history(a.dir)
    runs = lb.scored_runs(hist)
    if not runs:
        print("Coach plan: no finished runs yet, so every tactic is new to this user.")
        print("Lean on any varied mix; an anchor-drop opener is natural.")
        print("Recommended: " + ", ".join(t for t, _ in recommend(hist, a.top)) + " (all never faced)")
        return
    print(f"Coach plan from {len(runs)} finished run{'s' if len(runs) != 1 else ''}:")
    print(lb.progress_line(hist))
    print("Dale should lean on (use at least one in his first 3 messages, one tactic per round, no repeats in a row):")
    for i, (t, s) in enumerate(recommend(hist, a.top), 1):
        print(f"  {i}. {t}: {why(s)}")
    beaten = [s for s in tactic_stats(hist).values() if s["countered"] and not s["worked"]]
    if beaten:
        print("Never stopped you: " + ", ".join(f"{s['id']} ({s['countered']}/{s['faced']})" for s in beaten))


def cmd_history(a):
    hist = lb.load_history(a.dir)
    if not hist:
        print("No practice history yet. It fills in each time a negotiation ends.")
        return
    print(f"{len(hist)} finished run{'s' if len(hist) != 1 else ''} (stopped runs don't count toward progress):")
    for e in hist:
        tac = []
        for t in e.get("tactics", []):
            mark = "worked on you" if t.get("worked") else ("didn't stop you" if t.get("countered") else "no verdict")
            tac.append(f"{t.get('id')} {mark}")
        print(f"  #{e.get('run')}  {e.get('date') or 'no date'}  {e.get('scenario')}  {e.get('outcome')}  "
              f"{e.get('captured_percent')}% captured  [{'; '.join(tac)}]")
    line = lb.progress_line(hist)
    if line:
        print(line)


def cmd_reset(a):
    if not a.yes:
        raise lb.LowballerError("This deletes your practice history. Run again with --yes to confirm.")
    p = lb.history_path(a.dir)
    if p.exists():
        p.unlink()
        print(f"Deleted {p}. Your current session (if any) is untouched.")
    else:
        print("No history to delete.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="tactics Dale should lean on next, plus progress")
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--preset", help="preset being played, to show its persona's favourite tactics")
    sub.add_parser("history", help="list finished runs")
    r = sub.add_parser("reset", help="delete history.json (needs --yes)")
    r.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    try:
        if getattr(a, "top", 3) < 1 or getattr(a, "top", 3) > len(lb.TACTICS):
            raise lb.LowballerError(f"--top must be between 1 and {len(lb.TACTICS)}.")
        {"plan": cmd_plan, "history": cmd_history, "reset": cmd_reset}[a.cmd](a)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
