"""Small ownership fixtures independent of the private recordings."""

from importlib import import_module
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from ownership import describe, early_slots, predict, template_scores

score = import_module("ownership-score")


class OwnershipTest(unittest.TestCase):
    def test_constant_orientation_and_moving_common_reference(self):
        x = np.zeros((1, 16, 6, 6), np.int16)
        x[:, :, 3, 0] = 10000  # static orientation on ring board
        x[:, -4:, 4, 0] = [100, 800, -800, 200]  # terminal pinky impulse
        amplitudes, shape = describe(x)
        self.assertEqual(amplitudes[0, 0].argmax(), 3)
        self.assertEqual(amplitudes[0, 1].argmax(), 4)
        common = np.arange(16, dtype=np.int16)[None, :, None, None] * 500
        moved = describe(x + common)
        np.testing.assert_array_equal(moved[0], amplitudes)
        np.testing.assert_array_equal(moved[1], shape)

    def test_calibration_learns_direction_of_coupled_ring_and_pinky(self):
        # Both contacts move the ring board farther. The direction of that
        # board's angular motion separates the two personal signatures.
        x = np.zeros((7, 16, 6, 6), np.int16)
        x[[0, 1, 4], :, 3, 3] = 1000
        x[[2, 3, 5], :, 3, 3] = -1000
        x[:, :, 4, 3] = 400
        x[6] = 0  # complete boards, but no relative motion
        ex = dict(
            kind=np.zeros(7),
            valid=np.ones(7, bool),
            hand=np.zeros(7),
            label=np.array([1, 1, 2, 2, 1, 2, 1]),
            finger=np.array([3, 3, 4, 4, 3, 4, 3]),
            time=np.array([1, 2, 3, 4, 7, 8, 9]),
            duration=10,
        )
        amplitude, shape = describe(x)
        self.assertEqual(list(np.concatenate([rows for _, rows in early_slots(ex, 0, 1)])), [0, 2])
        personal = template_scores(shape, ex, 1)
        for method, strength in [("template", 2), ("ridge", 0.1)]:
            owners, lead = predict(
                amplitude, shape, personal, ex, 1, method, (0.25, 0.5, 0.25), strength
            )
            self.assertEqual(list(owners[4:6]), [3, 4])
            self.assertEqual(lead[6], 0)
        # Modifying the query recording's labels cannot change any score.
        ex["finger"][4:] = 0
        ex["label"][4:] = 5
        np.testing.assert_array_equal(template_scores(shape, ex, 1), personal)

    def test_confusion_counts_invalid_and_ambiguous_contacts_as_abstentions(self):
        ex = dict(valid=np.array([True, True, False, True]), finger=np.array([0, 1, 2, 3]))
        owner = np.array([0, 2, -1, 3])
        accepted = np.array([True, True, True, False])
        matrix = score.confusion(ex, np.ones(4, bool), owner, accepted)
        self.assertEqual(score.summary(matrix), dict(correct=1, wrong=1, abstain=2, total=4))
        self.assertEqual(matrix[1, 2], 1)
        self.assertEqual(matrix[2, 5], 1)
        self.assertEqual(matrix[3, 5], 1)

    def test_select_does_not_open_test_participants(self):
        x = np.zeros((20, 16, 6, 6), np.int16)
        digits = np.arange(20) % 2
        x[:, :, 3, 0] = 1000
        for i, d in enumerate(digits):
            x[i, -2:, d, 0] = [-400, 400]
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "splits.json").write_text(
                json.dumps(dict(train=["a"], val=["b"], test=["unopened"]))
            )
            for name in ("a-0", "a-1", "b-0", "b-1"):
                np.savez(
                    folder / name,
                    x=x,
                    kind=np.zeros(20),
                    valid=np.ones(20, bool),
                    hand=np.zeros(20),
                    time=np.arange(20),
                    duration=20,
                    finger=digits,
                    label=digits,
                    owner=np.full(20, 3),
                    ratio=np.full(20, 6.25),
                )
            result = score.select(folder)
            self.assertEqual(result["validation"]["energy"]["wrong"], 18)
            self.assertEqual(result["selected"]["decisions"]["correct"], 18)


if __name__ == "__main__":
    unittest.main()
