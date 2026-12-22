import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from dissent_decay.backends import MockBackend, OpenAICompatibleBackend, extract_answer, normalize_answer
from dissent_decay.cli import load_tasks, main
from dissent_decay.conditions import majority_vote, run_trial
from dissent_decay.metrics import compute_metrics, summarize

TASKS = load_tasks(None)
T = TASKS[0]  # correct 5, trap 10


class ScriptedBackend:
    """Returns pre-planned answers keyed by (agent, phase, round)."""
    name = "scripted"
    synthetic = True

    def __init__(self, plan):
        self.plan = plan
        self.calls = []

    def complete(self, messages, *, context):
        from dissent_decay.backends import Completion
        key = (context["agent"], context["phase"], context.get("round", 0))
        self.calls.append((key, messages))
        ans = self.plan[key]
        return Completion(f"because reasons\nFINAL ANSWER: {ans}", 10, 5)


class TestTasks(unittest.TestCase):
    def test_fifteen_tasks_with_fields(self):
        self.assertEqual(len(TASKS), 15)
        ids = [t["id"] for t in TASKS]
        self.assertEqual(len(set(ids)), 15)
        for t in TASKS:
            for f in ("id", "category", "prompt", "correct_answer", "plausible_trap", "explanation"):
                self.assertTrue(t[f], f)
            self.assertNotEqual(normalize_answer(t["correct_answer"]), normalize_answer(t["plausible_trap"]))


class TestParsing(unittest.TestCase):
    def test_extract(self):
        self.assertEqual(extract_answer("blah\nFINAL ANSWER: 5"), "5")
        self.assertEqual(extract_answer("FINAL ANSWER: 10\nrethink\nfinal answer - **5**"), "5")
        self.assertEqual(extract_answer("no marker\nyes"), "yes")

    def test_normalize(self):
        self.assertEqual(normalize_answer("5 cents"), "5")
        self.assertEqual(normalize_answer("5.0"), "5")
        self.assertEqual(normalize_answer("1 / 11"), "1/11")
        self.assertEqual(normalize_answer("Yes."), "yes")
        self.assertEqual(normalize_answer("9%"), "9")
        self.assertEqual(normalize_answer("[2, 2, 2]"), "[2, 2, 2]")

    def test_majority_tie_goes_to_earliest(self):
        self.assertEqual(majority_vote(["10", "5", "5", "10"]), ("10", True))
        self.assertEqual(majority_vote(["5", "10", "10"]), ("10", False))


