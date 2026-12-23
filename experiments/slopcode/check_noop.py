"""Stage 0, no model calls: does doing nothing fail?

Grades the reference solution of step k-1 against step k. The new core checks should fail;
otherwise a step cannot tell a finished program from an untouched one. Also stores the size
of the feedback a repair session would get.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from run import failure_text, passed  # noqa: E402
from task import HERE, SlopTask, config  # noqa: E402


def one(job: tuple[str, int]) -> tuple[tuple[str, int], dict]:
    name, step = job
    task = SlopTask(name)
    g = task.grade(task.reference(step - 1), step)
    old = {c.id for c in g.checks if c.group == "regression" and c.passed}
    core = [c for c in g.checks if c.group == "core"]
    new = [c for c in g.checks if c.group in ("core", "functionality")]
    return job, {"core_fail": sum(not c.passed for c in core), "core": len(core),
                 "new_fail": sum(not c.passed for c in new), "new": len(new),
                 "feedback_chars": len(failure_text(g.checks, old)), "error": g.error,
                 "passed": len(passed(g.checks)), "seconds": round(g.seconds)}


if __name__ == "__main__":
    names = sys.argv[1:] or list(config()["forks"])
    jobs = [(n, s) for n in names for s in range(SlopTask(n).steps, 1, -1)]
    out: dict = {}
    with ThreadPoolExecutor(8) as pool:
        for (n, s), r in pool.map(one, jobs):
            out.setdefault(n, {})[s] = r
            print(n, s, r, flush=True)
    (HERE / "data" / "noop_checks.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
