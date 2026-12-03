"""Model-independent protocol cases, including sustained incorrect self-training."""

import unittest

import numpy as np

from measure import match, metrics
from oracle import observe, position_evidence
from policy import Candidates, Head, adapt
from temporal import LongHistory
from data import HandStream


class CausalProtocol(unittest.TestCase):
    def test_long_history_cannot_bridge_a_dirty_receipt(self):
        raw = np.broadcast_to(np.arange(90, dtype="i2")[:, None, None], (90, 6, 6)).copy()
        valid = np.arange(90) >= 15
        valid[44:60] = False  # raw frame 44 failed; frame 60 certifies 45..60
        stream = LongHistory(HandStream(raw, np.arange(90) / 200, valid, np.zeros(90, bool)))
        self.assertEqual(stream.windows(np.array([60]))[0, 0, 0, 0], 45)
        before = stream.windows(np.array([72]))
        raw[73:] = -1000
        np.testing.assert_array_equal(stream.windows(np.array([72])), before)

    def test_negative_contact_can_consume_the_only_output(self):
        # A negative in source order precedes a nearby mapped contact. It
        # consumes the first emission even though that emission has the right key.
        truth, _ = match(np.array([1.018, 1.09]), np.array([1.0, 1.01]), np.array([-1, 3]))
        np.testing.assert_array_equal(truth, [-1, -2])
        row = metrics(np.array([0, 0, 1, 1]), np.array([1, 10.]))
        np.testing.assert_array_equal(row, [0, 0, 1, 2, 1, 0])

    def test_persistent_wrong_pseudo_labels_cannot_erase_the_anchor(self):
        anchor = np.zeros((2, 24), dtype="i1")
        anchor[0, 0], anchor[1, 1] = 127, 127
        head = Head(np.array([7, 9]), np.array([0, 0]), None, anchor, None, None, 0)
        length = 200
        query = np.zeros((length, 5, 24), dtype="i1")
        query[:, 0, 1] = 127  # motion points directly at the other class
        base = np.tile([20., -20.], (length, 1)).astype("f")
        features = np.zeros((length, 8), "f")
        features[:, 0] = 1
        obs = Candidates(np.arange(length) * .05, np.full(length, 7), features,
                         np.ones(length), base, query)
        coef = np.array([5, 0, 0, 0, 0, 0, 0, 0], dtype="f")
        key, _, (updates, shift) = adapt(obs, head, coef)
        self.assertEqual(updates, length)
        self.assertTrue(np.all(key == 7))
        self.assertGreater(shift, .25)
        self.assertLessEqual(shift, .3 + np.sqrt(24) / 254)
        self.assertEqual(anchor[0, 0], 127)
        self.assertEqual(anchor[0, 1], 0)

    def test_oracle_has_only_past_xy_and_changes_key_under_translation(self):
        clock = np.array([0., .004, .008, .012])
        pos = np.array([[0., 0.], [1., 0.], [20., 0.], [500., 0.]])
        xy = observe(clock, pos, np.array([.007, .010, .025]))
        np.testing.assert_equal(xy, [[1., 0.], [20., 0.], [np.nan, np.nan]])
        early = np.array([[-1., 0.], [0., 1.], [1., -1.], [19., 0.], [20., 1.], [21., -1.]])
        labels = np.repeat([3, 5], 3)
        bf, _ = position_evidence(early, labels, xy, np.array([3, 5]))
        np.testing.assert_array_equal(bf[:2].argmax(1), [0, 1])
        np.testing.assert_array_equal(bf[2], [0, 0])
        shifted, _ = position_evidence(early + [30, 75], labels, xy + [30, 75], np.array([3, 5]))
        np.testing.assert_allclose(bf, shifted)


if __name__ == "__main__":
    unittest.main()
