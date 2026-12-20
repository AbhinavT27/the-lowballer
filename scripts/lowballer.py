"""Shared helpers for The Lowballer. All money math lives here and in debrief.py."""
import json
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ".lowballer"

TACTICS = [
    "anchor-drop", "exploding-offer", "frozen-budget", "good-cop-manager",
    "phantom-candidate", "salary-history-probe", "benefits-bundle",
    "equity-fog", "silent-squeeze",
]
# Upward levers and their move sizes, per unit.
LEVERS = {
    "market-data": {"year": 6000, "hour": 6},
    "competing-offer": {"year": 7000, "hour": 7},
    "value-proof": {"year": 5000, "hour": 5},
    "hold-firm": {"year": 4000, "hour": 4},
    "ask-flexible": {"year": 3000, "hour": 3},
}
ALL_LEVERS = list(LEVERS) + ["undercut", "none"]
UNITS = ("year", "hour")
RANGES = {"year": (10_000, 2_000_000), "hour": (5, 1_000)}


class LowballerError(Exception):
    pass


def money(n, unit):
    n = int(round(n))
    return f"${n:,}/hr" if unit == "hour" else f"${n:,}"


def parse_amount(text):
    """Parse '$68,000', '68k', '68000', '45/hr', '45.50' into a number."""
    if text is None:
        raise LowballerError("No amount given.")
    t = str(text).strip().lower().replace(",", "").replace("$", "")
    t = re.sub(r"(/hr|/hour|per hour|an hour|/yr|/year|per year)$", "", t).strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(k)?", t)
    if not m:
        raise LowballerError(f"Couldn't read an amount from {text!r}. Try something like 68000 or $68k.")
    val = float(m.group(1)) * (1000 if m.group(2) else 1)
    return int(round(val))


def check_range(amount, unit):
    lo, hi = RANGES[unit]
    if not lo <= amount <= hi:
        raise LowballerError(f"{money(amount, unit)} is outside the range this practice tool handles "
                             f"for a {'yearly salary' if unit == 'year' else 'rate'} ({money(lo, unit)} to {money(hi, unit)}).")


def session_path(d):
    return Path(d) / "session.json"


def load(d):
    p = session_path(d)
    if not p.exists():
        raise LowballerError(f"No sealed session at {p}. Run scripts/seal.py first.")
    return json.loads(p.read_text(encoding="utf-8"))


def save(d, session):
    p = session_path(d)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(session, indent=2), encoding="utf-8")


def amount_strings(n, unit):
    """Every way a number might be written, so replies can be checked for leaks."""
    n = int(n)
    out = {f"{n:,}", str(n)}
    if unit == "year" and n % 1000 == 0:
        out |= {f"{n // 1000}k", f"{n // 1000}K", f"{n // 1000},000"}
    if unit == "year" and n % 1000 != 0:
        out.add(f"{n / 1000:.1f}k")
    return out


def leaks(text, session):
    """Return the hidden figures that appear in text as standalone numbers."""
    found = []
    for key in ("budget", "walk_away"):
        for form in amount_strings(session[key], session["unit"]):
            if re.search(rf"(?<![\d.,]){re.escape(form)}(?![\d,]|\.\d)", text):
                found.append(key)
                break
    return found


def round_moves(session):
    return [r for r in session["rounds"] if r.get("user") is not None]
