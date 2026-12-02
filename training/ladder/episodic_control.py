"""Retrain Lane I's fixed episodic architecture on the clean inertial rungs."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np

from evaluate import SHOTS, dump, read_records

METRIC_SHA = "3a905ed95e964fa53b2ab55917fcc8ca7d7f9d5c2f49ae532e077380efc9609c"


def load_metric(path):
    # Use the exact Lane I module from its local branch. Keep one implementation.
    with path.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != METRIC_SHA:
            raise ValueError('unexpected Lane I metric.py')
    spec = importlib.util.spec_from_file_location('lane_i_metric', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def view(record, rung, common=False):
    return dict(x=record.x[rung], valid=record.common if common else record.valid[rung],
                label=record.y, hand=record.hand, finger=record.finger, time=record.time,
                early=record.early, later=record.later)


def count(metric, model, records, rung, common):
    totals = {s: dict(mapped=0, exact=0, negative=0, negative_emits=0) for s in SHOTS}
    for r in records:
        data = view(r, rung, common)
        z = model.encode(data['x'])
        for s in SHOTS:
            pred, _ = metric.predict(model, z, data, s, mode='shrink', margin=0.)
            mapped = r.later & (r.y >= 0)
            negative = r.later & (r.y < 0)
            totals[s]['mapped'] += int(mapped.sum())
            totals[s]['exact'] += int(np.sum(mapped & (pred == r.y)))
            totals[s]['negative'] += int(negative.sum())
            totals[s]['negative_emits'] += int(np.sum(negative & (pred >= 0)))
    return totals


def run(args):
    splits = json.loads((args.examples / 'splits.json').read_text())
    rungs = tuple(f'R{i}' for i in range(1, 7))
    train = read_records(args.examples, args.sidecars, splits['train'], rungs)
    val = read_records(args.examples, args.sidecars, splits['val'], rungs)
    metric = load_metric(args.metric)
    models, out = {}, {'metric_sha256': METRIC_SHA, 'rotation_augmentation': False,
                        'train_episodes': 700, 'validation': {}, 'test': {}}
    for rung in ('R4', 'R5', 'R6'):
        models[rung] = metric.fit([view(r, rung) for r in train], method='episodic', seed=1703, steps=700)
        out['validation'][rung] = count(metric, models[rung], val, rung, False)
    test = read_records(args.examples, args.sidecars, splits['test'], rungs)
    for rung, model in models.items():
        out['test'][rung] = {key: count(metric, model, test, rung, common)
                             for key, common in (('all', False), ('common_support_and_input', True))}
    dump(args.output, out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('examples', 'sidecars', 'metric', 'output'):
        parser.add_argument(name, type=Path)
    run(parser.parse_args())
