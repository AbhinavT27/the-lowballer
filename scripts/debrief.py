#!/usr/bin/env python3
"""The reveal: hidden budget, money left on the table, tactics used, and which lines moved the number.

  debrief.py [--dir .lowballer] [--json debrief.json] [--date 2026-12-23]
  debrief.py --demo [--dir /tmp/somewhere]   # the bundled example run, no live chat needed

Every debrief also writes a printable call script to <dir>/call-script.md and
prints its path last. The run is added to <dir>/history.json (once).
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


def lever_table():
    rows = {}
    for line in (lb.SKILL_DIR / "tactics.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| `([a-z-]+)` \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", line)
        if m and m.group(1) in lb.LEVERS:
            rows[m.group(1)] = m.group(2).strip()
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
    verdicts = {t["id"]: t for t in lb.tactic_summary(s)}
    for r in s["rounds"]:
        if r["tactic"] not in [t["id"] for t in tactics]:
            v = verdicts.get(r["tactic"], {})
            tactics.append({"id": r["tactic"], "first_round": r["round"],
                            "countered": v.get("countered", 0), "worked": v.get("worked", 0)})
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


def verdict_text(t):
    """Plain verdict for a tactic: it worked on you, it didn't stop you, or nothing to say."""
    if t.get("worked"):
        return "it worked on you"
    if t.get("countered"):
        return "it didn't stop you"
    return ""


def opening_anchor(s, d):
    """(number, label) the call script tells the user to open at.

    Their own --target if given; else the highest number they asked for in their
    own lines, when it's above Dale's walk-away; else Dale's walk-away line.
    """
    u = d["unit"]
    mine = s.get("user_numbers") or {}
    if "target" in mine:
        return mine["target"], "your target"
    asked = [v for r in lb.round_moves(s) if r.get("user") and r["user"] != "(ended)"
             for v in lb.asked_amounts(r["user"], u)]
    top = max(asked, default=0)
    if top > d["walk_away"] and top <= lb.RANGES[u][1]:
        return int(round(top)), "the number you asked for"
    return d["walk_away"], "Dale's walk-away line from this run"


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
        verdict = verdict_text(t)
        verdict = f", {verdict}" if verdict else ""
        out.append(f"  - {info['name']} (round {t['first_round']}{verdict}). Counter: {info['counter']}")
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
    if d.get("progress"):
        out += ["", "Your progress: " + d["progress"]]
    return "\n".join(out)


def _one_line(text):
    return " ".join(str(text).split())


