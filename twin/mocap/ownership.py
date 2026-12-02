"""Optical estimate of Rev-A counts and board frames on the censored descent.

Use segment directions and the palm normal to infer the unobserved board roll.
Return NaNs for incomplete marker sets so no other digit can win by default.
"""
import json
from pathlib import Path

import numpy as np

PROFILE = json.loads((Path(__file__).resolve().parents[1] / "profiles/lsm6ds3tr-c.json").read_text())


def unit(v):
    with np.errstate(invalid="ignore", divide="ignore"):
        return v / np.linalg.norm(v, axis=-1, keepdims=True)


def optical_counts(marker):
    def filtered(code):
        p = marker(code)
        # Symmetric five-tap binomial low-pass before differentiating markers.
        return (p[:-4] + 4*p[1:-3] + 6*p[2:-2] + 4*p[3:-1] + p[4:]) / 16

    wrist = (filtered("Win") + filtered("Wout")) / 2
    palm = filtered("M1") - wrist
    normal = unit(np.cross(palm, filtered("I1") - filtered("L1")))
    normal *= np.sign(normal[:, 2:3])
    rows = []
    for d in "TIMRLW":
        if d == "W":
            first, segment = wrist, palm
        else:
            j = 2 if d == "T" else 1
            first = filtered(d + str(j))
            segment = filtered(d + str(j+1)) - first
        x = unit(segment)
        y = unit(np.cross(normal, x))
        axes = np.stack((x, y, np.cross(x, y)), axis=1)
        # Board center midway along the marked segment. Carrier offset, twist
        # and package motion are unknown in this recording.
        p = first + 0.5*segment
        acceleration = np.diff(p, n=2, axis=0) * 240**2 / 9806.65
        acceleration[:, 2] += 1
        omega = np.cross(axes[1:-1], (axes[2:] - axes[:-2]) * 120).sum(axis=1) / 2
        def project(vec):
            return np.einsum("nij,nj->ni", axes[1:-1], vec)
        def counts(vec, sensor):
            spec = PROFILE[sensor]
            return np.clip(project(vec), -spec["range"], spec["range"]) / spec["lsb"]

        accel = counts(acceleration, "accel")
        gyro = counts(np.rad2deg(omega), "gyro")
        rows.append(np.clip(np.rint(np.c_[accel, gyro]), -32768, 32767))
    return np.pad(np.stack(rows, axis=1), ((3,3),(0,0),(0,0)), constant_values=np.nan)


def window_scores(counts, end):
    grid = end - np.arange(15, -1, -1)*1.2
    lo, hi = np.floor(grid).astype(int), np.ceil(grid).astype(int)
    frac = (grid-lo)[:, None, None]
    signals = np.rint(counts[lo]*(1-frac) + counts[hi]*frac)
    if not np.isfinite(signals).all():
        return None
    relative = signals[:, :5] - signals[:, 5:]
    peak = (relative**2).sum(axis=2).max(axis=0)
    causal = ((relative-relative[0])**2).sum(axis=2).max(axis=0)
    second, first = np.sort(peak)[-2:]
    return [int(np.argmax(peak)), int(np.argmax(causal)), bool(first < 1.5*second)]


def recorded_windows(archive):
    # Retain the original descent-only selection for longitudinal comparisons.
    # Applying the complete-cycle inclusion rule would change the denominator.
    import csv
    import zipfile
    import pandas as pd
    from cycles import DIGITS, landmarks

    with zipfile.ZipFile(archive) as z:
        members = sorted(f for f in z.namelist() if f.endswith("_matched.csv"))
        for name in members[4::5]:
            with z.open(name) as f:
                table = pd.read_csv(f, skiprows=2, sep="\t", quoting=csv.QUOTE_NONE, low_memory=False)
            for side, hand in zip("LR", ("left","right")):
                marker, _ = landmarks(table, side)
                heights = np.stack([marker(d+"4")[:,2] for d in DIGITS], axis=1)
                wrist = (marker("Win") + marker("Wout"))/2
                counts = optical_counts(marker)
                times = table.time.to_numpy()
                for k,d in enumerate(DIGITS):
                    for i in np.flatnonzero(table.finger == f"Hands_{side}_{d}4"):
                        if i<46 or i+7>=len(table) or not np.isfinite(heights[i-44:i+7,k]).all():
                            continue
                        end = i-8 + np.argmin(heights[i-8:i+7,k]) - 3
                        start = end-32 + np.argmax(heights[end-32:end-4,k])
                        if not 2 < heights[start,k]-heights[end,k] < 45:
                            continue
                        if not np.isfinite(heights[start:end+1]).all() or not np.isfinite(wrist[[start,end]]).all():
                            continue
                        if end<21 or max(np.diff(times[min(start,end-21):end+4]))>.008:
                            continue
                        scores = window_scores(counts,end)
                        if scores:
                            yield (hand,k,*scores)


def generated_windows(lines):
    for line in lines:
        sample = json.loads(line)
        paths = sample["paths"]
        def marker(code):
            return np.array(paths["W" if code in ("Win", "Wout") else code])
        counts = optical_counts(marker)
        yield (sample["hand"],sample["index"],*window_scores(counts,len(counts)-1-3))


if __name__ == "__main__":
    import argparse
    from collections import Counter
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", help="Evaluate the six held-out recordings instead of stdin")
    args = parser.parse_args()
    windows = recorded_windows(args.archive) if args.archive else generated_windows(sys.stdin)
    for key,n in sorted(Counter(windows).items()):
        print(*key,n)
