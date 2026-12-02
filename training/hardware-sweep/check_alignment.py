"""Independently align source annotations and optical clocks to every frozen oracle row."""

import argparse
import csv
from hashlib import file_digest
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd

from prepare import ARCHIVE_SHA256

HANDS = ("left", "right")
DIGITS = ("thumb", "index", "middle", "ring", "pinky")


def check(archive, frozen, poses):
    with archive.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != ARCHIVE_SHA256:
            raise ValueError("unexpected source archive SHA-256")
    examples = frozen / "examples"
    layout = json.loads((examples / "layout.json").read_text())
    people = [p for part in json.loads((examples / "splits.json").read_text()).values() for p in part]
    keys = {s["key"]: i for i, s in enumerate(layout) if s["key"]}
    counters = dict(people=len(people), mounts=0, opticalRows=0, rawPresses=0, unassigned=0,
                    comparedOracleRows=0, mappedOracleRows=0, maxAbsTimeDifferenceSeconds=0.0)
    with ZipFile(archive) as z:
        members = {Path(m).name.split("_")[0]: m for m in z.namelist() if m.endswith("_matched.csv")}
        if set(members) != set(people) or len(people) != 30:
            raise ValueError("source and frozen cohorts differ")
        for person in people:
            with z.open(members[person]) as f:
                raw = pd.read_csv(f, sep="\t", skiprows=2, quoting=csv.QUOTE_NONE,
                                  usecols=["time", "key_symbol", "finger"], low_memory=False)
            clock = raw["time"].to_numpy(dtype=np.float64, copy=True)
            clock -= clock[0]
            with np.load(poses / f"{person}.npz") as p:
                np.testing.assert_array_equal(clock, p["time"])
            counters["opticalRows"] += len(clock)
            annotated = raw["key_symbol"].notna()
            times = clock[annotated]
            counters["rawPresses"] += len(times)
            by_hand = [[], []]
            for t, key, actor in zip(times, raw["key_symbol"][annotated], raw["finger"][annotated]):
                match = re.fullmatch(r"Hands_([LR])_([TIMRL])4", str(actor))
                if not match:
                    counters["unassigned"] += 1
                    continue
                hand = "LR".index(match[1])
                finger = "TIMRL".index(match[2])
                symbol = {"space": "Space", "BackSpace": "Backspace"}.get(key, key.upper() if len(key) == 1 else key)
                physical = keys.get(symbol, -1)
                canonical = physical >= 0 and (layout[physical]["hand"], layout[physical]["finger"]) == (
                    HANDS[hand], DIGITS[finger])
                by_hand[hand].append((t, hand, finger, physical if canonical else -1, physical))
            expected = np.asarray(by_hand[0] + by_hand[1])
            for mount in (0, 1):
                with np.load(examples / f"{person}-{mount}.npz") as e:
                    rows = e["kind"] == 0
                    np.testing.assert_array_equal(e["all_press"], times)
                    np.testing.assert_equal(e["duration"], clock[-1])
                    if rows.sum() != len(expected):
                        raise ValueError(f"event count mismatch for {person} mount {mount}")
                    for col, field in enumerate(("time", "hand", "finger", "label", "physical")):
                        actual = e[field][rows]
                        if field == "time":
                            err = float(np.max(np.abs(actual - expected[:, col])))
                            counters["maxAbsTimeDifferenceSeconds"] = max(counters["maxAbsTimeDifferenceSeconds"], err)
                        np.testing.assert_array_equal(actual, expected[:, col], err_msg=f"{person}-{mount} {field}")
                counters["mounts"] += 1
                counters["comparedOracleRows"] += len(expected)
                counters["mappedOracleRows"] += int((expected[:, 3] >= 0).sum())
    return counters


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("poses", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.archive, args.frozen, args.poses), indent=2))
