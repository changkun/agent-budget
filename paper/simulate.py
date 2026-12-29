"""Run every simulation in the paper and write its data. No model is called, nothing is paid.

    python3 -m paper.simulate        # about five minutes on 4 cores

The weekly loop and the simulated codebase are those of harness/, unchanged. Output:
data/results.csv (one row per effect strength, maintenance set and week), data/sensitivity.csv
(one row per changed assumption and strength), data/fig_*.csv (what the figures plot) and
numbers.tex (every simulated or computed number quoted in the text).
"""
from __future__ import annotations

import csv
import math
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import accumulate
from pathlib import Path
from statistics import fmean, stdev

from harness import config
from harness.loop import Ident, Plan, calibrate, percentile, run_series
from harness.sim_model import SimExecutor, SimMetrics, SimWorld

from . import model as M

HERE = Path(__file__).parent
SEED, REPS, WEEKS = "paper-v1", 400, 60
LATE = 1.5          # items done between passing a threshold and the next weekly check, on average
STRENGTHS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5)
SETS = {"none": (), "tests": ("tests",), "refactor": ("refactor",), "knowledge": ("knowledge",),
        "security": ("security",), "all": M.AGENTS}
SCALES = (0.5, 1.0, 2.0, 4.0)
SCALE_STRENGTHS = (0.0, 0.25, 0.5, 1.0)
SENS_REPS, LONG = 200, 120                    # repetitions of a changed setting; long horizon in weeks
MEASURED = 0.125    # strength whose premium after 29 items is about the largest one measured
SENS_STRENGTHS = (0.0, MEASURED, 0.25, 0.5, 1.0)
CEILING = 2.2       # item cost relative to the start at which growth stops in setting "ceiling"
# changed assumption -> what changes; everything else stays as in the main runs
SETTINGS = {
    "base": {}, "carry": {"carry": True}, "budget3": {"budget": 3.0}, "budget9": {"budget": 9.0},
    "thr0.5": {"thr": 0.5}, "thr2": {"thr": 2.0}, "carry+thr3": {"carry": True, "thr": 3.0},
    "price0.5": {"price": 0.5}, "price1.5": {"price": 1.5}, "price2": {"price": 2.0},
    "price3": {"price": 3.0}, "growth1.6": {"growth": 1.6}, "ceiling": {"ceiling": True}}
EXP, THR = config.experiment(), config.thresholds()
PRICES = config.model_prices(config.prices()["sim_model"])


class Memory:
    """Stands in for harness.logs.RunLog."""

    def __init__(self):
        self.tables = {"tasks": [], "weeks": [], "metrics": []}

    def append(self, name: str, row: dict) -> None:
        self.tables[name].append(row)


def variant(strength: float, name: str) -> dict:
    """Coefficients with one mechanism switched off, to test an explanation."""
    p = M.params(strength)
    if name == "sure":            # maintenance never fails
        p["maint"]["refactor"]["p_success"] = 1.0
    elif name == "fixable":       # input tokens grow only through the debt that knowledge repairs
        for k in ("loc_elasticity", "dup_input", "max_file_input"):
            p["effects"][k] = 0.0
    if name in ("flat", "alone"):  # maintenance does not get dearer as the code grows
        p["maint"]["refactor"]["loc_exponent"] = 0.0
    if name == "alone":           # and only the debt that refactoring repairs raises the cost
        for k in ("loc_elasticity", "context_step", "coverage_fail"):
            p["effects"][k] = 0.0
    return p


def scaled(thr: dict, scale: float) -> dict:
    out = {k: dict(v) for k, v in thr.items()}
    for k in ("dup_rel_rise_gt", "max_file_rel_rise_gt"):
        out["refactor"][k] *= scale
    return out


class Ceiling(SimWorld):
    """Debt stops raising the item cost beyond the state reached after `items` items."""

    def __init__(self, params: dict, root_seed: str, rep: int, items: int):
        super().__init__(params, root_seed, rep)
        w = SimWorld(params, "", 0)
        for _ in range(items):
            M.drift(w)
        self.limit = w.state

    def _limited(self, effect) -> float:
        own = self.state
        self.state = {k: max(x, self.limit[k]) if k == "coverage" else min(x, self.limit[k])
                      for k, x in own.items()}
        try:
            return effect(self)
        finally:
            self.state = own

    def impl_input(self) -> float:
        return self._limited(SimWorld.impl_input)

    def pass_factor(self) -> float:
        return self._limited(SimWorld.pass_factor)


