"""Build a private training-cycle library from the Zenodo v2 motion archive."""
import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from recordings import recorded_cycles

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archive", type=Path)
args = parser.parse_args()
if not os.getenv("TWIN_MOCAP_DIR"):
    parser.error("Set TWIN_MOCAP_DIR to a cache directory outside the checkout")
cache = Path(os.environ["TWIN_MOCAP_DIR"]).resolve()
if cache.is_relative_to(Path(__file__).resolve().parents[2]):
    parser.error("Choose a cache directory outside the checkout")
with args.archive.open("rb") as stream:
    checksum = hashlib.md5()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        checksum.update(chunk)
if checksum.hexdigest() != "03e27cb33b946b66217c93915babd68f":
    parser.error("Expected Motion Capture.zip from Zenodo record 4047775, version 2")

cache.mkdir(parents=True, exist_ok=True)
total = 0
with NamedTemporaryFile(dir=cache) as temp:
    with gzip.GzipFile(filename="", fileobj=temp, mode="wb", compresslevel=3, mtime=0) as out:
        for cycle in recorded_cycles(args.archive, cohorts=("train",)):
            thumb = cycle.pop("thumbBase")
            if thumb is None:
                continue
            # Wrist then T1..T4, I1..I4, M1..M4, R1..R4, L1..L4.
            series = cycle.pop("markers")
            joints = np.concatenate((series[:, :1], thumb[:, None], series[:, 1:]), axis=1)
            # Align the actor to the target. Retain all inter-marker distances
            # and wrist displacement, including the pre-contact filter warmup.
            joints -= joints[cycle["hit"], 4 * (cycle["digit"] + 1)].copy()
            cycle["positions"] = base64.b64encode(joints.astype("<f4").tobytes()).decode("ascii")
            out.write((json.dumps(cycle, allow_nan=False, separators=(",", ":")) + "\n").encode())
            total += 1
    if not total:
        raise ValueError("No complete training cycles")
    # The link is atomic and refuses to overwrite an existing library.
    temp.flush()
    os.link(temp.name, cache / "cycles-v1.ndjson.gz")
print(f"Built {total} complete training cycles in {cache}")
