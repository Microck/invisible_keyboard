"""Aggregate matched ownership winners and participant-level uncertainty."""

import argparse
from collections import defaultdict
import json
import sys

import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--revision", type=int, required=True)
args = parser.parse_args()
stages = ["tip", "segment", "imu", "ideal", "adc", "device", "host"]
by_person = defaultdict(lambda: np.zeros((5, 5), dtype=int))
for line in sys.stdin:
    row = json.loads(line)
    for source, scores in row["scores"].items():
        for stage, winner in scores.items():
            key = (row["cohort"], row["person"], row["hand"], source, stage)
            by_person[key][row["digit"], winner] += 1

people = sorted({key[1] for key in by_person if key[0] == "heldOut"})
sources = sorted({key[3] for key in by_person if key[0] == "heldOut"})
for stage in stages:
    # A whole-person draw keeps all fingers, hands, and paired windows together.
    draws = np.random.default_rng(4271).integers(len(people), size=(2000, len(people)))
    delta = []
    for person in people:
        both = [
            sum(
                m
                for (c, p, _, mode, s), m in by_person.items()
                if (c, p, mode, s) == ("heldOut", person, source, stage)
            )
            for source in ["generated", "recorded"]
        ]
        if both[0].sum() != both[1].sum():
            raise ValueError("Expected matched recording and generated windows")
        delta.append([np.trace(both[0]) - np.trace(both[1]), both[1].sum()])
    resampled = np.asarray(delta)[draws].sum(axis=1)
    interval = np.quantile(resampled[:, 0] / resampled[:, 1], [0.025, 0.975]).tolist()
    for hand in ["left", "right"]:
        matrices = {
            source: sum(
                m
                for (c, _, h, mode, s), m in by_person.items()
                if (c, h, mode, s) == ("heldOut", hand, source, stage)
            ).tolist()
            for source in sources
        }
        bands = []
        for digit in range(5):
            # The recording's ideal IMU is the optical virtual-board reconstruction.
            reference = "imu" if stage == "ideal" else stage
            train = [
                m[digit]
                for (c, _, h, mode, s), m in by_person.items()
                if (c, h, mode, s) == ("train", hand, "recorded", reference)
                and m[digit].sum()
            ]
            n = sum(
                bool(m[digit].sum())
                for (c, _, h, mode, s), m in by_person.items()
                if (c, h, mode, s) == ("heldOut", hand, "recorded", reference)
            )
            if not n or not train:
                bands.append(None)
                continue
            choice = np.random.default_rng(4271).integers(len(train), size=(2000, n))
            counts = np.asarray(train)[choice].sum(axis=1)
            bands.append(
                np.quantile(
                    counts / counts.sum(axis=1)[:, None], [0.025, 0.975], axis=0
                ).tolist()
            )
        print(
            json.dumps(
                dict(
                    revision=args.revision,
                    hand=hand,
                    stage=stage,
                    counts=matrices,
                    participantBands=bands,
                    pooledPairedDifference95=interval,
                ),
                separators=(",", ":"),
            )
        )
