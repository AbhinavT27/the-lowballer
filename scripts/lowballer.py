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


# A number as people write it in a message: "$102,000", "102000", "$102K", "102.5k",
# "102 k", "102 thousand", "102 grand", "$52/hr", "52 an hour", "52 bucks".
_NUM_RE = re.compile(
    r"(?<![\w.,$])\$?\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![\d,]*\.?\d)"
    r"(?:\s?(k|thousand|grand|g)\b)?",
    re.IGNORECASE,
)


def _amount_matches(text):
    """(value, start, end) for every money-like number in text, k/thousand applied."""
    out = []
    for m in _NUM_RE.finditer(text or ""):
        val = float(m.group(1).replace(",", "") + (m.group(2) or ""))
        if m.group(3):
            val *= 1000
        out.append((val, m.start(), m.end()))
    return out


def mentioned_amounts(text, unit):
    """Every money-like number in text, normalised to the session's unit.

    Yearly: a bare number counts as written ("110,000", "110000"); a thousand-word
    or k suffix multiplies by 1,000 ("110k", "110 grand", "102.5k"). A bare small
    number like "110 people" stays 110, so it can't match a $110,000 budget.
    Hourly: the number itself ("52", "$52/hr", "52 an hour", "52 bucks").
    """
    return [v for v, _, _ in _amount_matches(text)]


# Between two numbers of a range: "$45-55", "105k to 115k", "between 100k and 110k".
_RANGE_GAP = re.compile(r"\s*(?:-|\u2013|\u2014|to|and)\s*\$?\s*$", re.IGNORECASE)


def asked_amounts(text, unit):
    """Numbers the user put forward as their own ask, leaving out both ends of a range.

    "I'm asking $50/hr; the market range is $45-55" -> [50]. A range is market data,
    not an ask, so "$105k to $115k" alone gives [].
    """
    ms = _amount_matches(text)
    in_range = set()
    for i in range(len(ms) - 1):
        gap = (text or "")[ms[i][2]:ms[i + 1][1]]
        if _RANGE_GAP.fullmatch(gap):
            if gap.strip().lower() == "and" and not re.search(r"between\s*\$?\s*$", text[:ms[i][1]], re.IGNORECASE):
                continue
            in_range |= {i, i + 1}
    return [v for i, (v, _, _) in enumerate(ms) if i not in in_range]


def leaks(text, session, offer=None):
    """Return the hidden figures ("budget", "walk_away") that appear in text.

    The offer already on the table is never a leak, even when it equals the
    budget (Dale at his limit says his final number out loud). `offer` defaults
    to the session's current offer; the validator passes each round's offer.
    """
    unit = session["unit"]
    on_table = session.get("current_offer") if offer is None else offer
    values = mentioned_amounts(text, unit)
    found = []
    for key in ("budget", "walk_away"):
        hidden = session[key]
        if on_table is not None and hidden == on_table:
            continue
        if any(abs(v - hidden) < 0.005 for v in values):
            found.append(key)
    return found


MAX_DALE = 6
TACTIC_RESULTS = ("countered", "worked", "neutral")


def tactic_results(session):
    """Per round: did Dale's tactic stop the user's reply from moving the number?

    countered: the next reply still moved the number up ("it didn't stop you"),
               whatever lever it pulled.
    worked:    ("it worked on you") the reply pulled no lever (none) or bid against itself (undercut).
    neutral:   Dale was already at his budget, the reply reused a spent lever,
               or the run was stopped / ended without a reply.
    """
    out = []
    budget = session["budget"]
    rounds = session.get("rounds", [])
    for i, r in enumerate(rounds):
        if r.get("user") is None or r.get("user") == "(ended)":
            res = "neutral"
        elif r.get("offer", 0) >= budget:
            res = "neutral"
        elif (r.get("delta") or 0) > 0:
            res = "countered"
        elif r.get("lever") in ("none", "undercut"):
            last = i == len(rounds) - 1
            res = "neutral" if (last and session.get("outcome") == "stopped") else "worked"
        else:
            res = "neutral"
        out.append({"round": r["round"], "tactic": r["tactic"], "result": res})
    return out


def tactic_summary(session):
    """Aggregate tactic_results by tactic id, in first-used order."""
    agg = {}
    for row in tactic_results(session):
        t = agg.setdefault(row["tactic"], {"id": row["tactic"], "faced": 0, "countered": 0, "worked": 0})
        t["faced"] += 1
        if row["result"] in ("countered", "worked"):
            t[row["result"]] += 1
    for t in agg.values():
        t["beat"] = t["countered"] > 0 and t["worked"] == 0
    return list(agg.values())


# ---- history (survives seal.py; one entry per finished negotiation) ----

def history_path(d):
    return Path(d) / "history.json"


def load_history(d):
    p = history_path(d)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise LowballerError(f"{p} isn't valid JSON ({e.msg}). Fix it or run coach.py reset --yes.")
    if not isinstance(data, list):
        raise LowballerError(f"{p} should hold a list of runs. Fix it or run coach.py reset --yes.")
    return data


def save_history(d, entries):
    p = history_path(d)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(entries, indent=2), encoding="utf-8")


def run_id(session):
    """Stable id for a run: sealed at seal.py, or derived from the log for older sessions."""
    if session.get("run_id"):
        return session["run_id"]
    import hashlib
    blob = json.dumps([session.get("title"), session.get("rounds")], sort_keys=True)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def check_date(date):
    if date is None:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date)):
        raise LowballerError(f"Date {date!r} should look like 2026-12-23 (YYYY-MM-DD).")
    return str(date)


def record_history(d, session, captured_percent, date=None):
    """Append this finished run to history.json once. Returns the full history."""
    if not session.get("ended"):
        raise LowballerError("Only finished negotiations go into the history.")
    date = check_date(date)
    hist = load_history(d)
    rid = run_id(session)
    if any(e.get("run_id") == rid for e in hist):
        return hist
    hist.append({
        "run": len(hist) + 1,
        "run_id": rid,
        "date": date,
        "scenario": session.get("id", "pasted-offer"),
        "title": session.get("title"),
        "unit": session.get("unit"),
        "outcome": session.get("outcome"),
        "rounds": len(session.get("rounds", [])),
        "captured_percent": captured_percent,
        "tactics": tactic_summary(session),
    })
    save_history(d, hist)
    return hist


def scored_runs(hist):
    """Runs that count for progress and coaching (a stopped run doesn't)."""
    return [e for e in hist if e.get("outcome") in ("accepted", "walked")]


def progress_line(hist, last=8):
    runs = scored_runs(hist)[-last:]
    if not runs:
        return None
    return "Runs: " + " -> ".join(f"{e['captured_percent']}%" for e in runs) + " captured"


def round_moves(session):
    return [r for r in session["rounds"] if r.get("user") is not None]
