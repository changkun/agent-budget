"""Generic package: gate, sandbox, store, ledger, scheduler, session parsing, metrics."""
import json
import shutil
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from agentbudget import metrics, sandbox, session
from agentbudget.gate import Gate
from agentbudget.ledger import CapReached, Ledger
from agentbudget.pricing import Usage, UsageError, cost, session_usage
from agentbudget.sandbox import Sandbox
from agentbudget.scheduler import Job, Scheduler, Skip
from agentbudget.store import Store

PRICES = {"m": {"input": 2.0, "cache_write_5m": 2.5, "cache_write_1h": 4.0, "cache_read": 0.1,
                "output": 10.0},
          "h": {"input": 0.1, "cache_write_5m": 0.1, "cache_write_1h": 0.2, "cache_read": 0.01,
                "output": 0.5, "above_tier": {"input": 0.5, "cache_write_5m": 0.6,
                "cache_write_1h": 1.0, "cache_read": 0.05, "output": 2.5}}}


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)


def request(mid, inp, cw, read, out, model="m"):
    return {"type": "assistant", "message": {"id": mid, "model": model, "usage": {
        "input_tokens": inp, "cache_creation_input_tokens": cw, "cache_read_input_tokens": read,
        "output_tokens": out}}}


def result(inp, cw, read, out, model="m", usd=0.5, **kw):
    return {"type": "result", "subtype": "success", "is_error": False, "result": "ok",
            "num_turns": 2, "total_cost_usd": usd, "modelUsage": {model: {
                "inputTokens": inp, "cacheCreationInputTokens": cw, "cacheReadInputTokens": read,
                "outputTokens": out, "costUSD": usd}}, **kw}


def lines(*events):
    return [json.dumps(e) + "\n" for e in events]


class SessionReading(unittest.TestCase):
    def test_totals_confirmed_by_the_stream(self):
        s = session.read(lines(request("a", 1, 100, 1000, 5), request("a", 1, 100, 1000, 9),
                               request("b", 1, 50, 1100, 5), result(2, 150, 2100, 400)),
                         "", model="m", prices=PRICES)
        self.assertEqual(s.usage["m"], Usage(2, 0, 150, 2100, 400))
        self.assertAlmostEqual(s.usd, (2 * 2 + 150 * 4 + 2100 * 0.1 + 400 * 10) / 1e6)

    def test_mismatch_is_not_a_result_but_keeps_its_cost(self):
        with self.assertRaises(session.SessionError) as e:
            session.read(lines(request("a", 1, 100, 1000, 5), result(9, 100, 1000, 5, usd=0.7)),
                         "", model="m", prices=PRICES)
        self.assertEqual(e.exception.usd, 0.7)

    def test_budget_stop_is_a_result(self):
        s = session.read(lines(request("a", 1, 100, 1000, 5),
                               result(1, 100, 1000, 5, subtype="error_max_budget_usd", is_error=True)),
                         "", model="m", prices=PRICES)
        self.assertEqual(s.stopped, "budget")

    def test_limit_and_login_errors_are_unavailable(self):
        for text in ("You've hit your weekly limit", "API Error: 529 overloaded", "Not logged in"):
            with self.assertRaises(session.Unavailable):
                session.read(lines(result(0, 0, 0, 0, usd=0, is_error=True, result=text)), "",
                             model="m", prices=PRICES)

    def test_errors_that_waiting_does_not_cure(self):
        for text in ("API Error: response exceeded the 128000 output token maximum",
                     "API Error: 400 output blocked by content filtering policy"):
            with self.assertRaises(session.SessionError) as e:
                session.read(lines(request("a", 1, 0, 0, 5), result(1, 0, 0, 5, usd=1.6, is_error=True,
                                                                  result=text)), "", model="m", prices=PRICES)
            self.assertNotIsInstance(e.exception, session.Unavailable)
            self.assertEqual(e.exception.usd, 1.6)

    def test_death_without_a_result_is_never_a_result(self):
        with self.assertRaises(session.SessionError) as e:
            session.read(lines(request("a", 1, 10, 20, 3)), "Killed", model="m", prices=PRICES)
        self.assertIsNone(e.exception.usd)                 # unknown: the caller charges the limit
        with self.assertRaises(session.Unavailable) as e:
            session.read([], "", model="m", prices=PRICES, stopped="timeout", guard_usd=2)
        self.assertEqual(e.exception.usd, 0)

    def test_timeout_costs_its_limit(self):
        s = session.read(lines(request("a", 1, 10, 20, 3)), "", model="m", prices=PRICES,
                         stopped="timeout", guard_usd=2)
        self.assertEqual((s.usd, s.exact, s.stopped), (2, False, "timeout"))

    def test_a_normal_answer_that_mentions_limits_is_fine(self):
        s = session.read(lines(request("a", 1, 0, 0, 5),
                               result(1, 0, 0, 5, result="handles HTTP 429 rate limits")),
                         "", model="m", prices=PRICES)
        self.assertEqual(s.stopped, "")

    def test_model_priced_by_prompt_length_uses_the_cli_figure(self):
        self.assertEqual(cost({"h": Usage(output=1000)}, PRICES, {"h": 0.123}), 0.123)
        self.assertAlmostEqual(cost({"h": Usage(output=1000)}, PRICES, {}), 0.0025)
        with self.assertRaises(UsageError):
            cost({"x": Usage()}, PRICES, {})

    def test_killed_session_counts_what_the_stream_shows(self):
        self.assertEqual(session_usage([request("a", 1, 10, 20, 3)], "m")["m"].cache_read, 20)


