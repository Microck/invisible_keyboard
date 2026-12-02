"""Small regression tests for the integer metric and chronological support contract."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
from metric import CalibratedMetric, calibrate, classify, fit, load, predict


class MetricTest(unittest.TestCase):
    def test_integer_export_and_scalar_inference(self):
        rng = np.random.default_rng(9)
        means = rng.normal(size=(3, 18)).astype("f")
        records = []
        for _ in range(3):
            t = np.arange(90)
            label = t % 3
            x = means[label] + rng.normal(0, 0.3, size=(len(t), 18)).astype("f")
            records.append(
                {
                    "x": x,
                    "valid": t >= 0,
                    "early": t < 36,
                    "later": t > 45,
                    "label": label,
                    "hand": t * 0,
                    "finger": t * 0 + 1,
                }
            )
        for method in ("episodic", "fisher"):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as folder:
                model = fit(records[:2], method=method, steps=20)
                path = Path(folder) / "private.npz"
                model.save(path)
                exported = load(path)
                record = records[-1]
                z = exported.encode(record["x"])
                self.assertTrue(np.array_equal(z, model.encode(record["x"])))
                self.assertLess(exported.parameters + (44 + 10) * z.shape[1], 30000)
                for index in (0, 30, 75):
                    q = np.rint((record["x"][index] - exported.center) / exported.step)
                    q = q.clip(-127, 127).astype(np.int8)
                    for i, layer in enumerate(exported.layers):
                        self.assertEqual(layer.weight.dtype, np.int8)
                        self.assertEqual(layer.bias.dtype, np.int32)
                        accum = [
                            int(b) + sum(int(a) * int(w) for a, w in zip(q, col))
                            for col, b in zip(layer.weight.T, layer.bias)
                        ]
                        lo = 0 if i + 1 < len(exported.layers) else -127
                        q = np.rint(accum * layer.rescale).clip(lo, 127).astype(np.int8)
                    self.assertTrue(np.array_equal(z[index], q))

                scrambled = dict(record, label=np.where(record["later"], -1, record["label"]))
                for mode in ("strict", "personal", "shrink"):
                    before = predict(exported, z, record, 3, mode=mode)
                    after = predict(exported, z, scrambled, 3, mode=mode)
                    self.assertTrue(all(np.array_equal(a, b) for a, b in zip(before, after)))
                    early = record["early"]
                    support = {k: record[k][early] for k in ("valid", "label", "hand", "finger")}
                    heads = calibrate(exported, z[early], support, 3, mode)
                    packed = heads.to_bytes()
                    self.assertEqual(heads.nbytes, len(packed))
                    self.assertEqual(
                        heads.nbytes,
                        16 + 3 + 3 * z.shape[1] + (z.shape[1] if mode == "personal" else 0),
                    )
                    restored = CalibratedMetric.from_bytes(packed)
                    self.assertEqual(packed, restored.to_bytes())
                    batch = classify(restored, z, record["hand"], record["finger"], record["valid"])
                    self.assertTrue(all(np.array_equal(a, b) for a, b in zip(before, batch)))
                    one = classify(restored, z[77], 0, 1, True)
                    self.assertTrue(all(np.array_equal(a[77:78], b) for a, b in zip(batch, one)))
                    with self.assertRaises(ValueError):
                        CalibratedMetric.from_bytes(packed[:-1])
                self.assertTrue(
                    np.array_equal(
                        predict(exported, z, record, 1)[0],
                        predict(exported, z, record, 1, mode="personal")[0],
                    )
                )

    def test_nested_support_eligibility_and_abstention(self):
        # A spurious early A with value 100 is invalid. C has only two taps.
        values = [100, 0, 2, 4, 6, 8, 20, 16, 16, 16, 16, 40, 40, 10, 37, 0, 0]
        labels = [2] * 6 + [6] * 5 + [9] * 2 + [9, 2, 2, 2]
        time = np.arange(len(labels))
        valid = (time > 0) & (time != 15)
        record = {
            "label": np.array(labels),
            "early": time < 13,
            "hand": time * 0,
            "finger": time * 0,
            "time": time,
            "valid": valid,
            "kind": (time == 16).astype(int),
        }
        z = np.array(values, np.int8)[:, None]
        # Order deliberately differs from time order, including support rows.
        ix = np.random.default_rng(93).permutation(len(labels))
        shuffled = {k: v[ix] for k, v in record.items()}
        for shots, two_queries in ((1, [-1, 9]), (3, [6, 6]), (5, [2, 6])):
            out, conf = predict(None, z[ix], shuffled, shots)
            out = out[np.argsort(ix)]
            self.assertEqual(out[13:].tolist(), [*two_queries, -1, -1])
            if shots == 1:
                self.assertEqual(conf[np.argsort(ix)][13], 0)
        emitted, _ = predict(None, z, record, 3, margin=1)
        self.assertEqual(emitted[14], -1)
        for shots, margin in ((0, 0), (3, 1.1)):
            with self.assertRaises(ValueError):
                predict(None, z, record, shots, margin=margin)


if __name__ == "__main__":
    unittest.main()
