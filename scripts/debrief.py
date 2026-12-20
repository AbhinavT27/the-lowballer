#!/usr/bin/env python3
"""The reveal: hidden budget, money left on the table, tactics used, and which lines moved the number.

  debrief.py [--dir .lowballer] [--json debrief.json]
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402


def tactic_table():
    rows = {}
    for line in (lb.SKILL_DIR / "tactics.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| `([a-z-]+)` \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", line)
        if m and m.group(1) in lb.TACTICS:
            rows[m.group(1)] = {"name": m.group(2).strip(), "does": m.group(3).strip(), "counter": m.group(4).strip()}
    return rows


def compute(s):
    unit, opening, budget, final = s["unit"], s["opening_offer"], s["budget"], s["current_offer"]
    moves = lb.round_moves(s)
    room = budget - opening
    gained = final - opening
    movers = [{"round": r["round"], "line": r["user"], "lever": r["lever"], "delta": r["delta"]}
              for r in moves if r["delta"]]
    last = moves[-1]["round"] if moves else None
    flat = [{"round": r["round"], "line": r["user"], "lever": r["lever"],
             "why": "that lever was already used" if r["lever"] in lb.LEVERS else "no lever pulled"}
            for r in moves if not r["delta"]
            and not (r["round"] == last and r["lever"] == "none" and s["outcome"] in ("accepted", "walked"))
            and r["user"] != "(ended)"]
    tactics = []
    for r in s["rounds"]:
        if r["tactic"] not in [t["id"] for t in tactics]:
            tactics.append({"id": r["tactic"], "first_round": r["round"]})
    return {
        "scenario": s["title"], "unit": unit, "outcome": s["outcome"],
        "rounds": len(s["rounds"]), "opening_offer": opening, "final_offer": final,
        "budget": budget, "walk_away": s["walk_away"],
        "gained": gained, "left_on_table": budget - final,
        "captured_percent": round(100 * gained / room) if room else 0,
        "movers": movers, "movers_total": sum(m["delta"] for m in movers),
        "flat_lines": flat, "tactics": tactics,
        "unused_levers": [lv for lv in lb.LEVERS if lv not in s["used_levers"]],
    }


def render(d):
    u = d["unit"]; m = lambda n: lb.money(n, u)  # noqa: E731
    tt = tactic_table()
    out = ["THE REVEAL", "",
           f"Dale's hidden budget: {m(d['budget'])}   (walk-away line: {m(d['walk_away'])})",
           f"You went from {m(d['opening_offer'])} to {m(d['final_offer'])} in {d['rounds']} rounds ({d['outcome']}).",
           f"Left on the table: {m(d['left_on_table'])}. You captured {d['captured_percent']}% of the room.", "",
           "Tactics Dale used on you:"]
    for t in d["tactics"]:
        info = tt.get(t["id"], {"name": t["id"], "counter": ""})
        out.append(f"  - {info['name']} (round {t['first_round']}). Counter: {info['counter']}")
    out += ["", "Lines that moved the number:"]
    if d["movers"]:
        for mv in d["movers"]:
            out.append(f"  {mv['delta']:+,}  round {mv['round']} ({mv['lever']}): \"{mv['line']}\"")
        out.append(f"  = {d['movers_total']:+,} total, which matches {m(d['opening_offer'])} -> {m(d['final_offer'])}.")
    else:
        out.append("  None. Dale never had a reason to move.")
    if d["flat_lines"]:
        out += ["", "Lines that moved nothing:"]
        for f in d["flat_lines"]:
            out.append(f"  round {f['round']}: \"{f['line']}\"" + (f" ({f['why']})" if f["why"] else ""))
    if d["unused_levers"]:
        out += ["", "Levers you never pulled: " + ", ".join(
            f"{lv} (+{lb.LEVERS[lv][u]:,})" for lv in d["unused_levers"])]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    try:
        s = lb.load(a.dir)
        if not s["ended"]:
            raise lb.LowballerError("The negotiation hasn't ended. Run round.py end first, so the budget stays hidden until then.")
        d = compute(s)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    print(render(d))
    if a.json:
        Path(a.json).write_text(json.dumps(d, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
