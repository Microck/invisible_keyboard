"""Recover only keyboard-frame palm XY from the optical archive behind v3."""

import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

import modal

app = modal.App("ik-lane-s-oracle-geometry")
image = (modal.Image.debian_slim(python_version="3.11").pip_install("numpy==1.26.4", "pandas==2.2.3")
         .add_local_file(Path(__file__).with_name("archive.py"), "/root/joint-v2/archive.py"))
positions = modal.Volume.from_name("ik-lane-s-palm-xy", create_if_missing=True)
source = modal.Volume.from_name("ik-recorded-sessions-v3")
SOURCE = "https://zenodo.org/records/4047775/files/Motion%20Capture.zip?download=1"


@app.function(image=image, cpu=2, memory=4096, timeout=1000, max_containers=1, retries=0,
              volumes={"/v3": source.read_only(), "/xy": positions})
def prepare():
    import numpy as np
    import pandas as pd
    sys.path.insert(0, "/root/joint-v2")
    from archive import MANIFEST_SHA256, OPTICAL_SHA256

    raw = Path("/v3/MANIFEST.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError("archive does not match v3")
    split = json.loads(raw)["splits"]
    people = set(split["val"] + split["test"])
    path = Path("/tmp/motion.zip")
    with urllib.request.urlopen(SOURCE, timeout=120) as response, path.open("wb") as out:
        shutil.copyfileobj(response, out)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != OPTICAL_SHA256:
            raise ValueError("wrong optical source archive")
    # Raw optical x,z are horizontal in this dataset. Request no finger-of-press,
    # key, tip or annotation columns. An unsmoothed observation has no lookahead.
    markers = [f"Hands_{h}_{marker}_{axis}" for h in "LR"
               for marker in ("Win", "Wout", "M1") for axis in "xz"]
    hashes = {}
    with zipfile.ZipFile(path) as archive:
        for member in sorted(p for p in archive.namelist() if p.endswith("_matched.csv")):
            person = Path(member).name.split("_")[0]
            if person not in people:
                continue
            with archive.open(member) as f:
                frame = pd.read_csv(f, sep="\t", skiprows=2, quoting=csv.QUOTE_NONE,
                                    usecols=["time", *markers], low_memory=False)
            clock = frame.time.to_numpy(dtype="f8") - frame.time.iloc[0]
            with np.load(f"/v3/joint/examples/{person}-0.npz") as v3:
                if clock[-1] != v3["duration"] or np.any(np.diff(clock) <= 0):
                    raise ValueError("optical clock differs from v3")
            xy = []
            for h in "LR":
                def marker(m):
                    return frame[[f"Hands_{h}_{m}_{a}" for a in "xz"]].to_numpy(dtype=float)
                xy.append(1000 * (0.25 * (marker("Win") + marker("Wout")) + 0.5 * marker("M1")))
            out = Path("/xy") / (person + ".npz")
            np.savez_compressed(out, time=clock, xy=np.asarray(xy, dtype="f4"))
            hashes[person] = hashlib.sha256(out.read_bytes()).hexdigest()
    if hashes.keys() != people:
        raise ValueError("missing oracle position clocks")
    (Path("/xy") / "manifest.json").write_text(json.dumps(dict(source=OPTICAL_SHA256, v3=MANIFEST_SHA256, files=hashes)))
    positions.commit()
    return dict(people=len(hashes), source=OPTICAL_SHA256, v3=MANIFEST_SHA256)
