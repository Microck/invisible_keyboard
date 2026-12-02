"""Run with python -m unittest discover -s training/key-identity -p 'test_features.py'."""

import unittest

import numpy as np
from features import (
    MODES,
    _flexion,
    _turn,
    mount_rotations,
    reach_features,
    select_mode,
)


class ReachFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(42)
        self.ex = {
            "precontact": self.rng.integers(-2000, 2000, (5, 60, 6, 6), dtype=np.int16),
            "length": np.array([1, 60, 60, 0, 29]),
            "x": self.rng.integers(-2000, 2000, (5, 16, 6, 6), dtype=np.int16),
            "valid": np.array([True, True, True, False, True]),
            "kind": np.array([0, 1, 0, 0, 0]),
            "hand": np.array([1, 0, 0, 1, 0]),
            "finger": np.array([4, -1, 3, 4, 1]),
            "profile": "LSM6DS3TR-C",
        }

    def test_mode_views_and_rotations(self):
        rotation = mount_rotations(self.rng)
        gram = rotation @ rotation.swapaxes(-1, -2)
        np.testing.assert_allclose(gram, np.tile(np.eye(3), (2, 6, 1, 1)), atol=2e-7)
        np.testing.assert_allclose(np.linalg.det(rotation), 1, atol=2e-7)
        for rotations in (None, rotation):
            full, coverage = reach_features(self.ex, 300, rotations)
            np.testing.assert_array_equal(coverage, [1, 0, 60, 0, 29])
            for mode in MODES:
                direct, n = reach_features(self.ex, 300, rotations, mode)
                np.testing.assert_array_equal(n, coverage)
                np.testing.assert_allclose(select_mode(full, mode), direct, rtol=1e-5, atol=1e-6)
                np.testing.assert_array_equal(direct[n == 0], 0)

    def test_future_and_gap_isolation(self):
        full, _ = reach_features(self.ex, 300)
        self.ex["x"][:] = 10000
        # Input beyond the most recent contiguous run is inaccessible.
        for i, length in enumerate(self.ex["length"]):
            self.ex["precontact"][i, : 60 - length] = -30000
        np.testing.assert_array_equal(full, reach_features(self.ex, 300)[0])

        short, coverage = reach_features(self.ex, 100)
        np.testing.assert_array_equal(coverage, [1, 0, 20, 0, 20])
        self.ex["precontact"][:, :-20] = 30000
        np.testing.assert_array_equal(short, reach_features(self.ex, 100)[0])

    def test_legacy_fallback_discards_three_frames(self):
        ex = {key: val for key, val in self.ex.items() if key not in ("precontact", "length")}
        original, coverage = reach_features(ex, 100)
        np.testing.assert_array_equal(coverage, [13, 0, 13, 0, 13])
        ex["x"][:, -3:] = 30000
        np.testing.assert_array_equal(reach_features(ex, 100)[0], original)
        ex["x"][0, -4] = 30000
        self.assertFalse(np.array_equal(reach_features(ex, 100)[0][0], original[0]))

    def test_relative_rotation_sign_and_common_motion(self):
        width = 60
        cuts = np.rint(np.linspace(0, width - 1, 5)).astype(int)
        gyro = np.zeros((1, width, 2, 3), np.float32)
        gyro[:, :, 0, 2] = 90
        total = 90 * 0.005 * (width - 1)
        angles = _turn(gyro, cuts)[0]
        self.assertAlmostEqual(float(angles[:12].sum()), total, places=5)
        self.assertAlmostEqual(float(angles[-1]), np.sin(np.deg2rad(total / 2)), places=5)
        np.testing.assert_array_equal(angles[-3:-1], 0)
        gyro[:, :, 1] = gyro[:, :, 0]
        np.testing.assert_allclose(_turn(gyro, cuts), 0, atol=1e-6)

    def test_flexion_advects_to_endpoint(self):
        theta = np.linspace(-0.3, 0.2, 60)
        acc = np.zeros((1, len(theta), 6, 3), np.float32)
        acc[..., 1] = np.sin(theta)[None, :, None]
        acc[..., 2] = np.cos(theta)[None, :, None]
        gyro = 55 * acc
        gyro[..., 0] = np.rad2deg((theta[-1] - theta[0]) / (0.005 * (len(theta) - 1)))
        tip = theta[-1]
        expected = np.tile([np.cos(2 * tip), np.sin(2 * tip), np.sin(tip), np.cos(tip)], (5, 1))
        np.testing.assert_allclose(_flexion(acc, gyro).reshape(5, 4), expected, atol=1e-5)


if __name__ == "__main__":
    unittest.main()
