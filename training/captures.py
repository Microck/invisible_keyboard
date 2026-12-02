"""Read synthetic IKS3 recordings and construct production-order hand windows."""
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

FINGERS = ["thumb", "index", "middle", "ring", "pinky"]
HANDS = ["left", "right"]
BLOCKS = ["fit", "threshold", "held-out", "query"]


# The native reader returns the original wire frames and its rolling
# production-admission decision for each 16-frame endpoint.
ROW = np.dtype([("source", "u1"), ("valid", "?"), ("receipt", "<u8"), ("wire", "u1", (160,))])


def read_capture(path, native=None, *, compressed=False):
    native = native or os.environ.get(
        "SESSION_SEGMENTS", Path(__file__).resolve().parents[1] / "bazel-bin/training/session-segments")
    args = [native, "read-capture", path / "manifest.json"]
    if compressed:
        with gzip.open(path / "capture.gz", "rb") as capture:
            raw = subprocess.check_output(args, input=capture.read())
    else:
        with (path / "capture.iks").open("rb") as capture:
            raw = subprocess.check_output(args, stdin=capture)
    return np.frombuffer(raw, ROW)


def recording(folder):
    records = read_capture(folder, compressed=True)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    streams = []
    for h, hand in enumerate(manifest["hands"]):
        axes = np.array([s["axis_map"] for s in hand["sensors"]]).reshape(6, 3, 3)
        rows = records[records["source"] == h]
        streams.append(hand_windows(rows, axes))
    return streams


def hand_windows(rows, axes):
    receipts = rows["receipt"]
    sensors = rows["wire"][:, 72:156].copy().view("<i2").reshape(-1, 6, 7).astype(np.int32)
    clean = rows["valid"][15:]
    vectors = np.einsum("sij,tsmj->tsmi", axes, sensors[:, :, :6].reshape(-1, 6, 2, 3))
    if vectors.size and (vectors.min() < -32768 or vectors.max() > 32767):
        raise ValueError("canonical axis overflow")
    vectors = vectors.reshape(-1, 6, 6).astype(np.int32)
    dorsal = vectors[:, 5]
    relative = vectors[:, :5] - dorsal[:, None]
    energies = np.square(relative.astype(np.float64)).sum(-1)
    peaks = (sliding_window_view(energies, 16, axis=0).max(-1)
             if len(energies) >= 16 else np.empty((0, 5)))
    strongest = peaks.argmax(1)
    levels = np.sort(peaks, axis=1)[:, -2:]
    times = np.arange(len(strongest))[:, None] + np.arange(16)
    x = np.concatenate((relative[times, strongest[:, None]], dorsal[times]), axis=2)
    return dict(x=x, vectors=vectors, finger=strongest, levels=levels, valid=clean,
                time=np.array(receipts[15:]) / 1e9 - 1)


def events(folder, streams, layout):
    labels = {slot["label"]: i for i, slot in enumerate(layout)}
    for line in (folder / "events.ndjson").read_text().splitlines():
        event = json.loads(line)
        hand = HANDS.index(event["hand"])
        end = event["end"] - .01 if event["contact"] is None else event["contact"] + .012
        idx = np.searchsorted(streams[hand]["time"], end, side="right") - 1
        if idx < 0 or end - streams[hand]["time"][idx] >= .006:
            idx = None
        yield hand, idx, labels.get(event["label"], -1), event


def extract(cohort, out):
    out.mkdir()
    for folder in sorted(cohort.glob("user-*")):
        parts = []
        for block, name in enumerate(BLOCKS):
            cap = folder / name
            layout = json.loads((cap / "session.json").read_text())["layout"]
            streams = recording(cap)
            for hand, idx, label, _ in events(cap, streams, layout):
                s = streams[hand]
                if idx is None:
                    parts.append((np.zeros((16, 12), dtype=np.int32), label, hand, -1,
                                  False, np.zeros(2), block))
                else:
                    parts.append((s["x"][idx], label, hand, s["finger"][idx], s["valid"][idx],
                                  s["levels"][idx], block))
        fields = ["x", "label", "hand", "finger", "valid", "levels", "block"]
        np.savez_compressed(out / folder.name, **dict(zip(fields, map(np.array, zip(*parts)))))
    (out / "layout.json").write_text(json.dumps(layout))


if __name__ == "__main__":
    extract(*map(Path, sys.argv[1:]))
