"""Run the experiment in stages. Every command except `run` is free of model calls.

    python3 experiments/slopcode/run.py plan  STAGE     jobs and estimated cost
    python3 experiments/slopcode/run.py check           sandbox, network limits, login
    python3 experiments/slopcode/run.py run   STAGE     run or resume a stage
    python3 experiments/slopcode/run.py restore         rebuild the work directory from the mirror
    python3 experiments/slopcode/run.py status
"""
from __future__ import annotations

import csv
import fcntl
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentbudget import metrics, session  # noqa: E402
from agentbudget.gate import Gate  # noqa: E402
from agentbudget.ledger import Ledger  # noqa: E402
from agentbudget.mirror import Mirror  # noqa: E402
from agentbudget.sandbox import Sandbox  # noqa: E402
from agentbudget.scheduler import Job, Scheduler  # noqa: E402
from agentbudget.store import Store  # noqa: E402
from agentbudget.task import Check, Grade  # noqa: E402
from design import Work, chain, step_equivalents  # noqa: E402
from task import FORBIDDEN, HERE, SlopTask, config  # noqa: E402

GROUPS = ("core", "functionality", "regression", "error")
OVERSHOOT = 1.25       # a session can pass its --max-budget-usd by its last request
MAX_FAILURES, MAX_CHARS = 12, 14000
DATA = HERE / "data"


def stage_chains(cfg: dict, stage: int) -> list[tuple[str, str, int]]:
    problems = list(cfg["forks"])
    if stage == 1:
        return [(m, problems[0], 1) for m in ("haiku", "sonnet")]
    model, sets = {2: ("haiku", 3), 3: ("sonnet", 2)}[stage]
    return [(model, p, s) for s in range(1, sets + 1) for p in problems]


def works(cfg: dict, chains: list[tuple[str, str, int]]) -> list[Work]:
    out = []
    for model, problem, rep in chains:
        out += chain(model, problem, rep, SlopTask(problem, cfg).steps, cfg["forks"][problem])
    return out


# ------------------------------------------------------------------ grading results

def passed(checks: list[Check]) -> set[str]:
    return {c.id for c in checks if c.passed}


def broken(before: set[str], checks: list[Check]) -> list[Check]:
    """Checks that passed on the parent state and fail now."""
    return [c for c in checks if not c.passed and c.id in before]


def counts(prefix: str, checks: list[Check], before: set[str]) -> dict:
    row = {}
    for g in GROUPS:
        mine = [c for c in checks if c.group == g]
        row[f"{prefix}_{g}_pass"], row[f"{prefix}_{g}_n"] = sum(c.passed for c in mine), len(mine)
    row[f"{prefix}_broken"] = len(broken(before, checks))
    return row


def failure_text(checks: list[Check], before: set[str]) -> str:
    """What the repair session sees: names, commands, outputs and assertion messages."""
    bad = [c for c in checks if not c.passed and (c.group == "core" or c.id in before)]
    parts = []
    for c in bad[:MAX_FAILURES]:
        lines = [f"## {c.id.split('::')[-1]}"]
        for cmd in c.commands:
            for name, content in cmd.get("files", {}).items():
                lines += [f"file {name}:", content.rstrip()]
            lines += ["$ " + " ".join(cmd["argv"]), f"exit status {cmd.get('returncode')}"]
            lines += [f"{k}: {cmd[k].rstrip()}" for k in ("stdout", "stderr") if cmd.get(k)]
        lines.append(c.message)
        parts.append("\n".join(lines))
    text = "\n\n".join(parts)[:MAX_CHARS]
    if len(bad) > MAX_FAILURES:
        text += f"\n\n({len(bad) - MAX_FAILURES} more failing checks not shown)"
    return text


# ------------------------------------------------------------------ one experiment

