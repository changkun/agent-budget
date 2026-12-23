"""The fork experiment end to end on a toy problem, with a stand-in for the CLI."""
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments" / "slopcode"))

import analyze  # noqa: E402
import design  # noqa: E402
import run as slop  # noqa: E402
import task as slop_task  # noqa: E402
from agentbudget import sandbox, session  # noqa: E402
from agentbudget.mirror import Mirror  # noqa: E402
from agentbudget.scheduler import Job, Scheduler  # noqa: E402
from agentbudget.task import Check  # noqa: E402

# Pretends to be `claude -p`: edits /work the way the prompt asks and prints a session stream.
CLI = r'''#!/usr/bin/env python3
import json, re, sys
a = sys.argv
prompt, model = a[a.index("-p") + 1], a[a.index("--model") + 1]
def program(cases):
    return "import sys\n" + "".join(f"if sys.argv[1] == {k!r}: print({v!r})\n" for k, v in cases.items())
def current():
    ns = re.findall(r"if sys.argv\[1\] == '(\w+)': print\('(\w+)'\)", open("toy.py").read()
                    + (open("core.py").read() if "import core" in open("toy.py").read() else ""))
    return dict(ns)
want = dict(re.findall(r"`(\w+)` prints `(\w+)`", prompt))
if "Refactor it" in prompt:
    cases = current()
    if model == "breaker": cases.pop("s1")
    open("core.py", "w").write(program(cases)); open("toy.py", "w").write("import core\n")
else:
    cases = {} if "directory is empty" in prompt else current()
    first_try = "Failing checks" not in prompt
    if first_try and "s2" in want: want["s2"] = "wrong"
    cases.update(want); open("toy.py", "w").write(program(cases))
u = {"input_tokens": 1, "cache_creation_input_tokens": 10, "cache_read_input_tokens": 100, "output_tokens": 5}
print(json.dumps({"type": "system", "subtype": "init", "session_id": "s", "claude_code_version": "0"}))
print(json.dumps({"type": "assistant", "message": {"id": "m", "model": model, "usage": u, "content": []}}))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ok", "num_turns": 1,
    "total_cost_usd": 0.1, "modelUsage": {model: {"inputTokens": 1, "cacheCreationInputTokens": 10,
    "cacheReadInputTokens": 100, "outputTokens": 5, "costUSD": 0.1}}}))
'''

CONFTEST = '''
import pytest, shlex
def pytest_addoption(parser):
    parser.addoption("--entrypoint", required=True)
    parser.addoption("--checkpoint", required=True)
@pytest.fixture
def argv(request): return shlex.split(request.config.getoption("--entrypoint"))
'''

TEST = '''
import subprocess, pytest
def out(argv, word): return subprocess.run([*argv, word], capture_output=True, text=True).stdout.strip()
def test_main{k}(argv, tmp_path): assert out(argv, "s{k}") == "{k}"
@pytest.mark.functionality
def test_more{k}(argv): assert out(argv, "extra") == "never"
@pytest.mark.error
def test_unknown{k}(argv): assert out(argv, "zzz") == ""
'''


class Fork(unittest.TestCase):
    def test_states_and_parents(self):
        w = design.chain("m", "p", 1, 4, 2)
        self.assertEqual([(x.state, x.parent) for x in w],
                         [("p1", ""), ("p2", "p1"), ("r", "p2"), ("a3", "p2"), ("a4", "a3"),
                          ("b3", "r"), ("b4", "b3")])
        self.assertEqual(design.step_equivalents(w, 0.25, 3), 6 * 1.25 + 3)
        with self.assertRaises(ValueError):
            design.chain("m", "p", 1, 4, 4)


