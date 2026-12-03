"""Regression tests for frozen-contact inclusion and strict vs forced calibration."""

import unittest
from dataclasses import replace

import numpy as np

from evaluate import INVALID, Recording, count, predict


class CalibrationProtocol(unittest.TestCase):
    def setUp(self):
        # Labels 4 and 5 have chronological early support. Key 6 appears only
        # at query time. The last two rows must never provide training targets.
        y = np.array([4, 4, 5, 5, 4, 6, 5, 4])
        self.z = np.array([[0], [1], [10], [11], [0], [9], [10], [0]], dtype=float)
        n = len(y)
        valid = np.ones(n, bool)
        common = valid.copy()
        common[[2, -1]] = False
        early = np.arange(n) < 4
        self.r = Recording("a", 0, np.zeros(n), np.ones(n), y, np.arange(n), early, ~early,
                           {"R1": self.z}, {"R1": valid}, common, True)

    def classify(self, r, **kw):
        return predict(r, self.z, "R1", {}, {}, "nearest", **kw)

    def test_query_truth_only_scores_decisions(self):
        r = self.r
        before = self.classify(r, shots=1)
        swapped = r.y.copy()
        swapped[r.later] = [6, 4, -1, 5]
        after = self.classify(replace(r, y=swapped), shots=1)
        np.testing.assert_equal(before[0], after[0])
        np.testing.assert_equal(before[0], [4, 5, 5, 4])
        self.assertEqual(count(r, before)["mapped"], 4)
        self.assertEqual(count(r, before)["eligible"], 3)
        self.assertEqual(count(r, before)["exact"], 3)

    def test_coverage_and_singleton_head(self):
        r = self.r
        strict = self.classify(r, shots=2, common=True)
        forced = self.classify(r, shots=2, common=True, forced=True)
        np.testing.assert_equal(strict[0], [INVALID]*4)
        np.testing.assert_equal(forced[0], [4, 4, 4, INVALID])
        self.assertEqual(count(r, strict)["mapped"], 4)
        self.assertEqual(count(r, forced)["valid"], 3)
        self.assertEqual(count(r, forced)["eligible"], 1)

    def test_support_is_chronological(self):
        r = self.r
        self.z[0, 0], self.z[1, 0] = 11, 0
        time = r.time.copy()
        time[0], time[1] = time[1], time[0]
        result = self.classify(replace(r, time=time), shots=1)
        self.assertEqual(result[0][0], 4)


if __name__ == "__main__":
    unittest.main()
