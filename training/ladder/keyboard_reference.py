"""Closed-set optical reference using How We Type's measured table of key centers."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np


def read_centers(path, layout):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'md5').hexdigest() != '39c8e67a4a01debe06d388f07fd05a39':
            raise ValueError('unexpected published keyboard_flat_coordinates.csv')
    with path.open() as stream:
        coords = {r['key'].lower(): (float(r['x']) * 1000, float(r['z']) * 1000)
                  for r in csv.DictReader(stream, delimiter='\t')}
    return np.array([coords[s['key'].lower()] if s['key'] else (np.nan, np.nan) for s in layout])


def calibrated_centers(table, xy, labels, early, shots, method, digits):
    # Calibrate each condition independently. All observed classes may supply
    # at most the requested number of early examples, including rare letters.
    support = [np.flatnonzero(early & (labels == k))[:shots] for k in range(len(table))]
    rows = np.concatenate(support)
    predicted = table.copy()
    if not len(rows):
        return predicted
    letters = rows[np.isin(labels[rows], np.flatnonzero(~np.char.endswith(digits, '-thumb')))]
    if not len(letters):
        letters = rows
    offset = np.median(xy[letters] - table[labels[letters]], axis=0)
    predicted += offset
    if method.startswith('affine') and len(np.unique(labels[letters])) >= 3:
        # Two robust reweightings fit rotation, scale and offset of the lab frame.
        t = table[labels[letters]]
        mean = t.mean(axis=0)
        design = np.column_stack((t - mean, np.ones(len(t))))
        correction = xy[letters] - predicted[labels[letters]]
        weights = np.ones((len(t), 1))
        for _ in range(3):
            gram = design.T @ (design * weights) + np.diag([400., 400., .01])
            coeff = np.linalg.solve(gram, design.T @ (correction * weights))
            dist = np.linalg.norm(correction - design @ coeff, axis=1)
            weights = np.minimum(1, 5 / np.maximum(.01, dist))[:, None]
        predicted += np.column_stack((table - mean, np.ones(len(table)))) @ coeff
    if 'digit' in method:
        for digit in np.unique(digits):
            group = np.flatnonzero(digits == digit)
            selected = rows[np.isin(labels[rows], group)]
            if len(selected):
                delta = np.median(xy[selected] - predicted[labels[selected]], axis=0)
                predicted[group] += delta * len(selected) / (len(selected) + 2)
    if 'key' in method:
        for k, selected in enumerate(support):
            if len(selected):
                personal = np.median(xy[selected], axis=0)
                predicted[k] += len(selected) / (1 + len(selected)) * (personal - predicted[k])
    return predicted


def score(examples, poses, person, shots, method, layout, table):
    # World-space R1 is identical under both virtual mounts. Score once,
    # the caller reports distinct presses and the equivalent double count.
    name = person + '-0.npz'
    with np.load(examples / name) as frozen, np.load(poses / name) as side:
        press = frozen['kind'] == 0
        y, time, hand, finger = (frozen[k][press] for k in ('label', 'time', 'hand', 'finger'))
        duration = float(frozen['duration'])
        xy = side['R1'][:, :2]
    valid = np.isfinite(xy).all(1)
    early = valid & (time + .012 < .4 * duration) & (y >= 0)
    later = time >= .5 * duration + .1
    hand_names = ('left', 'right')
    digit_names = ('thumb', 'index', 'middle', 'ring', 'pinky')
    groups = np.array([s['hand'] + '-' + s['finger'] for s in layout])
    # Keep per-digit registration separate for left and right.
    pred = np.full(len(y), -1)
    # For the affine fit, exclude the broad space bar and the distant Backspace.
    # Other columns in the published table cover the physical keyboard letters.
    calibrated = calibrated_centers(table, xy, y, early, shots, method, groups)
    for h, hname in enumerate(hand_names):
        for f, fname in enumerate(digit_names):
            choices = np.flatnonzero((groups == hname + '-' + fname) & np.isfinite(table).all(1))
            use = valid & later & (hand == h) & (finger == f)
            if len(choices) and use.any():
                d2 = ((xy[use, None] - calibrated[choices]) ** 2).sum(2)
                pred[use] = choices[d2.argmin(1)]
    return dict(mapped=int((later & (y >= 0)).sum()), exact=int((later & (y >= 0) & (y == pred)).sum()),
                negative=int((later & (y < 0)).sum()), negative_emits=int((later & (y < 0) & (pred >= 0)).sum()))


def run(examples, poses, csv_path):
    layout = json.loads((examples / 'layout.json').read_text())
    table = read_centers(csv_path, layout)
    splits = json.loads((examples / 'splits.json').read_text())
    methods = ('offset', 'offset-digit', 'offset-digit-key', 'affine', 'affine-digit', 'affine-digit-key')
    validation = {m: [sum(score(examples, poses, p, s, m, layout, table)['exact'] for p in splits['val'])
                      for s in (1, 3, 5)] for m in methods}
    best = max(methods, key=lambda m: sum(validation[m]))
    test = {s: {p: score(examples, poses, p, s, best, layout, table) for p in splits['test']}
            for s in (1, 3, 5)}
    return dict(protocol='known mapped, physical keyboard geometry, reference condition only',
                validation_exact_by_shot=validation, selected=best, test=test)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('examples', 'poses', 'keyboard_csv', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = run(args.examples, args.poses, args.keyboard_csv)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
