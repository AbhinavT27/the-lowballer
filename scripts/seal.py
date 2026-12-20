#!/usr/bin/env python3
"""Seal a negotiation before round 1.

  seal.py --preset new-grad
  seal.py --offer "$68,000" --role "junior data analyst" [--unit year|hour]

The hidden budget and walk-away go into .lowballer/session.json and are never printed.
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402


def round_to(n, unit):
    step = 1000 if unit == "year" else 1
    return int(round(n / step) * step)


def from_preset(name):
    p = lb.SKILL_DIR / "scenarios" / f"{name}.json"
    if not p.exists():
        names = sorted(x.stem for x in (lb.SKILL_DIR / "scenarios").glob("*.json"))
        raise lb.LowballerError(f"No preset called {name!r}. Presets: {', '.join(names)}.")
    s = json.loads(p.read_text(encoding="utf-8"))
    s["mode"] = "preset"
    return s


def from_offer(offer_text, role, unit, rng):
    if unit not in lb.UNITS:
        raise lb.LowballerError("--unit must be year or hour.")
    offer = lb.parse_amount(offer_text)
    lb.check_range(offer, unit)
    role = (role or "").strip() or "the role in your offer"
    if len(role) > 120:
        raise lb.LowballerError("Keep the role under 120 characters.")
    budget = round_to(offer * rng.uniform(1.15, 1.30), unit)
    budget = max(budget, offer + (1000 if unit == "year" else 2))
    walk_away = round_to(budget * 1.07, unit)
    return {
        "id": "pasted-offer",
        "title": f"Your offer: {role}",
        "your_side": f"You have an offer of {lb.money(offer, unit)} for {role}.",
        "recruiter": "Dale, the recruiter or hiring manager on the other side",
        "unit": unit,
        "opening_offer": offer,
        "budget": budget,
        "walk_away": walk_away,
        "mode": "pasted",
        "notes": "Hidden budget sealed 15% to 30% above your pasted offer. Practice only.",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--preset")
    g.add_argument("--offer")
    ap.add_argument("--role", default="")
    ap.add_argument("--unit", default="year")
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    ap.add_argument("--seed", type=int, help="testing only")
    a = ap.parse_args(argv)
    rng = random.Random(a.seed) if a.seed is not None else random.SystemRandom()
    try:
        s = from_preset(a.preset) if a.preset else from_offer(a.offer, a.role, a.unit, rng)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    s.update({"current_offer": s["opening_offer"], "rounds": [], "ended": False,
              "outcome": None, "used_levers": []})
    lb.save(a.dir, s)
    print(f"Sealed: {s['title']}")
    print(f"Opening offer on the table: {lb.money(s['opening_offer'], s['unit'])}")
    print("Dale's budget and walk-away are sealed. They stay hidden until the debrief.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
