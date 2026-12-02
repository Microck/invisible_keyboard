"""Check support isolation and int8 readout round trips for the ridge candidate."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import discriminative
import numpy as np


class RidgeTest(unittest.TestCase):
    def test_capped_personal_state_and_unlabelled_query(self):
        rng = np.random.default_rng(416)
        t = np.arange(60)
        y = t % 3 - 1
        train = {
            "x": rng.normal(size=(60, 10)),
            "hand": t * 0,
            "finger": t * 0 + 1,
            "early": t < 30,
            "time": t,
            "valid": t >= 0,
            "label": y,
        }
        query = {**train, "x": rng.normal(size=(60, 10))}
        model = discriminative.fit([train])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.npz"
            model.save(path)
            restored = discriminative.load(path)
        z = model.encode(query["x"])
        np.testing.assert_array_equal(z, restored.encode(query["x"]))
        for shots in (1, 3, 5):
            head = discriminative.calibrate(restored, z, query, shots)
            blob = head.to_bytes()
            reloaded = discriminative.CalibratedClassifier.from_bytes(blob)
            self.assertEqual(reloaded.to_bytes(), blob)
            self.assertLess(head.parameters + model.parameters, 30000)
            # Arbitrary changes after support, including query labels, cannot
            # modify the personal coefficients or the first query's decision.
            later = t >= 3 * shots
            changed = {**query, "label": np.where(t >= 30, 18, y)}
            again = discriminative.calibrate(
                restored, np.where(later[:, None], 0, z), changed, shots
            )
            self.assertEqual(again.to_bytes(), blob)
            pred, conf = discriminative.predict(model, z, query, shots)
            for a, b in zip((pred, conf), discriminative.classify(reloaded, z[31], 0, 1, True)):
                np.testing.assert_array_equal(a[31:32], b)
            self.assertEqual(discriminative.classify(reloaded, z[31], 0, 1, False)[0][0], -1)


if __name__ == "__main__":
    unittest.main()
