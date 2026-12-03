"""Fixture with a rotated board, sequence gap and a delayed USB batch. No hardware claims."""

import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
capture = runpy.run_path(str(HERE / "one-hand-capture.py"))
sys.path.insert(0, str(HERE / "key-identity"))
from features import reach_features


def crc(b):
    return b + struct.pack("<I", zlib.crc32(b))


class PhysicalExport(unittest.TestCase):
    def test_receipt_alignment_axis_map_and_oracle_handoff(self):
        boot = b"B" * 16
        identity = hashlib.sha256(b"L").digest() + boot
        manifest = json.dumps({"hands": [{"hand": "left", "controller_id": "L",
            "boot_id": boot.hex(), "sensors": [{"role": role, "axis_map":
            [0, -1, 0, 1, 0, 0, 0, 0, 1]} for role in (*capture["FINGERS"], "dorsal")]}]}).encode()
        header = crc(struct.pack("<4sB3xI32s16s", b"IKS3", 3, 5000,
                                 hashlib.sha256(manifest).digest(), boot))
        rows = []
        for i in range(90):
            seq = i + (i >= 54)
            host_ns = max(i, 50) * 5_000_000 if i in (49, 50) else i * 5_000_000
            wire = crc(struct.pack("<4s4BIIQ48s", b"IKB2", 2, 0, 6, 63, 0, seq, seq*5000,
                                   identity) + struct.pack("<7h", i, -3, 5, 6, 7, 8, -40)*6)
            rows.append(b"REC3" + crc(struct.pack("<BB2xIQQ", 0, 0, 160, 160, host_ns) + wire))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "manifest").write_bytes(manifest)
            (path / "session").write_bytes(header + b"".join(rows) + crc(struct.pack("<4sQ", b"END3", 90)))
            stream = capture["frames"](path / "session", path / "manifest")
        # A true contact at 249 ms cannot see frames already sampled at 245 ms
        # but not yet delivered. The 250 ms one can see both together.
        contacts = [dict(trial_id=str(i), block="held-01", receipt_clock_ns=t*1_000_000,
                         actor=digit, site=key)
                    for i, (t, digit, key) in enumerate([(249, "index", "R"),
                        (250, "ring", "R"), (276, "thumb", "left-outer-thumb")])]
        layout = [dict(hand="left", label="R", key="R", finger="index"),
                  dict(hand="left", label="left-outer-thumb", key=None, finger="thumb")]
        ex = capture["align"](stream, contacts, layout)
        np.testing.assert_array_equal(ex["label"], [0, -1, -1])
        np.testing.assert_array_equal(ex["physical"], [0, 0, -1])
        np.testing.assert_array_equal(ex["length"], [0, 40, 2])
        np.testing.assert_array_equal(ex["precontact"][1, -1, 1], [3, 50, 5, -7, 6, 8])
        descriptor, coverage = reach_features(ex, 200)
        np.testing.assert_array_equal(coverage, ex["length"])
        self.assertTrue(np.isfinite(descriptor).all())
        self.assertFalse(stream["valid0"][54:69].any())
        self.assertTrue(stream["valid0"][69])


if __name__ == "__main__":
    unittest.main()
