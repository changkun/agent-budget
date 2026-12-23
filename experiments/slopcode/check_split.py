"""Stage 0, no model calls: is a program that is split into modules graded like one file?

Some tests copy only the entry file into their own directory. The treatment of this
experiment is refactoring, so that would count every split program as broken. Here each final
reference solution becomes a small entry file plus a package, and must pass the same checks.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from task import HERE, SlopTask, config  # noqa: E402

ENTRY = """import inspect
import sys

from program_parts.engine import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if inspect.signature(main).parameters else main())
"""


def one(name: str) -> tuple[str, dict]:
    task = SlopTask(name)
    with tempfile.TemporaryDirectory() as d:
        split = Path(d) / "split"
        shutil.copytree(task.reference(task.steps), split)
        (split / "program_parts").mkdir()
        (split / task.entry).rename(split / "program_parts" / "engine.py")
        (split / "program_parts" / "__init__.py").touch()
        (split / task.entry).write_text(ENTRY)
        a, b = (task.grade(x, task.steps) for x in (task.reference(task.steps), split))
    failed = [{c.id for c in g.checks if not c.passed} for g in (a, b)]
    return name, {"checks": len(a.checks), "only_split_fails": sorted(failed[1] - failed[0]),
                  "error": a.error or b.error}


if __name__ == "__main__":
    names = sys.argv[1:] or list(config()["forks"])
    with ThreadPoolExecutor(4) as pool:
        out = dict(pool.map(one, names))
    for n, r in out.items():
        print(n, r["checks"], len(r["only_split_fails"]), r["only_split_fails"][:3], r["error"][:200])
    path = HERE / "data" / "split_checks.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({**old, **out}, indent=1) + "\n")