def call_script(s, d, date=None):
    """Printable Markdown call script with checkboxes, built from a finished session."""
    u = d["unit"]; m = lambda n: lb.money(n, u)  # noqa: E731
    tt, lt = tactic_table(), lever_table()
    mine = s.get("user_numbers") or {}
    city = mine.get("city")
    where = f" in {city}" if city else ""
    date = date or s.get("ended_on")
    out = [f"# Call script: {d['scenario']}", "",
           "From your practice run with The Lowballer" + (f" on {date}" if date else "") + ". Print it, keep it next to you on the call, tick the boxes.", "",
           "## The offer", "",
           f"- Scenario: {_one_line(s.get('your_side') or d['scenario'])}",
           f"- Offer on the table: **{m(d['opening_offer'])}**"]
    if city:
        out.append(f"- City: {city}")
    out += ["", "## Your numbers", ""]
    anchor, why = opening_anchor(s, d)
    if "target" in mine:
        out.append(f"- [ ] Target (say it first): **{m(mine['target'])}**")
        if "walkaway" in mine:
            out.append(f"- [ ] Walk-away (lowest you'll accept; below this, say no politely): **{m(mine['walkaway'])}**")
        else:
            out.append("- [ ] Walk-away: not set. Pick the lowest number you'd accept before the call and write it here: ________")
    elif "walkaway" in mine:
        out.append(f"- [ ] Walk-away (lowest you'll accept): **{m(mine['walkaway'])}**")
        out.append(f"- [ ] Open at: {m(anchor)} ({why}; practice only)")
        out.append("- [ ] Target: not set. Pick the number you'll ask for (above the offer) and write it here: ________")
    else:
        out += ["You didn't give your own target or walk-away. Practice anchors from this run "
                "(**practice only**: made-up game numbers, not market data for a real offer):", "",
                f"- [ ] Open at: {m(anchor)} ({why})",
                f"- [ ] Don't settle below Dale's hidden budget: {m(d['budget'])}",
                "- [ ] For a real offer, replace these with your own target and walk-away from real market data."]
    out += ["", "## Opening line", "",
            f"> \"Thank you, I'm excited about this. Based on market data for this role{where} "
            f"([name your source and range]), I'm looking for {m(anchor)}. Can we get there?\""]
    if "target" not in mine and why == "the number you asked for":
        out += ["", "_That's the number you asked for in practice. Check it against real market data before a real call._"]
    elif "target" not in mine:
        out += ["", "_That number is a practice anchor from this run. Swap in your own target for a real call._"]
    out += ["", "## Your lines that moved Dale (your own words)", ""]
    if d["movers"]:
        for mv in d["movers"]:
            out.append(f"- [ ] \"{_one_line(mv['line'])}\" ({mv['delta']:+,}, {mv['lever']})")
    else:
        out.append("- None this run. Use the counters below and the levers you haven't pulled.")
    out += ["", "## Tactics to expect, and your counter", ""]
    for t in d["tactics"]:
        info = tt.get(t["id"], {"name": t["id"], "counter": ""})
        verdict = verdict_text(t)
        out.append(f"- [ ] **{info['name']}**: {info['counter']}" + (f" _(In practice, {verdict}.)_" if verdict else ""))
    out += ["", "## Levers you haven't pulled yet", ""]
    if d["unused_levers"]:
        for lv in d["unused_levers"]:
            out.append(f"- [ ] `{lv}` (+{lb.LEVERS[lv][u]:,} in practice): {lt.get(lv, '')}")
    else:
        out.append("- You pulled every lever. Bring them all again.")
    out += ["", "## Before the call", "",
            "- [ ] Write your target and walk-away on paper. Say the target first.",
            "- [ ] Have one sourced market number ready (site, role, city, range).",
            "- [ ] Have one accomplishment with a number, tied to this job.",
            "- [ ] Don't share your current or past salary. Redirect to the role's market value.",
            "- [ ] If they give a deadline, ask for a specific, reasonable extension.",
            "- [ ] After you name a number, stop talking and wait.",
            "- [ ] Ask for the final offer in writing (base, sign-on, equity, start date).", ""]
    if d.get("progress"):
        out += [f"Practice so far: {d['progress']}", ""]
    out += ["---", "",
            "_This is practice, not advice for a specific real offer. Real budgets vary by company, market and role._", ""]
    return "\n".join(out)


DEMO_SESSION = lb.SKILL_DIR / "examples" / "demo-session.json"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    ap.add_argument("--json")
    ap.add_argument("--date", help="today's date, YYYY-MM-DD, for the history and call script (optional)")
    ap.add_argument("--demo", action="store_true",
                    help="debrief the bundled example run (examples/demo-session.json); history is not touched")
    a = ap.parse_args(argv)
    try:
        date = lb.check_date(a.date)
        if a.demo:
            if not DEMO_SESSION.exists():
                raise lb.LowballerError(f"Demo session missing at {DEMO_SESSION}.")
            s = json.loads(DEMO_SESSION.read_text(encoding="utf-8"))
        else:
            s = lb.load(a.dir)
        if not s["ended"]:
            raise lb.LowballerError("The negotiation hasn't ended. Run round.py end first, so the budget stays hidden until then.")
        d = compute(s)
        if not a.demo:
            hist = lb.record_history(a.dir, s, d["captured_percent"], date or s.get("ended_on"))
            if len(lb.scored_runs(hist)) >= 2:
                d["progress"] = lb.progress_line(hist)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    print(render(d))
    if a.json:
        Path(a.json).write_text(json.dumps(d, indent=2), encoding="utf-8")
    out = Path(a.dir) / "call-script.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(call_script(s, d, date), encoding="utf-8")
    print("")
    print(f"Export: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