def changed_run(job) -> dict:
    """One run with a changed assumption (SETTINGS); returns items delivered by week."""
    strength, name, setting, weeks, rep, plan = job
    c, p = SETTINGS[setting], M.params(strength)
    for m in p["maint"].values():
        m["base_input"] *= c.get("price", 1.0)
        m["output"] *= c.get("price", 1.0)
        m["loc_exponent"] = c.get("growth", m["loc_exponent"])
    w = SimWorld(p, SEED, rep)
    if c.get("ceiling"):
        curve = M.premium_curve(p, 400, plan.cap) if strength else [1.0]
        w = Ceiling(p, SEED, rep, next((k for k, x in enumerate(curve) if x >= CEILING), len(curve)))
    if "budget" in c:
        plan = replace(plan, budget=plan.budget * c["budget"] / EXP["budget_multiplier"])
    thr = {a: {k: x * (c.get("thr", 1.0) if k.endswith("_gt") else 1.0) for k, x in v.items()}
           for a, v in THR.items()}
    log = Memory()

    def keep_unspent(_week, state) -> None:
        if c.get("carry"):
            state.carry -= log.tables["weeks"][-1]["unused_usd"]

    run_series(SimExecutor(w, PRICES, "sim"), SimMetrics(w), plan,
               dict(EXP, weeks=weeks, maint_order=list(SETS[name])), thr,
               [f"B{i}" for i in range(16 * weeks)], log,
               Ident("sim", "paper", "maint" if SETS[name] else "nomaint", rep), on_week_end=keep_unspent)
    return {"items": list(accumulate(r["completed_items"] for r in log.tables["weeks"]))}


def make_plan() -> Plan:
    """Weekly budget and cap from a large calibration, so that they carry no sampling error."""
    w, log = SimWorld(M.params(0), SEED, 0), Memory()
    costs, inputs = calibrate(SimExecutor(w, PRICES, "sim"), [f"C{i}" for i in range(20000)],
                              EXP, log, "sim", "paper", math.inf)
    plan = Plan.from_calibration(costs, inputs, w.metrics(), EXP)
    return replace(plan, calib_costs=[])      # sent to every worker job: keep it small


def one_run(job) -> dict:
    strength, name, scale, off, rep, plan = job
    w, log = SimWorld(variant(strength, off), SEED, rep), Memory()
    exp = dict(EXP, weeks=WEEKS, maint_order=list(SETS[name]))
    run_series(SimExecutor(w, PRICES, "sim"), SimMetrics(w), plan, exp, scaled(THR, scale),
               [f"B{i}" for i in range(8 * WEEKS)], log,
               Ident("sim", "paper", "maint" if SETS[name] else "nomaint", rep))
    items = tasks = 0
    out = {"items": [], "tasks": [], "unused": [], "cost": [], "started": [], "delivered": []}
    for r in log.tables["weeks"]:
        items += r["completed_items"]
        tasks += len([x for x in r["triggered"].split(";") if x])
        out["items"].append(items)
        out["tasks"].append(tasks)
        out["unused"].append(r["unused_usd"] / plan.budget)
    if name == "none":        # cost by number of items delivered before
        k = 0
        for r in log.tables["tasks"]:
            if r["debug_index"] == 0:
                out["cost"].append([k, 0.0, 0])
            out["cost"][-1][1] += r["cost_usd"]
            if r["accepted"]:
                out["cost"][-1][2] = 1
                k += 1
    return out


def prediction(job) -> dict:
    strength, name, scale, budget = job
    return M.mean_value(M.params(strength), budget, WEEKS, SETS[name], scaled(THR, scale))


# ------------------------------------------------- the model of section 3, with noise added

def ideal_run(rng: random.Random, beta: float, mu: float, interval: int, budget: float) -> int:
    spent = items = since = 0
    while True:
        if interval and since == interval:
            spent += mu * rng.lognormvariate(-0.125, 0.5)
            since = 0
        spent += (1 + beta * since) * rng.lognormvariate(-0.125, 0.5)
        if spent > budget:
            return items
        items, since = items + 1, since + 1


def ideal_cell(job) -> dict:
    beta, n, mu, interval = job
    budget = M.cost_plain(n, beta)
    d = []
    for rep in range(1500):
        a = ideal_run(random.Random(f"{SEED}|{job}|a|{rep}"), beta, mu, 0, budget)
        b = ideal_run(random.Random(f"{SEED}|{job}|b|{rep}"), beta, mu, interval, budget)
        d.append(b - a)
    return {"beta": beta, "n": n, "diff": fmean(d), "se": stdev(d) / math.sqrt(len(d)),
            "breakeven": M.rule_breakeven(beta, mu, interval)}


