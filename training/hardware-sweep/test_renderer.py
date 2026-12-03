"""Crabbox smoke and regression checks for virtual hardware, no press labels used."""

import unittest

import numpy as np

import render


def fixture():
    time = np.arange(960, dtype=float) / 240
    # Anatomical geometry in mm. Each nonthumb link has its own orientation.
    rest = [[-11, 0, 0], [11, 0, 0]]
    for d in range(5):
        x = 35 - 15 * d
        rest.extend(([x, 65, 1], [x, 90, 4], [x, 110, 1], [x, 122, -5]))
    rest.extend(([-12, -60, 0], [12, -60, 0], [-10, 30, 0], [10, 30, 0]))
    return time, np.broadcast_to(rest, (len(time), 26, 3)).astype(float).copy()


class RendererTest(unittest.TestCase):
    def test_analytic_world_acceleration(self):
        t, path = fixture()
        path[:, :, 2] += (9806.65 / 2) * t[:, None]**2
        # The world-up component is +2 g, projected into each board frame.
        # Static axes imply exactly zero angular velocity.
        for site in render.PLACEMENTS:
            out = render.board_signals(t, path, site, "dorsum", np.zeros((6, 3)))[1:-1]
            np.testing.assert_allclose(np.linalg.norm(out[:, :, :3], axis=2), 2, atol=1e-5)
            np.testing.assert_allclose(out[:, :, 3:], 0, atol=1e-6)
            a, b = out[0, 1, 0], out[0, 1, 2]
            self.assertGreater(b, 0)
            self.assertEqual(np.sign(a), 1 if site == "proximal" else -1)

    def test_wrist_orientation_independent_of_knuckles(self):
        t, path = fixture()
        offsets = np.zeros((6, 3))
        original = render.board_signals(t, path, "proximal", "wrist", offsets)
        path[:, 2:22, 2] += np.sin(3 * t)[:, None] * 10
        shifted = render.board_signals(t, path, "proximal", "wrist", offsets)
        np.testing.assert_array_equal(original[:, 5], shifted[:, 5])
        self.assertTrue(np.any(abs(original[1:-1, 2] - shifted[1:-1, 2]) > .001))

    def test_optical_gap_and_determinism(self):
        t, path = fixture()
        path[350:415, 7] = np.nan  # Index marker 2 lies on the proximal board.
        params = (t, path, "000001", 0, "lsm6ds3tr-c", "proximal", "dorsum", 208, 3109, 0)
        a, b = render.render_continuous(*params), render.render_continuous(*params)
        self.assertTrue(len(a) > 500)
        self.assertEqual(a.tobytes(), b.tobytes())
        packet_times = a["receipt"] / 1e9 - 1
        self.assertFalse(np.any((packet_times > t[350] + .008) & (packet_times < t[414] + .097)))
        _, lengths = render._windows(a, np.array([t[390], t[414] + .13, t[414] + .5]))
        self.assertEqual(lengths[0], 0)
        self.assertLess(lengths[1], 40)
        self.assertEqual(lengths[2], 40)

    def test_bmi_budget_and_theoretical_transport(self):
        t, path = fixture()
        motion = render.board_signals(t, path, "proximal", "dorsum", np.zeros((6, 3)))
        probes = np.arange(.5, t[-1], .05)

        def clean(rate, force):
            frames = render._acquire(t, motion, "000001", 0, "bmi270", rate, 3109, 0,
                                     force_real_bus=force)
            _, lengths = render._windows(frames, probes)
            return int((lengths == 40).sum())

        default = render._profile("bmi270")
        self.assertEqual((default["odrHz"], default["bandwidthHz"]), (200, 50))
        self.assertEqual(clean(400, True), 0)
        self.assertGreater(clean(default["odrHz"], True), 0)
        self.assertGreater(clean(400, False), 0)


if __name__ == "__main__":
    unittest.main()
