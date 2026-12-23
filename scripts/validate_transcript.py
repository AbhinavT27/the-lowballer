#!/usr/bin/env python3
"""Check a finished session against 15 rules. Exit 0 only if all pass.

  validate_transcript.py [--dir .lowballer]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402
import debrief  # noqa: E402

REQUIRED = ("title", "unit", "opening_offer", "budget", "walk_away", "current_offer", "rounds", "ended")


def checks(s):
    rounds = s.get("rounds", [])
    moves = [r for r in rounds if r.get("user") is not None]
    unit = s.get("unit")
    res = []

    def add(name, ok):
        res.append((name, bool(ok)))

    add("1 session has every required field", all(k in s for k in REQUIRED))
    add("2 unit is year or hour", unit in lb.UNITS)
    add("3 budget is above the opening offer", s["budget"] > s["opening_offer"])
    add("4 walk-away is at or above the budget", s["walk_away"] >= s["budget"])
    add("5 negotiation ended with a known outcome", s["ended"] and s.get("outcome") in ("accepted", "walked", "stopped"))
    add("6 rounds are numbered 1..n in order", [r["round"] for r in rounds] == list(range(1, len(rounds) + 1)))
    add("7 every round uses a catalog tactic", rounds and all(r["tactic"] in lb.TACTICS for r in rounds))
    add("8 every round has a user reply and a known lever", rounds and all(r.get("user") and r.get("lever") in lb.ALL_LEVERS for r in rounds))
    add("9 no offer ever exceeds the budget", all(r["offer"] <= s["budget"] for r in rounds) and s["current_offer"] <= s["budget"])
    chain = True
    for i, r in enumerate(rounds):
        nxt = rounds[i + 1]["offer"] if i + 1 < len(rounds) else s["current_offer"]
        chain &= (r["offer"] + (r["delta"] or 0) == nxt)
    add("10 each round's move equals the change in Dale's offer", chain)
    add("11 upward moves only come from real levers, at the catalog size or capped at the budget",
        all((r["delta"] or 0) <= 0 or (r["lever"] in lb.LEVERS and
            (r["delta"] == lb.LEVERS[r["lever"]][unit] or r["offer"] + r["delta"] == s["budget"])) for r in moves))
    add("12 downward moves only come from the user undercutting", all((r["delta"] or 0) >= 0 or r["lever"] == "undercut" for r in moves))
    ups = [r["lever"] for r in moves if (r["delta"] or 0) > 0]
    add("13 each lever moved the number at most once", len(ups) == len(set(ups)))
    add("14 Dale's messages never reveal the hidden budget or walk-away", all(not lb.leaks(r["dale"], s, offer=r["offer"]) for r in rounds))
    d = debrief.compute(s)
    add("15 debrief math is consistent (moves sum to the gain; gain + left on table = room)",
        d["movers_total"] == d["gained"] and d["gained"] + d["left_on_table"] == s["budget"] - s["opening_offer"])
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    a = ap.parse_args(argv)
    try:
        s = lb.load(a.dir)
        res = checks(s)
    except (lb.LowballerError, KeyError, TypeError) as e:
        print(f"FAIL: couldn't read the session ({e})")
        return 1
    for name, ok in res:
        print(("PASS " if ok else "FAIL ") + name)
    passed = sum(ok for _, ok in res)
    print(f"{passed}/{len(res)} checks passed")
    return 0 if passed == len(res) else 1


if __name__ == "__main__":
    sys.exit(main())
