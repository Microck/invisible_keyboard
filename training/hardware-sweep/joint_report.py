"""Export Lane E aggregate results and descriptive hardware rankings."""

import argparse
from itertools import product
import json
from pathlib import Path
import re

from sweep import Config, OFAT, PLACEMENTS, RATES, REFERENCES, write_json


COUNTS = ('exact', 'keys', 'valid', 'sameFingerWrong', 'abstain', 'negativeKeys', 'negative', 'extra')
DISPLAY = {'bmi270': 'BMI270', 'lsm6ds3tr-c': 'LSM6DS3TR-C',
           'lsm6dsv16x': 'LSM6DSV16X', 'lsm6dsv80x': 'LSM6DSV80X'}


def public_counts(raw):
    if set(raw) != set(COUNTS) or any(type(raw[k]) != int or raw[k] < 0 for k in COUNTS):
        raise ValueError('unexpected aggregate count schema')
    if (raw['sameFingerWrong'] > raw['keys'] - raw['exact'] - raw['abstain']
            or raw['negativeKeys'] > raw['negative'] or raw['valid'] > raw['keys']):
        raise ValueError('inconsistent joint result counts')
    return {k: raw[k] for k in COUNTS}


def public_report(source, configs):
    raw = json.loads(source.read_text())
    if set(raw['configurations']) != {c.slug() for c in configs}:
        raise ValueError(f'incomplete expected hardware comparisons in {source.name}')
    export = {k: raw[k] for k in ('baselineEncoderSha256', 'trainSeed', 'renderSeed',
                                   'bootstrapSeed', 'bootstrapDraws', 'shots', 'trainingUpdates', 'policy')}
    if (not re.fullmatch(r'[a-f0-9]{64}', export['baselineEncoderSha256'])
            or export['trainSeed'] != 63183 or export['renderSeed'] != 3109
            or export['shots'] != 3 or export['bootstrapSeed'] != 4271 or export['bootstrapDraws'] != 10000
            or export['trainingUpdates'] != {'sparse': 1800, 'dense': 3600}
            or export['policy'] != {'weight': 6., 'onlySupported': True, 'threshold': .85, 'refractorySeconds': .04}):
        raise ValueError('unexpected detector, calibration or confidence-interval settings')
    hashes = raw['sourceHashes']
    if not all(re.fullmatch(r'[\w.-]+', name) and re.fullmatch(r'[a-f0-9]{64}', value)
               for name, value in hashes.items()):
        raise ValueError('unexpected source digest')
    export['sourceHashes'] = hashes
    export['laneECommit'] = 'f843b2989b85d91f76168c6f3e3cc28b62b8ed8c'
    export['configurations'] = {}
    for cfg in configs:
        row = raw['configurations'][cfg.slug()]
        counts = public_counts(row['counts'])
        persons = {p: public_counts(c) for p, c in row['participantCounts'].items()}
        if (len(persons) != 6 or not all(re.fullmatch(r'\d{6}', p) for p in persons)
                or counts['keys'] != 3162 or counts['negative'] != 3600
                or any(sum(person[k] for person in persons.values()) != counts[k] for k in COUNTS)):
            raise ValueError('participant summaries disagree with frozen contact denominators')
        bands = row['participantBootstrap95']
        if set(bands) != {'exact', 'sameFingerWrong'} or any(
                len(pair) != 2 or not 0 <= pair[0] <= pair[1] <= 1 for pair in bands.values()):
            raise ValueError('unexpected interval')
        if row['encoderSha256'] is not None and not re.fullmatch(r'[a-f0-9]{64}', row['encoderSha256']):
            raise ValueError('unexpected private model digest')
        if row['fit'] not in ('baseline transfer', 'configuration-specific', 'no usable training windows'):
            raise ValueError('unexpected fitting status')
        emitted = counts['keys'] - counts['abstain'] + counts['negativeKeys'] + counts['extra']
        export['configurations'][cfg.slug()] = dict(counts=counts, participantCounts=persons,
            participantBootstrap95=bands, encoderSha256=row['encoderSha256'], fit=row['fit'],
            exactF1=2*counts['exact']/(counts['keys']+emitted))
        if 'validTrainWindows' in row:
            windows = row['validTrainWindows']
            if set(windows) != {'mapped','noncanonical','background'} or not all(
                    type(x) == int and x >= 0 for x in windows.values()):
                raise ValueError('unexpected training coverage counts')
            export['configurations'][cfg.slug()]['validTrainWindows'] = windows
    rows = export['configurations']
    export['rankedByExact'] = sorted(rows, key=lambda cfg: (-rows[cfg]['counts']['exact'],
                                                            rows[cfg]['counts']['extra'], cfg))
    return export


def table(report):
    lines = ['| Rank | IMU and ODR | Finger site / reference | Exact | Same-finger wrong | Abstained | Unmatched | Keys on negatives | Exact F1 |',
             '|---:|---|---|---:|---:|---:|---:|---:|---:|']
    for rank, slug in enumerate(report['rankedByExact'], 1):
        chip, digit, ref, raw_hz = slug.split('_')
        hz = int(raw_hz)
        bus = '†' if 6 * 207 * hz > 400_000 else ''
        case = report['configurations'][slug]
        c = case['counts']
        metrics = []
        for field in ('exact', 'sameFingerWrong'):
            lo, hi = case['participantBootstrap95'][field]
            metrics.append(f"{c[field]} ({100*c[field]/c['keys']:.1f}%, {100*lo:.1f} to {100*hi:.1f})")
        lines.append(f"| {rank} | {DISPLAY[chip]} {hz}{bus} | {digit} / {ref} | {metrics[0]} | {metrics[1]} | "
                     f"{c['abstain']} | {c['extra']} | {c['negativeKeys']} | {100*case['exactF1']:.1f}% |")
    return '\n'.join(lines)


