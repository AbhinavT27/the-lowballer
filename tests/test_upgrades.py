"""Tests for the v2 upgrade: message cap, leak forms, history + coach, call script, new presets."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scripts"
sys.path.insert(0, str(S))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowballer as lb  # noqa: E402
import debrief, validate_transcript  # noqa: E402
from test_lowballer import run, demo_run  # noqa: E402


_SEEDS = iter(range(100, 10_000))


def play(d, preset, replies, outcome="accepted", date=None, tactics=None, seed=None):
    """Seal a preset and play len(replies) rounds; replies are (lever, text[, names]).

    Each call seals with its own --seed (fresh, deterministic budget and run id).
    """
    tactics = tactics or ["anchor-drop", "exploding-offer", "frozen-budget", "phantom-candidate",
                          "benefits-bundle", "silent-squeeze"]
    seed = next(_SEEDS) if seed is None else seed
    r = run("seal.py", "--preset", preset, "--seed", str(seed), d=d)
    assert r.returncode == 0, r.stderr
    for i, rep in enumerate(replies):
        r = run("round.py", "dale", "--tactic", tactics[i % len(tactics)], "--text", "Here's where we are.", d=d)
        assert r.returncode == 0, r.stderr
        extra = ["--names", rep[2]] if len(rep) > 2 else []
        r = run("round.py", "user", "--text", rep[1], "--lever", rep[0], *extra, d=d)
        assert r.returncode == 0, r.stderr
    args = ["round.py", "end", "--outcome", outcome] + (["--date", date] if date else [])
    r = run(*args, d=d)
    assert r.returncode == 0, r.stderr
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()


class MessageCap(Base):
    def test_seventh_dale_message_refused_and_sixth_is_flagged(self):
        run("seal.py", "--preset", "new-grad", d=self.d)
        for i in range(6):
            r = run("round.py", "dale", "--tactic", ["anchor-drop", "silent-squeeze"][i % 2], "--text", "Hmm.", d=self.d)
            self.assertEqual(r.returncode, 0, r.stderr)
            if i == 5:
                self.assertIn("final offer round", r.stdout)
            else:
                self.assertNotIn("final offer round", r.stdout)
            r = run("round.py", "user", "--text", "ok", "--lever", "none", d=self.d)
        self.assertIn("cap is reached", r.stdout)
        r = run("round.py", "dale", "--tactic", "anchor-drop", "--text", "One more?", d=self.d)
        self.assertEqual(r.returncode, 2)
        self.assertIn("6 messages", r.stderr)
        self.assertEqual(len(lb.load(self.d)["rounds"]), 6)
        self.assertEqual(run("round.py", "end", "--outcome", "accepted", d=self.d).returncode, 0)
        self.assertTrue(all(ok for _, ok in validate_transcript.checks(lb.load(self.d))))

    def test_end_twice_refused(self):
        demo_run(self.d)
        self.assertEqual(run("round.py", "end", "--outcome", "walked", d=self.d).returncode, 2)
        self.assertEqual(len(lb.load_history(self.d)), 1)


class LeakForms(unittest.TestCase):
    Y = {"unit": "year", "budget": 102000, "walk_away": 109000, "current_offer": 85000}
    H = {"unit": "hour", "budget": 52, "walk_away": 56, "current_offer": 40}

    def test_yearly_spelled_and_shorthand_forms_caught(self):
        for text in ["I can stretch to 102 thousand.", "Call it 102 grand.", "Maybe $102K.", "102 k tops",
                     "my ceiling is 102,000", "fine, 102000", "between 100 and 102k", "walk-away 109 grand"]:
            self.assertTrue(lb.leaks(text, self.Y), text)
        self.assertEqual(lb.leaks("109 thousand is the line", self.Y), ["walk_away"])

    def test_decimal_k_form(self):
        s = dict(self.Y, budget=102500)
        self.assertEqual(lb.leaks("I could do 102.5k.", s), ["budget"])
        self.assertEqual(lb.leaks("I could do 102k.", s), [])

    def test_hourly_forms_caught(self):
        for text in ["52 an hour is the most", "52 bucks, final", "$52/hr", "$52.00 per hour", "56 an hour"]:
            self.assertTrue(lb.leaks(text, self.H), text)

    def test_no_false_positives(self):
        for text in ["$85,000 is a strong offer.", "1020 people applied.", "102 people applied.",
                     "We have 102 days of runway.", "102.5k", "85 grand is generous", "$40/hr", "52.5 an hour"]:
            self.assertEqual(lb.leaks(text, self.Y if "/hr" not in text and "hour" not in text else self.H), [], text)

    def test_offer_on_table_is_not_a_leak_even_at_budget(self):
        s = dict(self.H, current_offer=52)
        self.assertEqual(lb.leaks("$52/hr is my final number.", s), [])
        self.assertEqual(lb.leaks("56 an hour? No way.", s), ["walk_away"])

    def test_validator_checks_each_round_against_its_own_offer(self):
        with tempfile.TemporaryDirectory() as d:
            run("seal.py", "--preset", "freelance", d=d)
            b = lb.load(d)["budget"]
            for lv in ["competing-offer", "market-data", "value-proof", "hold-firm", "ask-flexible"]:
                run("round.py", "dale", "--tactic", "silent-squeeze", "--text", "Hmm.", d=d)
                run("round.py", "user", "--text", "x", "--lever", lv, d=d)
            r = run("round.py", "dale", "--tactic", "exploding-offer", "--text", f"${b}/hr is my final number.", d=d)
            self.assertEqual(r.returncode, 0, r.stderr)  # at the budget, saying the offer is fine
            run("round.py", "user", "--text", "Deal.", "--lever", "none", d=d)
            run("round.py", "end", "--outcome", "accepted", d=d)
            s = lb.load(d)
            self.assertTrue(all(ok for _, ok in validate_transcript.checks(s)))
            s["rounds"][0]["dale"] = f"I could go to {b} bucks."  # round 1 offer was 40: a real leak
            failed = [n for n, ok in validate_transcript.checks(s) if not ok]
            self.assertTrue(any(n.startswith("14") for n in failed))

    def test_round_refuses_shorthand_leak(self):
        with tempfile.TemporaryDirectory() as d:
            run("seal.py", "--preset", "new-grad", d=d)
            k = lb.load(d)["budget"] // 1000
            for text in [f"{k} grand is the ceiling.", f"I might reach {k} thousand.", f"${k}K max"]:
                r = run("round.py", "dale", "--tactic", "anchor-drop", "--text", text, d=d)
                self.assertEqual(r.returncode, 2, text)
            run("seal.py", "--preset", "freelance", d=d)
            b = lb.load(d)["budget"]
            r = run("round.py", "dale", "--tactic", "anchor-drop", "--text", f"{b} bucks an hour is the max.", d=d)
            self.assertEqual(r.returncode, 2)


class History(Base):
    def test_history_survives_rematch_and_records_tactics(self):
        demo_run(self.d)
        run("seal.py", "--preset", "new-grad", d=self.d)  # rematch
        h = lb.load_history(self.d)
        self.assertEqual(len(h), 1)
        e = h[0]
        self.assertEqual((e["scenario"], e["outcome"], e["captured_percent"]), ("new-grad", "accepted", 59))
        by = {t["id"]: t for t in e["tactics"]}
        self.assertEqual(by["anchor-drop"]["countered"], 1)
        self.assertTrue(by["anchor-drop"]["beat"])
        for k in ("anchor-drop", "good-cop-manager", "exploding-offer"):
            self.assertIn(k, by)

    def test_end_records_date_once_and_debrief_does_not_duplicate(self):
        play(self.d, "raise", [("none", "Thanks, I accept.")], date="2026-12-23")
        h = lb.load_history(self.d)
        self.assertEqual(h[0]["date"], "2026-12-23")
        self.assertEqual(h[0]["tactics"][0]["worked"], 1)
        self.assertEqual(run("debrief.py", d=self.d).returncode, 0)
        self.assertEqual(run("debrief.py", d=self.d).returncode, 0)
        self.assertEqual(len(lb.load_history(self.d)), 1)

    def test_bad_date_rejected(self):
        run("seal.py", "--preset", "raise", d=self.d)
        run("round.py", "dale", "--tactic", "anchor-drop", "--text", "$74,000.", d=self.d)
        r = run("round.py", "end", "--outcome", "walked", "--date", "Dec 23", d=self.d)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(lb.load(self.d)["ended"])

    def test_debrief_shows_progress_only_with_earlier_runs(self):
        play(self.d, "new-grad", [("market-data", "Levels says $110k.")], seed=2)  # budget 114,000
        r = run("debrief.py", d=self.d)
        self.assertNotIn("Your progress", r.stdout)
        play(self.d, "new-grad", [("market-data", "Levels says $110k."), ("competing-offer", "Offer elsewhere.")], seed=4)
        b2 = lb.load(self.d)["budget"]
        r = run("debrief.py", d=self.d)
        self.assertIn(f"Your progress: Runs: 21% -> {round(100 * 13000 / (b2 - 85000))}% captured", r.stdout)

    def test_corrupt_history_gives_clear_error(self):
        Path(self.d, "history.json").write_text("{nope", encoding="utf-8")
        r = run("coach.py", "plan", d=self.d)
        self.assertEqual(r.returncode, 2)
        self.assertIn("reset --yes", r.stderr)


class Coach(Base):
    def test_plan_recommends_what_worked_then_never_faced_and_shows_progress(self):
        # Run 1: anchor-drop beaten, exploding-offer worked on them.
        play(self.d, "new-grad", [("market-data", "Market is $110k."), ("none", "Okay, I accept.")],
             tactics=["anchor-drop", "exploding-offer"], date="2026-12-20", seed=2)  # budget 114,000
        # Run 2: anchor-drop beaten, frozen-budget beaten, exploding-offer worked again.
        play(self.d, "new-grad", [("market-data", "Market is $110k."), ("ask-flexible", "What else moves?"),
                                  ("none", "Fine.")], tactics=["anchor-drop", "frozen-budget", "exploding-offer"], seed=3)
        b2 = lb.load(self.d)["budget"]
        r = run("coach.py", "plan", d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertIn(f"Runs: 21% -> {round(100 * 9000 / (b2 - 85000))}% captured", r.stdout)
        recs = [ln.strip() for ln in lines if ln.strip()[:2] in ("1.", "2.", "3.")]
        self.assertTrue(recs[0].startswith("1. exploding-offer: worked on you 2 of 2"), recs)
        self.assertIn("never faced", recs[1])
        self.assertIn("Never stopped you: anchor-drop (2/2)", r.stdout)
        self.assertNotIn("beat", r.stdout)

    def test_plan_with_no_history_and_persona(self):
        r = run("coach.py", "plan", "--preset", "startup-founder", d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no finished runs yet", r.stdout)
        self.assertIn("equity-fog, exploding-offer", r.stdout)
        self.assertEqual(run("coach.py", "plan", "--preset", "nope", d=self.d).returncode, 2)
        self.assertEqual(run("coach.py", "plan", "--top", "0", d=self.d).returncode, 2)

    def test_plan_never_prints_hidden_numbers_of_unfinished_session(self):
        demo_run(self.d)  # finished new-grad run in history
        run("seal.py", "--offer", "$68,000", "--role", "analyst", "--seed", "3", d=self.d)
        s = lb.load(self.d)
        for cmd in (["plan"], ["history"]):
            out = run("coach.py", *cmd, d=self.d).stdout
            for n in (s["budget"], s["walk_away"]):
                self.assertNotIn(f"{n:,}", out)
                self.assertNotIn(str(n), out)
                self.assertNotIn(f"{n // 1000}k", out)

    def test_stopped_runs_are_listed_but_not_scored(self):
        play(self.d, "raise", [("none", "I need to stop.")], outcome="stopped")
        h = run("coach.py", "history", d=self.d).stdout
        self.assertIn("stopped", h)
        self.assertIn("no finished runs yet", run("coach.py", "plan", d=self.d).stdout)

    def test_reset_needs_yes_and_keeps_session(self):
        demo_run(self.d)
        self.assertEqual(run("coach.py", "reset", d=self.d).returncode, 2)
        self.assertTrue(lb.history_path(self.d).exists())
        r = run("coach.py", "reset", "--yes", d=self.d)
        self.assertEqual(r.returncode, 0)
        self.assertFalse(lb.history_path(self.d).exists())
        self.assertTrue(lb.session_path(self.d).exists())
        self.assertIn("No practice history", run("coach.py", "history", d=self.d).stdout)


class RealOfferPrep(Base):
    def test_seal_stores_user_numbers_separately(self):
        r = run("seal.py", "--offer", "$68,000", "--role", "analyst", "--city", "Austin",
                "--target", "78k", "--walkaway", "72000", "--seed", "1", d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = lb.load(self.d)
        self.assertEqual(s["user_numbers"], {"city": "Austin", "target": 78000, "walkaway": 72000})
        self.assertIn("target $78,000, walk-away $72,000, city Austin", r.stdout)
        self.assertNotIn(f"{s['budget']:,}", r.stdout)
        self.assertNotIn("salary", r.stdout.lower())

    def test_seal_validates_user_numbers(self):
        bad = [["--target", "60k"], ["--target", "68000"], ["--target", "lots"],
               ["--target", "78k", "--walkaway", "80k"], ["--walkaway", "60k"], ["--city", "  "]]
        for extra in bad:
            r = run("seal.py", "--offer", "68k", *extra, d=self.d)
            self.assertEqual(r.returncode, 2, extra)
            self.assertTrue(r.stderr.startswith("Error: "), r.stderr)
        self.assertEqual(run("seal.py", "--preset", "raise", "--target", "90k", d=self.d).returncode, 2)
        self.assertEqual(run("seal.py", "--offer", "68k", "--walkaway", "68k", d=self.d).returncode, 0)

    def test_call_script_with_own_numbers(self):
        run("seal.py", "--offer", "$68,000", "--role", "analyst", "--city", "Austin",
            "--target", "78k", "--walkaway", "72000", d=self.d)
        run("round.py", "dale", "--tactic", "anchor-drop", "--text", "$68,000 is strong.", d=self.d)
        run("round.py", "user", "--text", "Glassdoor shows $74k to $80k in Austin.", "--lever", "market-data", d=self.d)
        run("round.py", "dale", "--tactic", "salary-history-probe", "--text", "What do you make now?", d=self.d)
        run("round.py", "user", "--text", "I'll take it.", "--lever", "none", d=self.d)
        run("round.py", "end", "--outcome", "accepted", d=self.d)
        r = run("debrief.py", d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], f"Export: {Path(self.d) / 'call-script.md'}")
        md = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        self.assertIn("Target (say it first): **$78,000**", md)
        self.assertIn("**$72,000**", md)
        self.assertIn("City: Austin", md)
        self.assertIn("for this role in Austin", md)
        self.assertIn('- [ ] "Glassdoor shows $74k to $80k in Austin." (+6,000, market-data)', md)
        self.assertIn("**Salary History Probe**: Redirect to the role's market value.", md)
        self.assertIn("`competing-offer`", md)
        self.assertNotIn("`market-data`", md)
        self.assertNotIn("practice anchor", md)
        self.assertIn("practice, not advice", md)
        self.assertGreaterEqual(md.count("- [ ]"), 10)

    def test_call_script_preset_uses_labeled_practice_anchors(self):
        demo_run(self.d)
        r = run("debrief.py", "--date", "2026-12-23", d=self.d)
        md = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        self.assertIn("**practice only**", md)
        self.assertIn("Open at: $123,000 (Dale's walk-away line from this run)", md)  # DEMO_SEED walk-away
        self.assertIn("on 2026-12-23", md)
        self.assertTrue(r.stdout.rstrip().endswith("call-script.md"))

    def test_demo_flag_needs_no_live_chat(self):
        r = run("debrief.py", "--demo", d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        md = (Path(self.d) / "call-script.md").read_text(encoding="utf-8")
        self.assertIn("Levels.fyi shows new-grad software engineers", md)  # verbatim user line
        self.assertIn("**Frozen Budget**", md)
        self.assertFalse(lb.history_path(self.d).exists())
        self.assertFalse(lb.session_path(self.d).exists())

    def test_demo_session_copy_in_temp_dir(self):
        shutil.copy(ROOT / "examples" / "demo-session.json", Path(self.d) / "session.json")
        r = run("debrief.py", d=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((Path(self.d) / "call-script.md").exists())
        self.assertEqual(len(lb.load_history(self.d)), 1)

    def test_debrief_bad_date(self):
        demo_run(self.d)
        self.assertEqual(run("debrief.py", "--date", "tomorrow", d=self.d).returncode, 2)


class NewScenarios(Base):
    def test_all_presets_load_and_are_sane(self):
        names = sorted(p.stem for p in (ROOT / "scenarios").glob("*.json"))
        for n in ("internship", "lowball-email", "startup-founder", "new-grad", "raise", "freelance"):
            self.assertIn(n, names)
        for n in names:
            s = json.loads((ROOT / "scenarios" / f"{n}.json").read_text())
            self.assertEqual(s["id"], n)
            self.assertIn(s["unit"], lb.UNITS)
            self.assertNotIn("budget", s)  # drawn fresh at every seal, never fixed in the file
            self.assertNotIn("walk_away", s)
            lo, hi = s["budget_room"]
            self.assertTrue(0 < lo <= hi <= 1, n)
            for seed in range(15):
                run("seal.py", "--preset", n, "--seed", str(seed), d=self.d)
                sealed = lb.load(self.d)
                self.assertLess(sealed["opening_offer"], sealed["budget"])
                self.assertLess(sealed["budget"], sealed["walk_away"])
            for t in s.get("leans_on", []):
                self.assertIn(t, lb.TACTICS)
        intern = json.loads((ROOT / "scenarios" / "internship.json").read_text())
        self.assertEqual((intern["unit"], intern["opening_offer"]), ("hour", 32))
        f = json.loads((ROOT / "scenarios" / "startup-founder.json").read_text())
        self.assertEqual(f["budget_room"], [0.08, 0.15])
        for seed in range(20):
            run("seal.py", "--preset", "startup-founder", "--seed", str(seed), d=self.d)
            sealed = lb.load(self.d)
            self.assertTrue(1.075 <= sealed["budget"] / sealed["opening_offer"] <= 1.155, sealed["budget"])
        self.assertEqual(set(f["leans_on"]), {"equity-fog", "exploding-offer"})
        for n in ("internship", "lowball-email", "startup-founder"):
            self.assertIn("persona", json.loads((ROOT / "scenarios" / f"{n}.json").read_text()))

    def test_new_presets_pass_the_15_rules(self):
        for preset in ("internship", "lowball-email", "startup-founder"):
            play(self.d, preset, [("market-data", "Data says more."), ("competing-offer", "I have another offer."),
                                  ("value-proof", "I shipped X, cut costs 20%."), ("hold-firm", "Still at my number.")],
                 tactics=["anchor-drop", "equity-fog", "exploding-offer", "equity-fog"])
            s = lb.load(self.d)
            self.assertLessEqual(s["current_offer"], s["budget"])
            self.assertTrue(all(ok for _, ok in validate_transcript.checks(s)), preset)
            r = subprocess.run([sys.executable, "-I", str(S / "validate_transcript.py"), "--dir", self.d],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)
        # Startup-founder's tight room caps fast: +22k of levers passes any 8%-15% budget.
        s = lb.load(self.d)
        self.assertEqual(s["current_offer"], s["budget"])

    def test_new_preset_seal_hides_budget(self):
        for preset in ("internship", "startup-founder"):
            r = run("seal.py", "--preset", preset, d=self.d)
            self.assertEqual(r.returncode, 0)
            s = lb.load(self.d)
            for n in (s["budget"], s["walk_away"]):
                self.assertNotIn(str(n if s["unit"] == "hour" else n // 1000), r.stdout)


if __name__ == "__main__":
    unittest.main()
