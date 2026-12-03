"""Verify the frozen release and measure Core-28 targets per scored wall second."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frozen import verify as verify_release


def audit(folder):
    verified = verify_release(folder)
    splits = json.loads((folder / "examples/splits.json").read_text())
    layout = json.loads((folder / "examples/layout.json").read_text())
    slot_ids = {slot["key"]: index for index, slot in enumerate(layout) if slot["key"]}
    result = {
        "manifestSha256": verified["manifestSha256"],
        "verifiedPayloads": verified["files"],
        "participants": {split: len(people) for split, people in splits.items()},
    }
    for split in ("val", "test"):
        total = Counter()
        for person in splits[split]:
            for mount in (0, 1):
                path = folder / "examples" / f"{person}-{mount}.npz"
                with np.load(path, allow_pickle=False) as ex:
                    fits = json.loads(str(ex["calibration"]))
                    total["threeShotHandFits"] += len(fits)
                    total["threeShotHandsAccepted"] += sum(hand[1] is None for hand in fits)
                    duration = float(ex["duration"])
                    start = duration / 2 + 0.1
                    contacts = ex["kind"] == 0
                    labels_all = ex["label"]
                    query = (ex["time"] >= start) & contacts
                    labels = labels_all[query]
                    total["mapped"] += int(np.count_nonzero(labels >= 0))
                    total["negative"] += int(np.count_nonzero(labels < 0))
                    for key in ("Space", "Backspace"):
                        total["mapped" + key] += int(np.count_nonzero(labels == slot_ids[key]))
                    # Lane E's three-shot policy enables a slot only with three early examples.
                    early = contacts & ex["valid"] & (labels_all >= 0)
                    early &= ex["time"] + 0.012 < 0.4 * duration
                    total["validEarlyBackspace"] += int(
                        np.count_nonzero(early & (labels_all == slot_ids["Backspace"]))
                    )
                    for hand in (0, 1):
                        on_hand = ex["hand"] == hand
                        support = np.bincount(labels_all[early & on_hand], minlength=len(layout))
                        mapped = labels_all[query & on_hand & (labels_all >= 0)]
                        total["unsupportedAtThreeShots"] += int(np.count_nonzero(support[mapped] < 3))
                    total["recordedPresses"] += int(np.count_nonzero(ex["all_press"] >= start))
                    # All parallel hand streams share this recording clock, including gaps.
                    total["scoredSeconds"] += duration - start
                    total["recordings"] += 1
        result[split] = dict(total)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="private copy of ik-recorded-sessions-v3")
    print(json.dumps(audit(parser.parse_args().folder), indent=2))
