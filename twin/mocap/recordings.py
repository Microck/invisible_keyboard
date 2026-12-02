"""Read hand landmarks and the five measured phases of each usable press."""
import csv
import json
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd
from cycles import DIGITS, cycles, marker_reader, smooth_markers


KEY_LABELS = {
    "BackSpace": "Backspace", "space": "Space",
    ";": "semicolon", ",": "comma", ".": "period", "/": "slash",
}


def key_label(value):
    key = str(value)
    return KEY_LABELS.get(key, key.upper() if len(key) == 1 else key)


def recorded_cycles(path, cohorts=("train", "heldOut")):
    fit = json.loads(Path(__file__).with_name("motion-fit.json").read_text())
    codes = [d + str(j) for d in DIGITS for j in range(1, 5)]
    with zipfile.ZipFile(path) as archive:
        for member in sorted(n for n in archive.namelist() if n.endswith("_matched.csv")):
            person = Path(member).name.split("_")[0]
            cohort = "train" if person in fit["split"]["train"] else "heldOut"
            if cohort not in cohorts:
                continue
            with archive.open(member) as source:
                table = pd.read_csv(
                    source, skiprows=2, sep="\t", quoting=csv.QUOTE_NONE, low_memory=False
                )
            presses = np.flatnonzero(table.finger.notna().to_numpy())
            times = table.time.to_numpy()
            for side, hand in zip("LR", ("left", "right")):
                marker = marker_reader(table, side)
                wrist = (marker("Win") + marker("Wout")) / 2
                points = smooth_markers(np.stack([wrist, *(marker(code) for code in codes)], axis=1))
                tips = points[:, [4, 8, 12, 16, 20, 0]]
                # The staged comparison includes clips missing the thumb base.
                # Its stream has always stored T1 separately for that reason.
                filtered = points[:, [0, *range(2, 21)]]
                thumb_base = points[:, 1]
                for digit, press, bounds in cycles(table, side, tips):
                    contact = bounds[2]
                    # Both arms use the same 12 ms post-contact endpoint and at
                    # least 100 ms of filter warm-up ahead of the scored window.
                    lo = min(contact - 48, bounds[0])
                    hi = max(contact + 8, bounds[-1])
                    if lo < 2 or hi + 2 >= len(tips):
                        continue
                    series = filtered[lo : hi + 1]
                    dt = np.diff(times[lo - 2 : hi + 3])
                    if not np.isfinite(series).all() or not np.all((dt > 0) & (dt < 0.008)):
                        continue
                    prev = np.searchsorted(presses, press) - 1
                    previous = presses[prev] if prev >= 0 else None
                    yield dict(
                        person=person, cohort=cohort, hand=hand, digit=digit,
                        label=key_label(table.key_symbol.iloc[press]), press=int(press),
                        previousKey=key_label(table.key_symbol.iloc[previous]) if previous is not None else None,
                        previousFinger=str(table.finger.iloc[previous]) if previous is not None else None,
                        interval=float(times[press] - times[previous]) if previous is not None else None,
                        frames=np.diff(bounds).tolist(), start=int(bounds[0] - lo),
                        hit=int(contact - lo), markers=series,
                        thumbBase=thumb_base[lo:hi+1] if np.isfinite(thumb_base[lo:hi+1]).all() else None,
                    )
