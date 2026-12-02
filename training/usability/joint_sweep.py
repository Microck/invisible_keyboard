"""Rescore Lane E's three-shot validation grid from its archived aggregate counts."""

import argparse
import itertools
import json
from pathlib import Path

from score import efficiency


FIELDS = ("weight", "onlySupported", "threshold", "refractorySeconds")
THRESHOLDS = (0.10, 0.16, 0.24, 0.34, 0.45, 0.58, 0.72, 0.85, 0.93, 0.97, 1.0)


def validation_sweep(grid):
    expected = set(itertools.product((1, 3, 6), (False, True), THRESHOLDS, (0.04, 0.075)))
    configs = {tuple(row["config"]) for row in grid}
    if configs != expected or len(grid) != len(expected):
        raise ValueError("incomplete or duplicate Lane E validation configuration")

    def rank(row):
        correct, targets, emitted = row["counts"]
        return efficiency(correct, targets, emitted), correct, -emitted

    per_threshold = [
        max((row for row in grid if row["config"][2] == threshold), key=rank)
        for threshold in THRESHOLDS
    ]
    return per_threshold, max(grid, key=rank)


def validation_row(row):
    correct, targets, emitted = row["counts"]
    return dict(
        zip(FIELDS, row["config"], strict=True),
        correct=correct,
        targets=targets,
        emitted=emitted,
        efficiency=efficiency(correct, targets, emitted),
    )


def held_out(evidence, config):
    # Only these policies were applied to the historical continuous test streams.
    if config == evidence["selected"]:
        return evidence["test"]["3"]["all"]
    if config == evidence["conservative"]["selected"]:
        return evidence["conservative"]["test"]["all"]
    raise ValueError("no archived held-out replay for the validation winner")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="Lane E training/joint/results.json")
    parser.add_argument("--test", action="store_true", help="also read the winner's held-out row")
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text())
    per_threshold, winner = validation_sweep(evidence["validationGrid"])
    result = {
        "validationConfigurations": len(evidence["validationGrid"]),
        "bestByThreshold": [validation_row(row) for row in per_threshold],
        "selectedOnValidation": validation_row(winner),
    }
    if args.test:
        config = dict(zip(FIELDS, winner["config"], strict=True))
        row = held_out(evidence, config)
        correct, targets, abstained = row["exact"], row["keys"], row["abstain"]
        wrong = targets - correct - abstained
        extras = row["extra"] + row["negativeKeys"]
        result["heldOut"] = dict(
            targets=targets,
            correct=correct,
            wrong=wrong,
            abstained=abstained,
            unmatched=row["extra"],
            onNegative=row["negativeKeys"],
            extras=extras,
            efficiency=efficiency(correct, targets, correct + wrong + extras),
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
