"""Measure acquisition failure modes on real motion for a single participant.

Includes over-budget native clocks on the real 400 kHz transport as controls.
Reports counts pooled across both hands of one mount; flags can overlap.
"""

import argparse
import json
from pathlib import Path

import numpy as np

import render


def diagnose(pose, frozen, mount, seed):
    participant = pose.stem
    with np.load(pose) as p:
        time, points = p["time"], p["points"]
    with np.load(frozen / "examples" / f"{participant}-{mount}.npz") as e:
        query = (e["kind"] == 0) & (e["label"] >= 0) & (e["time"] >= .5 * float(e["duration"]) + .1)
        hand, press = e["hand"][query], e["time"][query]
    motions = [render.board_signals(time, points[:, h], "proximal", "dorsum",
                                   render._mount_offsets(participant, mount, h)) for h in (0, 1)]
    result = []
    for profile, rate, ideal in (
        ("lsm6ds3tr-c", 104, False), ("lsm6ds3tr-c", 208, False),
        ("bmi270", 200, False), ("lsm6dsv16x", 240, False),
        ("bmi270", 400, False), ("lsm6ds3tr-c", 416, False),
        ("lsm6ds3tr-c", 416, True),
    ):
        total = dict(frames=0, sourceMaskIncomplete=0, overrun=0, repeated=0,
                     allValidSkewOver5ms=0, clean=0, validMappedPresses=0)
        for h, signal in enumerate(motions):
            frames = render._acquire(time, signal, participant, mount, profile, rate, seed, h,
                                     force_real_bus=not ideal)
            wire = frames["wire"]
            flags = wire[:, 8:12].copy().view("<u4").ravel()
            offsets = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)[:, :, 6].astype(np.int32)
            full = wire[:, 7] == 63
            skew = np.ptp(offsets, axis=1) > 5000
            _, lengths = render._windows(frames, press[hand == h])
            total["frames"] += len(frames)
            total["sourceMaskIncomplete"] += int((~full).sum())
            total["overrun"] += int(((flags & 4) != 0).sum())
            total["repeated"] += int(((flags & 0x3f00) != 0).sum())
            total["allValidSkewOver5ms"] += int((full & skew).sum())
            total["clean"] += int((full & ~skew & ((flags & 6) == 0)).sum())
            total["validMappedPresses"] += int((lengths == 40).sum())
        result.append(dict(profile=profile, nativeHz=rate, idealService=ideal, mapped=len(press), **total))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pose", type=Path)
    p.add_argument("frozen", type=Path)
    p.add_argument("--mount", type=int, choices=(0, 1), default=1)
    p.add_argument("--seed", type=int, default=3109)
    args = p.parse_args()
    print(json.dumps(diagnose(args.pose, args.frozen, args.mount, args.seed), indent=2))