def publish(work, out):
    full = [Config(chip, site, ref, hz) for chip, rates in RATES.items()
            for site, ref, hz in product(PLACEMENTS, REFERENCES, rates)]
    matched = public_report(work / 'joint-matched.json', OFAT)
    transfer = public_report(work / 'joint-factorial.json', full)
    followup = work / 'joint-selected.json'
    proof = json.loads(followup.read_text())['validationChoice']
    if set(proof) != {'config', 'validationExact', 'validationMapped', 'validationNegativeEmits',
                      'primaryRenderSeed', 'primaryModelSeed', 'eligibleConfigurations'}:
        raise ValueError('unexpected validation selection metadata')
    if (proof['config'] not in {c.slug() for c in full if c.rate * 6 * 207 <= 400_000}
            or proof['validationMapped'] != 2606 or proof['eligibleConfigurations'] != 48
            or (proof['primaryRenderSeed'], proof['primaryModelSeed']) != (3109, 1703)
            or not all(type(proof[k]) == int for k in proof if k != 'config')):
        raise ValueError('unexpected validation choice')
    chosen = next(c for c in full if c.slug() == proof['config'])
    selected = public_report(followup, [chosen])
    complete_path = work / 'joint-full-matched.json'
    complete = None
    if complete_path.exists() and len(json.loads(complete_path.read_text())['configurations']) == len(full):
        complete = public_report(complete_path, full)
        if complete['sourceHashes'] != matched['sourceHashes']:
            raise ValueError('full grid and nine planned comparisons used different sources')
        for prior in (matched, selected):
            for slug, row in prior['configurations'].items():
                if row['counts'] != complete['configurations'][slug]['counts']:
                    raise ValueError('inconsistent results in overlapping matched configurations')
    public_matched = complete if complete is not None else matched
    public_matched['prespecifiedComparisons'] = [c.slug() for c in OFAT]
    public_matched['validationSelected'] = dict(selection=proof, result=selected['configurations'][chosen.slug()])
    if not matched['sourceHashes'] == transfer['sourceHashes'] == selected['sourceHashes']:
        raise ValueError('transfer and matched runs used different source code or optical arrays')
    out.mkdir(exist_ok=True, parents=True)
    write_json(out / 'joint-transfer.json', transfer)
    write_json(out / 'joint-matched.json', public_matched)
    full_table = ''
    if complete is not None:
        nfit = sum(r['encoderSha256'] is not None for r in complete['configurations'].values())
        full_table = (f'The full matched grid has {nfit} fitted encoders and {len(full)-nfit} conditions '
                      'without usable training windows. Each condition retains all mapped test contacts.\n\n'
                      '<details>\n<summary>All 72 matched configurations, ranked by exact keys</summary>\n\n'
                      + table(complete) + '\n\n</details>\n')
    text = f'''# Continuous joint decoder hardware sweep

Each row covers the same 3,162 mapped contacts and 3,600 noncanonical contacts from six held-out people and two mounts. The detector reads the latest 16 frames of each valid 200 Hz hand stream. Each slot receives its first three usable taps with press plus 12 ms before 40% of the recording. Scoring starts 100 ms after the midpoint. Each press can consume the nearest unused same-hand emission within 15 ms of press plus 12 ms. The slot head, confidence threshold of 0.85 and 40 ms refractory period use Lane E's published policy. The shared model uses seed 63183 and the renderer uses seed 3109. [Joint adapter](joint.py) · [Hardware experiment](../../docs/research/hardware-design-sweep.md)

Exact and same-finger wrong show counts, percentages of all mapped contacts and 95% intervals. Each interval resamples six participant clusters 10,000 times with seed 4271, keeping both mounts together. Unmatched counts emitted keys without a matching contact. Keys on negatives counts emissions matched to noncanonical contacts. Exact F1 is twice exact keys divided by mapped contacts plus all emissions. Descriptive ranks use held-out exact keys, then fewer unmatched emissions and configuration name. The dagger marks theoretical bus service above 400 kHz capacity.

## Nine configuration-specific fits

The same 20 training participants supply generated samples for 1,800 sparse and 3,600 dense updates per supported configuration. Sparse background uses a regular subsample of valid frames at least 75 ms from every press. The 104 Hz condition yields no valid training windows and abstains throughout. Each row uses the archived operating point. [Matched model digests, counts and intervals](joint-matched.json)

{table(matched)}

## Validation-selected hardware

The primary oracle study selected this design from 48 bus-feasible configurations using the four validation participants. With render seed 3109 and fit seed 1703, it scored {proof['validationExact']:,}/{proof['validationMapped']:,} exact oracle keys and {proof['validationNegativeEmits']:,} emissions on validation negatives. Ties favor fewer such emissions, then configuration name. The row below gives the configuration-specific joint model on the six test participants.

{table(selected)}

{full_table}
## Transfer of the proximal Rev-A encoder to all 72 configurations

The shared encoder was fitted once on LSM6DS3TR-C at 208 Hz with proximal boards and a dorsal reference. Only personal calibration changes across hardware. The encoder accepts raw counts, so the BMI270 result includes its different count scale. Finger or reference relocation also changes the input distribution. [Transfer counts and intervals](joint-transfer.json)

<details>
<summary>All 72 transfer configurations, ranked by exact keys</summary>

{table(transfer)}

</details>
'''
    (out / 'joint-ranking.md').write_text(text)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work', type=Path)
    p.add_argument('out', type=Path)
    a = p.parse_args()
    publish(a.work, a.out)
