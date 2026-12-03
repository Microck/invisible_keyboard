"""Prepare a private, local replay of annotated reaches. Do not distribute its output.

python replay.py /scratch/motion.zip $PARTICIPANT /scratch/reaches.json --count 20
Requires the built twin-bridge or TWIN_BRIDGE and a participant with complete anatomy.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import zipfile

import numpy as np
import pandas as pd
from cycles import cycles, landmarks
from recordings import key_label

parser = argparse.ArgumentParser()
parser.add_argument("archive", type=Path)
parser.add_argument("participant")
parser.add_argument("output", type=Path)
parser.add_argument("--count", type=int, default=20)
args = parser.parse_args()
if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
    parser.error("Store the replay outside the repository")
fit = json.loads(Path(__file__).with_name("motion-fit.json").read_text())
if args.participant not in [d["participant"] for d in fit["donors"]]:
    parser.error("Participant needs complete training-set anatomy")
layout = {slot["label"]:slot for slot in json.loads(subprocess.check_output(
    [os.getenv("TWIN_BRIDGE", "bazel-bin/twin-bridge"), "layout"]))}
with zipfile.ZipFile(args.archive) as archive:
    with archive.open(f"Motion Capture/{args.participant}_sentences_mocap_matched.csv") as f:
        table = pd.read_csv(f, sep="\t", skiprows=2, quoting=csv.QUOTE_NONE, low_memory=False)
events = []
for side, hand in [("L","left"), ("R","right")]:
    marker, points = landmarks(table, side)
    bends = []
    for code in "TIMRL":
        low = marker(code+"3") - marker(code+"2")
        high = marker(code+"4") - marker(code+"3")
        cosine = (low*high).sum(axis=1)/(np.linalg.norm(low,axis=1)*np.linalg.norm(high,axis=1))
        bends.append(np.arccos(np.clip(cosine,-1,1)))
    for k, press, bounds in cycles(table, side, points):
        label = key_label(table.key_symbol[press])
        slot = layout.get(label)
        if not slot or slot["hand"] != hand or slot["finger"] != ["thumb","index","middle","ring","pinky"][k]:
            continue
        a,b = bounds[[0,-1]]
        paths = (points[a:b+1]-points[a]).transpose(1,0,2)
        digits = [np.column_stack([path, bend[a:b+1]]) for path,bend in zip(paths,bends)]
        if not np.isfinite(digits).all():
            continue
        events.append(dict(label=label, time=table.time.iloc[bounds[2]], recorded=dict(
            participant=args.participant, frames=np.diff(bounds).tolist(),
            paths=[p.round(4).tolist() for p in [*digits,paths[5]]])))
events = sorted(events, key=lambda e:e["time"])[:args.count]
if not events:
    raise ValueError("No eligible reaches")
origin = events[0]["time"] - .5
for event in events:
    event["time"] -= origin
with args.output.open("x") as f:
    json.dump(events, f, allow_nan=False, separators=(",",":"))
