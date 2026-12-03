"""Public regression fixtures for training admission and diagnostic denominators."""

import gzip
import io
from importlib import import_module
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

import numpy as np

from captures import events, read_capture, recording

session = import_module("session-data")
ROOT = Path(__file__).resolve().parents[1]
NATIVE = Path(os.environ.get("SESSION_SEGMENTS", ROOT / "bazel-bin/training/session-segments"))
BRIDGE = Path(os.environ.get("TWIN_BRIDGE", ROOT / "bazel-bin/twin-bridge"))


class SessionAdmissionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name) / "capture"
        config = Path(temp.name) / "options.json"
        config.write_text(json.dumps(dict(odrBiasPpm=-50000, odrPpm=0, jitterUs=0)))
        subprocess.run(["node", ROOT / "twin/cli.mjs", "generate", "--config", config,
                        "--out", cls.folder, "--text", "fjfjfjfj", "--boot-instance", "admission"],
                       check=True, stdout=subprocess.DEVNULL)
        cls.raw = (cls.folder / "capture.iks").read_bytes()
        cls.checked = read_capture(cls.folder, NATIVE)

    def test_builder_normalizes_float_clock_without_mutating_pandas_storage(self):
        sys.path.insert(0, str(ROOT / "twin/mocap"))
        try:
            builder = import_module("build-sessions")
        finally:
            sys.path.pop(0)
        tsv = b"export\nmetadata\ntime\tkey_symbol\tfinger\n12.0\t\t\n12.005\tF\tHands_L_I4\n"
        with TemporaryDirectory() as output:
            builder.participant(io.BytesIO(tsv), Path(output))
            time = np.fromfile(Path(output) / "time.bin", dtype="<f8")
            np.testing.assert_allclose(time, [0., .005], atol=1e-12)
            presses = json.loads((Path(output) / "presses.json").read_text())
            self.assertEqual(presses[0]["time"], time[1])

    def test_scored_contact_cannot_change_training_threshold(self):
        time = np.array([4.3, 4.7, 4.88, 5.2])
        energy = np.array([1., 1., 10000., 100.])
        for held_contact in (5.110, 5.200):
            _, quiet = session.threshold_masks(time, 10., np.ones(4, bool), np.ones(4, bool),
                                                np.array([held_contact]))
            np.testing.assert_array_equal(quiet, [True, True, False, False])
            self.assertEqual((energy[quiet].max() + 100.) / 2, 50.5)

    def test_reserved_position_trains_the_fitter_but_never_becomes_a_key(self):
        layout = [{"label": "K", "key": "K"}, {"label": "comma", "key": None}]
        # The twin has already checked the physical key, hand and acting finger.
        # A comma on a noncanonical finger has label "_" and keeps its raw symbol.
        events = [{"label": "K", "key": "K"}, {"label": "comma", "key": None},
                  {"label": "_", "key": None, "recorded": {"symbol": "comma"}}]
        positions, keys = session.contact_labels(layout, events)
        np.testing.assert_array_equal(positions, [0, 1, -1])
        np.testing.assert_array_equal(keys, [0, -1, -1])

    def test_native_key_stream_requires_the_reserved_fit(self):
        layout = json.loads((self.folder / "session.json").read_text())["layout"]
        slots = [i for i, s in enumerate(layout) if s["hand"] == "left"]
        a = next(i for i in slots if layout[i]["label"] == "A")
        outer = next(i for i in slots if layout[i]["label"] == "left-outer-thumb")
        header = self.checked["wire"][self.checked["source"] == 0][0].tobytes()[:72]
        rows = []

        def append_window(slot):
            for j in range(16):
                frame = bytearray(header) + bytearray(88)
                struct.pack_into("<IIQ", frame, 8, 0, len(rows), 1_000_000 + 5_000 * len(rows))
                frame[7] = 63
                if slot is not None and j >= 12:
                    s = layout[slot]
                    digit = session.FINGERS.index(s["finger"])
                    struct.pack_into("<h", frame, 72 + 14 * digit + 2 * s["slot"], (j - 11) * 3_000)
                struct.pack_into("<I", frame, 156, zlib.crc32(frame[:156]))
                rows.append(frame)
            return len(rows) - 1

        positions = np.array(slots * 4)
        endpoints = np.array([append_window(s) for s in positions])
        fit = np.arange(len(positions)) < 3 * len(slots)
        for _ in range(4):
            append_window(None)
        start = len(rows)
        append_window(a)
        append_window(None)
        idle = np.arange(endpoints[-1] + 16, start, 16)
        for support, accepted in [(fit, True), (fit & (positions != outer), False)]:
            status, keys = session.strict_fits(NATIVE, "left", np.array(rows, dtype=np.uint8),
                                               endpoints, positions, support, np.flatnonzero(~fit), idle, start)
            self.assertEqual(status[1] is None, accepted)
            self.assertEqual(keys, [[16, a]] if accepted else [])

    def test_product_score_counts_negative_keys_and_unmatched_emissions(self):
        score = import_module("integration-score").production_score(
            np.array([.1, .2, .3, .4]), np.array([4, -1, 1, 3]),
            [[.112, 4], [.212, 4], [.312, 2], [.8, 4]])
        self.assertEqual(score, dict(targets=3, exact=1, wrong=1, abstained=1,
                                     negatives=1, negativeKeys=1, unmatched=1, emitted=4))

    def native_read(self, raw):
        return subprocess.run([NATIVE, "read-capture", self.folder / "manifest.json"],
                              input=raw, capture_output=True)

    def test_record_crc_binds_receipt(self):
        raw = bytearray(self.raw)
        raw[64 + 20] ^= 64
        failure = self.native_read(raw)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn(b"checksum", failure.stderr.lower().replace(b"crc", b"checksum"))

    def test_authenticated_record_must_match_declared_controller(self):
        raw = bytearray(self.raw)
        offset, wire = 64, 64 + 28
        raw[wire + 24] ^= 1
        struct.pack_into("<I", raw, wire + 156, zlib.crc32(raw[wire:wire + 156]))
        struct.pack_into("<I", raw, wire + 160, zlib.crc32(raw[offset + 4:wire + 160]))
        failure = self.native_read(raw)
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn(b"identity mismatch", failure.stderr)

    def test_interior_sequence_swap_invalidates_whole_window(self):
        raw = bytearray(self.raw)
        left = np.flatnonzero(self.checked["source"] == 0)
        i = 30
        for row, seq in [(left[i], i + 1), (left[i + 1], i)]:
            # Decoded IKS3 records have 28 header bytes, 160 wire bytes and CRC.
            offset = 64 + int(row) * 192
            wire = offset + 28
            struct.pack_into("<I", raw, wire + 12, seq)
            struct.pack_into("<I", raw, wire + 156, zlib.crc32(raw[wire:wire + 156]))
            struct.pack_into("<I", raw, wire + 160, zlib.crc32(raw[offset + 4:wire + 160]))
        changed = self.native_read(raw)
        self.assertEqual(changed.returncode, 0, changed.stderr)
        checked = np.frombuffer(changed.stdout, dtype=self.checked.dtype)
        self.assertTrue(self.checked["valid"][left[i + 8]])
        self.assertFalse(checked["valid"][left[i + 8]])
        self.assertTrue(checked["valid"][left[i + 17]])

    def test_archived_gzip_uses_same_legal_repeat_windows(self):
        (self.folder / "capture.gz").write_bytes(gzip.compress(self.raw))
        streams = recording(self.folder)
        repeated = 0
        for side, stream in enumerate(streams):
            rows = self.checked[self.checked["source"] == side]
            np.testing.assert_array_equal(stream["valid"], rows["valid"][15:])
            repeated += np.count_nonzero(rows["valid"] & (rows["wire"][:, 9] != 0))
        self.assertGreater(repeated, 0)

    def test_post_eof_annotation_remains_in_both_benchmark_denominators(self):
        with TemporaryDirectory() as tmp:
            late = Path(tmp)
            (late / "capture.iks").symlink_to(self.folder / "capture.iks")
            event = dict(hand="left", label="F", contact=18., end=18.1)
            (late / "events.ndjson").write_text(json.dumps(event) + "\n")
            layout = json.loads((self.folder / "session.json").read_text())["layout"]
            streams = [dict(time=self.checked["receipt"][self.checked["source"] == h] / 1e9 - 1)
                       for h in range(2)]
            self.assertIsNone(next(events(late, streams, layout))[1])
            report = json.loads(subprocess.check_output([BRIDGE, "diagnose", self.folder,
                                                         self.folder, late]))
            left = report["label_aligned"][0]
            self.assertEqual(left["unavailable"], 1)
            self.assertEqual(left["acting_finger"]["contacts"], 1)
            self.assertEqual(left["acting_finger"].get("accepted", 0), 0)


if __name__ == "__main__":
    unittest.main()
