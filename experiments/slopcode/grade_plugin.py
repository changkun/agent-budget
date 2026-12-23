"""pytest plugin, runs inside the grading sandbox: writes one JSON record per test.

A record holds what an agent may see after a failure: the commands the test ran with their
output, and the assertion message. It never holds test source.
"""
import json
import os
import re
import subprocess

LIMIT = 1500
RECORDS = {}
CURRENT = []


def _tail(text):
    if text is None:
        return ""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    return text if len(text) <= LIMIT else text[:LIMIT] + f"... [{len(text) - LIMIT} more characters]"


_init, _communicate = subprocess.Popen.__init__, subprocess.Popen.communicate


def _inputs(argv, cwd):
    """Small text files named on the command line: without them a command says little."""
    out = {}
    for arg in argv:
        value = arg.split("=", 1)[-1]
        path = os.path.join(cwd or os.getcwd(), value)
        if value and path.startswith("/tmp/") and os.path.isfile(path) and os.path.getsize(path) <= LIMIT:
            try:
                with open(path, encoding="utf-8") as f:
                    out[value] = f.read()
            except (OSError, UnicodeDecodeError):
                continue
    return out


def _patched_init(self, args, *a, **kw):
    argv = [str(x) for x in args] if isinstance(args, (list, tuple)) else [str(args)]
    self._grade_entry = {"argv": argv, "files": _inputs(argv, kw.get("cwd"))}
    CURRENT.append(self._grade_entry)
    _init(self, args, *a, **kw)


def _patched_communicate(self, *a, **kw):
    out, err = _communicate(self, *a, **kw)
    entry = getattr(self, "_grade_entry", None)
    if entry is not None:
        entry.update(stdout=_tail(out), stderr=_tail(err), returncode=self.returncode)
    return out, err


subprocess.Popen.__init__ = _patched_init
subprocess.Popen.communicate = _patched_communicate


def _step(path):
    m = re.search(r"test_checkpoint_(\d+)\.py", str(path))
    return int(m.group(1)) if m else 0


def pytest_collection_modifyitems(config, items):
    only = os.environ.get("GRADE_ONLY")
    if only:
        with open(only, encoding="utf-8") as f:
            wanted = set(json.load(f))
        items[:] = [i for i in items if i.nodeid in wanted]
    for item in items:
        marks = {m.name for m in item.iter_markers()}
        kind = next((k for k in ("error", "regression", "functionality") if k in marks), "core")
        RECORDS[item.nodeid] = {"id": item.nodeid, "step": _step(item.fspath),
                                "kind": kind, "outcome": "notrun", "message": "", "commands": []}


def pytest_runtest_logstart(nodeid, location):
    CURRENT.clear()


def pytest_exception_interact(node, call, report):
    rec = RECORDS.get(node.nodeid)
    if rec is not None and call.excinfo is not None:
        rec["message"] = _tail(call.excinfo.exconly())


def pytest_runtest_logreport(report):
    rec = RECORDS.get(report.nodeid)
    if rec is None:
        return
    if report.failed:
        rec["outcome"] = "failed"
    elif report.when == "call" and rec["outcome"] == "notrun":
        rec["outcome"] = report.outcome
    elif report.skipped and rec["outcome"] == "notrun":
        rec["outcome"] = "skipped"
    if report.when == "teardown" and rec["outcome"] == "failed":
        rec["commands"] = [dict(c) for c in CURRENT[-3:]]


def pytest_sessionfinish(session):
    with open(os.environ["GRADE_OUT"], "w", encoding="utf-8") as f:
        json.dump(list(RECORDS.values()), f)
