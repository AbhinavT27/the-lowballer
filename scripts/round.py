#!/usr/bin/env python3
"""Log the negotiation round by round. Every move is traceable.

  round.py dale --tactic anchor-drop --text "Dale's message"
  round.py user --text "the user's line" --lever market-data [--names 95000]
  round.py end --outcome accepted|walked|stopped [--date 2026-12-23]

A round is one Dale message followed by the user's reply. The lever on the
user's reply sets Dale's offer for the next round. Dale's text is refused if
it contains the hidden budget or walk-away. Dale gets at most 6 messages; the
6th is his final offer. Ending a run appends it to .lowballer/history.json.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402
import debrief  # noqa: E402

MAX_TEXT = 4000


def cmd_dale(s, a):
    if s["ended"]:
        raise lb.LowballerError("This negotiation already ended. Run debrief.py.")
    if a.tactic not in lb.TACTICS:
        raise lb.LowballerError(f"Unknown tactic {a.tactic!r}. Use one of: {', '.join(lb.TACTICS)}.")
    text = (a.text or "").strip()
    if not text:
        raise lb.LowballerError("Dale's text is empty.")
    if len(text) > MAX_TEXT:
        raise lb.LowballerError("Dale's text is too long.")
    if s["rounds"] and s["rounds"][-1].get("user") is None:
        raise lb.LowballerError("Log the user's reply to the last round before Dale speaks again.")
    if len(s["rounds"]) >= lb.MAX_DALE:
        raise lb.LowballerError(f"Dale already sent {lb.MAX_DALE} messages, the cap. Log the user's answer to his "
                                "final offer if you haven't, then run round.py end --outcome accepted|walked|stopped.")
    leaked = lb.leaks(text, s)
    if leaked:
        raise lb.LowballerError(f"Refused: Dale's text reveals the hidden {' and '.join(leaked)}. Rewrite it without that number.")
    r = {"round": len(s["rounds"]) + 1, "tactic": a.tactic, "offer": s["current_offer"], "dale": text,
         "user": None, "lever": None, "delta": None}
    s["rounds"].append(r)
    print(f"Round {r['round']} logged. Dale's offer on the table: {lb.money(r['offer'], s['unit'])}.")
    if r["round"] == lb.MAX_DALE:
        print(f"Note: this is Dale's {lb.MAX_DALE}th and last message, his final offer round. "
              "The user accepts or walks next; Dale can't send another message.")


def cmd_user(s, a):
    if s["ended"]:
        raise lb.LowballerError("This negotiation already ended. Run debrief.py.")
    if not s["rounds"] or s["rounds"][-1].get("user") is not None:
        raise lb.LowballerError("Dale has to speak first in each round.")
    if a.lever not in lb.ALL_LEVERS:
        raise lb.LowballerError(f"Unknown lever {a.lever!r}. Use one of: {', '.join(lb.ALL_LEVERS)}.")
    text = (a.text or "").strip()
    if not text:
        raise lb.LowballerError("The user's line is empty. Log it with --lever none and the text '(no reply)'.")
    r = s["rounds"][-1]
    unit, cur = s["unit"], s["current_offer"]
    note = ""
    if a.lever == "undercut":
        if a.names is None:
            raise lb.LowballerError("--lever undercut needs --names with the number the user named.")
        named = lb.parse_amount(a.names)
        if named >= cur:
            raise lb.LowballerError("That number isn't below Dale's offer, so it isn't an undercut.")
        new = named
    elif a.lever == "none":
        new = cur
    elif a.lever in s["used_levers"]:
        new = cur
        note = " (lever already used once; no move)"
    else:
        new = min(cur + lb.LEVERS[a.lever][unit], s["budget"])
        s["used_levers"].append(a.lever)
        if new == s["budget"] and cur + lb.LEVERS[a.lever][unit] > s["budget"]:
            note = " (Dale is now at his limit)"
    r.update({"user": text[:MAX_TEXT], "lever": a.lever, "delta": new - cur})
    s["current_offer"] = new
    # The "final offer" hint only helps if Dale speaks again: not after an accepting
    # line (logged as none), not after an undercut, and not once the cap is reached.
    hint = new >= s["budget"] and a.lever in lb.LEVERS and r["round"] < lb.MAX_DALE
    print(f"Round {r['round']} reply logged: lever {a.lever}, move {r['delta']:+,}{note}.")
    print(f"Dale's offer is now {lb.money(new, unit)}." + (" He can't go higher; play the next round as a final offer." if hint else ""))
    if r["round"] >= lb.MAX_DALE:
        print("Dale's message cap is reached. End now: round.py end --outcome accepted|walked|stopped.")


def cmd_end(s, a):
    if a.outcome not in ("accepted", "walked", "stopped"):
        raise lb.LowballerError("--outcome must be accepted, walked or stopped.")
    if s["ended"]:
        raise lb.LowballerError("This negotiation already ended. Run debrief.py.")
    lb.check_date(a.date)
    if s["rounds"] and s["rounds"][-1].get("user") is None:
        # Dale spoke last and the user ended without replying.
        s["rounds"][-1].update({"user": "(ended)", "lever": "none", "delta": 0})
    s["ended"] = True
    s["outcome"] = a.outcome
    if a.date:
        s["ended_on"] = a.date
    hist = lb.record_history(a.dir, s, debrief.compute(s)["captured_percent"], a.date)
    print(f"Negotiation ended ({a.outcome}). Final offer: {lb.money(s['current_offer'], s['unit'])}. Run debrief.py for the reveal.")
    print(f"Saved to your practice history (run {len(hist)}).")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=lb.DEFAULT_DIR)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dale"); d.add_argument("--tactic", required=True); d.add_argument("--text", required=True)
    u = sub.add_parser("user"); u.add_argument("--text", required=True); u.add_argument("--lever", required=True); u.add_argument("--names")
    e = sub.add_parser("end"); e.add_argument("--outcome", required=True)
    e.add_argument("--date", help="today's date, YYYY-MM-DD, for the history (optional)")
    a = ap.parse_args(argv)
    try:
        s = lb.load(a.dir)
        {"dale": cmd_dale, "user": cmd_user, "end": cmd_end}[a.cmd](s, a)
        lb.save(a.dir, s)
    except lb.LowballerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
