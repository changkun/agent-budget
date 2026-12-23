"""Run dependent jobs on a few threads; resume after a stop; wait out usage limits.

A finished job is recorded in a log, then `after(job)` is called, for example to copy results
to another machine. A failure in `after` is reported and does not undo the job.
"""
from __future__ import annotations

import json
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .ledger import CapReached
from .session import Unavailable


class Skip(RuntimeError):
    """Raised by a job that must not start now; it and the jobs that need it are left out."""


@dataclass
class Job:
    id: str
    run: Callable[[], None]
    deps: tuple[str, ...] = ()
    order: tuple = ()
    meta: dict = field(default_factory=dict)


class Scheduler:
    def __init__(self, jobs: list[Job], log: Path, *, workers: int, after: Callable = lambda job: None,
                 say: Callable[[str], None] = print, first_pause_s: float = 60,
                 max_pause_s: float = 1800, give_up_s: float = 6 * 3600, tries: int = 2):
        self.jobs = {j.id: j for j in jobs}
        missing = {d for j in jobs for d in j.deps} - set(self.jobs)
        if missing or len(self.jobs) != len(jobs):
            raise ValueError(f"unknown dependencies {sorted(missing)} or duplicate job ids")
        self.log, self.workers, self.after, self.say = Path(log), workers, after, say
        self.first_pause, self.max_pause, self.give_up, self.tries = (
            first_pause_s, max_pause_s, give_up_s, tries)
        self.lock = threading.Condition()
        self.done = {e["id"] for e in self._entries() if e["status"] == "done"} & set(self.jobs)
        self.running: set[str] = set()
        self.failed: dict[str, int] = {}       # attempts that count towards `tries`
        self.skipped: set[str] = set()
        self.pause, self.resume_at, self.waited = first_pause_s, 0.0, 0.0
        self.stopped = ""

    def _entries(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text().splitlines() if x.strip()]

    def _record(self, job: Job, status: str, note: str = "") -> None:
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": round(time.time(), 1), "id": job.id, "status": status,
                                **({"note": note[-1500:]} if note else {})}) + "\n")

    def _take(self) -> Job | None:
        """Next job, or None when this worker can stop."""
        with self.lock:
            while not self.stopped:
                wait = self.resume_at - time.time()
                if wait > 0:
                    self.lock.wait(min(wait, 30))
                    continue
                ready = [j for j in self.jobs.values() if j.id not in self.done | self.running | self.skipped
                         and self.failed.get(j.id, 0) < self.tries
                         and self.done.issuperset(j.deps)]
                if ready:
                    job = min(ready, key=lambda j: (j.order, j.id))
                    self.running.add(job.id)
                    return job
                if not self.running:
                    return None
                self.lock.wait(30)
            return None

    def _work(self) -> None:
        while job := self._take():
            status, note, paid = "done", "", False
            try:
                job.run()
            except CapReached as e:
                status, note = "cap", str(e)
            except Skip as e:
                status, note = "skipped", str(e)
            except Unavailable as e:
                status, note, paid = "unavailable", str(e), e.usd != 0
            except Exception:  # noqa: BLE001 - one broken job must not stop the others
                status, note = "error", traceback.format_exc()
            with self.lock:
                self.running.discard(job.id)
                self._record(job, status, note)
                if status == "done":
                    self.done.add(job.id)
                    self.pause, self.waited = self.first_pause, 0.0
                elif status == "cap":
                    self.stopped = f"cap: {note}"
                elif status == "skipped":
                    self.skipped.add(job.id)
                elif status == "unavailable":
                    if paid:           # waiting is free, repeating half a session is not
                        self.failed[job.id] = self.failed.get(job.id, 0) + 1
                    if time.time() >= self.resume_at:      # one pause per wave of failures
                        self.resume_at = time.time() + self.pause
                        self.waited += self.pause
                        self.pause = min(2 * self.pause, self.max_pause)
                    if self.waited > self.give_up:
                        self.stopped = f"model unavailable for {self.waited / 3600:.1f} h: {note}"
                else:
                    self.failed[job.id] = self.failed.get(job.id, 0) + 1
                self.say(f"{status} {job.id} ({len(self.done)}/{len(self.jobs)})"
                         + (f": {note.strip().splitlines()[-1][:200]}" if note else ""))
                self.lock.notify_all()
            if status == "done":
                try:
                    self.after(job)
                except Exception as e:  # noqa: BLE001
                    self.say(f"after {job.id}: {e}")

    def run(self) -> dict:
        threads = [threading.Thread(target=self._work, daemon=True) for _ in range(self.workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return {"done": len(self.done), "jobs": len(self.jobs), "stopped": self.stopped,
                "failed": sorted(i for i, n in self.failed.items() if n >= self.tries),
                "skipped": sorted(self.skipped)}
