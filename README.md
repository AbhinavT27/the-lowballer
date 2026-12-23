# The Lowballer

**He's lying. His budget is $110k.**

A free Claude skill that lets you practice salary negotiation against a recruiter who plays dirty. Dale has a hidden budget, a secret walk-away line and 9 real pressure tactics. You spar round by round. Then the reveal shows his real budget, the money you left on the table, every tactic he used on you, and exactly which of your lines moved the number.

## What you get

- **A sparring match that's fair:** a sealed hidden budget (a fresh one every seal, presets included, so a rematch never reuses numbers you've seen), fixed lever sizes, a 6-message cap, and a validator that proves every move.
- **The reveal:** Dale's budget, the money you left on the table, % of the room you captured, which tactics worked on you and which didn't stop you.
- **A Dale who learns you:** your runs are kept in a local history, and next time Dale leans on the tactics that worked on you (or ones you've never faced). Your progress shows as `Runs: 40% -> 62% -> 75% captured`.
- **A call script to keep:** every debrief saves `.lowballer/call-script.md`, a printable checklist for the real call: your target and walk-away (or labeled practice anchors), an opening line at your own number (your target, or the highest number you asked for when it beat Dale's walk-away), your own lines that moved Dale, a counter for every tactic he used, the levers you never pulled, and a before-the-call checklist. Earlier scripts are kept as `call-script-1.md`, `call-script-2.md`, ...

![The Lowballer demo](assets/demo.gif)

## Install (under 2 minutes)

```bash
git clone https://github.com/AbhinavT27/the-lowballer ~/.claude/skills/the-lowballer
```

Then in Claude Code say **"lowball me"**. Pick a preset or paste your own offer. No API keys, no account, no setup beyond Python 3.

In the Claude app: download [`download/the-lowballer.zip`](download/the-lowballer.zip) and upload it under Settings > Capabilities > Skills.

## Seven ways to spar

1. **New-grad offer** (`new-grad`): $85,000 for a Software Engineer I role. Every run seals a fresh hidden budget 18% to 35% above it, so your progress line compares skill, not memory.
2. **Raise** (`raise`): your manager comes back with a 3% merit bump.
3. **Freelance rate** (`freelance`): a startup opens at $40/hr for a 6-week project.
4. **Summer internship** (`internship`): $32/hr for a 12-week software engineering internship, from an upbeat campus recruiter.
5. **Lowball email** (`lowball-email`): a $64,000 offer arrives by email. You write your counter as an email reply and Dale answers like email.
6. **Startup founder** (`startup-founder`): $120,000 plus equity from a founder who leans on equity fog and exploding deadlines, with much less room to move (a hidden budget only 8% to 15% above the offer).
7. **Your own offer:** "I got $68,000 for a junior data analyst role." The skill seals a hidden budget 15% to 30% above your offer before round 1. Prepping for a real call? Add your own target, walk-away and city, and they go straight into your call script (Dale never sees them).

A preset's persona changes Dale's tone only. The rules, levers and move sizes are the same everywhere.

## How it works

- `scripts/seal.py` draws a fresh budget and walk-away (within the preset's `budget_room`), seals them into `.lowballer/session.json` and prints only the opening offer. It clears last run's `debrief.json` and keeps last run's call script as `call-script-<n>.md`.
- Every round is logged with `scripts/round.py`: Dale's message with one tactic from [`tactics.md`](tactics.md), and your reply with the lever it pulled (sourced market data, a competing offer, proof of value, holding firm, asking what's flexible). Moves are fixed sizes, each lever counts once, and Dale can never pass his budget. Dale's messages are refused if they leak a hidden number.
- `scripts/debrief.py` does all the money math for the reveal and writes your call script. `debrief.py --demo` shows it on the bundled example run, no chat needed.
- `scripts/coach.py` reads your finished runs and tells Dale which tactics to lean on next. `coach.py history` lists your runs; `coach.py reset --yes` wipes them.
- `scripts/validate_transcript.py` checks the whole session against 15 rules (no offer above budget, every move traced to a lever, moves add up exactly, no leaks).

## What's inside

```
the-lowballer/
├── SKILL.md                  # how Claude plays Dale, step by step
├── tactics.md                # the 9 tactics, their counters, and the levers
├── scenarios/                # 6 presets with a budget_room each (new-grad, raise, freelance, internship, lowball-email, startup-founder)
├── scripts/
│   ├── seal.py               # draws + seals a fresh hidden budget (+ your own target/walk-away for a real offer)
│   ├── round.py              # logs every round, enforces the 6-message cap, refuses leaks
│   ├── debrief.py            # the reveal + .lowballer/call-script.md
│   ├── coach.py              # adaptive Dale plan, history, progress
│   ├── validate_transcript.py
│   └── lowballer.py          # shared money math, leak guard, history
├── examples/                 # a real logged session and its debrief
├── tests/                    # pytest suite
└── tools/build_release_zip.sh
```

## Example run (preset, real logged session)

Full log: [`examples/demo-session.json`](examples/demo-session.json) and [`examples/demo-debrief.json`](examples/demo-debrief.json).

| | |
|---|---|
| Opening offer | $85,000 |
| Final offer | $102,000 after 5 rounds |
| Hidden budget | $110,000 |
| Left on the table | $8,000 (68% of the room captured) |
| Lines that moved him | market data +$6,000, competing process +$7,000, holding firm +$4,000 |
| Tactics he used | Anchor Drop, Good Cop Manager, Exploding Offer, Benefits Bundle, Frozen Budget |
| Validator | 15/15 |

## Tests

```bash
python3 -m pytest -q tests
```

60 tests: hidden budget never printed at sealing, pasted-offer budgets always 15% to 30% above, every preset drawing a fresh budget inside its own room (rounded, walk-away a few % above), re-sealing clearing the old debrief and keeping every call script, the opening anchor (your target, then your own highest ask, then Dale's walk-away), the final-offer hint only when the talk can go on, "it didn't stop you" wording, amount parsing, bad input, the example math, validator passes a clean run and catches tampering, leak guard refuses "my max is 110k" and also "110 grand", "110 thousand", "$110K", "102.5k" and "65 bucks an hour" without flagging the offer on the table or unrelated numbers, the 6-message cap, history surviving rematches, the coach plan and progress line, the coach never printing an unfinished run's budget, your own target and walk-away validated, the call script (with and without your numbers, and from `--demo`), the three new presets passing all 15 validator rules, asking for the budget moves nothing, levers count once, cap at budget, undercutting, debrief refuses before the end, and injected instructions treated as plain text.

## Limitations

- It's practice, not advice for a specific real offer. Real budgets vary by company, market and role.
- The scenarios and Dale's move sizes are made up and simplified. Real recruiters don't move in fixed steps.
- Dale's judgment of which lever your line pulled is made by the model, guided by the rules in `tactics.md`. Borderline lines can go either way.
- The hidden numbers sit in a plain file in `.lowballer/`. If you open it, or expand the tool output where the skill reads it, you spoil the game.
- "It didn't stop you" is a simple rule: your next reply still moved the number, whatever lever you pulled. It doesn't judge tone, wording, or whether you used that tactic's exact counter.
- The call script's "highest number you asked for" is read from your own lines; both ends of a range ("$45-55") count as market data, not an ask.
- The call script's practice anchors come from a made-up game budget, not market data. For a real offer, use your own target and walk-away.
- The leak guard catches numbers written as digits ("110k", "110 grand", "$52/hr"). Fully spelled-out words ("one hundred ten thousand") aren't checked; SKILL.md still forbids hinting.
- History lives in the folder you play from. Play from a different folder and Dale starts fresh.
- English only.

## Requirements

- Claude Code (or the Claude app with skills turned on).
- Python 3.8 or newer. Standard library only, so there is nothing to `pip install`.

## Security and privacy

- No API keys, accounts or secrets. Nothing to configure.
- The scripts make no network calls. Everything they save stays local in `.lowballer/` in your working folder: `session.json`, `history.json` (your finished runs), `debrief.json`, `call-script.md` and your earlier `call-script-<n>.md` scripts. Nothing is sent anywhere. Delete the folder (or run `coach.py reset --yes` for just the history) to wipe it.
- The skill never asks for your current or past salary. Your own target, walk-away and city are optional and only used in your call script.
- Anything you type, including a pasted offer, goes to the Claude session you're using, like any other message. Leave out details you don't want to share.
- The preset scenarios are made up and contain no real company data.
- Dale's messages are checked before logging and refused if they leak the hidden numbers.

## License

MIT
