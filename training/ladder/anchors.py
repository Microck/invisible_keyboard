"""Compare clean firmware, external planar position, and their combination."""

import argparse
import json
from pathlib import Path

import numpy as np

from evaluate import SHOTS, cluster_interval, dump, read_records, score_runs, select, summarize
from poses import ANCHORS, sha256

PANELS = ('R6', *ANCHORS, *(f'R6_plus_{k}' for k in ANCHORS))


def records(examples, sensors, anchors, people):
    rows = read_records(examples, sensors, people, ('R6',))
    for r in rows:
        name = f'{r.person}-{r.mount}.npz'
        with np.load(anchors / name, allow_pickle=False) as z:
            if int(z['frames_early']) or str(z['frozen_sha256']) != sha256(examples / name):
                raise ValueError(f'wrong optical/record binding for {name}')
            for key in ANCHORS:
                value = z[key]
                if value.shape != (len(r.y), 2):
                    raise ValueError(f'{key} contact count mismatch for {name}')
                r.x[key] = value
                r.common &= np.isfinite(value).all(axis=1)
        for key in ANCHORS:
            r.x[key][~r.common] = 0
            r.x[f'R6_plus_{key}'] = np.column_stack((r.x['R6'], r.x[key]))
        for panel in PANELS:
            # Identical finite support and query rows for every intervention.
            r.valid[panel] = r.common
    return rows


def run(examples, sensors, anchors, out):
    splits = json.loads((examples / 'splits.json').read_text())
    training = records(examples, sensors, anchors, splits['train'])
    validation = records(examples, sensors, anchors, splits['val'])
    chosen = {}
    result = {'panels': {}, 'paired_exact_gain': {}, 'shots': list(SHOTS)}
    for panel in PANELS:
        winners, candidates = select(training, validation, panel)
        name, encoder, head, pop = winners[False]  # ordinary negative bucket
        trial = next(c for c in candidates if not c['forced'] and c['embedding'] == name and c['head'] == head)
        result['panels'][panel] = dict(embedding=name, head=head, validation=trial['shots'])
        chosen[panel] = encoder, head, pop
        print('selected', panel, name, head, flush=True)
    del training, validation
    # Test is opened only after all seven configurations have been chosen.
    test = records(examples, sensors, anchors, splits['test'])
    for panel, (encoder, head, pop) in chosen.items():
        embeddings = [encoder.apply(r, panel) for r in test]
        per_shot = {}
        for shot in SHOTS:
            runs = score_runs(test, embeddings, panel, pop, head, shot)
            per_shot[shot] = summarize(test, runs)
        result['panels'][panel]['test'] = per_shot
        print(panel, [per_shot[s]['exact'] for s in SHOTS], flush=True)
        dump(out, result)
    for key in ANCHORS:
        for comparator in ('R6', key):
            fusion = f'R6_plus_{key}'
            gain = {}
            for shot in SHOTS:
                above = result['panels'][fusion]['test'][shot]['people']
                below = result['panels'][comparator]['test'][shot]['people']
                if any(above[p]['eligible'] != below[p]['eligible'] for p in above):
                    raise ValueError('paired eligibility mismatch')
                delta = [above[p]['exact'] - below[p]['exact'] for p in above]
                den = [above[p]['mapped'] for p in above]
                gain[shot] = dict(exact=sum(delta), mapped=sum(den), ci95=cluster_interval(delta, den))
            result['paired_exact_gain'][f'{fusion}_minus_{comparator}'] = gain
    dump(out, result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('examples', 'sensors', 'anchors', 'out'):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
