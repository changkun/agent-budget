"""Estimates of the fork experiment, as fixed in PLAN-redo.md section 3.

    python3 experiments/slopcode/analyze.py MODEL     prints JSON

The unit of analysis is the problem. Within a chain, only steps after the fork count.

    pi          mean cost per step without refactoring / with refactoring - 1
    delta       checks passed at the first attempt, refactored minus not refactored. The share
                is taken for core, functionality and regression checks separately and then
                averaged, otherwise the many regression checks would decide alone; groups
                without checks at a step are left out, error-handling checks are not counted
    m_over_c0   cost of the refactoring session / mean cost per step after it
    payback     m_over_c0 / pi, in steps; assumes that pi stays constant
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import fmean, stdev

T95 = {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895, 8: 1.860, 9: 1.833}
MARGIN = 0.05          # difference in pass share that counts as no difference
COUNTED = ("core", "functionality", "regression")


def interval(values: list[float]) -> dict:
    """Mean and 90% t interval over problems."""
    n = len(values)
    half = T95[n - 1] * stdev(values) / math.sqrt(n) if n > 1 else math.inf
    mean = fmean(values)
    return {"mean": mean, "lo": mean - half, "hi": mean + half, "n": n}


def group_share(step: dict, group: str) -> float | None:
    n = int(step[f"first_{group}_n"])
    return int(step[f"first_{group}_pass"]) / n if n else None


def pass_share(step: dict) -> float:
    return fmean(x for g in COUNTED if (x := group_share(step, g)) is not None)


def core_solved(step: dict) -> float:
    return float(step["first_core_pass"] == step["first_core_n"])


def chains(steps: list[dict], sessions: list[dict]) -> list[dict]:
    """One row per chain with both arms complete."""
    usd: dict = defaultdict(float)
    for s in sessions:
        usd[s["chain"], s["state"]] += float(s["usd"])
    by_chain: dict = defaultdict(list)
    for s in steps:
        by_chain[s["chain"]].append(s)
    out = []
    for name, rows in sorted(by_chain.items()):
        arms = {a: [r for r in rows if r["arm"] == a and r["kind"] == "step"] for a in ("keep", "refactor")}
        fix = [r for r in rows if r["kind"] == "refactor"]
        if not fix:
            continue
        expected = [str(k) for k in range(int(fix[0]["step"]) + 1, int(fix[0]["steps_total"]) + 1)]
        if any(sorted((str(r["step"]) for r in v), key=int) != expected for v in arms.values()):
            continue
        cost = {a: fmean(usd[name, r["state"]] for r in v) for a, v in arms.items()}
        changed = [int(r["diff_removed"]) / int(r["diff_before"]) for r in arms["keep"] if int(r["diff_before"])]
        out.append({"chain": name, "model": rows[0]["model"], "problem": rows[0]["problem"],
                    "pi": cost["keep"] / cost["refactor"] - 1,
                    "m_over_c0": usd[name, "r"] / cost["refactor"],
                    "delta": fmean(map(pass_share, arms["refactor"])) - fmean(map(pass_share, arms["keep"])),
                    "core_solved": fmean(map(core_solved, arms["refactor"])) - fmean(map(core_solved, arms["keep"])),
                    "inexact_costs": sum(s["chain"] == name and s["exact"] == "0" for s in sessions),
                    "reverted": int(fix[0]["reverted"]), "max_rework": max(changed, default=0.0)})
    return out


def verdict(pi: dict, delta: dict) -> str:
    cost = "saves" if pi["lo"] > 0 else "costs more" if pi["hi"] < 0 else "no detectable cost effect"
    if delta["lo"] > MARGIN:
        quality = "more correct"
    elif delta["hi"] < -MARGIN:
        quality = "less correct"
    elif -MARGIN <= delta["lo"] and delta["hi"] <= MARGIN:
        quality = "equally correct"
    else:
        quality = "correctness undecided"
    return f"{cost}; {quality}"


def estimate(rows: list[dict]) -> dict:
    """Average the sets of a problem first, then take the interval over problems."""
    per_problem: dict = defaultdict(list)
    for r in rows:
        per_problem[r["problem"]].append(r)
    est = {k: interval([fmean(r[k] for r in v) for v in per_problem.values()])
           for k in ("pi", "delta", "m_over_c0", "core_solved")}
    pi, m = est["pi"], est["m_over_c0"]["mean"]
    est["payback"] = {"mean": m / pi["mean"] if pi["mean"] > 0 else math.inf,
                      "lo": m / pi["hi"] if pi["hi"] > 0 else math.inf,
                      "hi": m / pi["lo"] if pi["lo"] > 0 else math.inf}
    est["verdict"] = verdict(pi, est["delta"])
    est["problems_with_rework"] = sum(max(r["max_rework"] for r in v) > 0.10 for v in per_problem.values())
    est["reverted"] = sum(r["reverted"] for r in rows)
    return est


def main(model: str) -> int:
    data = Path(__file__).resolve().parent / "data"
    tables = [list(csv.DictReader(open(data / f"{n}.csv", encoding="utf-8"))) for n in ("steps", "sessions")]
    rows = [r for r in chains(*tables) if r["model"] == model]
    left_out = sorted({s["chain"] for s in tables[0] if s["model"] == model} - {r["chain"] for r in rows})
    print(json.dumps({"chains": rows, "incomplete_chains": left_out,
                      "estimate": estimate(rows) if rows else None}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