class LedgerRules(Temp):
    def test_parallel_reservations_cannot_pass_the_cap(self):
        led, ok = Ledger(self.tmp / "l.jsonl", 10.0, poll_s=0.001), []

        def worker():
            for _ in range(20):
                try:
                    rid = led.reserve(1.5)
                except CapReached:
                    return
                time.sleep(0.001)
                led.settle(rid, 1.4)
                ok.append(1)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertLessEqual(led.spent(), 10.0)
        self.assertGreaterEqual(len(ok), 5)
        self.assertEqual(led.reserved(), {})

    def test_open_reservation_blocks_until_settled(self):
        led = Ledger(self.tmp / "l", 10, poll_s=0.01)
        rid = led.reserve(9)
        threading.Timer(0.1, lambda: led.settle(rid, 1)).start()
        t0 = time.time()
        led.reserve(5)
        self.assertGreater(time.time() - t0, 0.05)
        with self.assertRaises(CapReached):
            led.reserve(9.5)

    def test_crash_leftovers_are_charged_in_full(self):
        rid = Ledger(self.tmp / "l", 10).reserve(4)
        led = Ledger(self.tmp / "l", 10)
        self.assertEqual(led.settle_all_open("crash"), {rid: 4})
        self.assertEqual((led.spent(), led.reserved()), (4, {}))


class States(Temp):
    def tree(self, **files):
        d = Path(tempfile.mkdtemp(dir=self.tmp))
        for name, text in files.items():
            (d / name.replace("__", "/")).parent.mkdir(parents=True, exist_ok=True)
            (d / name.replace("__", "/")).write_text(text)
        return d

    def test_fork_bundle_restore(self):
        s = Store(self.tmp / "a.git")
        one = self.tree(**{"main.py": "a = 1\nb = 2\n", "pkg__x.py": "x = 1\n"})
        s.save("p1", one)
        s.save("a2", self.tree(**{"main.py": "a = 1\nb = 3\nc = 4\n", "pkg__x.py": "x = 1\n"}), "p1")
        s.save("r", self.tree(**{"main.py": "b = 2\n"}), "p1")
        self.assertEqual(s.diff_stat("p1", "a2"), {"before": 3, "added": 2, "removed": 1})
        bundle = s.export(self.tmp / "s.bundle")
        shutil.rmtree(self.tmp / "a.git")
        again = Store.restore_from(bundle, self.tmp / "b.git")
        out = again.checkout("p1", self.tmp / "out")
        self.assertEqual((out / "pkg" / "x.py").read_text(), "x = 1\n")
        self.assertEqual(sorted(again.states()), ["a2", "p1", "r"])
        self.assertFalse((out / ".git").exists())

    def test_parallel_use_of_one_state(self):
        s = Store(self.tmp / "a.git")
        s.save("p1", self.tree(**{f"f{i}.py": f"{i}\n" for i in range(40)}))
        sizes = []

        def use(i):
            out = s.checkout("p1", self.tmp / str(i) / "work")
            (out / "new.py").write_text(str(i))
            s.save(f"a{i}", out, "p1")
            sizes.append(len(list(s.checkout(f"a{i}", self.tmp / str(i) / "again").iterdir())))

        threads = [threading.Thread(target=use, args=(i,)) for i in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sizes, [41] * 8)

    def test_agent_repository_and_ignore_file_do_not_hide_code(self):
        d = self.tree(**{"main.py": "1\n", ".gitignore": "data.json\n", "data.json": "{}",
                         "__pycache____m.pyc": "x", ".git__HEAD": "ref"})
        s = Store(self.tmp / "a.git")
        s.save("p1", d)
        out = s.checkout("p1", self.tmp / "out")
        self.assertEqual(sorted(p.name for p in out.iterdir()), [".gitignore", "data.json", "main.py"])