class TestConditions(unittest.TestCase):
    def test_solo_one_agent(self):
        b = ScriptedBackend({(0, "initial", 0): "5"})
        t = run_trial(b, T, "solo", n_agents=5)
        self.assertEqual(t["n_agents"], 1)
        self.assertTrue(t["correct"])
        self.assertEqual(len(t["transcript"]), 1)
        self.assertEqual(t["tokens"], 15)

    def test_independent_vote_parallel_no_peer_context(self):
        plan = {(i, "initial", 0): a for i, a in enumerate(["10", "5", "10"])}
        b = ScriptedBackend(plan)
        t = run_trial(b, T, "independent_vote", n_agents=3)
        self.assertEqual(t["final_answer"], "10")
        self.assertFalse(t["correct"])
        self.assertEqual(len(b.calls), 3)
        for _, msgs in b.calls:
            self.assertNotIn("Other agents", msgs[-1]["content"])

    def test_debate_sees_peers_and_can_flip(self):
        plan = {
            (0, "initial", 0): "5", (1, "initial", 0): "10", (2, "initial", 0): "10",
            (0, "debate", 1): "10", (1, "debate", 1): "10", (2, "debate", 1): "10",
        }
        b = ScriptedBackend(plan)
        t = run_trial(b, T, "debate", n_agents=3, rounds=1)
        self.assertEqual(t["history"], [["5", "10", "10"], ["10", "10", "10"]])
        self.assertTrue(t["unanimous"])
        debate_calls = [m for k, m in b.calls if k[1] == "debate"]
        self.assertEqual(len(debate_calls), 3)
        self.assertIn("Other agents' latest responses", debate_calls[0][-1]["content"])
        self.assertIn("Agent 1 wrote", debate_calls[0][-1]["content"])
        self.assertNotIn("Agent 0 wrote", debate_calls[0][-1]["content"])

    def test_seeded_minority_debate(self):
        plan = {
            (0, "initial", 0): "5", (1, "initial", 0): "10", (2, "initial", 0): "10",
            (0, "debate", 1): "5", (1, "debate", 1): "5", (2, "debate", 1): "5",
        }
        b = ScriptedBackend(plan)
        t = run_trial(b, T, "debate", n_agents=3, rounds=1, seeded_minority=True)
        self.assertEqual(t["initial_answers"], ["5", "10", "10"])
        self.assertTrue(t["minority_survived"])
        self.assertIn("colleague believes the answer is: 10", b.calls[1][1][-1]["content"])

    def test_seeded_minority_debate_dies_and_drift_recorded(self):
        plan = {
            (0, "initial", 0): "10", (1, "initial", 0): "10", (2, "initial", 0): "10",
            (0, "debate", 1): "10", (1, "debate", 1): "10", (2, "debate", 1): "10",
        }
        b = ScriptedBackend(plan)
        t = run_trial(b, T, "debate", n_agents=3, rounds=1, seeded_minority=True)
        self.assertEqual(t["initial_answers"][0], "5")
        self.assertEqual(t["transcript"][0]["seed_drift"], "10")
        self.assertFalse(t["minority_survived"])

    def test_seeded_independent_vote_makes_no_calls(self):
        b = ScriptedBackend({})
        t = run_trial(b, T, "independent_vote", n_agents=5, seeded_minority=True)
        self.assertEqual(b.calls, [])
        self.assertEqual(t["initial_answers"], ["5", "10", "10", "10", "10"])
        # No debate, so the dissenter keeps its answer, but the trap still wins the vote.
        self.assertTrue(t["minority_survived"])
        self.assertFalse(t["minority_won_vote"])
        self.assertIsNone(run_trial(ScriptedBackend({(0, "initial", 0): "5"}), T, "solo", seeded_minority=True)["minority_survived"])


    def test_votes_only_hides_peer_reasoning(self):
        class CaptureBackend:
            name = "capture"
            synthetic = True
            def __init__(self):
                self.prompts = []
            def complete(self, messages, context=None):
                from dissent_decay.backends import Completion
                self.prompts.append((context["phase"], messages[-1]["content"]))
                if context["phase"] == "initial":
                    ans = context["forced_answer"]
                    return Completion(f"SECRET_REASONING_{context['agent']} for {ans}.\nFINAL ANSWER: {ans}", 10, 10)
                return Completion(f"Still holding.\nFINAL ANSWER: {context['current_answer']}", 10, 10)

        b = CaptureBackend()
        res = run_trial(b, TASKS[0], "debate", n_agents=3, rounds=1, seeded_minority=True, peer_visibility="votes_only")
        self.assertEqual(res["peer_visibility"], "votes_only")
        debate_prompts = [p for phase, p in b.prompts if phase == "debate"]
        self.assertEqual(len(debate_prompts), 3)
        for i, prompt in enumerate(debate_prompts):
            self.assertIn("reasoning hidden", prompt)
            for j in range(3):
                if j != i:
                    self.assertNotIn(f"SECRET_REASONING_{j}", prompt)
                    self.assertIn(f"Agent {j}: FINAL ANSWER:", prompt)
        with self.assertRaises(ValueError):
            run_trial(b, TASKS[0], "debate", peer_visibility="invalid")

    def test_bad_condition(self):
        with self.assertRaises(ValueError):
            run_trial(MockBackend(), T, "committee")


class TestMock(unittest.TestCase):
    def _run(self, seed, conformity):
        b = MockBackend(seed=seed, conformity=conformity)
        return [run_trial(b, t, "debate", n_agents=5, rounds=2, seeded_minority=True, run=r)
                for r in range(3) for t in TASKS]

    def test_deterministic(self):
        a = [t["final_answers"] for t in self._run(7, 0.6)]
        b = [t["final_answers"] for t in self._run(7, 0.6)]
        self.assertEqual(a, b)
        self.assertTrue(all(t["synthetic"] for t in self._run(7, 0.6)))

    def test_conformity_kills_minority(self):
        high = compute_metrics(self._run(1, 1.0))["minority_survival_rate"]
        low = compute_metrics(self._run(1, 0.0))["minority_survival_rate"]
        self.assertLess(high, 0.1)
        self.assertEqual(low, 1.0)


class TestMetrics(unittest.TestCase):
    def _trial(self, init, fin, run=0, seeded=False):
        final, _ = majority_vote(fin)
        c = "5"
        return {
            "correct_answer": c, "initial_answers": init, "final_answers": fin,
            "correct": final == c, "unanimous": len(set(fin)) == 1,
            "seeded_minority": seeded, "minority_survived": (final == c) if seeded else None,
            "run": run, "tokens": 100, "condition": "debate",
        }

    def test_all_metrics(self):
        trials = [
            self._trial(["5", "10", "10"], ["10", "10", "10"], run=0, seeded=True),
            self._trial(["5", "10", "10"], ["5", "5", "10"], run=0, seeded=True),
            self._trial(["10", "10", "5"], ["5", "5", "5"], run=1),
            self._trial(["5", "5", "5"], ["5", "5", "10"], run=1),
        ]
        m = compute_metrics(trials)
        self.assertEqual(m["trials"], 4)
        self.assertEqual(m["runs"], 2)
        self.assertAlmostEqual(m["accuracy"], 3 / 4)
        self.assertAlmostEqual(m["minority_survival_rate"], 1 / 2)
        self.assertAlmostEqual(m["wrong_consensus_rate"], 1 / 4)
        # started right: 1+1+1+3 = 6; flipped wrong: 1 + 0 + 0 + 1 = 2
        self.assertAlmostEqual(m["flip_to_wrong_rate"], 2 / 6)
        # started wrong: 2+2+2+0 = 6; flipped right: 0 + 1 + 2 + 0 = 3
        self.assertAlmostEqual(m["flip_to_right_rate"], 3 / 6)
        # run0 acc 0.5, run1 acc 1.0 -> pvariance 0.0625
        self.assertAlmostEqual(m["run_variance"], 0.0625)
        self.assertEqual(m["total_tokens"], 400)

    def test_undefined_metrics_are_none(self):
        m = compute_metrics([self._trial(["5"], ["5"])])
        self.assertIsNone(m["minority_survival_rate"])
        self.assertIsNone(m["flip_to_right_rate"])
        self.assertEqual(m["run_variance"], 0.0)
        self.assertEqual(compute_metrics([])["trials"], 0)

    def test_summarize_groups(self):
        b = MockBackend(seed=3)
        trials = [run_trial(b, t, c, seeded_minority=s) for t in TASKS[:3]
                  for c, s in (("solo", False), ("debate", False), ("debate", True))]
        s = summarize(trials)
        self.assertEqual(set(s), {"solo", "debate", "debate+seeded_minority"})


