"""Physical invariances and failure cases for the position-sensing experiment."""

import unittest

import numpy as np

from evaluate import INVALID, Encoder, Recording
from poseoracle import FACTORS, PREDICTED, optical_components, oracle_inputs, predict_reach
from position import DorsalTrace, camera, flow_counts, inertial_track, last_observation, rails
from positiongrade import decisions, fixed_panel


class PositionSensing(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(201) * .005
        self.pose = np.tile(np.eye(3), (len(self.t), 1, 1))
        self.imu = np.tile([0., 0., 1., 0., 0., 0.], (len(self.t), 1))
        self.breaks = np.arange(len(self.t)) == 0

    def track(self, origin, period=None, flow=None, relative=False, keyed=False):
        trace = DorsalTrace.from_samples(self.t, self.imu, self.breaks)
        return inertial_track(trace, origin, self.pose, period=period, flow=flow, relative=relative,
                              reset_noise=np.zeros((len(self.t), 3)), keyed_heading=keyed)

    def test_constant_horizontal_acceleration_after_stationary_reset(self):
        self.imu[1:, 0] = 100. / 9806.65
        origin = np.tile([20., 30., 0.], (len(self.t), 1))
        xy, age, _ = self.track(origin, keyed=True)
        self.assertAlmostEqual(age[-1], 1)
        self.assertAlmostEqual(xy[-1, 0], 70., delta=.3)
        self.assertAlmostEqual(xy[-1, 1], 30.)

    def test_missing_gyro_is_not_an_absolute_fix(self):
        self.breaks[70] = True
        origin = np.zeros((len(self.t), 3))
        once, _, _ = self.track(origin)
        periodic, _, _ = self.track(origin, period=.5)
        self.assertTrue(np.isnan(once[70:]).all())
        self.assertTrue(np.isnan(periodic[70:100]).all())
        np.testing.assert_allclose(periodic[100:], 0, atol=1e-8)

    def test_counts_are_translation_invariant_and_lift_hides_motion(self):
        # The lens is 24 mm below the dorsal die; the desk is z = -25 mm.
        origin = np.tile([0., 0., 1.4], (len(self.t), 1))
        origin[:, 0] = self.t * 25
        origin[40:61, 2] += 10
        def sense(shift):
            return flow_counts(origin + shift, self.pose, self.breaks,
                               np.random.default_rng(42))
        first = sense([0., 0., 0.])
        shifted = sense([57., -19., 0.])
        np.testing.assert_allclose(first, shifted, equal_nan=True)
        self.assertTrue(np.isnan(first[40:62]).all())
        self.assertTrue(np.isfinite(first[62:]).all())
        a, _, _ = self.track(origin, flow=first, relative=True)
        b, _, _ = self.track(origin + [57., -19., 0.], flow=shifted, relative=True)
        np.testing.assert_allclose(a, b)

    def test_measurement_not_available_before_delivery(self):
        values = np.array([[1., 2.], [3., 4.]])
        out = last_observation(np.array([1., 1.01]), values,
                               np.array([.999, 1., 1.009, 1.03]), .015)
        np.testing.assert_allclose(out, [[np.nan, np.nan], [1, 2], [1, 2],
                                          [np.nan, np.nan]], equal_nan=True)

    def test_position_fix_does_not_read_optical_yaw(self):
        self.imu[1:, 5] = 15.
        origin = np.zeros((len(self.t), 3))
        first = self.track(origin, period=.25)[2]
        self.pose[:] = np.nan
        np.testing.assert_allclose(self.track(origin, period=.25)[2], first)
        self.assertAlmostEqual(np.rad2deg(first[-1] - first[0]), 15., delta=.1)

    def test_missing_support_cannot_change_paired_denominator(self):
        y = np.array([1]*4 + [2]*4 + [1, 2])
        n = len(y)
        t = np.arange(n)
        common = np.ones(n, bool)
        seen = common.copy()
        seen[1] = False
        r = Recording("test", 0, t*0, t*0, y, t, t < 8, t >= 8,
                      {"s": y[:, None].astype(float)}, {"s": seen}, common, True)
        fixed, eligible = fixed_panel(r)
        model = ("scaled", Encoder((np.zeros(1), np.ones(1)), None, None), "nearest", ({}, {}))
        ordinary, paired = decisions(r, "s", model, fixed)
        np.testing.assert_array_equal(eligible, [True, True])
        np.testing.assert_array_equal(ordinary, [1, 2])
        np.testing.assert_array_equal(paired, [INVALID, INVALID])

    def test_two_ranges_see_two_independent_projections(self):
        axes = np.tile([[0., 1., 0.], [-1., 0., 0.], [0., 0., 1.]], (len(self.t), 1, 1))
        p = np.tile([70., -100., 50.], (len(self.t), 1))
        def sense(shift):
            return rails(self.t, p + shift, axes, 0, np.random.default_rng(42))[1]
        base = sense([0., 0., 0.])
        moved = sense([20., 0., 0.])
        seen = np.isfinite(base).all(1) & np.isfinite(moved).all(1)
        self.assertGreater(seen.sum(), 20)
        np.testing.assert_allclose((moved - base)[seen, 0], 20.)
        np.testing.assert_allclose((moved - base)[seen, 1], 0.)
        self.assertTrue(np.isnan(sense([0., 0., 120.])).all())

    def test_one_camera_blob_cannot_supply_two_fingers(self):
        hands = [np.zeros((len(self.t), 16, 3)) for _ in range(2)]
        for side, h in enumerate(hands):
            h[:, 3::3, 0] = 45. + side*110 + np.arange(5)*15
            h[:, 3::3, 1] = -70.
        hands[0][:, 6] = hands[0][:, 3]
        _, xy = camera(self.t, hands, np.random.default_rng(12), .01)
        self.assertTrue(np.isnan(xy[:, :2]).all())
        self.assertTrue(np.isfinite(xy[5:, 2:]).all())

    def test_oracle_restoration_and_heading_independence(self):
        x, y = np.deg2rad([35., -20.])
        tilt = np.array([[np.cos(y), np.sin(y)*np.sin(x), np.sin(y)*np.cos(x)],
                         [0., np.cos(x), -np.sin(x)],
                         [-np.sin(y), np.cos(y)*np.sin(x), np.cos(y)*np.cos(x)]])
        quarter_turn = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
        origin = np.array([[125., -75., 16.]])
        reach = np.array([[55., -20., -40.]])
        def sense(rotation):
            return oracle_inputs(origin, rotation.T[None], reach)
        first = sense(tilt)
        spun = sense(quarter_turn @ tilt)
        np.testing.assert_allclose(first["tip-neutral"], [[20., 55., -40.]])
        np.testing.assert_allclose(first["tip-xy"], [[145., -20., -40.]])
        np.testing.assert_allclose(first["tip-tilt"], spun["tip-tilt"], atol=1e-10)
        np.testing.assert_allclose(first[FACTORS[-1]], origin + reach @ tilt.T)
        self.assertFalse(np.allclose(first["tip-yaw"], spun["tip-yaw"]))

    def test_component_accounting_splits_interactions_not_just_main_effects(self):
        n = np.array([100, 100])
        hits = {name: np.array([35, 40]) + 10*bool(mask & 1) + 6*bool(mask & 2) + 8*((mask & 3) == 3)
                for mask, name in enumerate(FACTORS)}
        hits.update(R2=hits[FACTORS[0]], R1=hits[FACTORS[-1]])
        effects = optical_components(hits, n)["pose_components"]
        self.assertAlmostEqual(effects["xy"]["points"], 14.)
        self.assertAlmostEqual(effects["yaw"]["points"], 10.)
        self.assertAlmostEqual(effects["tilt"]["points"], 0.)
        self.assertAlmostEqual(effects["z"]["points"], 0.)

    def test_estimated_tip_uses_no_query_reach_or_key(self):
        axes = np.array([[0., 1., 0.], [-1., 0., 0.], [0., 0., 1.]])
        pose = np.tile(np.r_[[100., -50., 20.], axes.ravel()], (2, 1))
        flags = np.ones(2, bool)
        r = Recording("new", 0, np.zeros(2, int), np.zeros(2, int), np.array([3, -1]),
                      np.arange(2), ~flags, flags, {"hand-pose": pose, "R6": np.array([[2.], [9.]])},
                      {"hand-pose": flags, "R6": np.array([True, False])}, flags, True)
        # No optical tip is present. The readout predicts (14, 3, -5) in
        # body axes, which this quarter-turned hand places at (97, -36, 15).
        readout = ((np.zeros(1), np.ones(1)), {(0, 0): np.array([[10., 3., -5.], [2., 0., 0.]])})
        predict_reach([r], readout)
        np.testing.assert_array_equal(r.valid[PREDICTED], [True, False])
        np.testing.assert_allclose(r.x[PREDICTED][0], [97., -36., 15.])


if __name__ == "__main__":
    unittest.main()
