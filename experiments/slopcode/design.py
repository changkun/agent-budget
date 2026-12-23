"""The fork design as a list of jobs.

One chain = (model, problem, set). States of a chain:

    p1 .. pj        shared steps up to the fork
    a(j+1) .. an    continued without refactoring
    r               the code at pj after one refactoring
    b(j+1) .. bn    continued from r
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Work:
    model: str
    problem: str
    rep: int
    kind: str            # "step" or "refactor"
    step: int            # step implemented, or the fork step for a refactoring
    arm: str             # "shared", "keep" or "refactor"
    parent: str          # state to start from; "" = empty directory
    state: str           # state to produce

    @property
    def chain(self) -> str:
        return f"{self.model}-{self.problem}-s{self.rep}"

    @property
    def id(self) -> str:
        return f"{self.chain}:{self.state}"


def chain(model: str, problem: str, rep: int, steps: int, fork: int) -> list[Work]:
    if not 1 <= fork < steps:
        raise ValueError(f"{problem}: fork {fork} outside 1..{steps - 1}")
    out, parent = [], ""
    for k in range(1, fork + 1):
        out.append(Work(model, problem, rep, "step", k, "shared", parent, f"p{k}"))
        parent = f"p{k}"
    out.append(Work(model, problem, rep, "refactor", fork, "refactor", parent, "r"))
    for arm, prefix, first in (("keep", "a", parent), ("refactor", "b", "r")):
        prev = first
        for k in range(fork + 1, steps + 1):
            out.append(Work(model, problem, rep, "step", k, arm, prev, f"{prefix}{k}"))
            prev = f"{prefix}{k}"
    return out


def step_equivalents(work: list[Work], repair: float, refactor: float) -> float:
    """Cost of a list of work in units of one implementation session."""
    return sum(refactor if w.kind == "refactor" else 1 + repair for w in work)