# ------------------------------------------------------------------------------ helpers

def refactor_terms(p: dict, scale: float = 1.0, late: float = LATE) -> dict:
    """What the closed form needs, read off the coefficients; triggers are checked weekly, so
    a task starts on average half a week (`late` items) after the threshold is passed."""
    w, thr = SimWorld(p, "", 0), scaled(THR, scale)
    base = M.per_delivered(w)
    ref = {**w.metrics(), "avg_input_tokens": w.impl_input()}

    def until() -> float:
        k = 0.0
        while not M.fires("refactor", w, ref, thr, 0.0, math.inf, 1.0):
            for ch in ("dup", "max"):
                M.drift(w, 0.05, ch)
            k += 0.05
        for ch in ("dup", "max"):
            M.drift(w, late, ch)
        return k + late

    first = until()
    before = M.per_delivered(w) / base
    mu = M.maint_cost(w, "refactor") / base / p["maint"]["refactor"]["p_success"]
    w.apply_maint("refactor")
    drop = before - M.per_delivered(w) / base
    later = until()
    return {"first": first, "later": later, "drop": drop, "mu": mu,
            "breakeven": M.payback(mu, drop, first, later)}


def mean_breakeven(p: dict, budget: M.Budget) -> float:
    """Break-even of refactoring in the mean-value model, over twice the simulated horizon."""
    a, b = (list(accumulate(M.mean_value(p, budget, 2 * WEEKS, SETS[n], THR)["weeks"]))
            for n in ("none", "refactor"))
    return crossing(a, [y - x for x, y in zip(a, b)])


def t95(df: int) -> float:
    """95% quantile of Student's t."""
    c = math.gamma((df + 1) / 2) / math.sqrt(df * math.pi) / math.gamma(df / 2)
    area, x, h = 0.5, 0.0, 1e-3
    while area < 0.95:
        area += h * c * (1 + (x + h / 2) ** 2 / df) ** (-(df + 1) / 2)
        x += h
    return x


def premium_after(strength: float, items: int, cap: float) -> float:
    """How much dearer the next item is without maintenance than after tests and refactoring."""
    w = SimWorld(M.params(strength), "", 0)
    M.drift(w, items)
    before = M.per_delivered(w, cap)
    w.apply_maint("tests")
    w.apply_maint("refactor")
    return before / M.per_delivered(w, cap) - 1


def runs_for_bound(n: int, mu: float, cv: float) -> int:
    """Runs of n items without maintenance that show beta < 4 mu / n^2 (one-sided 95%, power
    80%) by the slope of item cost, when the true beta is 0."""
    need = (2.486 * cv / M.beta_never(n, mu)) ** 2 * 12 / (n * (n * n - 1))
    return max(1, math.ceil(need))


def pairs_for_split(n: int, drop: float, mu: float, cv: float) -> int:
    """Pairs of branches that show a net saving n*drop - mu (90% interval, power 80%); every item
    has variation cv, the task 0.2."""
    sd = math.sqrt(2 * n * cv ** 2 + (0.2 * mu) ** 2)
    return math.ceil((2.486 * sd / (n * drop - mu)) ** 2)


def last_behind(diff: list[float]) -> int:
    """Last week in which the maintenance group is behind (0 = never)."""
    return max((i + 1 for i, d in enumerate(diff) if d < 0), default=0)


def pairs_needed(diffs: list[int], power: float = 0.8) -> int:
    """Fewest pairs for which a 90% t interval excludes 0 with this probability (resampled)."""
    rng = random.Random(SEED)
    for n in range(3, 100):
        t, hits = t95(n - 1), 0
        for _ in range(4000):
            d = rng.choices(diffs, k=n)
            hits += fmean(d) + t * stdev(d) / math.sqrt(n) < 0
        if hits >= power * 4000:
            return n
    raise ValueError("more than 100 pairs")


def crossing(n0: list[float], diff: list[float]) -> float | None:
    """Items without maintenance at the horizon after which the difference stays positive."""
    last = max((i for i, d in enumerate(diff) if d < 0), default=None)
    if last is None or last == len(diff) - 1:
        return None
    a, b = diff[last], diff[last + 1]
    return n0[last] + (n0[last + 1] - n0[last]) * -a / (b - a)


def write(name: str, rows: list[dict]) -> None:
    with open(HERE / "data" / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: f"{v:.5g}" if isinstance(v, float) else v for k, v in r.items()})


def signed(x: float, digits: int = 1) -> str:
    return f"${x:+.{digits}f}$"