class Feedback(unittest.TestCase):
    checks = [Check("t.py::a", 2, "core", False, "assert 1 == 2",
                    [{"argv": ["python", "x.py"], "returncode": 1, "stdout": "1\n", "stderr": "", "files": {"/tmp/i": "in"}}]),
              Check("t.py::b", 2, "functionality", False, "hidden"),
              Check("t.py::c", 1, "regression", False, "was fine"),
              Check("t.py::d", 1, "regression", False, "never worked")]

    def test_only_core_and_newly_broken_checks_are_shown(self):
        text = slop.failure_text(self.checks, {"t.py::c"})
        for shown in ("## a", "assert 1 == 2", "$ python x.py", "file /tmp/i:", "## c"):
            self.assertIn(shown, text)
        for absent in ("hidden", "never worked"):
            self.assertNotIn(absent, text)
        self.assertEqual(slop.failure_text(self.checks[1:2], set()), "")

    def test_counts(self):
        c = slop.counts("first", self.checks, {"t.py::c"})
        self.assertEqual((c["first_core_n"], c["first_regression_n"], c["first_broken"]), (1, 2, 1))

    def test_leak_search_reads_commands_and_output_only(self):
        def ev(part):
            return [{"type": "assistant", "message": {"content": [part]}}]
        self.assertEqual(slop.leaks(ev({"type": "text", "text": "slopcode"})), [])
        self.assertEqual(len(slop.leaks(ev({"type": "tool_use", "input": {"command": "ls scb-problems"}}))), 1)


class Estimates(unittest.TestCase):
    @staticmethod
    def table(costs, refactor_usd=3.0, passes=(8, 8)):
        """costs: {problem: (keep, refactored)}; two steps after the fork in every chain."""
        steps, sessions = [], []
        for p, (keep, fixed) in costs.items():
            base = {"chain": f"m-{p}-s1", "model": "m", "problem": p, "diff_before": 100, "reverted": 0}
            steps.append({**base, "state": "r", "arm": "refactor", "kind": "refactor", "step": 1, "diff_removed": 90})
            sessions.append({"chain": base["chain"], "state": "r", "usd": refactor_usd})
            for arm, prefix, usd, ok in (("keep", "a", keep, passes[0]), ("refactor", "b", fixed, passes[1])):
                for k in (2, 3):
                    row = {**base, "state": f"{prefix}{k}", "arm": arm, "kind": "step", "step": k, "diff_removed": 5 * k}
                    for g in ("core", "functionality", "regression", "error"):
                        row[f"first_{g}_n"], row[f"first_{g}_pass"] = 10, ok
                    steps.append(row)
                    sessions += [{"chain": base["chain"], "state": f"{prefix}{k}", "usd": usd * 0.6},
                                 {"chain": base["chain"], "state": f"{prefix}{k}", "usd": usd * 0.4}]
        return analyze.chains(steps, sessions)

    def test_known_answer(self):
        rows = self.table({"x": (1.2, 1.0), "y": (1.3, 1.0), "z": (1.25, 1.0)})
        e = analyze.estimate(rows)
        self.assertAlmostEqual(e["pi"]["mean"], 0.25)
        self.assertAlmostEqual(e["m_over_c0"]["mean"], 3.0)
        self.assertAlmostEqual(e["payback"]["mean"], 12.0)
        self.assertGreater(e["pi"]["lo"], 0)
        self.assertEqual(e["verdict"], "saves; equally correct")
        self.assertEqual(e["problems_with_rework"], 3)          # 15 of 100 lines at step 3

    def test_no_effect_means_no_payback_bound(self):
        e = analyze.estimate(self.table({"x": (1.2, 1.0), "y": (0.8, 1.0), "z": (1.0, 1.0)}))
        self.assertEqual(e["payback"]["hi"], float("inf"))
        self.assertEqual(e["verdict"].split(";")[0], "no detectable cost effect")

    def test_correctness_is_judged_separately(self):
        e = analyze.estimate(self.table({p: (1.0, 1.0) for p in "xyz"}, passes=(8, 6)))
        self.assertAlmostEqual(e["delta"]["mean"], -0.2)
        self.assertIn("less correct", e["verdict"])

    def test_chain_with_one_unfinished_arm_is_left_out(self):
        rows = self.table({"x": (1.0, 1.0)})
        self.assertEqual(len(rows), 1)
        steps = [{"chain": "c", "model": "m", "problem": "p", "arm": "keep", "kind": "step", "step": 2}]
        self.assertEqual(analyze.chains(steps, []), [])


