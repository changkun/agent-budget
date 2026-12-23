"""Stage 0, no model calls: grade every reference solution several times.

FULL runs cover all checks up to each step, NEW runs only the checks a step introduces.
data/reference_checks.json: per step, times, checks per group, and [failures, runs] of every
check that failed. data/void_checks.json: checks that are not counted. A check the reference
always fails at a step is void there (a later step changed the behavior on purpose). A check
it fails only sometimes depends on timing and is void at every step. Results are added to
those of earlier invocations; delete both files to start over.

    python3 experiments/slopcode/check_references.py FULL NEW [problem ...]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from task import HERE, SlopTask, config  # noqa: E402


def one(job):
    name, step, new_only, _run = job
    task = SlopTask(name)
    return job, task.grade_once(task.reference(step), step, drop_void=False, new_only=new_only)


def main(full: int, new: int, names: list[str]) -> int:
    names = names or list(config()["forks"])
    size = {n: SlopTask(n).steps for n in names}
    jobs = [(n, s, new_only, r) for new_only, runs in ((False, full), (True, new)) for r in range(runs)
            for n in names for s in range(size[n], 0, -1)]
    info: dict = {n: {s: {"errors": 0, "seconds": 0} for s in range(1, size[n] + 1)} for n in names}
    ran: Counter = Counter()
    failed: Counter = Counter()
    with ThreadPoolExecutor(6) as pool:
        for (n, s, new_only, r), g in pool.map(one, jobs):
            print(f"{'new ' if new_only else 'full'} {r} {n} {s} {g.seconds:.0f}s {g.error[:80]}", flush=True)
            e = info[n][s]
            e["errors"] += bool(g.error)
            if not new_only and not g.error:
                e["seconds"] = max(e["seconds"], round(g.seconds))
                e["checks"] = dict(sorted(Counter(c.group for c in g.checks).items()))
            ran.update((n, s, c.id) for c in g.checks)
            failed.update((n, s, c.id) for c in g.checks if not c.passed)
    data = HERE / "data"
    data.mkdir(exist_ok=True)
    before = data / "reference_checks.json"
    for n, steps in (json.loads(before.read_text()) if before.exists() else {}).items():
        for s, e in steps.items() if n in names else ():
            info[n][int(s)]["errors"] += e["errors"]
            for check, (k, runs) in e.get("failed", {}).items():
                failed[n, int(s), check] += k
                ran[n, int(s), check] += runs
    void: dict = {n: {s: set() for s in info[n]} for n in names}
    for n in names:
        for (m, s, check), k in failed.items():
            if m != n:
                continue
            info[n][s].setdefault("failed", {})[check] = [k, ran[m, s, check]]
            origin = int(check.split(".py")[0].rsplit("_", 1)[1])
            for t in range(origin, size[n] + 1) if k < ran[m, s, check] else [s]:
                void[n][t].add(check)
    out = {n: {s: sorted(v) for s, v in steps.items() if v} for n, steps in void.items()}
    for name, new_part in (("reference_checks", info), ("void_checks", out)):
        path = data / f"{name}.json"
        old = json.loads(path.read_text()) if path.exists() else {}
        path.write_text(json.dumps({**old, **new_part}, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]))
