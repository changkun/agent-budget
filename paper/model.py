"""Closed forms and the mean-value model used in the paper. No model is called.

Unit: one item on a clean codebase costs 1 (c0). `beta` is the rise of the item cost per
delivered item, `mu` the cost of one maintenance task in items.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from statistics import NormalDist

from harness import config
from harness.sim_model import SimWorld

EFFECTS = ("loc_elasticity", "dup_input", "max_file_input", "context_step", "coverage_fail",
           "dup_fail", "max_file_fail")
CHANNELS = ("loc", "dup", "max", "context", "coverage")
AGENTS = ("security", "tests", "refactor", "knowledge")


# ---------------------------------------------------------------- closed forms

def cost_plain(n: float, beta: float) -> float:
    """n items without maintenance; item k sees the debt of k - 1 earlier items."""
    return n + beta * n * (n - 1) / 2


def cost_segments(lengths, beta: float, mu: float) -> float:
    """Full repair between consecutive segments."""
    return sum(cost_plain(x, beta) for x in lengths) + (len(lengths) - 1) * mu


def beta_never(n: float, mu: float) -> float:
    """Below this rate no schedule of any number of maintenance tasks pays."""
    return 4 * mu / (n * n)


def beta_never_slowed(n: float, mu: float, debt: float = 0.0) -> float:
    """The same when maintenance may also slow the debt that builds up after it."""
    return 2 * mu / (n * (n - 1) + 2 * debt * n)


def items_plain(budget: float, beta: float) -> float:
    """Items delivered for a total budget (in items) without maintenance."""
    if beta == 0:
        return budget
    b = 1 - beta / 2
    return (-b + math.sqrt(b * b + 2 * beta * budget)) / beta


def rule_breakeven(beta: float, mu: float, interval: float) -> float:
    """Total items after which a rule that maintains every `interval` items has paid."""
    return 2 * mu / (beta * interval) if beta else math.inf


def payback(mu: float, drop: float, first: float, later: float) -> float:
    """Total items from which the threshold rule stays ahead. Net savings are a sawtooth: every
    task costs first and earns later. With several tasks before that point its exact position
    depends on the phase; this is the value averaged over the phase (within later/2)."""
    if drop < 1e-9:
        return math.inf
    wait = mu / drop
    return first + (wait if wait <= later / 2 else 2 * wait - later / 2)


def false_trigger(theta: float, n: float, cv: float) -> float:
    """Chance that the mean of n noisy observations is above 1 + theta without any change."""
    return 1 - NormalDist().cdf(theta * math.sqrt(n) / cv)


# ------------------------------------------- the simulator's coefficients, as expectations

def params(strength: float) -> dict:
    """Simulation coefficients with every debt effect scaled: 0 = none, 1 = strong.toml."""
    p = copy.deepcopy(config.sim_params("strong"))
    e = p["effects"]
    for k in EFFECTS:
        e[k] *= strength
    e["context_after_knowledge"] = 1 - (1 - e["context_after_knowledge"]) * strength
    return p


def token_price(p: dict) -> tuple[float, float]:
    price = config.model_prices(config.prices()["sim_model"])
    t = p["tokens"]
    r, w = t["cache_read_share"], t["cache_write_share"]
    inp = (1 - r - w) * price["input"] + w * price["cache_write_1h"] + r * price["cache_read"]
    return inp / 1e6, price["output"] / 1e6


@dataclass
class ItemCost:
    mean: float        # expected cost of one attempted item, debugging included
    done: float        # chance that it is delivered
    cv2: float         # squared coefficient of variation of its cost


def below(cap: float, *means: float, sigma: float) -> float:
    """P(sum of independent log-normal costs < cap); the sum is matched by its two moments."""
    if math.isinf(cap):
        return 1.0
    mean = sum(means)
    var = math.log(1 + (math.exp(sigma ** 2) - 1) * sum(x * x for x in means) / mean ** 2)
    return NormalDist().cdf((math.log(cap / mean) + var / 2) / math.sqrt(var))


def item_cost(world: SimWorld, cap: float = math.inf) -> ItemCost:
    """Up to two debugging sessions; none starts once the item has cost `cap`."""
    p = world.p
    pin, pout = token_price(p)
    t, a, q = p["tokens"], p["acceptance"], world.pass_factor()
    x = world.impl_input()
    impl = x * pin + t["impl_output"] * pout
    debug = x * t["debug_input_ratio"] * pin + t["debug_output"] * pout
    f1, f2 = 1 - a["p_impl"] * q, 1 - a["p_debug"] * q
    d1 = f1 * below(cap, impl, sigma=t["noise_sigma"])                  # P(first debug runs)
    d2 = f1 * f2 * below(cap, impl, debug, sigma=t["noise_sigma"])      # P(second debug runs)
    mean = impl + (d1 + d2) * debug
    e2 = math.exp(t["noise_sigma"] ** 2)          # E[eps^2]
    second = (e2 * impl ** 2 + d1 * (e2 * debug ** 2 + 2 * impl * debug)
              + d2 * (e2 * debug ** 2 + 2 * impl * debug + 2 * debug ** 2))
    return ItemCost(mean, 1 - f1 + (d1 + d2) * (1 - f2), second / mean ** 2 - 1)


def drift(world: SimWorld, items: float = 1.0, only: str | None = None) -> None:
    """Expected change of the codebase after `items` delivered items."""
    d, s = world.p["drift"], world.state
    added = d["loc_added_mean"] * items
    if only in (None, "coverage"):
        s["coverage"] = (s["coverage"] * s["loc"] + d["new_code_coverage"] * added) / (s["loc"] + added)
    if only in (None, "loc"):
        s["loc"] += added
    if only in (None, "dup"):
        s["dup_ratio"] = min(0.95, s["dup_ratio"] + d["dup_ratio_step"] * items)
    if only in (None, "max"):
        s["max_file_lines"] += d["hot_file_share"] * added
    if only in (None, "context"):
        s["context_factor"] += world.p["effects"]["context_step"] * items


def per_delivered(world: SimWorld, cap: float = math.inf) -> float:
    c = item_cost(world, cap)
    return c.mean / c.done


def channel_rates(p: dict) -> dict[str, float]:
    """beta by channel: relative rise of the cost per delivered item, at the start."""
    out, h = {}, 1e-4
    for ch in CHANNELS + (None,):
        w = SimWorld(p, "", 0)
        base = per_delivered(w)
        drift(w, h, ch)
        out[ch or "total"] = (per_delivered(w) / base - 1) / h
    return out


def maint_cost(world: SimWorld, agent: str) -> float:
    m = world.p["maint"][agent]
    pin, pout = token_price(world.p)
    return (m["base_input"] * (1 + world.deviations()["xL"]) ** m["loc_exponent"] * pin
            + m["output"] * pout)


def premium_curve(p: dict, n: int, cap: float = math.inf) -> list[float]:
    """Cost per delivered item after 0..n items without maintenance, relative to the start."""
    w = SimWorld(p, "", 0)
    base, out = per_delivered(w, cap), []
    for _ in range(n + 1):
        out.append(per_delivered(w, cap) / base)
        drift(w)
    return out


@dataclass
class Budget:
    week: float
    cap: float

    def usable(self, c: ItemCost) -> float:
        """Expected spend per week: work stops once less than one cap is left."""
        return min(self.week, self.week - self.cap + c.mean * (1 + c.cv2) / 2)


def mean_value(p: dict, budget: Budget, weeks: int, agents: tuple, thr: dict,
               step: float = 0.05) -> dict:
    """The simulator with every random quantity replaced by its expectation.

    Repairs always succeed but cost 1/s times as much, where s is the chance of success: a
    failed task leaves the codebase as it was and is repeated. The input-token trigger reads
    the mean of a few noisy sessions, so it fires with a probability, and the repair is applied
    in that proportion.
    """
    w = SimWorld(p, "", 0)
    base = {**w.metrics(), "avg_input_tokens": w.impl_input()}
    cv = math.sqrt(math.exp(p["tokens"]["noise_sigma"] ** 2) - 1)
    delivered, tasks, spend, by_week = 0.0, 0.0, 0.0, []
    last_input, last_n = w.impl_input(), math.inf
    for _ in range(weeks):
        left = budget.usable(item_cost(w, budget.cap))
        free = budget.week
        for agent in AGENTS:
            fire = fires(agent, w, base, thr, last_input, last_n, cv) if agent in agents else 0.0
            if fire <= 0 or free < budget.cap:       # skipped: less than one cap is left
                continue
            n = fire / p["maint"][agent]["p_success"]
            m = n * maint_cost(w, agent)
            before = dict(w.state)
            w.apply_maint(agent)
            for k, v in before.items():
                w.state[k] = fire * w.state[k] + (1 - fire) * v
            tasks, left, free, spend = tasks + n, left - m, free - m, spend + m
        inputs, n0, started = [], delivered, 0.0
        while left > 1e-9:
            c = item_cost(w, budget.cap)
            share = min(step, left / c.mean)
            left -= share * c.mean
            started += share
            inputs.append(w.impl_input())
            drift(w, share * c.done)
            delivered += share * c.done
        if inputs:
            last_input, last_n = sum(inputs) / len(inputs), started
        by_week.append(delivered - n0)
    return {"items": delivered, "tasks": tasks, "spend": spend, "weeks": by_week}


def fires(agent: str, w: SimWorld, base: dict, thr: dict, last_input: float, last_n: float,
          cv: float) -> float:
    s = w.state
    if agent == "security":            # a new hole appears with this chance each week
        return w.p["weekly_events"]["p_new_vuln"]
    if agent == "tests":
        return float(1 - s["coverage"] / base["coverage"] > thr["tests"]["coverage_rel_drop_gt"] + 1e-9)
    if agent == "refactor":
        t = thr["refactor"]
        return float(s["dup_ratio"] / base["dup_ratio"] - 1 > t["dup_rel_rise_gt"] + 1e-9
                     or s["max_file_lines"] / base["max_file_lines"] - 1 > t["max_file_rel_rise_gt"] + 1e-9)
    level = last_input / base["avg_input_tokens"]
    theta = (1 + thr["knowledge"]["avg_input_tokens_rel_rise_gt"]) / level - 1
    if math.isinf(last_n):
        return float(theta < 0)
    return false_trigger(theta, last_n, cv)
