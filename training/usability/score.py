"""Convert one-to-one key-event counts into modeled, correction-adjusted WPM."""

import argparse
import math


def efficiency(correct, targets, emitted):
    """Share of offered cadence retained with same-decoder retries and ideal Backspace."""
    if targets <= 0 or not 0 <= correct <= min(targets, emitted):
        raise ValueError("require positive targets and 0 <= correct <= min(targets, emitted)")
    return correct / (targets + emitted - correct)


def effective_wpm(correct, targets, emitted, seconds):
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("query duration must be finite and positive")
    return 12 * targets / seconds * efficiency(correct, targets, emitted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("correct", "wrong", "abstained", "extras"):
        parser.add_argument(field, type=int)
    parser.add_argument("seconds", type=float, help="query wall seconds, counted once per recording")
    args = parser.parse_args()
    if min(args.correct, args.wrong, args.abstained, args.extras) < 0:
        parser.error("event counts must be nonnegative")
    targets = args.correct + args.wrong + args.abstained
    emitted = args.correct + args.wrong + args.extras
    try:
        wpm = effective_wpm(args.correct, targets, emitted, args.seconds)
    except ValueError as error:
        parser.error(str(error))
    print(f"{wpm:.4f} effective WPM")
