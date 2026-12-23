"""Spend ledger with a hard cap, shared by parallel workers and processes.

A session reserves its maximum cost before it starts and settles the real cost afterwards.
Reservations count as spent, so parallel sessions cannot pass the cap together. If a session
fits under the cap only after open reservations are settled, `reserve` waits for that.
"""
from __future__ import annotations

import fcntl
import json
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class CapReached(RuntimeError):
    pass


class Ledger:
    def __init__(self, path: Path, cap_usd: float, poll_s: float = 5):
        self.path, self.cap, self.poll_s = Path(path), cap_usd, poll_s
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch()

    @contextmanager
    def _locked(self):
        with open(self.path, "r+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield f

    @staticmethod
    def _state(f) -> tuple[float, dict[str, float]]:
        f.seek(0)
        spent, open_ = 0.0, {}
        for line in f:
            if not line.strip():
                continue
            e = json.loads(line)
            if e["kind"] == "reserve":
                open_[e["id"]] = e["usd"]
            else:
                open_.pop(e.get("id"), None)
                spent += e["usd"]
        return spent, open_

    @staticmethod
    def _write(f, **entry) -> None:
        f.seek(0, 2)
        f.write(json.dumps({"t": round(time.time(), 1), **entry}) + "\n")
        f.flush()

    def reserve(self, usd: float, **meta) -> str:
        while True:
            with self._locked() as f:
                spent, open_ = self._state(f)
                if spent + sum(open_.values()) + usd <= self.cap:
                    rid = uuid.uuid4().hex[:12]
                    self._write(f, kind="reserve", id=rid, usd=usd, **meta)
                    return rid
                if spent + usd > self.cap or not open_:
                    raise CapReached(f"spent {spent:.2f}, next up to {usd:.2f}, cap {self.cap:.2f}")
            time.sleep(self.poll_s)

    def settle(self, rid: str, usd: float, **meta) -> None:
        with self._locked() as f:
            self._write(f, kind="spend", id=rid, usd=usd, **meta)

    def spent(self) -> float:
        with self._locked() as f:
            return self._state(f)[0]

    def reserved(self) -> dict[str, float]:
        with self._locked() as f:
            return self._state(f)[1]

    def settle_all_open(self, why: str) -> dict[str, float]:
        """Charge every open reservation in full. Only for the start of a run, when no session
        can be running: a crash lost the real cost, and the full amount is the safe figure."""
        open_ = self.reserved()
        for rid, usd in open_.items():
            self.settle(rid, usd, why=why)
        return open_

    def ids(self) -> set[str]:
        return {json.loads(x)["id"] for x in self.path.read_text().splitlines() if x.strip()}
