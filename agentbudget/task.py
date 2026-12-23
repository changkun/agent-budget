"""What an experiment must provide for the generic parts to run it."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class Check:
    """One automatic check of a code state. `group` is defined by the task."""
    id: str
    step: int            # the step that introduced the check
    group: str
    passed: bool
    message: str = ""
    commands: list[dict] = field(default_factory=list)


@dataclass
class Grade:
    checks: list[Check]
    seconds: float
    error: str = ""      # set when the checks could not run; then `checks` is not usable
    cut_off: bool = False  # stopped at the time limit; checks that were not reached count as failed


class Task(Protocol):
    name: str
    steps: int

    def spec(self, step: int) -> str:
        """Text given to the agent for a step."""

    def grade(self, state: Path, step: int) -> Grade:
        """Check a code state against the steps 1..step. Must not modify `state`."""
