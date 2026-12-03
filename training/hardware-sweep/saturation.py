"""Count modeled rail codes across six held-out people using distinct clean source edges."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import numpy as np

import render


def rail_codes(spec):
    return np.clip(np.floor(np.array([-spec["range"], spec["range"]]) / spec["lsb"] + .5),
                   -32768, 32767).astype(np.int32)


def measure(task):
    poses, person, mount, seed = task
    with np.load(poses / f"{person}.npz") as f:
        t, points = f["time"], f["points"]
    result = {slug: np.zeros((2, 3), np.int64) for slug in render.RATES}
    for hand in (0, 1):
        signals = render.board_signals(t, points[:, hand], "proximal", "dorsum",
                                       render._mount_offsets(person, mount, hand))
        for slug, rates in render.RATES.items():
            frames = render._acquire(t, signals, person, mount, slug, rates[1], seed, hand)
            wire = frames["wire"]
            data = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
            valid = (wire[:, 7] == 63) & ((wire[:, 8] & 6) == 0)
            valid &= np.ptp(data[:, :, 6].astype(np.int32), axis=1) <= 5000
            origin = wire[:, 16:24].copy().view("<u8").ravel().astype(np.int64)[valid]
            data = data[valid]
            edges = origin[:, None] + data[:, :, 6]
            if np.any(np.diff(edges, axis=0) < 0):
                raise ValueError("source edges regressed")
            distinct = np.ones(edges.shape, dtype=bool)
            distinct[1:] = edges[1:] != edges[:-1]
            counts = data[:, :, :6][distinct]
            for group, name in enumerate(("accel", "gyro")):
                lo, hi = rail_codes(render._profile(slug)[name])
                obs = counts[:, 3*group:3*group+3]
                result[slug][group] += (obs.size, np.count_nonzero(obs == lo), np.count_nonzero(obs == hi))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("poses", type=Path)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("--seed", type=int, default=3109)
    args = parser.parse_args()
    people = json.loads((args.frozen / "examples/splits.json").read_text())["test"]
    totals = {slug: np.zeros((2, 3), np.int64) for slug in render.RATES}
    tasks = [(args.poses, person, mount, args.seed) for person in people for mount in (0, 1)]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for result in pool.map(measure, tasks):
            for slug, values in result.items():
                totals[slug] += values
    output = []
    for slug, values in totals.items():
        row = {"profile": slug, "nativeHz": render.RATES[slug][1]}
        for group, name in enumerate(("accel", "gyro")):
            n, low, high = map(int, values[group])
            row[name] = dict(axisValues=n, low=low, high=high, percent=100 * (low + high) / n,
                             railCodes=rail_codes(render._profile(slug)[name]).tolist())
        output.append(row)
    print(json.dumps(output, indent=2))