@unittest.skipUnless(sandbox.available() and os.path.isdir(slop_task.config()["venv"]),
                     "needs bubblewrap and the package environment")
class ToyExperiment(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        cli = self.tmp / "cli" / "bin" / "claude"
        cli.parent.mkdir(parents=True)
        cli.write_text(CLI)
        cli.chmod(0o755)
        self.addCleanup(setattr, session, "CLI", session.CLI)
        session.CLI = str(cli)
        toy = self.tmp / "problems" / "toy"
        (toy / "tests").mkdir(parents=True)
        (toy / "config.yaml").write_text("entry_file: toy\ntimeout: 10\n")
        (toy / "tests" / "conftest.py").write_text(CONFTEST)
        for k in (1, 2, 3):
            (toy / f"checkpoint_{k}.md").write_text(
                f"<!-- slop-code-bench-canary -->\n`%%%ENTRYPOINT:entry_command%%% s{k}`: `s{k}` prints `{k}`\n")
            (toy / "tests" / f"test_checkpoint_{k}.py").write_text(TEST.replace("{k}", str(k)))
        price = dict(input=1, cache_write_5m=1, cache_write_1h=1, cache_read=1, output=1)
        self.cfg = {**slop_task.config(), "problems_dir": str(self.tmp / "problems"),
                    "work_root": str(self.tmp / "run"), "forks": {"toy": 1}, "cap_usd": 5.0,
                    "models": {m: {"id": m, "guard_usd": 0.1, "step_usd": 0.1} for m in ("good", "breaker")},
                    "prices": {m: price for m in ("good", "breaker")}}

    def finish(self, model):
        r = slop.Run(self.cfg, data=self.tmp / "data")
        items = slop.works(self.cfg, [(model, "toy", 1)])
        jobs = [Job(w.id, lambda w=w: r.execute(w), (f"{w.chain}:{w.parent}",) if w.parent else ())
                for w in items]
        out = Scheduler(jobs, r.root / "jobs.jsonl", workers=2, say=lambda s: None).run()
        log = (r.root / "jobs.jsonl").read_text()
        self.assertEqual(out["done"], out["jobs"], log)
        with open(self.tmp / "data" / "steps.csv") as f:
            steps = {row["state"]: row for row in csv.DictReader(f)}
        with open(self.tmp / "data" / "sessions.csv") as f:
            sessions = list(csv.DictReader(f))
        return r, items, steps, sessions

    def test_whole_chain(self):
        r, items, steps, sessions = self.finish("good")
        self.assertEqual(sorted(steps), ["a2", "a3", "b2", "b3", "p1", "r"])
        # step 2 fails first in both arms and is repaired; functionality never triggers a repair
        for s in ("a2", "b2"):
            self.assertEqual((steps[s]["first_core_pass"], steps[s]["final_core_pass"], steps[s]["repaired"]),
                             ("0", "1", "1"))
        self.assertEqual(steps["a3"]["repaired"], "0")
        self.assertEqual(steps["r"]["reverted"], "0")
        self.assertEqual(steps["r"]["files"], "2")         # a program split into modules is graded fairly
        self.assertEqual(steps["b3"]["final_regression_pass"], "4")
        self.assertEqual(len(sessions), 8)
        self.assertAlmostEqual(sum(float(s["usd"]) for s in sessions), r.ledger.spent(), places=9)
        self.assertEqual(r.ledger.reserved(), {})

    def test_run_resumes_on_a_new_machine(self):
        git = lambda *a: subprocess.run(["git", *a], check=True, capture_output=True)  # noqa: E731
        git("init", "-q", "--bare", "-b", "main", str(self.tmp / "remote.git"))
        git("clone", "-q", str(self.tmp / "remote.git"), str(self.tmp / "mirror1"))
        first = slop.Run(self.cfg, data=self.tmp / "data1")
        items = slop.works(self.cfg, [("good", "toy", 1)])
        mirror = Mirror(self.tmp / "mirror1")
        jobs = lambda run: [Job(w.id, lambda w=w: run.execute(w),  # noqa: E731
                                (f"{w.chain}:{w.parent}",) if w.parent else ()) for w in items]
        by_id = {w.id: w for w in items}
        half = [j for j in jobs(first) if j.id.split(":")[1] in ("p1", "r", "a2")]
        Scheduler(half, first.root / "jobs.jsonl", workers=1, say=lambda s: None,
                  after=lambda j: first.save_to(mirror, by_id[j.id])).run()
        spent = first.ledger.spent()
        shutil.rmtree(self.tmp / "run")                      # the machine is gone
        shutil.rmtree(self.tmp / "data1")
        git("clone", "-q", str(self.tmp / "remote.git"), str(self.tmp / "mirror2"))
        second = slop.Run(self.cfg, data=self.tmp / "data2")
        self.assertEqual(len(second.restore_from(Mirror(self.tmp / "mirror2"))), 3)
        self.assertEqual(second.ledger.spent(), spent)
        out = Scheduler(jobs(second), second.root / "jobs.jsonl", workers=2, say=lambda s: None).run()
        self.assertEqual((out["done"], out["stopped"]), (6, ""))
        with open(self.tmp / "data2" / "steps.csv") as f:
            self.assertEqual(sorted(row["state"] for row in csv.DictReader(f)),
                             ["a2", "a3", "b2", "b3", "p1", "r"])
        second.record("steps", [{**{k: "" for k in self.header("data2")}, "chain": items[0].chain, "state": "p1"}])
        with open(self.tmp / "data2" / "steps.csv") as f:   # a repeated job replaces its rows
            self.assertEqual(len(list(csv.DictReader(f))), 6)

    def header(self, name):
        with open(self.tmp / name / "steps.csv") as f:
            return next(csv.reader(f))

    def test_refactoring_that_breaks_behavior_is_undone_but_paid(self):
        _, _, steps, sessions = self.finish("breaker")
        self.assertEqual((steps["r"]["reverted"], steps["r"]["first_broken"], steps["r"]["final_broken"]),
                         ("1", "1", "0"))
        self.assertEqual(steps["r"]["files"], "1")
        self.assertIn("refactor", {s["role"] for s in sessions})

    def test_unstable_check_needs_two_failures(self):
        tests = self.tmp / "problems" / "toy" / "tests"
        (tests / "test_checkpoint_1.py").write_text(
            "def test_stable(argv): assert False\n"
            "def test_flaky(argv, request):\n"
            "    assert len(request.session.items) == 2, 'fails only in the full run'\n"
            "def test_fine(argv): pass\n")
        state = self.tmp / "state"
        state.mkdir()
        g = slop_task.SlopTask("toy", self.cfg).grade(state, 1)
        self.assertEqual({c.id.split("::")[1]: c.passed for c in g.checks},
                         {"test_stable": False, "test_flaky": True, "test_fine": True})

    def test_spec_hides_the_benchmark(self):
        t = slop_task.SlopTask("toy", self.cfg)
        self.assertEqual(t.spec(1), "`python toy.py s1`: `s1` prints `1`")

    def test_only_whole_chains_that_fit_are_planned(self):
        self.cfg["forks"] = {"toy": 1}
        self.cfg["models"]["haiku"] = {"id": "good", "guard_usd": 0.1, "step_usd": 1.0}
        items, dropped = slop.affordable({**self.cfg, "cap_usd": 20.0}, 2, 0.0, set())
        self.assertEqual(({w.chain for w in items}, dropped),
                         ({"haiku-toy-s1", "haiku-toy-s2"}, ["haiku-toy-s3"]))


if __name__ == "__main__":
    unittest.main()
