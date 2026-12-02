"""Synthetic receipt-time, gap, and frozen-overlap checks for reach recovery."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from history import FRAME, FRAMES, recover


def firmware_rows():
    # Omit sequence 24. Set the overrun bit on sequence 50. All other frames
    # are clean, including a repeated sensor on sequence 18.
    sequence = np.array([i for i in range(76) if i != 24], dtype="<u4")
    rows = np.zeros(len(sequence), dtype=FRAME)
    rows["receipt"] = 1000000000 + sequence.astype(np.uint64) * 5000000
    wire = rows["wire"]
    wire[:, 7] = 63
    wire[:, 12:16] = sequence.view("u1").reshape(-1, 4)
    wire[sequence == 50, 8] = 4
    wire[sequence == 18, 9] = 1
    axis = np.arange(36, dtype="<i2").reshape(6, 6)
    readings = np.zeros((len(rows), 6, 7), dtype="<i2")
    readings[:, :, :6] = sequence.astype("<i2")[:, None, None] * 100 + axis[None]
    wire[:, 72:156] = readings.view("u1").reshape(-1, 84)
    return rows, sequence, readings[:, :, :6]


class HistoryTest(unittest.TestCase):
    def test_recorded_and_precontact_endpoints(self):
        rows, seq, counts = firmware_rows()
        # Only the first press has a clean 16-frame historical window ending
        # by press + 12 ms. The second and fifth presses acquire enough history
        # before the gap or fault that occurs after contact.
        press = [0.091, 0.116, 0.124, 0.146, 0.246, 0.251, 0.386]
        n = len(press)
        ex = {
            "time": np.array(press),
            "kind": np.zeros(n, int),
            "hand": np.zeros(n, int),
            "valid": np.array([True, False, False, False, False, False, False]),
            "x": np.zeros((n, 16, 6, 6), "<i2"),
        }
        ex["x"][0] = counts[(seq >= 5) & (seq <= 20)]
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "frames.bin"
            rows.tofile(path)
            history = np.zeros((n, FRAMES, 6, 6), dtype="<i2")
            length = np.zeros(n, dtype=np.uint8)
            self.assertEqual(recover(ex, path, 0, history, length), 1)
            np.testing.assert_array_equal(length, [19, 24, 0, 5, 25, 0, 0])
            for row, last in ((0, 18), (1, 23), (3, 29), (4, 49)):
                size = int(length[row])
                np.testing.assert_array_equal(
                    history[row, -size:], counts[(seq > last - size) & (seq <= last)]
                )
                np.testing.assert_array_equal(history[row, :-size], 0)
            ex["x"][0, -1, 0, 0] += 1
            with self.assertRaisesRegex(ValueError, "frozen tail mismatch"):
                recover(ex, path, 0, history, length)

    def test_truncated_frame(self):
        rows, _, _ = firmware_rows()
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "frames.bin"
            path.write_bytes(rows.tobytes()[:-1])
            ex = {"kind": np.array([0]), "hand": np.array([0])}
            with self.assertRaisesRegex(ValueError, "partial frame"):
                recover(ex, path, 0, None, None)


if __name__ == "__main__":
    unittest.main()
