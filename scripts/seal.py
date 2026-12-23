#!/usr/bin/env python3
"""Seal a negotiation before round 1.

  seal.py --preset new-grad
  seal.py --offer "$68,000" --role "junior data analyst" [--unit year|hour]
          [--city "Austin"] [--target 78000] [--walkaway 72000]

The hidden budget and walk-away go into .lowballer/session.json and are never printed.
Every seal draws a fresh hidden budget, presets included (within the preset's
"budget_room", default 15% to 30% above the opening offer), so a rematch never
reuses numbers you saw in the last reveal. Last run's debrief.json is deleted and
its call-script.md is kept as call-script-<run>.md.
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


DEFAULT_ROOM = (0.15, 0.30)  # hidden budget sits this far above the opening offer
WALK_AWAY_ROOM = (0.04, 0.08)  # walk-away line sits a few % above the budget


def draw_numbers(offer, unit, rng, room=DEFAULT_ROOM):
    """A fresh hidden budget and walk-away, rounded like a real offer."""
    step = 1000 if unit == "year" else 1
    budget = round_to(offer * (1 + rng.uniform(*room)), unit)
    budget = max(budget, offer + (1000 if unit == "year" else 2))
    walk_away = round_to(budget * (1 + rng.uniform(*WALK_AWAY_ROOM)), unit)
    walk_away = max(walk_away, budget + step)
    return budget, walk_away


def budget_room(s, name):
    room = s.get("budget_room", list(DEFAULT_ROOM))
    if (not isinstance(room, list) or len(room) != 2 or not all(isinstance(x, (int, float)) for x in room)
            or not 0 < room[0] <= room[1] <= 1):
        raise lb.LowballerError(f"Preset {name!r} has a bad budget_room {room!r}. Use two fractions, low then high, like [0.15, 0.30].")
    return tuple(room)


def from_preset(name, rng):
    p = lb.SKILL_DIR / "scenarios" / f"{name}.json"
    if not p.exists():
        names = sorted(x.stem for x in (lb.SKILL_DIR / "scenarios").glob("*.json"))
        raise lb.LowballerError(f"No preset called {name!r}. Presets: {', '.join(names)}.")
    s = json.loads(p.read_text(encoding="utf-8"))
    s["budget"], s["walk_away"] = draw_numbers(s["opening_offer"], s["unit"], rng, budget_room(s, name))
    s["mode"] = "preset"
    return s


def clear_last_run(d):
    """Delete last run's debrief.json (it holds an old budget) and keep its call script.

    call-script.md becomes call-script-<n>.md, n = the last run number in the history,
    so every script stays. Returns the archived path, or None.
    """
    d = Path(d)
    old = d / "debrief.json"
    if old.exists():
        old.unlink()
    script = d / "call-script.md"
    if not script.exists():
        return None
    try:
        hist = lb.load_history(d)
    except lb.LowballerError:
        hist = []
    n = hist[-1].get("run", len(hist)) if hist else 0
    target = d / f"call-script-{n}.md"
    i = 2
    while target.exists():
        target = d / f"call-script-{n}-{i}.md"
        i += 1
    script.rename(target)
    return target


def from_offer(offer_text, role, unit, rng):
    if unit not in lb.UNITS:
        raise lb.LowballerError("--unit must be year or hour.")
    offer = lb.parse_amount(offer_text)
    lb.check_range(offer, unit)
    role = (role or "").strip() or "the role in your offer"
    if len(role) > 120:
        raise lb.LowballerError("Keep the role under 120 characters.")
    budget, walk_away = draw_numbers(offer, unit, rng)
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
        s = from_preset(a.preset, rng) if a.preset else from_offer(a.offer, a.role, a.unit, rng)
        mine = {} if a.preset else user_numbers(s["opening_offer"], s["unit"], a.city, a.target, a.walkaway)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    s.update({"current_offer": s["opening_offer"], "rounds": [], "ended": False,
              "outcome": None, "used_levers": [], "run_id": "%012x" % rng.getrandbits(48)})
    if mine:
        s["user_numbers"] = mine
    kept = clear_last_run(a.dir)
    lb.save(a.dir, s)  # history.json sits beside session.json and is never touched here
    print(f"Sealed: {s['title']}")
    print(f"Opening offer on the table: {lb.money(s['opening_offer'], s['unit'])}")
    if mine:
        bits = [f"{label} {lb.money(mine[k], s['unit'])}" for k, label in (("target", "target"), ("walkaway", "walk-away"))
                if k in mine]
        if "city" in mine:
            bits.append(f"city {mine['city']}")
        print("Your own numbers (for your call script, not Dale's): " + ", ".join(bits) + ".")
    print("Dale's budget and walk-away are sealed (fresh ones every seal). They stay hidden until the debrief.")
    if kept:
        print(f"Kept your last call script as {kept}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
