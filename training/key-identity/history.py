"""Recover missing causal reach samples into private sidecars, checking frozen clip overlap."""

import argparse
import hashlib
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FRAME = np.dtype([("receipt", "<u8"), ("wire", "u1", (160,))])
FRAMES = 60


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def recover(ex, frames, side, precontact, length):
    ids = np.flatnonzero((ex["kind"] == 0) & (ex["hand"] == side))
    if not len(ids):
        return 0
    if frames.stat().st_size % FRAME.itemsize:
        raise ValueError("partial frame in private replay")
    rows = np.fromfile(frames, FRAME)
    wire = np.ascontiguousarray(rows["wire"])
    # Preserve the recorded scorer's conversion order for the overlap check.
    t = rows["receipt"] / 1e9 - 1
    seq = wire[:, 12:16].copy().view("<u4").ravel()
    readings = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
    counts = readings[:, :, :6]
    clean = (wire[:, 7] == 63) & ((wire[:, 8] & 6) == 0)
    clean &= np.ptp(readings[:, :, 6].astype(int), axis=1) <= 5000
    if len(t) > 1 and np.any(np.diff(t) <= 0):
        raise ValueError("nonmonotone replay receipt times")
    # Start a fresh run at a missing sequence or dirty frame.
    index = np.arange(len(t))
    breaks = np.r_[True, np.diff(seq) != 1] if len(t) else np.empty(0, bool)
    boundary = np.maximum(np.where(breaks, index, 0), np.where(clean, 0, index + 1))
    start = np.maximum.accumulate(boundary)
    run = index + 1 - start
    press = ex["time"][ids]
    old = np.searchsorted(t, press + 0.012, side="right") - 1
    now = np.searchsorted(t, press, side="right") - 1
    for j, i, k, event in zip(ids, old, now, press):
        valid = i >= 15 and run[i] >= 16 and event + 0.012 - t[i] < 0.006
        mismatch = valid and not np.array_equal(counts[i - 15 : i + 1], ex["x"][j])
        if valid != ex["valid"][j] or mismatch:
            raise ValueError(f"frozen tail mismatch at hand {side}, row {j}")
        if k >= 0 and event - t[k] < 0.006:
            n = min(int(run[k]), FRAMES)
            if n:
                precontact[j, -n:] = counts[k - n + 1 : k + 1]
                length[j] = n
    return int(ex["valid"][ids].sum())


def extract(path, out):
    with np.load(path, allow_pickle=False) as archive:
        ex = {
            k: archive[k]
            for k in ("time", "kind", "hand", "valid", "x", "profile", "surface", "library")
        }
    person, mount = path.stem.split("-")
    library = Path(os.environ["TWIN_MOCAP_DIR"]) / "sessions-v1/sha256.json"
    if sha(library) != str(ex["library"]):
        raise ValueError("optical library and frozen replay have different hashes")
    precontact = np.zeros((len(ex["time"]), FRAMES, 6, 6), dtype="<i2")
    length = np.zeros(len(precontact), dtype=np.uint8)
    with TemporaryDirectory(dir=out) as scratch:
        subprocess.run(
            [
                "node",
                HERE / "frames.mjs",
                person,
                mount,
                str(ex["profile"]).lower(),
                str(ex["surface"]),
                path.parent / "layout.json",
                scratch,
            ],
            check=True,
        )
        matched = sum(
            recover(ex, Path(scratch) / name, h, precontact, length)
            for h, name in enumerate(("left.bin", "right.bin"))
        )
        temp = Path(scratch) / path.name
        np.savez_compressed(
            temp,
            precontact=precontact,
            length=length,
            matched=np.int64(matched),
            frozen_sha256=sha(path),
        )
        temp.replace(out / path.name)
        print(path.name, matched, "valid frozen tails verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--split", choices=["train", "val", "test"], action="append")
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(REPO) or args.out.resolve() == args.examples.resolve():
        raise ValueError("new reach sidecars need their own private directory")
    args.out.mkdir(exist_ok=True, parents=True)
    split = json.loads((args.examples / "splits.json").read_text())
    paths = [
        args.examples / f"{p}-{m}.npz"
        for s in args.split or split
        for p in split[s]
        for m in (0, 1)
    ]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(lambda p: extract(p, args.out), paths))


if __name__ == "__main__":
    main()
