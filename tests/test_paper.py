"""Checks the propositions of paper/main.tex by summing item by item."""
import itertools
import math
import random
import unittest
from statistics import fmean

from harness import config
from harness.sim_model import SimWorld
from paper import model as M


def total(n, beta, mu, repairs, drop=None):
    """Cost of n items, repaired after the item counts in `repairs`; drop=None is full repair."""
    cost, premium = 0.0, 0.0
    for done in range(n):
        if done in repairs:
            cost += mu
            premium = 0.0 if drop is None else premium - drop
        cost += 1 + premium
        premium += beta
    return cost


class Formulas(unittest.TestCase):
    """Sections 4 and 5: the threshold rule and the straight-line example."""

    def test_one_task_saves_drop_times_remaining(self):
        for k, n, beta, drop in itertools.product((3, 10), (1, 7, 20), (0.01, 0.05), (0.02, 0.1)):
            saved = total(k + n, beta, 0, ()) - total(k + n, beta, 0, (k,), drop)
            self.assertAlmostEqual(saved, drop * n)

    def test_segments(self):
        rng = random.Random(1)
        for _ in range(300):
            n, beta, mu = rng.randint(4, 60), rng.uniform(0, 0.1), rng.uniform(0.1, 5)
            cuts = sorted(rng.sample(range(1, n), rng.randint(1, min(5, n - 1))))
            lengths = [b - a for a, b in zip([0, *cuts], [*cuts, n])]
            self.assertAlmostEqual(total(n, beta, mu, cuts), M.cost_segments(lengths, beta, mu))

    def test_no_schedule_pays_below_the_bound_and_one_does_above(self):
        for n, mu in ((8, 1.0), (12, 2.0)):
            star = M.beta_never(n, mu)
            for beta, pays in ((star * 0.999, False), (star * 1.001, True)):
                plain = total(n, beta, 0, ())
                best = min(total(n, beta, mu, c) for r in range(1, n)
                           for c in itertools.combinations(range(1, n), r))
                self.assertEqual(best < plain, pays)

    def test_growth(self):
        for n, mu in ((30, 2.0), (100, 3.0)):
            self.assertLess(M.cost_plain(n, M.beta_never(n, mu)) - n, 2 * mu)
        beta, mu, every = 0.03, 2.0, 8
        whole = M.cost_segments([every] * 50 + [0], beta, mu)
        self.assertAlmostEqual(whole / (50 * every), 1 + beta * (every - 1) / 2 + mu / every)
        self.assertAlmostEqual(M.cost_plain(M.items_plain(500, beta), beta), 500)
        self.assertAlmostEqual(M.items_plain(2e8, beta) / M.items_plain(1e8, beta), math.sqrt(2), 3)

    def test_threshold_rule_breakeven(self):
        beta, mu, first, later = 0.02, 2.0, 7, 5
        drop = beta * later                       # falls back to beta * (first - later)
        even = 2 * mu / drop + first - later
        for r in range(1, 20):
            n = first + r * later
            saved = total(n, beta, 0, ()) - total(n, beta, mu, [first + i * later for i in range(r)], drop)
            self.assertEqual(saved > 1e-9, n > even + 1e-9, n)

    def test_payback_of_the_threshold_rule(self):
        """The last change of sign, and the change of sign averaged over the trigger's phase."""
        mu = 2.0
        for later, beta in itertools.product((4, 10, 20, 40), (0.01, 0.04, 0.1)):
            drop, first = beta * later, later
            horizon = int(4 * mu / drop + 6 * later)
            net = lambda n, start: (total(n, beta, 0, ()) - total(  # noqa: E731
                n, beta, mu, range(start, n, later), drop))
            # lowest point at n items: a task that starts now is already paid for
            low = lambda n: net(n, first) - (mu if (n - first) % later == 0 and n >= first else 0)  # noqa: E731
            stays = max(n for n in range(1, horizon) if low(n) < -1e-9)      # sign changes in (stays, stays + 1]
            even = 2 * mu / drop + first - later
            if mu / drop <= later / 2:
                self.assertAlmostEqual(stays + 0.5, first + mu / drop, delta=0.501)
            else:
                self.assertGreaterEqual(stays + 1, even + later / 2 - 1e-9)
                self.assertLess(stays, even + later)
            if mu / drop > later:      # several tasks: average over the phase
                smooth = [fmean(net(n, first - later // 2 + i) for i in range(later)) for n in range(1, horizon)]
                cross = max(i for i, y in enumerate(smooth, 1) if y < 0) + 1
                self.assertAlmostEqual(cross, M.payback(mu, drop, first, later), delta=0.15 * later + 1)

    def test_extra_repair_between_two_repairs(self):
        beta, mu, n = 0.04, 2.0, 60
        for a, k, b in ((0, 5, 10), (10, 13, 30), (20, 35, 50)):
            fixed = [c for c in (a, b) if c]
            gain = total(n, beta, mu, fixed) - total(n, beta, mu, sorted([*fixed, k]))
            self.assertAlmostEqual(gain, beta * (k - a) * (b - k) - mu)

    def test_failure_channel_adds_up_to_the_measured_rate(self):
        p = M.params(1.0)
        w = SimWorld(p, "", 0)
        pin, pout = M.token_price(p)
        t, a, e, d = p["tokens"], p["acceptance"], p["effects"], p["drift"]
        impl = w.impl_input() * pin + t["impl_output"] * pout
        lam = (w.impl_input() * t["debug_input_ratio"] * pin + t["debug_output"] * pout) / impl
        x_loc = d["loc_added_mean"] / p["initial"]["loc"]
        x_dup = d["dup_ratio_step"] / p["initial"]["dup_ratio"]
        x_max = d["hot_file_share"] * d["loc_added_mean"] / p["initial"]["max_file_lines"]
        x_cov = (1 - d["new_code_coverage"] / p["initial"]["coverage"]) * x_loc
        rise = (e["loc_elasticity"] * x_loc + e["context_step"] + e["dup_input"] * x_dup
                + e["max_file_input"] * x_max) * t["explore_input"] * pin / impl
        fall = e["coverage_fail"] * x_cov + e["dup_fail"] * x_dup + e["max_file_fail"] * x_max
        f1, f2 = 1 - a["p_impl"], 1 - a["p_debug"]
        g1, g2 = a["p_impl"] * fall, a["p_debug"] * fall
        beta = (rise + lam * (g1 * (1 + f2) + f1 * g2) / (1 + lam * f1 * (1 + f2))
                + (g1 * f2 ** 2 + 2 * f1 * f2 * g2) / (1 - f1 * f2 ** 2))
        self.assertAlmostEqual(beta, M.channel_rates(p)["total"], 3)

    def test_weekly_budget_and_false_trigger_against_sampling(self):
        rng = random.Random(2)
        cost = lambda: rng.lognormvariate(-0.125, 0.5)  # noqa: E731  mean 1, cv 0.53
        cv2 = math.exp(0.25) - 1
        spent = 0.0
        for _ in range(40000):
            left = 4.5
            while left >= 2:
                left -= cost()
            spent += 4.5 - left
        self.assertAlmostEqual(spent / 40000, 4.5 - 2 + (1 + cv2) / 2, delta=0.03)
        hits = sum(sum(cost() for _ in range(3)) / 3 > 1.2 for _ in range(40000)) / 40000
        self.assertAlmostEqual(hits, M.false_trigger(0.2, 3, math.sqrt(cv2)), delta=0.05)

    def test_mean_value_model_without_effects_or_maintenance(self):
        budget = M.Budget(2.4, 1.1)
        p = M.params(0.0)
        c = M.item_cost(SimWorld(p, "", 0), budget.cap)
        out = M.mean_value(p, budget, 10, (), config.thresholds())
        self.assertAlmostEqual(out["items"], 10 * budget.usable(c) / c.mean * c.done, 3)
        self.assertEqual(out["tasks"], 0)


class Rules(unittest.TestCase):
    """Sections 2 to 4: every schedule of up to six items, on random costs."""

    @staticmethod
    def gains(cost, n):
        base = sum(cost((), j) for j in range(n))
        return {t: base - sum(cost(t, j) for j in range(n))
                for r in range(n + 1) for t in itertools.combinations(range(n), r)}

    def check(self, gains, n, mu):
        """No synergy, and some schedule pays exactly when one task alone pays."""
        for t, saved in gains.items():
            self.assertLessEqual(saved, sum(gains[(k,)] for k in t) + 1e-9)
        pays = any(saved > len(t) * mu + 1e-9 for t, saved in gains.items())
        self.assertEqual(pays, any(gains[(k,)] > mu + 1e-9 for k in range(n)))
        return pays

    @staticmethod
    def last(t, j):
        return max((k for k in t if k <= j), default=0)

    def test_full_repair_with_arbitrary_item_costs(self):
        rng, seen = random.Random(3), set()
        for _ in range(400):
            n, mu = rng.randint(2, 6), rng.uniform(0.1, 4)
            table = [[0.0] * n for _ in range(n)]
            for j in range(n):
                table[0][j] = rng.uniform(1, 5)
                for k in range(1, j + 1):
                    table[k][j] = table[0][j] - rng.uniform(0, 1) * rng.choice((0.1, 1))
            pays = self.check(self.gains(lambda t, j: table[self.last(t, j)][j], n), n, mu)
            beta = max((table[0][j] - table[k][j]) / k for j in range(n) for k in range(1, j + 1))
            if beta <= 4 * mu / n ** 2:
                self.assertFalse(pays)
            seen.add((beta <= 4 * mu / n ** 2, pays))
        self.assertEqual(seen, {(True, False), (False, False), (False, True)})

    def test_extra_repair_counts_only_up_to_the_next_one(self):
        rng = random.Random(7)
        for _ in range(300):
            n = rng.randint(3, 8)
            table = [[rng.uniform(0, 5) for _ in range(n)] for _ in range(n)]
            k = rng.randint(1, n - 2)
            b = rng.randint(k + 1, n - 1)
            rest = [t for t in range(1, n) if (t < k or t > b) and rng.random() < 0.5]
            cost = lambda t: sum(table[self.last(t, j)][j] for j in range(n))  # noqa: E731
            before = self.last(rest, k)
            self.assertAlmostEqual(cost([*rest, b]) - cost([*rest, b, k]),
                                   sum(table[before][j] - table[k][j] for j in range(k, b)))

    def test_debts_that_add_up_are_judged_apart(self):
        rng = random.Random(8)
        for _ in range(200):
            n = rng.randint(2, 6)
            parts = [[[rng.uniform(0, 3) for _ in range(n)] for _ in range(n)] for _ in range(3)]
            plan = [[k for k in range(1, n) if rng.random() < 0.5] for _ in parts]
            one = lambda i, t: sum(parts[i][self.last(t, j)][j] for j in range(n))  # noqa: E731
            both = lambda ts: sum(sum(parts[i][self.last(t, j)][j] for i, t in enumerate(ts))  # noqa: E731
                                  for j in range(n))
            self.assertAlmostEqual(both([[]] * 3) - both(plan),
                                   sum(one(i, []) - one(i, t) for i, t in enumerate(plan)))

    def test_threshold_rule_on_any_cost(self):
        rng = random.Random(9)
        for _ in range(200):
            first, later, r = rng.randint(1, 8), rng.randint(1, 8), rng.randint(1, 6)
            drop, mu = rng.uniform(0.01, 0.5), rng.uniform(0.1, 4)
            n = first + (r - 1) * later + rng.randint(0, later)
            base = [rng.uniform(0, 5) for _ in range(n)]
            times = [first + i * later for i in range(r)]
            kept = sum(b - drop * sum(k <= j for k in times) for j, b in enumerate(base)) + r * mu
            self.assertAlmostEqual(sum(base) - kept,
                                   r * (drop * (n - first - (r - 1) * later / 2) - mu))

    def test_any_growth_compares_the_two_halves(self):
        rng, seen = random.Random(4), set()
        for _ in range(400):
            half, mu = rng.randint(1, 3), rng.uniform(0.1, 4)
            h = sorted(rng.uniform(0, 3) for _ in range(2 * half))
            pays = self.check(self.gains(lambda t, j: 1 + h[j - self.last(t, j)], 2 * half),
                              2 * half, mu)
            self.assertEqual(pays, sum(h[half:]) - sum(h[:half]) > mu)
            seen.add(pays)
        self.assertEqual(seen, {True, False})

    def test_inherited_debt_tightens_the_bound(self):
        rng, seen = random.Random(6), set()
        for _ in range(400):
            n, debt, mu = rng.randint(2, 6), rng.randint(0, 12), rng.uniform(0.1, 4)
            beta = rng.uniform(0, 2) * 4 * mu / (n + debt) ** 2
            pays = self.check(self.gains(
                lambda t, j: 1 + beta * (j - max((k for k in t if k <= j), default=-debt)), n), n, mu)
            if beta <= 4 * mu / (n + debt) ** 2:
                self.assertFalse(pays)
            elif debt <= n and (n + debt) % 2 == 0:  # the best moment is a whole number of items
                self.assertTrue(pays)
            seen.add((debt > 0, pays))
        self.assertEqual(len(seen), 4)

    def test_debts_that_multiply(self):
        rng = random.Random(5)
        for _ in range(400):
            n = rng.randint(2, 6)
            a, b = (sorted(rng.uniform(1, 2) for _ in range(n)) for _ in range(2))
            self.check(self.gains(lambda t, j: a[j - self.last([k for k in t if k % 2], j)]
                                  * b[j - self.last([k for k in t if k % 2 == 0], j)], n),
                       n, rng.uniform(0.1, 4))


if __name__ == "__main__":
    unittest.main()
