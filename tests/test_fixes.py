"""Tests for the live-test fixes: fresh preset budgets, clean re-seal, opening anchor,
final-offer hint, and the "it didn't stop you" wording."""
import json, random, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scripts"
sys.path.insert(0, str(S))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402
import debrief, seal  # noqa: E402
from test_lowballer import run, demo_run  # noqa: E402
from test_upgrades import play  # noqa: E402

PRESETS = ("new-grad", "raise", "freelance", "internship", "lowball-email", "startup-founder")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def sealed(self, *args):
        r = run("seal.py", *args, d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        return lb.load(self.d), r


# 1. Fresh hidden budget for presets
class FreshPresetBudgets(Base):
    def test_every_preset_draws_within_its_room_rounded_with_walkaway_a_few_percent_above(self):
        for name in PRESETS:
            room = json.loads((ROOT / "scenarios" / f"{name}.json").read_text())["budget_room"]
            for seed in range(25):
                s, _ = self.sealed("--preset", name, "--seed", str(seed))
                o, b, w = s["opening_offer"], s["budget"], s["walk_away"]
                step = 1000 if s["unit"] == "year" else 1
                self.assertEqual(b % step, 0, (name, b))
                self.assertEqual(w % step, 0, (name, w))
                self.assertGreaterEqual(b, o * (1 + room[0]) - step / 2 - 0.01, (name, seed, b))
                self.assertLessEqual(b, o * (1 + room[1]) + step / 2 + 0.01, (name, seed, b))
                self.assertGreater(w, b)
                self.assertLessEqual(w, b * 1.08 + step / 2 + step, (name, seed, w))

    def test_rematch_gets_new_numbers_and_seed_is_deterministic(self):
        seen = set()
        for seed in range(8):
            s, _ = self.sealed("--preset", "new-grad", "--seed", str(seed))
            seen.add((s["budget"], s["walk_away"]))
        self.assertGreater(len(seen), 3)  # not one fixed budget any more
        a, _ = self.sealed("--preset", "raise", "--seed", "11")
        b, _ = self.sealed("--preset", "raise", "--seed", "11")
        self.assertEqual((a["budget"], a["walk_away"]), (b["budget"], b["walk_away"]))

    def test_no_seed_still_seals_and_hides_numbers(self):
        s, r = self.sealed("--preset", "lowball-email")
        self.assertIn("fresh ones every seal", r.stdout)
        for n in (s["budget"], s["walk_away"]):
            self.assertNotIn(f"{n:,}", r.stdout)
            self.assertNotIn(f"{n // 1000}k", r.stdout)

    def test_budget_room_default_and_bad_values(self):
        self.assertEqual(seal.budget_room({}, "x"), (0.15, 0.30))
        self.assertEqual(seal.budget_room({"budget_room": [0.08, 0.15]}, "x"), (0.08, 0.15))
        for bad in ([0.3, 0.1], [0, 0.2], [0.1], "wide", [0.1, 1.5]):
            with self.assertRaises(lb.LowballerError):
                seal.budget_room({"budget_room": bad}, "x")

    def test_tiny_hourly_offer_still_leaves_room(self):
        b, w = seal.draw_numbers(5, "hour", random.Random(0), (0.01, 0.02))
        self.assertGreaterEqual(b, 7)
        self.assertGreater(w, b)


# 2. A new seal clears last run's debrief and keeps its call script
class CleanReseal(Base):
    def test_seal_deletes_debrief_json_and_archives_call_script(self):
        demo_run(self.d)
        self.assertEqual(run("debrief.py", "--json", str(Path(self.d) / "debrief.json"), d=self.d).returncode, 0)
        script = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        _, r = self.sealed("--preset", "new-grad", "--seed", "9")
        self.assertFalse((Path(self.d) / "debrief.json").exists())
        self.assertFalse((Path(self.d) / "call-script.md").exists())
        kept = Path(self.d) / "call-script-1.md"
        self.assertEqual(kept.read_text(encoding="utf-8"), script)
        self.assertIn(f"Kept your last call script as {kept}.", r.stdout)
        self.assertEqual(len(lb.load_history(self.d)), 1)  # history untouched

    def test_every_script_kept_across_runs_latest_stays_call_script(self):
        play(self.d, "raise", [("market-data", "Data says $82k.")])
        run("debrief.py", d=self.d)
        play(self.d, "raise", [("value-proof", "I cut tickets 30%.")])  # seal archives run 1's script
        run("debrief.py", d=self.d)
        play(self.d, "raise", [("none", "Okay.")])  # seal archives run 2's script
        run("debrief.py", d=self.d)
        names = sorted(p.name for p in Path(self.d).glob("call-script*.md"))
        self.assertEqual(names, ["call-script-1.md", "call-script-2.md", "call-script.md"])
        self.assertIn("Data says $82k.", (Path(self.d) / "call-script-1.md").read_text(encoding="utf-8"))
        self.assertIn("I cut tickets 30%.", (Path(self.d) / "call-script-2.md").read_text(encoding="utf-8"))

    def test_name_clash_and_nothing_to_archive(self):
        _, r = self.sealed("--preset", "raise", "--seed", "1")
        self.assertNotIn("Kept your last call script", r.stdout)  # first seal: nothing to keep
        demo_run(self.d)
        run("debrief.py", d=self.d)
        (Path(self.d) / "call-script-1.md").write_text("older copy", encoding="utf-8")
        self.sealed("--preset", "raise", "--seed", "2")
        self.assertEqual((Path(self.d) / "call-script-1.md").read_text(encoding="utf-8"), "older copy")
        self.assertTrue((Path(self.d) / "call-script-1-2.md").exists())

    def test_corrupt_history_does_not_block_seal(self):
        (Path(self.d) / "call-script.md").write_text("old", encoding="utf-8")
        (Path(self.d) / "history.json").write_text("{nope", encoding="utf-8")
        self.sealed("--preset", "raise", "--seed", "1")
        self.assertTrue((Path(self.d) / "call-script-0.md").exists())


# 3. Opening anchor in the call script
def _session(lines, unit="hour", mine=None):
    rounds = [{"round": i + 1, "user": t, "lever": "none", "delta": 0} for i, t in enumerate(lines)]
    s = {"rounds": rounds}
    if mine:
        s["user_numbers"] = mine
    return s, {"unit": unit, "walk_away": 47}


class OpeningAnchor(Base):
    def test_rule_order(self):
        live = "I'm asking for $50/hr. Glassdoor shows $45-55 for interns in Seattle."
        s, d = _session([live])
        self.assertEqual(debrief.opening_anchor(s, d), (50, "the number you asked for"))
        s, d = _session([live], mine={"target": 52})
        self.assertEqual(debrief.opening_anchor(s, d), (52, "your target"))
        s, d = _session(["Could you do $46?", "Market is $45 to $55."])  # ask below walk-away, range ignored
        self.assertEqual(debrief.opening_anchor(s, d), (47, "Dale's walk-away line from this run"))
        s, d = _session(["I want 48.", "Okay, I'd really want 49 an hour."])
        self.assertEqual(debrief.opening_anchor(s, d)[0], 49)

    def test_asked_amounts_skips_ranges(self):
        self.assertEqual(lb.asked_amounts("I'm asking $50/hr; data shows $45-55.", "hour"), [50])
        self.assertEqual(lb.asked_amounts("Market data says $105k to $115k.", "year"), [])
        self.assertEqual(lb.asked_amounts("Between 100k and 110k, so I want 120k.", "year"), [120000])
        self.assertEqual(lb.asked_amounts("I want 50 and a review in 6 months", "hour"), [50, 6])

    def test_call_script_opens_at_users_own_ask(self):
        self.sealed("--preset", "internship", "--seed", "0")
        s = lb.load(self.d)
        ask = s["walk_away"] + 3
        run("round.py", "dale", "--tactic", "anchor-drop", "--text", "We're at $32/hr.", d=self.d)
        run("round.py", "user", "--text", f"I'm asking ${ask}/hr. Levels shows ${ask - 5}-{ask + 5} for this.",
            "--lever", "market-data", d=self.d)
        run("round.py", "dale", "--tactic", "frozen-budget", "--text", "That's a lot for an intern.", d=self.d)
        run("round.py", "user", "--text", "Okay, deal.", "--lever", "none", d=self.d)
        run("round.py", "end", "--outcome", "accepted", d=self.d)
        self.assertEqual(run("debrief.py", d=self.d).returncode, 0)
        md = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        self.assertIn(f"- [ ] Open at: ${ask}/hr (the number you asked for)", md)
        self.assertIn(f"I'm looking for ${ask}/hr.", md)
        self.assertNotIn("walk-away line", md)
        self.assertIn("the number you asked for in practice", md)

    def test_walkaway_only_branch_uses_same_anchor(self):
        self.sealed("--offer", "68k", "--role", "analyst", "--walkaway", "70k", "--seed", "1")
        w = lb.load(self.d)["walk_away"]
        run("round.py", "dale", "--tactic", "anchor-drop", "--text", "$68,000 is strong.", d=self.d)
        run("round.py", "user", "--text", "Fine.", "--lever", "none", d=self.d)
        run("round.py", "end", "--outcome", "accepted", d=self.d)
        run("debrief.py", d=self.d)
        md = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        self.assertIn(f"- [ ] Open at: ${w:,} (Dale's walk-away line from this run; practice only)", md)
        self.assertIn("Walk-away (lowest you'll accept): **$70,000**", md)


# 4. Final-offer hint only when the negotiation can continue
class FinalOfferHint(Base):
    HINT = "play the next round as a final offer"

    def at_budget(self):
        self.sealed("--preset", "startup-founder", "--seed", "3")
        run("round.py", "dale", "--tactic", "anchor-drop", "--text", "We're at $120,000.", d=self.d)
        r = run("round.py", "user", "--text", "I have an offer elsewhere.", "--lever", "competing-offer", d=self.d)
        run("round.py", "dale", "--tactic", "equity-fog", "--text", "Think of the equity.", d=self.d)
        r = run("round.py", "user", "--text", "Market says more.", "--lever", "market-data", d=self.d)
        self.assertEqual(lb.load(self.d)["current_offer"], lb.load(self.d)["budget"])
        return r

    def test_hint_after_upward_lever_reaching_budget(self):
        self.assertIn(self.HINT, self.at_budget().stdout)

    def test_no_hint_after_accepting_or_undercut(self):
        self.at_budget()
        run("round.py", "dale", "--tactic", "exploding-offer", "--text", "Final answer by Friday.", d=self.d)
        r = run("round.py", "user", "--text", "Deal, I accept.", "--lever", "none", d=self.d)
        self.assertNotIn(self.HINT, r.stdout)
        self.assertIn("Dale's offer is now", r.stdout)
        run("round.py", "dale", "--tactic", "silent-squeeze", "--text", "...", d=self.d)
        r = run("round.py", "user", "--text", "Fine, 125k works.", "--lever", "undercut", "--names", "125000", d=self.d)
        self.assertNotIn(self.HINT, r.stdout)

    def test_no_hint_on_last_round(self):
        self.sealed("--preset", "freelance", "--seed", "1")
        levers = ["competing-offer", "market-data", "value-proof", "hold-firm", "none", "ask-flexible"]
        for i, lv in enumerate(levers):
            run("round.py", "dale", "--tactic", ["anchor-drop", "silent-squeeze"][i % 2], "--text", "Hmm.", d=self.d)
            r = run("round.py", "user", "--text", "x", "--lever", lv, d=self.d)
        s = lb.load(self.d)
        self.assertEqual(s["current_offer"], s["budget"])  # at the limit, upward lever, but round 6
        self.assertNotIn(self.HINT, r.stdout)
        self.assertIn("cap is reached", r.stdout)


# 5. "it didn't stop you" / "it worked on you" wording everywhere
class VerdictWording(Base):
    def test_debrief_call_script_and_coach_wording(self):
        play(self.d, "new-grad", [("market-data", "Levels says $110k."), ("none", "Okay, I accept.")],
             tactics=["anchor-drop", "exploding-offer"], seed=2)
        r = run("debrief.py", d=self.d)
        self.assertIn("Anchor Drop (round 1, it didn't stop you)", r.stdout)
        self.assertIn("Exploding Offer (round 2, it worked on you)", r.stdout)
        md = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        self.assertIn("_(In practice, it didn't stop you.)_", md)
        self.assertIn("_(In practice, it worked on you.)_", md)
        hist = run("coach.py", "history", d=self.d).stdout
        self.assertIn("anchor-drop didn't stop you", hist)
        self.assertIn("exploding-offer worked on you", hist)
        play(self.d, "new-grad", [("hold-firm", "Still at $112k."), ("none", "Fine.")],
             tactics=["frozen-budget", "anchor-drop"], seed=3)
        plan = run("coach.py", "plan", "--top", "9", d=self.d).stdout
        self.assertIn("frozen-budget: it didn't stop you 1 of 1", plan)
        for out in (r.stdout, md, hist, plan):
            self.assertNotIn("beat", out)

    def test_verdict_text_edge_cases(self):
        self.assertEqual(debrief.verdict_text({"worked": 0, "countered": 0}), "")  # e.g. Dale already at budget
        self.assertEqual(debrief.verdict_text({"worked": 1, "countered": 1}), "it worked on you")
        self.assertEqual(debrief.verdict_text({"countered": 2}), "it didn't stop you")


if __name__ == "__main__":
    unittest.main()
