"""Estimates of the capability experiment: interval over code copies, payback in further items."""
import math
import unittest

from harness import capability_stats as cs


class Estimates(unittest.TestCase):
    def test_t_interval(self):
        mean, lo, hi = cs.t_interval([0.0, 0.1, 0.2])
        self.assertAlmostEqual(mean, 0.1)
        self.assertAlmostEqual(hi - mean, 2.920 * 0.1 / math.sqrt(3))
        self.assertAlmostEqual(mean - lo, hi - mean)

    def test_payback_is_infinite_without_a_premium(self):
        self.assertAlmostEqual(cs.payback(8.0, 0.05), 160)
        self.assertEqual(cs.payback(8.0, 0.0), math.inf)
        self.assertEqual(cs.payback(8.0, -0.1), math.inf)

    def test_premium_uses_one_value_per_code_copy(self):
        d = cs.load()
        e = cs.premium(d, "sonnet55", "opus55", 29, "sonnet55")
        self.assertEqual((e["reps"], e["pairs"], len(e["pi_by_copy"])), (3, 18, 3))
        self.assertAlmostEqual(e["pi"], sum(e["pi_by_copy"]) / 3)
        # after this many items the savings, at a constant premium, equal the maintenance cost
        self.assertAlmostEqual(e["payback"] * e["pi"] * e["cts_m"], e["m"])


if __name__ == "__main__":
    unittest.main()
