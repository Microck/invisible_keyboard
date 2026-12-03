"""Extract private, smoothed optical landmarks from the published How We Type archive."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import file_digest
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "twin/mocap"))
from cycles import DIGITS, smooth_markers

ARCHIVE_SHA256 = "fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881"
MARKERS = ["Win", "Wout", *(f"{digit}{j}" for digit in DIGITS for j in range(1, 5)),
           "Ain", "Aout", "Cin", "Cout"]
# Match the twin's right/forward/up order, with metres converted to millimetres.
COLUMNS = [f"Hands_{side}_{marker}_{axis}" for side in "LR" for marker in MARKERS for axis in "xzy"]


def extract(args):
    archive, member, dest = args
    # Restrict parsing at the CSV boundary: key, actor and timing annotations never
    # enter the extracted optical data. The raw `time` is the camera frame clock.
    wanted = {"time", *COLUMNS}
    with ZipFile(archive) as z, z.open(member) as f:
        table = pd.read_csv(f, sep="\t", skiprows=2, quoting=csv.QUOTE_NONE,
                            usecols=wanted.__contains__, dtype=np.float64)
    times = table.pop("time").to_numpy(copy=True)
    times -= times[0]
    dt = np.diff(times)
    if not np.isfinite(times).all() or (dt <= 0).any():
        raise ValueError(f"invalid optical frame clock in {member}")
    # A participant can lack a marker entirely. Preserve the missing observation
    # as NaN at every frame; individual board geometries select what they need.
    missing = [c for c in COLUMNS if c not in table]
    points = table.reindex(columns=COLUMNS).to_numpy().reshape(len(times), 2 * len(MARKERS), 3) * 1000
    cuts = np.r_[0, np.flatnonzero(dt > .008) + 1, len(times)]
    for lo, hi in zip(cuts[:-1], cuts[1:]):
        points[lo:hi] = smooth_markers(points[lo:hi])
    with NamedTemporaryFile(dir=dest.parent, suffix=".npz", delete=False) as tmp:
        try:
            np.savez(tmp, time=times.astype("<f8"),
                     points=points.reshape(len(times), 2, len(MARKERS), 3).astype("<f4"))
            tmp.flush()
            Path(tmp.name).replace(dest)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return dest.stem, len(times), missing


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--participant", action="append", help="limit extraction to these source IDs")
    args = p.parse_args()
    archive = args.archive.resolve()
    out = args.out.resolve()
    if out.is_relative_to(ROOT) or archive.is_relative_to(ROOT):
        p.error("the licensed input and derived optical arrays require private paths outside the checkout")
    if args.jobs < 1:
        p.error("--jobs must be positive")
    with archive.open("rb") as f:
        sha256 = file_digest(f, "sha256").hexdigest()
    if sha256 != ARCHIVE_SHA256:
        raise ValueError(f"optical archive SHA-256 differs from published source: {sha256}")
    print(f"source SHA-256 {sha256}", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as z:
        members = {}
        for name in sorted(z.namelist()):
            if not name.endswith("_matched.csv"):
                continue
            uid = Path(name).name.split("_", 1)[0]
            if not re.fullmatch(r"\d{6}", uid) or uid in members:
                raise ValueError(f"unexpected marker archive member {name}")
            members[uid] = name
    if len(members) != 30:
        raise ValueError("expected one matched marker recording for each of 30 participants")
    chosen = sorted(set(args.participant or members))
    unknown = set(chosen) - set(members)
    if unknown:
        raise ValueError(f"participant absent from optical archive: {sorted(unknown)}")
    tasks = [(archive, members[uid], out / f"{uid}.npz") for uid in chosen]
    with ProcessPoolExecutor(max_workers=args.jobs) as workers:
        for uid, n, missing in workers.map(extract, tasks):
            print(f"{uid} {n} optical frames; absent columns {missing}", flush=True)


if __name__ == "__main__":
    main()