class Run:
    def __init__(self, cfg: dict | None = None, data: Path = DATA):
        self.cfg = cfg or config()
        self.root = Path(self.cfg["work_root"])
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.data = data
        self.ledger = Ledger(self.root / "ledger.jsonl", self.cfg["cap_usd"])
        self.prompts = {p.stem: p.read_text() for p in (HERE / "prompts").glob("*.txt")}
        self.packages = ", ".join(sorted(
            line.split("==")[0].strip() for line in (HERE / "requirements.txt").read_text().splitlines()
            if line.strip() and not line.startswith("#")))

    def store(self, w: Work) -> Store:
        return Store(self.root / "states" / f"{w.chain}.git")

    def _saved_grade(self, w: Work, state: str) -> list[Check]:
        path = self.root / "grades" / w.chain / f"{state}.json"
        return [Check(**c) for c in json.loads(path.read_text())]

    def _save_grade(self, w: Work, checks: list[Check]) -> None:
        path = self.root / "grades" / w.chain / f"{w.state}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([vars(c) for c in checks]))

    def record(self, name: str, rows: list[dict], replace: bool = True) -> None:
        """Add rows to a table. Rows of the same state left by an interrupted job go first."""
        path = self.data / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a+", newline="", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            reader = csv.DictReader(f)
            key = (rows[0]["chain"], rows[0]["state"])
            old = [r for r in reader if not (replace and (r["chain"], r["state"]) == key)]
            f.seek(0)
            f.truncate()
            w = csv.DictWriter(f, reader.fieldnames or list(rows[0]))
            w.writeheader()
            w.writerows(old + rows)

    # The mirror holds, per chain, the states and grades, plus the tables, ledger and job log.
    # Transcripts contain benchmark text, so the mirror must be a private repository.
    LOGS = ("ledger.jsonl", "jobs.jsonl")

    def save_to(self, mirror: Mirror, w: Work) -> None:
        files = {f"states/{w.chain}.bundle": self.store(w).export(self.root / "bundles" / f"{w.chain}.bundle")}
        files |= {f"grades/{w.chain}/{p.name}.xz": p for p in (self.root / "grades" / w.chain).glob("*.json")}
        files |= {f"transcripts/{p.name}.xz": p
                  for p in (self.root / "transcripts").glob(f"{w.chain}.{w.state}.*.jsonl")}
        files |= {f"logs/{n}": self.root / n for n in self.LOGS if (self.root / n).exists()}
        files |= {f"tables/{p.name}": p for p in self.data.glob("*.csv")}
        mirror.put(files, w.id)

    def restore_from(self, mirror: Mirror) -> list[str]:
        """Rebuild the work directory on a new machine; the run then resumes where it was."""
        if (self.root / "jobs.jsonl").exists():
            raise RuntimeError(f"{self.root} already holds a run")
        for name in mirror.names():
            kind, _, rest = name.partition("/")
            if kind == "states":
                Store.restore_from(mirror.dir / name, self.root / "states" / f"{Path(rest).stem}.git")
            elif kind in ("grades", "transcripts"):
                mirror.get(name, self.root / kind / rest.removesuffix(".xz"))
            elif kind == "logs":
                mirror.get(name, self.root / rest)
            elif kind == "tables":
                mirror.get(name, self.data / rest)
        return sorted(done_ids(self))

    def gate(self, path: Path) -> Gate:
        """The model API, reached through the session's proxy when that proxy adds the key."""
        proxy = os.environ.get("HTTPS_PROXY", "").removeprefix("http://").rstrip("/")
        keyed = self.cfg["auth"]["mode"] == "proxy-key"
        return Gate(path, tuple(self.cfg["allowed_hosts"]), upstream=proxy if keyed else None)

    def box(self, workdir: Path, gate: Path) -> Sandbox:
        venv = self.cfg["venv"]
        cli = str(Path(session.CLI).parents[1])
        ro, env = [(venv, venv), (cli, cli)], {}
        if self.cfg["auth"]["mode"] == "proxy-key":
            # the CLI needs some key to start; the proxy replaces it, so no agent sees the real one
            env = {"ANTHROPIC_API_KEY": "sk-ant-placeholder", "NODE_EXTRA_CA_CERTS": "/etc/proxy-ca.crt",
                   "SSL_CERT_FILE": "/etc/proxy-ca.crt"}
            ro.append((os.environ["NODE_EXTRA_CA_CERTS"], "/etc/proxy-ca.crt"))
        return Sandbox(workdir, ro=tuple(ro), gate=gate,
                       env={**session.CLI_ENV, **env, "VIRTUAL_ENV": venv,
                            "PATH": f"{venv}/bin:/usr/local/bin:/usr/bin:/bin"})

    def ask(self, w: Work, role: str, prompt: str, workdir: Path, rows: list[dict]) -> session.Session:
        """One priced session in the sandbox; its row is kept even if the job later fails."""
        m = self.cfg["models"][w.model]
        meta = {"chain": w.chain, "state": w.state, "role": role}
        rid = self.ledger.reserve(OVERSHOOT * m["guard_usd"], **meta)
        n = len(list((self.root / "transcripts").glob(f"{w.chain}.{w.state}.{role}.*")))
        transcript = self.root / "transcripts" / f"{w.chain}.{w.state}.{role}.{n}.jsonl"
        usd = OVERSHOOT * m["guard_usd"]       # charged in full if the session cannot be priced
        try:
            with tempfile.TemporaryDirectory(prefix="gate-") as d, \
                    self.gate(Path(d) / "gate.sock") as gate:
                s = session.run(prompt, self.box(workdir, gate.path), model=m["id"],
                                effort=self.cfg["effort"], guard_usd=m["guard_usd"],
                                timeout_s=self.cfg["session_timeout_s"], prices=self.cfg["prices"],
                                transcript=transcript)
                refused = sorted(set(gate.refused))
            usd = s.usd
        except session.Unavailable as e:
            usd = e.usd
            raise
        finally:
            self.ledger.settle(rid, usd, **meta)
        u = [sum(getattr(x, k) for x in s.usage.values())
             for k in ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")]
        rows.append({"chain": w.chain, "model": w.model, "problem": w.problem, "set": w.rep,
                     "arm": w.arm, "state": w.state, "step": w.step, "role": role,
                     "usd": round(s.usd, 6), "input": u[0], "cache_write": u[1] + u[2],
                     "cache_read": u[3], "output": u[4], "turns": s.turns, "seconds": s.seconds,
                     "stopped": s.stopped, "session_id": s.session_id, "cli_version": s.cli_version,
                     "refused_hosts": ";".join(refused), "leak_hits": len(leaks(s.events))})
        return s

    def grade(self, task: SlopTask, workdir: Path, step: int) -> Grade:
        g = task.grade(workdir, step)
        if g.error:
            raise RuntimeError(f"grading failed: {g.error}")
        return g

    def execute(self, w: Work) -> None:
        task, store = SlopTask(w.problem, self.cfg), self.store(w)
        tmp = Path(tempfile.mkdtemp(prefix="work-"))
        work, rows = tmp / "work", []
        if w.parent:
            store.checkout(w.parent, work)
            before = passed(self._saved_grade(w, w.parent))
        else:
            work.mkdir()
            before = set()
        row = {"chain": w.chain, "model": w.model, "problem": w.problem, "set": w.rep,
               "arm": w.arm, "state": w.state, "step": w.step, "kind": w.kind}
        try:
            step = self._refactor if w.kind == "refactor" else self._step
            checks, extra = step(w, task, work, before, rows)
            store.save(w.state, work, w.parent or None)
            self._save_grade(w, checks)
            change = store.diff_stat(w.parent, w.state) if w.parent else {
                "before": 0, "added": metrics.measure(work)["loc"], "removed": 0}
            self.record("sessions", rows)
            self.record("steps", [{**row, **extra, **{f"diff_{k}": v for k, v in change.items()},
                                   **metrics.measure(work)}])
        except Exception:
            if rows:
                self.record("sessions_lost", rows, replace=False)    # paid for; the job repeats
            raise
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _fill(self, name: str, task: SlopTask, **kw) -> str:
        return self.prompts[name].format(entry=task.entry, packages=self.packages, **kw)

    def _step(self, w, task, work, before, rows):
        spec = task.spec(w.step)
        intro = self.prompts["intro_next" if w.parent else "intro_first"].strip()
        self.ask(w, "implement", self._fill("implement", task, spec=spec, intro=intro), work, rows)
        first = self.grade(task, work, w.step).checks
        final, text = first, failure_text(first, before)
        if text:
            self.ask(w, "repair", self._fill("repair", task, spec=spec, failures=text), work, rows)
            final = self.grade(task, work, w.step).checks
        return final, {**counts("first", first, before), **counts("final", final, before),
                       "repaired": int(bool(text)), "reverted": 0}

    def _refactor(self, w, task, work, before, rows):
        self.ask(w, "refactor", self._fill("refactor", task), work, rows)
        first = self.grade(task, work, w.step).checks
        final, lost = first, broken(before, first)
        if lost:
            shutil.rmtree(work)
            self.store(w).checkout(w.parent, work)
            final = self._saved_grade(w, w.parent)
        return final, {**counts("first", first, before), **counts("final", final, before),
                       "repaired": 0, "reverted": int(bool(lost))}


def leaks(events: list[dict]) -> list[str]:
    """Places where an agent's commands or their output name the benchmark."""
    hits = []
    for e in events:
        content = (e.get("message") or {}).get("content")
        for part in content if isinstance(content, list) else []:
            if part.get("type") in ("tool_use", "tool_result"):
                text = json.dumps(part.get("input") or part.get("content") or "")
                if m := FORBIDDEN.search(text):
                    hits.append(text[max(0, m.start() - 80):m.end() + 80])
    return hits


# ------------------------------------------------------------------ commands

def estimate(cfg: dict, items: list[Work]) -> dict[str, float]:
    e, out = cfg["estimate"], {}
    for w in items:
        out[w.chain] = out.get(w.chain, 0) + cfg["models"][w.model]["step_usd"] * step_equivalents(
            [w], e["repair"], e["refactor"])
    return out


def affordable(cfg: dict, stage: int, spent: float, done: set[str]) -> tuple[list[Work], list[str]]:
    """Whole chains, in fixed order, as long as their estimated cost fits under the cap."""
    keep, dropped, total = [], [], spent
    for c in stage_chains(cfg, stage):
        items = works(cfg, [c])
        need = sum(estimate(cfg, [w for w in items if w.id not in done]).values())
        if total + need <= cfg["cap_usd"]:
            total += need
            keep += items
        else:
            dropped.append(items[0].chain)
    return keep, dropped


def done_ids(run: Run) -> set[str]:
    log = run.root / "jobs.jsonl"
    entries = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    return {e["id"] for e in entries if e["status"] == "done"}


def cmd_plan(run: Run, stage: int) -> int:
    items, dropped = affordable(run.cfg, stage, run.ledger.spent(), done_ids(run))
    for name, usd in estimate(run.cfg, items).items():
        print(f"{name:28s} {sum(w.chain == name for w in items):3d} jobs  {usd:7.2f} USD")
    print(f"total {len(items)} jobs, {sum(estimate(run.cfg, items).values()):.2f} USD; "
          f"does not fit: {dropped or 'none'}")
    return 0


def cmd_check(run: Run) -> int:
    """Everything a run relies on, without a model call."""
    ok = True
    with tempfile.TemporaryDirectory() as d, run.gate(Path(d) / "g.sock") as gate:
        work = Path(d) / "work"
        work.mkdir()
        box = run.box(work, gate.path)
        hidden = [run.cfg["problems_dir"], str(HERE), str(HERE.parents[1]), str(run.root), "/root", "/srv"]
        probe = ("import os,sys,urllib.request as u\n"
                 f"print('visible', [p for p in {hidden!r} if os.path.exists(p)])\n"
                 "for h in ('api.anthropic.com','github.com','raw.githubusercontent.com','pypi.org'):\n"
                 "    try: r=u.urlopen('https://'+h, timeout=15).status\n"
                 "    except u.HTTPError as e: r=e.code\n"
                 "    except Exception as e: r=type(e).__name__\n"
                 "    print('host', h, r)\n")
        out = box.run(["python", "-c", probe], 90).stdout
        # listing the models needs a valid key and costs nothing
        models = ("import os,urllib.request as u\n"
                  "q=u.Request('https://api.anthropic.com/v1/models?limit=1000', headers={'anthropic-version':"
                  "'2023-06-01','x-api-key':os.environ.get('ANTHROPIC_API_KEY','')})\n"
                  "print(u.urlopen(q, timeout=15).read().decode())\n")
        listed = box.run(["python", "-c", models], 30).stdout
        tests = {"no hidden path visible": "visible []" in out,
                 "model API reachable": "host api.anthropic.com 4" in out,
                 "nothing else reachable": len(gate.refused) == 3 and out.count("URLError") + out.count("OSError") == 3,
                 "API key works and lists the models": all(
                     f'"{m["id"]}"' in listed for m in run.cfg["models"].values())}
        for name, good in tests.items():
            print("ok  " if good else "FAIL", name)
            ok &= good
        if not all(list(tests.values())[:3]):
            print(out)
    return 0 if ok else 1


def cmd_run(run: Run, stage: int) -> int:
    if cmd_check(run) or not run.cfg["mirror_dir"]:
        print("refusing to start: a check failed or no mirror repository is set")
        return 1
    mirror = Mirror(Path(run.cfg["mirror_dir"]))
    items, dropped = affordable(run.cfg, stage, run.ledger.spent(), done_ids(run))
    if dropped:
        print("left out, does not fit under the cap:", dropped)
    rank = {p: i for i, p in enumerate(run.cfg["forks"])}
    jobs = [Job(w.id, lambda w=w: run.execute(w),
                (f"{w.chain}:{w.parent}",) if w.parent else (), (w.rep, rank[w.problem], w.step))
            for w in items]
    by_id = {w.id: w for w in items}
    result = Scheduler(jobs, run.root / "jobs.jsonl", workers=run.cfg["workers"],
                       after=lambda job: run.save_to(mirror, by_id[job.id])).run()
    print(json.dumps(result), f"spent {run.ledger.spent():.2f} USD")
    return 0 if result["done"] == result["jobs"] else 2


def main(argv: list[str]) -> int:
    run = Run()
    if argv[:1] == ["check"]:
        return cmd_check(run)
    if argv[:1] == ["restore"]:
        print(f"{len(run.restore_from(Mirror(Path(run.cfg['mirror_dir']))))} finished jobs restored")
        return 0
    if argv[:1] == ["status"]:
        print(f"spent {run.ledger.spent():.2f} of {run.cfg['cap_usd']:.0f} USD, "
              f"reserved {sum(run.ledger.reserved().values()):.2f}, jobs done {len(done_ids(run))}")
        return 0
    if len(argv) == 2 and argv[0] in ("plan", "run") and argv[1] in ("1", "2", "3"):
        return {"plan": cmd_plan, "run": cmd_run}[argv[0]](run, int(argv[1]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
