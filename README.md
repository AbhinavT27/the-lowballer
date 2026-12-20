# The Lowballer

**He's lying. His budget is $110k.**

A free Claude skill that lets you practice salary negotiation against a recruiter who plays dirty. Dale has a hidden budget, a secret walk-away line and 9 real pressure tactics. You spar round by round. Then the reveal shows his real budget, the money you left on the table, every tactic he used on you, and exactly which of your lines moved the number.

![The Lowballer demo](assets/demo.gif)

## Install (under 2 minutes)

```bash
git clone https://github.com/AbhinavT27/the-lowballer ~/.claude/skills/the-lowballer
```

Then in Claude Code say **"lowball me"**. Pick a preset or paste your own offer. No API keys, no account, no setup beyond Python 3.

In the Claude app: download [`download/the-lowballer.zip`](download/the-lowballer.zip) and upload it under Settings > Capabilities > Skills.

## Four ways to spar

1. **New-grad offer** (`new-grad`): $85,000 for a Software Engineer I role. Hidden budget is fixed so you can compare runs.
2. **Raise** (`raise`): your manager comes back with a 3% merit bump.
3. **Freelance rate** (`freelance`): a startup opens at $40/hr for a 6-week project.
4. **Your own offer:** "I got $68,000 for a junior data analyst role." The skill seals a hidden budget 15% to 30% above your offer before round 1.

## How it works

- `scripts/seal.py` seals Dale's budget and walk-away into `.lowballer/session.json` and prints only the opening offer.
- Every round is logged with `scripts/round.py`: Dale's message with one tactic from [`tactics.md`](tactics.md), and your reply with the lever it pulled (sourced market data, a competing offer, proof of value, holding firm, asking what's flexible). Moves are fixed sizes, each lever counts once, and Dale can never pass his budget. Dale's messages are refused if they leak a hidden number.
- `scripts/debrief.py` does all the money math for the reveal.
- `scripts/validate_transcript.py` checks the whole session against 15 rules (no offer above budget, every move traced to a lever, moves add up exactly, no leaks).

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
python3 -m unittest discover -s tests -v
```

13 unit tests: hidden budget never printed at sealing, pasted-offer budgets always 15% to 30% above, amount parsing, bad input, the example math ($102,000 final, $8,000 left, 68%), validator passes a clean run and catches tampering, leak guard refuses "my max is 110k", asking for the budget moves nothing, levers count once, cap at budget, undercutting, debrief refuses before the end, paste mode seals in well under 30 seconds, and injected instructions treated as plain text.

## Limitations

- It's practice, not advice for a specific real offer. Real budgets vary by company, market and role.
- The scenarios and Dale's move sizes are made up and simplified. Real recruiters don't move in fixed steps.
- Dale's judgment of which lever your line pulled is made by the model, guided by the rules in `tactics.md`. Borderline lines can go either way.
- The hidden numbers sit in a plain file in `.lowballer/`. If you open it, or expand the tool output where the skill reads it, you spoil the game.
- English only.

## Requirements

- Claude Code (or the Claude app with skills turned on).
- Python 3.8 or newer. Standard library only, so there is nothing to `pip install`.

## Security and privacy

- No API keys, accounts or secrets. Nothing to configure.
- The scripts make no network calls. They only read and write `.lowballer/session.json` in your working folder.
- Anything you type, including a pasted offer, goes to the Claude session you're using, like any other message. Leave out details you don't want to share.
- The preset scenarios are made up and contain no real company data.
- Dale's messages are checked before logging and refused if they leak the hidden numbers.

## License

MIT