def main() -> None:
    (HERE / "data").mkdir(exist_ok=True)
    plan = make_plan()
    budget = M.Budget(plan.budget, plan.cap)
    runs, keys = [], []
    for s in STRENGTHS:
        for name in SETS:
            keys.append((s, name, 1.0))
        if s in SCALE_STRENGTHS:
            keys += [(s, "refactor", x) for x in SCALES if x != 1.0]
    extra = [(s, n, 1.0, "sure") for s in (0.5, 1.0) for n in ("none", "refactor")] + [(1.0, "knowledge", 1.0, "fixable")]
    todo = [(*k, "") for k in keys] + extra
    jobs = [(*k, rep, plan) for k in todo for rep in range(1, REPS + 1)]
    sens = [(s, n, x, WEEKS) for x in SETTINGS for s in SENS_STRENGTHS for n in ("none", "all")]
    sens += [(s, n, "base", LONG) for s in (0.0, MEASURED, 0.25, 1.0) for n in ("none", "all")]
    sens += [(0.25, n, "carry", LONG) for n in ("none", "all")]
    more_jobs = [(*k, rep, plan) for k in sens for rep in range(1, SENS_REPS + 1)]
    cells = [(b / 1000, n, 2.0, 8) for b in (0, 5, 10, 15, 20, 30, 40, 50, 60) for n in (16, 24, 32, 48, 64, 80, 96)]
    with ProcessPoolExecutor() as pool:
        flat = list(pool.map(one_run, jobs, chunksize=25))
        got = [r["items"] for r in pool.map(changed_run, more_jobs, chunksize=25)]
        ideal = list(pool.map(ideal_cell, cells, chunksize=2))
        pred = dict(zip(keys, pool.map(prediction, [(*k, budget) for k in keys])))
    by_job = {k: flat[i * REPS:(i + 1) * REPS] for i, k in enumerate(todo)}
    sim = {k: by_job[(*k, "")] for k in keys}
    changed = {k: got[i * SENS_REPS:(i + 1) * SENS_REPS] for i, k in enumerate(sens)}

    results = {}
    for s, name, x in keys:
        base, runs, p0, p1 = sim[s, "none", 1.0], sim[s, name, x], pred[s, "none", 1.0], pred[s, name, x]
        for t in range(1, WEEKS + 1):
            d = [b["items"][t - 1] - a["items"][t - 1] for a, b in zip(base, runs)]
            sd = stdev(d) if name != "none" else 0.0
            results[s, name, x, t] = {
                "strength": s, "set": name, "threshold_scale": x, "week": t,
                "items_without": fmean(a["items"][t - 1] for a in base), "diff": fmean(d),
                "se": sd / math.sqrt(REPS), "sd": sd, "p5": percentile(d, 0.05), "p95": percentile(d, 0.95),
                "tasks": fmean(b["tasks"][t - 1] for b in runs),
                "model_items_without": sum(p0["weeks"][:t]),
                "model_diff": sum(p1["weeks"][:t]) - sum(p0["weeks"][:t])}
    write("results.csv", list(results.values()))
    write("fig_ideal.csv", [{**c, "sign": 1 if c["diff"] > 2 * c["se"] else -1 if c["diff"] < -2 * c["se"] else 0}
                            for c in ideal])

    # figure: growth of the total cost in the plain model (exact, no simulation)
    beta, mu, every = 0.04, 2.0, 8
    write("fig_growth.csv", [{
        "n": n, "none": M.cost_plain(n, beta),
        "rule": M.cost_segments([every] * (n // every) + [n % every], beta, mu)} for n in range(0, 61)])

    # figure: cost against debt
    curves = {s: M.premium_curve(M.params(s), 60, plan.cap) for s in (0.25, 0.5, 1.0)}
    rate = {s: M.channel_rates(M.params(s)) for s in STRENGTHS}
    c0 = M.per_delivered(SimWorld(M.params(0), "", 0), plan.cap)
    rows = []
    for k in range(0, 61):
        row = {"k": k}
        for s, tag in ((0.25, "a"), (0.5, "b"), (1.0, "c")):
            row["model_" + tag] = curves[s][k]
            lo = k // 4 * 4
            got = [x for r in sim[s, "none", 1.0] for x in r["cost"] if lo <= x[0] < lo + 4]
            row["sim_" + tag] = (sum(x[1] for x in got) / sum(x[2] for x in got) / c0
                                 if k % 4 == 2 and sum(x[2] for x in got) >= 200 else "nan")
        rows.append(row)
    write("fig_cost.csv", rows)

    # figure: gain against horizon
    tags = {0.0: "z", 0.25: "a", 0.5: "b", 1.0: "c"}
    for name in ("all", "refactor"):
        rows = []
        for t in range(1, WEEKS + 1):
            row = {"week": t}
            for s, tag in tags.items():
                r = results[s, name, 1.0, t]
                row |= {"sim_" + tag: r["diff"], "model_" + tag: r["model_diff"]}
            rows.append(row)
        write(f"fig_horizon_{name}.csv", rows)

    # figure: model against simulation
    rows = [r | {"code": list(SETS).index(r["set"])} for (s, n, x, t), r in results.items()
            if n != "none" and x == 1.0 and t in (8, 16, 26, 52)]
    write("fig_scatter.csv", [{k: r[k] for k in ("code", "strength", "week", "model_diff", "diff")} for r in rows])

    # figure and table: break-even
    even = []
    for s in STRENGTHS[1:]:
        r = [results[s, "refactor", 1.0, t] for t in range(1, WEEKS + 1)]
        even.append({"strength": s, **refactor_terms(M.params(s)),
                     "undelayed": refactor_terms(M.params(s), late=0.0)["breakeven"],
                     "model": mean_breakeven(M.params(s), budget),
                     "flat": mean_breakeven(variant(s, "flat"), budget),
                     "alone": mean_breakeven(variant(s, "alone"), budget),
                     "sim": crossing([x["items_without"] for x in r], [x["diff"] for x in r])})
    write("fig_breakeven.csv", even)

    # ------------------------------------------------------------- numbers for the text
    num: dict[str, str] = {}
    clean = M.item_cost(SimWorld(M.params(0), "", 0), plan.cap)
    num["Reps"], num["Weeks"] = str(REPS), str(WEEKS)
    num["CleanCost"], num["CleanDone"] = f"{clean.mean:.3f}", f"{100 * clean.done:.1f}"
    num["CleanCv"] = f"{math.sqrt(clean.cv2):.2f}"
    num["CostPerDelivered"] = f"{c0:.3f}"
    num["BudgetItems"], num["CapItems"] = f"{plan.budget / clean.mean:.2f}", f"{plan.cap / clean.mean:.2f}"
    num["UnusedModel"] = f"{100 * (1 - budget.usable(clean) / plan.budget):.0f}"
    num["UnusedSim"] = f"{100 * fmean(fmean(r['unused']) for r in sim[0.0, 'none', 1.0]):.0f}"
    num["WeeklyModel"] = f"{budget.usable(clean) / clean.mean * clean.done:.2f}"
    num["WeeklySim"] = f"{results[0.0, 'none', 1.0, WEEKS]['items_without'] / WEEKS:.2f}"
    v = math.sqrt(math.exp(0.25) - 1)
    n = budget.usable(clean) / clean.mean
    num["InputCv"], num["SessionsPerWeek"] = f"{v:.2f}", f"{n:.1f}"
    num["FalseModel"] = f"{100 * M.false_trigger(0.2, n, v):.0f}"
    num["FalseSim"] = f"{100 * results[0.0, 'knowledge', 1.0, WEEKS]['tasks'] / WEEKS:.0f}"
    know = results[1.0, "knowledge", 1.0, 52]
    num["KnowledgeTasksStrong"], num["KnowledgeTasksNull"] = (
        f"{results[s, 'knowledge', 1.0, 52]['tasks']:.0f}" for s in (1.0, 0.0))
    num["AllTasksNull"] = f"{results[0.0, 'all', 1.0, 52]['tasks']:.0f}"
    for tag, t in (("Eight", 8), ("TwentySix", 26), ("FiftyTwo", 52)):
        for stag, s in (("Null", 0.0), ("Low", 0.25), ("Mid", 0.5), ("Full", 1.0)):
            r = results[s, "all", 1.0, t]
            num[f"All{stag}{tag}"] = signed(r["diff"])
            num[f"All{stag}{tag}Model"] = signed(r["model_diff"])
            num[f"Without{stag}{tag}"] = f"{r['items_without']:.1f}"
            num[f"Without{stag}{tag}Model"] = f"{r['model_items_without']:.1f}"
    one = results[1.0, "all", 1.0, 8]
    num["PairSd"] = f"{one['sd']:.1f}"
    num["PairLow"], num["PairHigh"] = signed(one["p5"], 0), signed(one["p95"], 0)
    num["PairsNeeded"] = str(pairs_needed([b["items"][7] - a["items"][7] for a, b in
                                           zip(sim[1.0, "none", 1.0], sim[1.0, "all", 1.0])]))
    num["PairsIndependent"] = str(pairs_needed([b["items"][7] - a["items"][7] for a, b in zip(
        sim[1.0, "none", 1.0], sim[1.0, "all", 1.0][1:] + sim[1.0, "all", 1.0][:1])]))
    num["MaxSe"] = f"{max(r['se'] for r in results.values()):.2f}"
    errs = [abs(r["model_items_without"] / r["items_without"] - 1) for (s, n_, x, t), r in results.items()
            if n_ == "none" and t in (8, 16, 26, 52)]
    num["WithoutMaxError"] = f"{100 * max(errs):.0f}"
    pts = [r for (s, n_, x, t), r in results.items() if n_ != "none" and x == 1.0 and t in (8, 16, 26, 52)]
    clear = [r for r in pts if abs(r["diff"]) > 2 * r["se"]]
    same = [r for r in clear if r["diff"] * r["model_diff"] > 0]
    num["ScatterAll"], num["ScatterClear"], num["ScatterSame"] = str(len(pts)), str(len(clear)), str(len(same))
    wrong = [r for r in clear if r["diff"] * r["model_diff"] <= 0]
    num["ScatterWrongMax"] = f"{max((abs(r['diff']) for r in wrong), default=0):.1f}"
    num["ScatterWrongSimPositive"] = str(sum(r["diff"] > 0 for r in wrong))
    num["ScatterWrong"] = str(len(wrong))
    free = [r for r in clear if r["strength"] and r["set"] != "security"]   # sign not fixed by design
    num["ScatterFixed"], num["ScatterFree"] = str(len(clear) - len(free)), str(len(free))
    num["ScatterFreeSame"] = str(sum(r["diff"] * r["model_diff"] > 0 for r in free))
    num["ScatterFreeSimple"] = str(max(sum((r["strength"] * r["week"] > c) == (r["diff"] > 0) for r in free)
                                       for c in range(80)))
    num["ScatterMae"] = f"{fmean(abs(r['diff'] - r['model_diff']) for r in pts):.1f}"
    num["ScatterMaxGap"] = f"{max(abs(r['diff'] - r['model_diff']) for r in pts):.1f}"
    good = [c for c in ideal if abs(c["diff"]) > 2 * c["se"]]
    agree = [c for c in good if (c["diff"] > 0) == (c["n"] > c["breakeven"] if c["beta"] else False)]
    num["IdealCells"], num["IdealClear"], num["IdealAgree"] = str(len(ideal)), str(len(good)), str(len(agree))
    ratio = [e["breakeven"] / e["sim"] - 1 for e in even]
    raw = [e["undelayed"] / e["sim"] - 1 for e in even]
    num["UndelayedLow"], num["UndelayedHigh"] = f"{100 * min(raw):.0f}", f"{100 * max(raw):.0f}"
    for tag, s in (("Mid", 0.5), ("Full", 1.0)):
        a, b = ([fmean(r["items"][t] for r in by_job[s, n, 1.0, "sure"]) for t in range(WEEKS)]
                for n in ("none", "refactor"))
        got = crossing(a, [y - x for x, y in zip(a, b)])
        want = refactor_terms(variant(s, "sure"))["breakeven"]
        e = next(e for e in even if e["strength"] == s)
        num["Gap" + tag] = f"{100 * (e['breakeven'] / e['sim'] - 1):.0f}"
        for key in ("model", "flat", "alone"):
            num[f"Even{key.capitalize()}{tag}"] = f"{e[key]:.1f}"
            num[f"Gap{key.capitalize()}{tag}"] = f"{abs(round(100 * (e['breakeven'] / e[key] - 1)))}"
        num["GapSure" + tag] = f"{100 * (want / got - 1):.0f}"
    # changed assumptions, all four kinds
    rows = []
    for x in SETTINGS:
        for s in SENS_STRENGTHS:
            a, b = changed[s, "none", x, WEEKS], changed[s, "all", x, WEEKS]
            d = [[v[t] - u[t] for u, v in zip(a, b)] for t in range(WEEKS)]
            rows.append({"setting": x, "strength": s, **{f"diff{t}": fmean(d[t - 1]) for t in (8, 26, 52, 60)},
                         "se52": stdev(d[51]) / math.sqrt(SENS_REPS),
                         "last_behind": last_behind([fmean(q) for q in d])})
    write("sensitivity.csv", rows)
    sens52 = {(r["setting"], r["strength"]): r["diff52"] for r in rows}
    others = [r for r in rows if r["strength"] == MEASURED]
    num["SensSettings"] = str(len(SETTINGS))
    num["SensMeasuredAhead"] = str(sum(r["diff52"] > 2 * r["se52"] for r in others))
    num["SensReps"], num["Long"] = str(SENS_REPS), str(LONG)
    num["SensMaxSe"] = f"{max(r['se52'] for r in rows):.1f}"
    for tag, key in (("PriceHigh", "price1.5"), ("PriceDouble", "price2"),
                     ("PriceTriple", "price3"), ("Growth", "growth1.6"), ("Ceiling", "ceiling")):
        num["Sens" + tag + "Mid"] = signed(sens52[key, 0.5])
        num["Sens" + tag + "Full"] = signed(sens52[key, 1.0])
    worst = next(r for r in rows if (r["setting"], r["strength"]) == ("price3", 0.5))
    num["PriceTripleMidEight"], num["PriceTripleMidSixty"] = signed(worst["diff8"]), signed(worst["diff60"])
    num["CarryLowFiftyTwo"] = signed(sens52["carry", 0.25])
    num["CarryFullEight"] = signed(next(r["diff8"] for r in rows if (r["setting"], r["strength"]) == ("carry", 1.0)))
    for tag, key in (("LongMeasured", (MEASURED, "base")), ("LongLow", (0.25, "base")), ("LongLowCarry", (0.25, "carry"))):
        a, b = (changed[key[0], n, key[1], LONG] for n in ("none", "all"))
        num[tag] = str(last_behind([fmean(v[t] - u[t] for u, v in zip(a, b)) for t in range(LONG)]))
    # debt matters (s = 1) or does not (s = 0), equally likely: deliveries against time for 50 items
    for tag, n in (("Plain", "none"), ("Maint", "all")):
        num["Mixed" + tag] = f"{fmean(results[s, 'none', 1.0, 52]['items_without'] + (results[s, n, 1.0, 52]['diff'] if n == 'all' else 0) for s in (0.0, 1.0)):.1f}"
        num["MixedWeeks" + tag] = f"{fmean(next(i + 1 for i, k in enumerate(r) if k >= 50) for s in (0.0, 1.0) for r in changed[s, n, 'base', LONG]):.0f}"
    for tag, s in (("Measured", MEASURED), ("Low", 0.25), ("Mid", 0.5), ("Full", 1.0)):
        num["Premium" + tag] = f"{100 * premium_after(s, 29, plan.cap):.0f}"
    # price of one round of tests and refactoring after 29 items, in items on the maintained code
    for tag, s in (("Measured", MEASURED), ("Mid", 0.5)):
        w = SimWorld(M.params(s), "", 0)
        M.drift(w, 29)
        pay = sum(M.maint_cost(w, a) for a in ("tests", "refactor"))
        w.apply_maint("tests")
        w.apply_maint("refactor")
        num["RoundPrice" + tag] = f"{pay / M.per_delivered(w, plan.cap):.1f}"
    # end of the horizon: price of bringing the unmaintained code back, in clean items
    w = SimWorld(M.params(1.0), "", 0)
    M.drift(w, results[1.0, "none", 1.0, 8]["model_items_without"])
    num["CatchUpFullEight"] = f"{sum(M.maint_cost(w, a) / w.p['maint'][a]['p_success'] for a in ('tests', 'refactor', 'knowledge')) / c0:.1f}"
    for tag, n in (("Thirty", 30), ("Hundred", 100)):
        num["BoundRuns" + tag] = str(runs_for_bound(n, 2, 0.55))
        num["BoundRunsQuiet" + tag] = str(runs_for_bound(n, 2, 0.12))
    num["SplitPairs"], num["SplitPairsQuiet"] = (str(pairs_for_split(30, 0.1, 2, v)) for v in (0.55, 0.12))
    num["KnowledgeTasksFixable"] = "%.0f" % fmean(r["tasks"][51] for r in by_job[1.0, "knowledge", 1.0, "fixable"])
    num["RefactorLowTwentySix"] = signed(results[0.25, "refactor", 1.0, 26]["diff"])
    num["ClosedLow"], num["ClosedHigh"] = f"{100 * min(ratio):.0f}", f"{100 * max(ratio):.0f}"
    for ch in M.CHANNELS + ("total",):
        num["Rate" + ch.capitalize()] = f"{100 * rate[1.0][ch]:.2f}"
    num["RateSum"] = f"{100 * sum(rate[1.0][c] for c in M.CHANNELS):.2f}"
    num["LocShare"] = f"{100 * rate[1.0]['loc'] / rate[1.0]['total']:.0f}"
    w = SimWorld(M.params(0), "", 0)
    for a in M.AGENTS:
        num["Mu" + a.capitalize()] = f"{M.maint_cost(w, a) / c0 / w.p['maint'][a]['p_success']:.2f}"
    for tag, s in (("Mid", 0.5), ("Full", 1.0)):
        fixable = rate[s]["dup"] + rate[s]["max"]
        mu = refactor_terms(M.params(s))["mu"]
        num[f"RefactorRate{tag}"] = f"{100 * fixable:.1f}"
        num[f"RefactorInterval{tag}"] = f"{math.sqrt(2 * mu / fixable):.0f}"
    for tag, n in (("Thirty", 30), ("Hundred", 100)):
        num[f"BetaSlow{tag}"] = f"{100 * M.beta_never_slowed(n, 2):.2f}"
        num[f"BetaNever{tag}"] = f"{100 * M.beta_never(n, 2):.2f}"
        num[f"ExtraShare{tag}"] = f"{100 * (M.cost_plain(n, M.beta_never(n, 2)) / n - 1):.0f}"
    w = SimWorld(M.params(1.0), "", 0)
    x0 = w.impl_input()
    w.apply_maint("knowledge")
    num["KnowledgeDrop"] = f"{100 * (1 - w.impl_input() / x0):.0f}"
    num["MaintShareNull"] = f"{100 * -results[0.0, 'all', 1.0, 52]['diff'] / results[0.0, 'none', 1.0, 52]['items_without']:.0f}"
    rows = []
    for s in SCALE_STRENGTHS:
        for x in SCALES:
            t = refactor_terms(M.params(s), x)
            r = results[s, "refactor", x, 52]
            path = [results[s, "refactor", x, k] for k in range(1, WEEKS + 1)]
            even_sim = crossing([y["items_without"] for y in path], [y["diff"] for y in path])
            rows.append({"strength": s, "scale": x, "interval": t["later"], "breakeven": t["breakeven"],
                         "sim": f"{even_sim:.0f}" if even_sim else f"$>{path[-1]['items_without']:.0f}$", "diff52": r["diff"], "tasks52": r["tasks"], "model52": r["model_diff"]})
    write("table_scale.csv", rows)

    more = [results[s, "refactor", 0.5, 52]["tasks"] / results[s, "refactor", 1.0, 52]["tasks"] for s in SCALE_STRENGTHS]
    for tag, s in (("Null", 0.0), ("Full", 1.0)):
        for group, n in (("Plain", "none"), ("Maint", "all")):
            num[f"Lost{group}{tag}"] = f"{100 * fmean(fmean(r['unused'][:52]) for r in sim[s, n, 1.0]):.0f}"
    num["HalfLow"], num["HalfHigh"] = f"{min(more):.1f}", f"{max(more):.1f}"

    def tex(x: float) -> str:
        return r"$\infty$" if math.isinf(x) else f"{x:.0f}"

    body = {"TableSens": "".join(
                f"\\sens{{{x}}} & " + " & ".join(signed(sens52[x, s]) for s in SENS_STRENGTHS) + " \\\\\n"
                for x in SETTINGS),
            "TableScale": "".join(
                f"{r['strength']:g} & {r['scale']:g} & {r['interval']:.1f} & {tex(r['breakeven'])} & {r['sim']} & "
                f"{r['tasks52']:.1f} & {signed(r['diff52'])} & {signed(r['model52'])} \\\\\n"
                + ("\\midrule\n" if r["scale"] == SCALES[-1] and r["strength"] < 1 else "") for r in rows),
            "TableEven": "".join(
                f"{e['strength']:g} & {100 * e['drop']:.1f} & {e['mu']:.2f} & {e['first']:.1f} / {e['later']:.1f} & "
                f"{e['breakeven']:.1f} & {e['model']:.1f} & {e['sim']:.1f} \\\\\n" for e in even),
            "TableAgents": "".join(
                {"tests": r"\agentTests", "refactor": r"\agentRefactor", "knowledge": r"\agentKnowledge",
                 "security": r"\agentSecurity", "all": r"\agentAll"}[name] + " & " + " & ".join(
                    f"{results[s, name, 1.0, 26]['tasks']:.1f} & {signed(results[s, name, 1.0, 26]['diff'])} & "
                    f"{signed(results[s, name, 1.0, 26]['model_diff'])}" for s in (0.0, 0.5, 1.0)) + " \\\\\n"
                for name in ("tests", "refactor", "knowledge", "security", "all"))}
    lines = ["% Written by paper/simulate.py; do not edit."]
    lines += [f"\\newcommand{{\\n{k}}}{{{v}}}" for k, v in num.items()]
    lines += [f"\\newcommand{{\\n{k}}}{{%\n{v}}}" for k, v in body.items()]
    (HERE / "numbers.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
