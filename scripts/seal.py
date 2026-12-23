#!/usr/bin/env python3
"""Seal a negotiation before round 1.

  seal.py --preset new-grad
  seal.py --offer "$68,000" --role "junior data analyst" [--unit year|hour]
          [--city "Austin"] [--target 78000] [--walkaway 72000]

The hidden budget and walk-away go into .lowballer/session.json and are never printed.
--city, --target and --walkaway are YOUR numbers for a real offer (optional). They are
stored separately from Dale's hidden ones and only used for your call script.
Your practice history (.lowballer/history.json) is kept across rematches.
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


def user_numbers(offer, unit, city, target, walkaway):
    """Validate the user's own target and walk-away for a real offer."""
    out = {}
    if city is not None:
        city = city.strip()
        if not city:
            raise lb.LowballerError("--city is empty. Leave it out or give a city name.")
        if len(city) > 60:
            raise lb.LowballerError("Keep --city under 60 characters.")
        out["city"] = city
    t = w = None
    if target is not None:
        t = lb.parse_amount(target)
        lb.check_range(t, unit)
        if t <= offer:
            raise lb.LowballerError(f"Your target ({lb.money(t, unit)}) should be above the offer ({lb.money(offer, unit)}). "
                                    "It's the number you ask for, so aim higher than what's on the table.")
        out["target"] = t
    if walkaway is not None:
        w = lb.parse_amount(walkaway)
        lb.check_range(w, unit)
        if w < offer:
            raise lb.LowballerError(f"Your walk-away ({lb.money(w, unit)}) is below the offer you already have "
                                    f"({lb.money(offer, unit)}), so you'd take this offer as is. Use a number from the offer "
                                    "up to your target, or leave --walkaway out.")
        if t is not None and w > t:
            raise lb.LowballerError(f"Your walk-away ({lb.money(w, unit)}) is above your target ({lb.money(t, unit)}). "
                                    "The walk-away is the lowest number you'd accept, so it sits between the offer and your target.")
        out["walkaway"] = w
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--preset")
    g.add_argument("--offer")
    ap.add_argument("--role", default="")
    ap.add_argument("--unit", default="year")
    ap.add_argument("--city", help="your city, for the call script (with --offer)")
    ap.add_argument("--target", help="YOUR target number for a real offer (with --offer)")
    ap.add_argument("--walkaway", help="YOUR walk-away number for a real offer (with --offer)")
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    ap.add_argument("--seed", type=int, help="testing only")
    a = ap.parse_args(argv)
    rng = random.Random(a.seed) if a.seed is not None else random.SystemRandom()
    try:
        if a.preset and any(v is not None for v in (a.city, a.target, a.walkaway)):
            raise lb.LowballerError("--city, --target and --walkaway go with --offer (your real offer), not a preset.")
        s = from_preset(a.preset) if a.preset else from_offer(a.offer, a.role, a.unit, rng)
        mine = {} if a.preset else user_numbers(s["opening_offer"], s["unit"], a.city, a.target, a.walkaway)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    s.update({"current_offer": s["opening_offer"], "rounds": [], "ended": False,
              "outcome": None, "used_levers": [], "run_id": "%012x" % rng.getrandbits(48)})
    if mine:
        s["user_numbers"] = mine
    lb.save(a.dir, s)  # history.json sits beside session.json and is never touched here
    print(f"Sealed: {s['title']}")
    print(f"Opening offer on the table: {lb.money(s['opening_offer'], s['unit'])}")
    if mine:
        bits = [f"{label} {lb.money(mine[k], s['unit'])}" for k, label in (("target", "target"), ("walkaway", "walk-away"))
                if k in mine]
        if "city" in mine:
            bits.append(f"city {mine['city']}")
        print("Your own numbers (for your call script, not Dale's): " + ", ".join(bits) + ".")
    print("Dale's budget and walk-away are sealed. They stay hidden until the debrief.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
