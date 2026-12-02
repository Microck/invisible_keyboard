"""Compare the native baseline to the JS/WASM recorded-session twin with no presses.

Run in a Crabbox with IK_SWEEP_RENDERER and TWIN_FIRMWARE set to private builds.
Only summaries are emitted. Both implementations use source seed 42 (Lane I).
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

import render


def stats(native, js):
    native_seq = native["wire"][:, 12:16].copy().view("<u4").ravel()
    js_seq = js["wire"][:, 12:16].copy().view("<u4").ravel()
    seq, a, b = np.intersect1d(native_seq, js_seq, return_indices=True)
    if not len(seq):
        raise ValueError("no admitted rows in common")
    sa, sb = native["wire"][a], js["wire"][b]
    ra, rb = [s[:, 72:156].copy().view("<i2").reshape(-1, 6, 7) for s in (sa, sb)]
    diff = np.abs(ra[:, :, :6].astype(np.int32) - rb[:, :, :6])
    receipt = np.abs(native["receipt"][a].astype(np.int64) - js["receipt"][b].astype(np.int64))
    return {
        "nativeFrames": len(native), "jsFrames": len(js), "commonSequences": len(seq),
        "receiptMismatch": int(np.count_nonzero(receipt)), "maxReceiptNsDifference": int(receipt.max()),
        "identicalWireFrames": int(np.all(sa == sb, axis=1).sum()),
        "headerMismatchFrames": int(np.any(sa[:, :72] != sb[:, :72], axis=1).sum()),
        "sourceOffsetMismatch": int(np.count_nonzero(ra[:, :, 6] != rb[:, :, 6])),
        "axisValues": int(diff.size), "axisDifferences": int(np.count_nonzero(diff)),
        "differentCountsPerBoard": np.count_nonzero(diff, axis=(0, 2)).tolist(),
        "maxCountDifference": int(diff.max()),
        "axisDifferencesOverOne": int((diff > 1).sum()),
    }


def compare(pose, mount, seconds, common_wrist):
    participant = pose.stem
    if not participant.isdigit():
        raise ValueError("provide a prepared participant NPZ")
    with np.load(pose) as data:
        time = data["time"]
        limit = np.searchsorted(time, seconds, side="right")
        time, points = time[:limit], data["points"][:limit].copy()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "sessions-v1" / participant
        path.mkdir(parents=True)
        time.astype("<f8").tofile(path / "time.bin")
        (path / "presses.json").write_text("[]")
        (path / "quiet.json").write_text("{}")
        for h, name in enumerate(("L.bin", "R.bin")):
            p = points[:, h]
            wrist = ((p[:, 0].astype(np.float64) + p[:, 1]) / 2).astype("<f4")
            if common_wrist:
                p[:, 0] = p[:, 1] = wrist
            # build-sessions.py retains one f32 wrist midpoint and three
            # markers for each digit. The thumb begins at T2.
            selected = [3, 4, 5, 6, 7, 9, 10, 11, 13, 14, 15, 17, 18, 19, 21]
            np.concatenate((wrist[:, None], p[:, selected]), axis=1).astype("<f4").tofile(path / name)
        hashes = {participant + "/" + f.name: hashlib.sha256(f.read_bytes()).hexdigest()
                  for f in path.iterdir()}
        (path.parent / "sha256.json").write_text(json.dumps(hashes))
        layout = root / "layout.json"
        layout.write_text("[]")
        out = root / "replay"
        out.mkdir()
        env = {**os.environ, "TWIN_MOCAP_DIR": str(root)}
        subprocess.run(["node", render.ROOT / "training/key-identity/frames.mjs", participant,
                        str(mount), "lsm6ds3tr-c", "wood", layout, out], env=env, check=True)
        comparisons = {}
        for hand, name in enumerate(("left", "right")):
            native = render.render_continuous(time, points, participant, mount, "lsm6ds3tr-c",
                                              "proximal", "dorsum", 208, 42, hand)
            comparisons[name] = stats(native, np.fromfile(out / (name + ".bin"), dtype=render.FRAME))
    return comparisons


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pose", type=Path)
    parser.add_argument("--mount", type=int, choices=(0, 1), default=0)
    parser.add_argument("--seconds", type=float, default=8)
    parser.add_argument("--common-wrist", action="store_true", help="round midpoint once for both input formats")
    args = parser.parse_args()
    print(json.dumps(compare(args.pose, args.mount, args.seconds, args.common_wrist), indent=2))