class Scheduling(Temp):
    def go(self, jobs, **kw):
        kw = {"workers": 3, "say": lambda s: None, "first_pause_s": 0.05, "max_pause_s": 0.1, **kw}
        return Scheduler(jobs, self.tmp / "jobs.jsonl", **kw).run()

    def test_order_resume_and_persistence_hook(self):
        seen, saved = [], []
        jobs = [Job("c", lambda: seen.append("c"), ("a", "b")), Job("a", lambda: seen.append("a")),
                Job("b", lambda: seen.append("b"), ("a",))]
        self.assertEqual(self.go(jobs, after=lambda j: saved.append(j.id))["done"], 3)
        self.assertEqual(seen, ["a", "b", "c"])
        self.assertEqual(saved, ["a", "b", "c"])
        self.go(jobs)
        self.assertEqual(len(seen), 3)

    def test_failing_hook_does_not_undo_a_job(self):
        self.assertEqual(self.go([Job("a", lambda: None)], after=lambda j: 1 / 0)["done"], 1)

    def test_unavailable_waits_and_repeats(self):
        tries = []

        def flaky():
            tries.append(1)
            if len(tries) < 3:
                raise session.Unavailable("limit", 0)

        self.assertEqual(self.go([Job("a", flaky)])["done"], 1)
        self.assertEqual(len(tries), 3)

    def test_paid_attempts_are_limited(self):
        tries = []

        def costly():
            tries.append(1)
            raise session.Unavailable("overloaded", 1.5)

        out = self.go([Job("a", costly), Job("b", lambda: None)])
        self.assertEqual((len(tries), out["done"], out["failed"]), (2, 1, ["a"]))

    def test_skipped_job_and_its_dependents_are_left_out(self):
        def no():
            raise Skip("too expensive")
        out = self.go([Job("a", no), Job("b", lambda: 1 / 0, ("a",)), Job("c", lambda: None)])
        self.assertEqual((out["done"], out["skipped"], out["failed"]), (1, ["a"], []))

    def test_error_blocks_only_dependents_and_cap_stops(self):
        out = self.go([Job("bad", lambda: 1 / 0), Job("next", lambda: None, ("bad",)),
                       Job("other", lambda: None)])
        self.assertEqual((out["done"], out["failed"]), (1, ["bad"]))

        def cap():
            raise CapReached("full")
        self.assertIn("cap", self.go([Job("x", cap), Job("y", lambda: None, ("x",))])["stopped"])


class Structure(Temp):
    def test_measures(self):
        block = "".join(f"    v{i} = {i}\n" for i in range(6))
        branches = "".join(f"    if x == {i}:\n        return {i}\n" for i in range(12))
        (self.tmp / "m.py").write_text(f"def a(x):\n{block}\ndef b(x):\n{block}\ndef c(x):\n{branches}")
        (self.tmp / "tests").mkdir()
        (self.tmp / "tests" / "test_m.py").write_text("def test():\n    pass\n")
        m = metrics.measure(self.tmp)
        self.assertEqual((m["files"], m["test_loc"], m["functions"], m["max_complexity"]), (1, 2, 3, 13))
        self.assertAlmostEqual(m["complex_share"], 13 / 15, places=3)
        self.assertAlmostEqual(m["dup_ratio"], 12 / 39, places=3)


@unittest.skipUnless(sandbox.available(), "bubblewrap is not installed")
class Isolation(Temp):
    def test_files_network_and_privileges(self):
        secret = self.tmp / "secret"
        secret.write_text("x")
        work = self.tmp / "work"
        work.mkdir()
        gate_path = self.tmp / "g" / "gate.sock"
        script = (f"test -e {secret} && echo SEES_SECRET; ls /root /home/user /srv 2>/dev/null;"
                  "id -u; echo out > /work/out; echo x > /usr/x 2>/dev/null && echo WROTE_USR;"
                  "python3 - <<'P'\nimport urllib.request as u\n"
                  "try: u.urlopen('https://example.com', timeout=5); print('REACHED')\n"
                  "except Exception as e: print('blocked')\nP\n"
                  "curl -s -m 3 --noproxy '*' http://127.0.0.1:1 ; echo end")
        with Gate(gate_path, ("allowed.invalid:443",)) as gate:
            r = Sandbox(work, gate=gate_path).run(["bash", "-c", script], 30)
            self.assertEqual(gate.refused, ["CONNECT example.com:443"])
        self.assertEqual(r.stdout.split(), ["1000", "blocked", "end"])
        self.assertEqual((work / "out").read_text(), "out\n")

    def test_gate_can_go_through_another_proxy(self):
        asked = []
        server = socket.create_server(("127.0.0.1", 0))

        def proxy():
            c, _ = server.accept()
            asked.append(c.recv(4096).split(b"\r\n")[0].decode())
            c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            c.sendall(b"echo:" + c.recv(4096))
            c.close()

        threading.Thread(target=proxy, daemon=True).start()
        with Gate(self.tmp / "g.sock", ("model.invalid:443",),
                  upstream=f"127.0.0.1:{server.getsockname()[1]}"):
            c = socket.socket(socket.AF_UNIX)
            c.settimeout(5)
            c.connect(str(self.tmp / "g.sock"))
            c.sendall(b"CONNECT model.invalid:443 HTTP/1.1\r\n\r\n")
            self.assertIn(b"200", c.recv(100))
            c.sendall(b"hi")
            self.assertEqual(c.recv(100), b"echo:hi")
            c.close()
        server.close()
        self.assertEqual(asked, ["CONNECT model.invalid:443 HTTP/1.1"])

    def test_timeout_kills_everything_inside(self):
        t0 = time.time()
        r = Sandbox(self.tmp).run(["bash", "-c", "sleep 60 & sleep 60"], 1)
        self.assertEqual(r.returncode, 124)
        self.assertLess(time.time() - t0, 10)


if __name__ == "__main__":
    unittest.main()
