"""Count held-out reach neighbors whose world position and mapped key differ."""
import argparse
import json
from pathlib import Path

import numpy as np


PITCH = 19.05


def counts():
    return dict(queryMapped=0, nearestAvailable=0, bothMapped=0, nearestSameMappedKey=0,
                negativeQueries=0, nearestMappedOnNegative=0, closeRelative=0,
                closeRelativeDifferentKey=0, closeRelativeFarWorld=0,
                closeRelativeFarWorldDifferentKey=0)


def audit(examples, optical, out):
    participants = {}
    for person in json.loads((examples / 'splits.json').read_text())['test']:
        # The two conditions share motion. Count only the reference mount.
        name = f'{person}-0.npz'
        with np.load(examples / name, allow_pickle=False) as z:
            at = z['kind'] == 0
            hand, finger, times, labels = (z[k][at] for k in ('hand', 'finger', 'time', 'label'))
            duration = float(z['duration'])
        with np.load(optical / name, allow_pickle=False) as z:
            absolute, relative = z['R1'], z['R2']
        valid = np.isfinite(absolute).all(1) & np.isfinite(relative).all(1)
        early = times + .012 < .4 * duration
        late = times >= .5 * duration + .1
        row = counts()
        row['queryMapped'] = int(np.sum(late & (labels >= 0)))
        row['negativeQueries'] = int(np.sum(late & (labels < 0)))
        for side in (0, 1):
            for digit in range(5):
                group = (hand == side) & (finger == digit) & valid
                support = np.flatnonzero(group & early)
                query = np.flatnonzero(group & late)
                if not len(support) or not len(query):
                    continue
                # Geometry-only selection among *all* observed early contacts.
                # The labels only score the already selected pairs below.
                distances = np.linalg.norm(relative[query, None] - relative[support], axis=2)
                col = np.argmin(distances, axis=1)
                neighbor = support[col]
                mapped = (labels[query] >= 0) & (labels[neighbor] >= 0)
                close = mapped & (distances[np.arange(len(query)), col] <= PITCH / 4)
                far = np.linalg.norm(absolute[query, :2] - absolute[neighbor, :2], axis=1) >= PITCH / 2
                different = labels[query] != labels[neighbor]
                row['nearestAvailable'] += int(np.sum(labels[query] >= 0))
                row['bothMapped'] += int(mapped.sum())
                row['nearestSameMappedKey'] += int(np.sum(mapped & ~different))
                row['nearestMappedOnNegative'] += int(np.sum((labels[query] < 0) & (labels[neighbor] >= 0)))
                row['closeRelative'] += int(close.sum())
                row['closeRelativeDifferentKey'] += int(np.sum(close & different))
                row['closeRelativeFarWorld'] += int(np.sum(close & far))
                row['closeRelativeFarWorldDifferentKey'] += int(np.sum(close & far & different))
        participants[person] = row
    totals = {k: sum(row[k] for row in participants.values()) for k in counts()}
    result = dict(relativeRadiusMm=PITCH / 4, worldXYDistanceMm=PITCH / 2,
                  referenceConditionOnly=True, totals=totals, byPerson=participants)
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(totals, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('examples', type=Path)
    parser.add_argument('optical', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    audit(args.examples, args.optical, args.out)
