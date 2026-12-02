"""Build a private, timestamped landmark library from How We Type v2."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

import numpy as np
import pandas as pd

from cycles import DIGITS, marker_reader, smooth_markers
from recordings import key_label


def digest(stream, algorithm):
    checksum = hashlib.new(algorithm)
    for block in iter(lambda: stream.read(1 << 20), b""):
        checksum.update(block)
    return checksum.hexdigest()


def participant(source, dest):
    table = pd.read_csv(source, sep="\t", skiprows=2, quoting=csv.QUOTE_NONE, low_memory=False)
    times = table.time.to_numpy(dtype="float64") - table.time.iloc[0]
    if (np.diff(times) <= 0).any():
        raise ValueError(f"nonmonotone frame clock in {dest.name}")
    times.astype("<f8").tofile(dest / "time.bin")
    presses = []
    for i in np.flatnonzero(table.key_symbol.notna()):
        actor = str(table.finger.iloc[i])
        presses.append(
            dict(
                row=int(i),
                time=float(times[i]),
                symbol=key_label(table.key_symbol.iloc[i]),
                actor=actor if actor != "nan" else None,
            )
        )
    # Wrist midpoint, two endpoints of each mounted link and five fingertips.
    # Thumb uses T2..T3 (the proximal phalanx). T1 is unnecessary here.
    cuts = np.r_[0, np.flatnonzero(np.diff(times) > 0.008) + 1, len(times)]
    quiet = {}
    for side in "LR":
        marker = marker_reader(table, side)
        points = [(marker("Win") + marker("Wout")) / 2]
        for digit in DIGITS:
            start = 2 if digit == "T" else 1
            points.extend(
                [marker(digit + str(start)), marker(digit + str(start + 1)), marker(digit + "4")]
            )
        points = np.stack(points, axis=1)
        for lo, hi in zip(cuts[:-1], cuts[1:]):
            points[lo:hi] = smooth_markers(points[lo:hi])
        # A quiet proxy for negative exposure. Require all tips and wrist
        # to move less than 20 mm/s for 100 ms of uninterrupted observation.
        speeds = np.linalg.norm(np.diff(points[:, [0, 3, 6, 9, 12, 15]], axis=0), axis=2) * 240
        still = np.r_[False, (speeds.max(1) < 20) & (np.diff(times) < 0.008)]
        edges = np.flatnonzero(np.diff(np.r_[False, still, False]))
        quiet[side] = [
            [float(times[a]), float(times[b - 1])]
            for a, b in edges.reshape(-1, 2)
            if times[b - 1] - times[a] >= 0.1
        ]
        points.astype("<f4").tofile(dest / f"{side}.bin")
    (dest / "quiet.json").write_text(json.dumps(quiet))
    (dest / "presses.json").write_text(json.dumps(presses, allow_nan=False))


def build(archive, cache):
    repo = Path(__file__).resolve().parents[2]
    if cache.is_relative_to(repo) or archive.is_relative_to(repo):
        raise ValueError("use private input and cache paths outside the checkout")
    with archive.open("rb") as source:
        if digest(source, "md5") != "03e27cb33b946b66217c93915babd68f":
            raise ValueError("expected the v2 motion archive from Zenodo 4047775")
    cache.mkdir(exist_ok=True, parents=True)
    dest = cache / "sessions-v1"
    if dest.exists():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=cache) as tmp, zipfile.ZipFile(archive) as z:
        root = Path(tmp) / "sessions-v1"
        root.mkdir()
        hashes = {}
        for member in sorted(n for n in z.namelist() if n.endswith("_matched.csv")):
            folder = root / Path(member).name.split("_")[0]
            folder.mkdir()
            with z.open(member) as source:
                participant(source, folder)
            for file in sorted(folder.iterdir()):
                with file.open("rb") as f:
                    hashes[str(file.relative_to(root))] = digest(f, "sha256")
            print(folder.name, flush=True)
        manifest = json.dumps(hashes, sort_keys=True).encode()
        (root / "sha256.json").write_bytes(manifest)
        root.rename(dest)
        print("Library SHA-256", hashlib.sha256(manifest).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    build(args.archive.resolve(), Path(os.environ["TWIN_MOCAP_DIR"]).resolve())