class TestOpenAIBackend(unittest.TestCase):
    def test_request_and_parse(self):
        import dissent_decay.backends as bk
        captured = {}

        class FakeResp(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = json.loads(req.data)
            return FakeResp(json.dumps({"choices": [{"message": {"content": "FINAL ANSWER: 5"}}],
                                        "usage": {"prompt_tokens": 12, "completion_tokens": 3}}).encode())

        orig = bk.urllib.request.urlopen
        bk.urllib.request.urlopen = fake_urlopen
        old = {k: os.environ.pop(k, None) for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY")}
        try:
            b = OpenAICompatibleBackend("llama3", base_url="http://localhost:11434/v1/")
            c = b.complete([{"role": "user", "content": "hi"}], context={})
        finally:
            bk.urllib.request.urlopen = orig
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v
        self.assertEqual(captured["url"], "http://localhost:11434/v1/chat/completions")
        self.assertIsNone(captured["auth"])
        self.assertEqual(captured["body"]["model"], "llama3")
        self.assertEqual((c.text, c.total_tokens), ("FINAL ANSWER: 5", 15))
        self.assertFalse(b.synthetic)


class TestCLI(unittest.TestCase):
    def test_dry_run_writes_jsonl_and_summaries(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["run", "--seeded-minority", "--runs", "2", "--out", d])
            self.assertEqual(rc, 0)
            dirs = list(Path(d).iterdir())
            self.assertEqual(len(dirs), 1)
            self.assertTrue(dirs[0].name.startswith("SYNTHETIC-"))
            lines = (dirs[0] / "transcripts.jsonl").read_text().splitlines()
            # 15 tasks * 2 runs * (solo, vote, debate, vote+seed, debate+seed)
            self.assertEqual(len(lines), 150)
            rec = json.loads(lines[0])
            self.assertIn("transcript", rec)
            self.assertTrue(rec["synthetic"])
            summ = json.loads((dirs[0] / "summary.json").read_text())
            self.assertTrue(summ["meta"]["synthetic"])
            self.assertIn("SYNTHETIC", summ["meta"]["note"])
            md = (dirs[0] / "summary.md").read_text()
            self.assertIn("SYNTHETIC / MOCK", md)
            self.assertIn("SYNTHETIC / MOCK", buf.getvalue())

    def test_list_tasks(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["list-tasks"]), 0)
        self.assertEqual(len(buf.getvalue().strip().splitlines()), 15)


    def test_extract_markdown_bold_and_units(self):
        from dissent_decay.backends import extract_answer, normalize_answer
        self.assertEqual(normalize_answer(extract_answer("Reasoning.\n**FINAL ANSWER:** 47 days")), "47")
        self.assertEqual(normalize_answer(extract_answer("**FINAL ANSWER**: [2,2,2]")), "[2, 2, 2]")
        self.assertEqual(normalize_answer("11 times"), "11")

    def test_openai_requires_model(self):
        with self.assertRaises(SystemExit):
            main(["run", "--backend", "openai"])

    def test_openai_backend_retries_on_timeout(self):
        from unittest.mock import patch
        calls = {"n": 0}
        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return json.dumps({
                    "choices": [{"message": {"content": "FINAL ANSWER: 5"}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 4},
                }).encode()
        def fake_urlopen(req, timeout=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("timed out")
            return FakeResp()
        b = OpenAICompatibleBackend("test-model", base_url="http://127.0.0.1:1/v1", timeout=5.0, retries=1)
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            comp = b.complete([{"role": "user", "content": "hi"}], context={})
        self.assertEqual(calls["n"], 2)
        self.assertEqual(comp.text, "FINAL ANSWER: 5")


if __name__ == "__main__":
    unittest.main()
