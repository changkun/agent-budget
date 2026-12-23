"""SlopCodeBench problems as tasks: spec text for the agent, sandboxed grading.

The problem set is not part of this repository. `problems_dir` is a clone of
gabeorlanski/scb-problems at the commit named in config.toml; it holds hidden tests and
reference solutions, so it must never be visible inside an agent's sandbox.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
from pathlib import Path

import tomllib

from agentbudget.sandbox import WORK, Sandbox
from agentbudget.task import Check, Grade

HERE = Path(__file__).resolve().parent
CANARY = re.compile(r"\A<!--.*?-->\n?", re.DOTALL)
CONFIRM_LIMIT = 150     # with more failures than this the program is plainly broken
FORBIDDEN = re.compile(r"slop-?code|scbench|scb-problems|canary|%%%", re.IGNORECASE)
IGNORE = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv")


def config() -> dict:
    return tomllib.loads((HERE / "config.toml").read_text())


class SlopTask:
    def __init__(self, name: str, cfg: dict | None = None):
        self.cfg = cfg or config()
        self.name = name
        self.dir = Path(self.cfg["problems_dir"]) / name
        meta = (self.dir / "config.yaml").read_text()
        self.entry = re.search(r"^entry_file:\s*(\S+)", meta, re.MULTILINE).group(1) + ".py"
        self.timeout = int(re.search(r"^timeout:\s*(\d+)", meta, re.MULTILINE).group(1))
        self.steps = len(list(self.dir.glob("checkpoint_*.md")))
        path = HERE / "data" / "void_checks.json"
        void = json.loads(path.read_text()) if path.exists() else {}
        self.void = {int(k): set(v) for k, v in void.get(name, {}).items()}

    def spec(self, step: int) -> str:
        text = CANARY.sub("", (self.dir / f"checkpoint_{step}.md").read_text(encoding="utf-8"))
        text = text.replace("%%%ENTRYPOINT:entry_file%%%", self.entry)
        text = text.replace("%%%ENTRYPOINT:entry_command%%%", f"python {self.entry}").strip()
        if found := FORBIDDEN.search(text):
            raise ValueError(f"{self.name} step {step}: spec contains {found.group(0)!r}")
        return text

    def reference(self, step: int) -> Path:
        return self.dir / "solutions" / f"checkpoint_{step}"

    def grade(self, state: Path, step: int) -> Grade:
        """Grade a state; a check counts as failed only if it also fails when run again.

        Some checks depend on timing. A false failure would start a repair session or undo a
        refactoring, so failures are confirmed on a second, otherwise idle run.
        """
        first = self.grade_once(state, step)
        failed = [c.id for c in first.checks if not c.passed]
        if first.error or first.cut_off or not failed or len(failed) > CONFIRM_LIMIT:
            return first
        second = self.grade_once(state, step, only=failed)
        if second.error or second.cut_off:
            return first
        again = {c.id: c for c in second.checks}
        checks = [again.get(c.id, c) if not c.passed else c for c in first.checks]
        return Grade(checks, first.seconds + second.seconds)

    def grade_once(self, state: Path, step: int, drop_void: bool = True,
                   only: list[str] | None = None, new_only: bool = False) -> Grade:
        """Run the tests of steps 1..step (or just of `step`) on a throwaway copy of `state`.

        Groups: tests of earlier steps are "regression"; tests of this step are "core",
        "functionality", "error" or "regression" as marked by the benchmark. Checks that the
        reference solution of this step fails (void_checks.json) are left out.
        """
        venv = self.cfg["venv"]
        tmp = Path(tempfile.mkdtemp(prefix="grade-"))
        try:
            shutil.copytree(state, tmp / "work", ignore=IGNORE, symlinks=True)
            (tmp / "out").mkdir()
            env = {"PATH": f"{venv}/bin:/usr/bin:/bin", "GRADE_OUT": "/grade/out/r.jsonl",
                   "PYTHONPATH": "/grade/plugin", "PYTHONDONTWRITEBYTECODE": "1"}
            if only:
                (tmp / "out" / "only.json").write_text(json.dumps(only))
                env["GRADE_ONLY"] = "/grade/out/only.json"
            box = Sandbox(tmp / "work", ro=((venv, venv), (str(self.dir / "tests"), "/grade/tests"),
                                            (str(HERE / "grade_plugin.py"), "/grade/plugin/grade_plugin.py")),
                          rw=((str(tmp / "out"), "/grade/out"),), env=env)
            files = [f"/grade/tests/test_checkpoint_{i}.py"
                     for i in range(step if new_only else 1, step + 1)]
            t0 = time.time()
            # -P: /work, the current directory, must not be on pytest's own import path
            res = box.run([f"{venv}/bin/python", "-P", "-m", "pytest", "-q", "-p", "grade_plugin",
                           "-p", "no:cacheprovider", "--rootdir", "/grade/tests", "--tb", "no",
                           f"--timeout={self.timeout}", *files,
                           f"--entrypoint=python {WORK}/{self.entry}",
                           f"--checkpoint=checkpoint_{step}"], self.cfg["grade_timeout_s"])
            seconds = time.time() - t0
            out = tmp / "out" / "r.jsonl"
            cut_off = res.returncode == 124
            if not out.exists() or not (cut_off or res.returncode in (0, 1)):
                return Grade([], seconds, f"exit {res.returncode}: {(res.stdout + res.stderr)[-1500:]}")
            lines = out.read_text().splitlines()
            records = {r["id"]: r for r in json.loads(lines[0])}
            for line in lines[1:]:
                try:
                    r = json.loads(line)
                except ValueError:          # the last line can be cut off
                    continue
                records[r["id"]] = r
            checks = []
            for r in records.values():
                if r["outcome"] == "skipped" or (drop_void and r["id"] in self.void.get(step, ())):
                    continue
                group = "regression" if r["step"] < step else r["kind"]
                message = r["message"] or ("not reached: the program was too slow or did not end"
                                           if r["outcome"] == "notrun" else "")
                checks.append(Check(r["id"], r["step"], group, r["outcome"] == "passed", message,
                                    r["commands"]))
            return Grade(checks, seconds, cut_off=cut_off)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
