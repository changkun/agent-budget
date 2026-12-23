"""Spend ledger with a hard cap, shared by parallel workers and processes.

A session reserves its maximum cost before it starts and settles the real cost afterwards.
Reservations count as spent, so parallel sessions cannot pass the cap together. A reservation
left behind by a crash stays until `release_stale` is called after checking what it cost.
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
    def __init__(self, path: Path, cap_usd: float):
        self.path, self.cap = Path(path), cap_usd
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
        with self._locked() as f:
            spent, open_ = self._state(f)
            if spent + sum(open_.values()) + usd > self.cap:
                raise CapReached(f"spent {spent:.2f}, reserved {sum(open_.values()):.2f}, "
                                 f"next up to {usd:.2f}, cap {self.cap:.2f}")
            rid = uuid.uuid4().hex[:12]
            self._write(f, kind="reserve", id=rid, usd=usd, **meta)
            return rid

    def settle(self, rid: str, usd: float, **meta) -> None:
        with self._locked() as f:
            self._write(f, kind="spend", id=rid, usd=usd, **meta)

    def spent(self) -> float:
        with self._locked() as f:
            return self._state(f)[0]

    def reserved(self) -> dict[str, float]:
        with self._locked() as f:
            return self._state(f)[1]

    def release_stale(self, rid: str, usd: float, why: str) -> None:
        self.settle(rid, usd, stale=why)
