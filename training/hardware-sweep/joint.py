"""Fit Lane E on baseline motion-only streams, then freeze it for a hardware transfer test."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from tempfile import TemporaryDirectory
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

from render import render_continuous
from sweep import BASE, OFAT, PLACEMENTS, RATES, REFERENCES, RENDER_SEED, Config, verify, write_json


def imports():
    folder = Path(__file__).resolve().parents[1] / 'joint'
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


def quiet(times, points):
    wrist = (points[:, 0] + points[:, 1]) / 2
    tracked = np.concatenate((wrist[:, None], points[:, [5, 9, 13, 17, 21]]), axis=1)
    speed = np.linalg.norm(np.diff(tracked, axis=0), axis=-1) * 240
    still = np.r_[False, (speed.max(1) < 20) & (np.diff(times) < .008)]
    edges = np.flatnonzero(np.diff(np.r_[False, still, False])).reshape(-1, 2)
    return [(times[i], times[j-1]) for i, j in edges if times[j-1] - times[i] >= .1]


def recording(frozen, pose, person, mount, cfg, background=False):
    imports()
    from data import nearest, stream_from_wires

    name = f'{person}-{mount}.npz'
    with np.load(frozen / 'examples' / name) as source:
        press = source['kind'] == 0
        ex = {k: source[k][press] for k in ('hand', 'finger', 'time', 'label', 'kind', 'physical')}
        for k in ('duration', 'all_press'):
            ex[k] = source[k]
    ex.update(profile=cfg.profile, surface='optical', condition='alternate' if mount else 'reference')
    with np.load(pose / f'{person}.npz') as optical:
        times, points = optical['time'], optical['points']
    ex['x'] = np.zeros((press.sum(), 16, 6, 6), dtype='<i2')
    ex['valid'] = np.zeros(press.sum(), dtype=bool)
    pair, exposure, negatives = [], [], []
    for h in (0, 1):
        frame = render_continuous(times, points, person, mount, cfg.profile, cfg.placement,
                                  cfg.reference, cfg.rate, RENDER_SEED, h)
        s = stream_from_wires(frame, quiet(times, points[:, h]))
        pair.append(s)
        rows = np.flatnonzero(ex['hand'] == h)
        target = ex['time'][rows] + .012
        end = np.searchsorted(s.time, target, side='right') - 1
        ok = end >= 15
        ok[ok] &= s.valid[end[ok]] & (target[ok] - s.time[end[ok]] < .006)
        ex['x'][rows[ok]] = s.windows(end[ok])
        ex['valid'][rows[ok]] = True
        far = nearest(s.time, ex['all_press'])
        query = s.valid & (s.time >= float(ex['duration']) / 2 + .1)
        exposure.append(dict(validSeconds=float(query.sum()/200),
                             quietSeconds=float((query & s.quiet & (far > .25)).sum()/200),
                             ordinarySeconds=float((query & ~s.quiet & (far > .25)).sum()/200)))
        if background:
            # No historic detector proposals. Sparse warm-up background is a
            # regular subsample of valid observed windows far from every press.
            idx = np.flatnonzero(s.valid & (far > .075))[::32]
            negatives.append((h, s.time[idx], s.windows(idx)))
    ex['exposure'] = json.dumps(exposure)
    for h, t, x in negatives:
        for key, value in dict(hand=np.full(len(t), h), finger=np.full(len(t), -1), time=t,
                               label=np.full(len(t), -1), kind=np.ones(len(t), int),
                               physical=np.full(len(t), -1), x=x, valid=np.ones(len(t), bool)).items():
            ex[key] = np.concatenate((ex[key], value))
    return ex, pair


def stage_one(task):
    frozen, pose, work, person, mount, config = task
    imports()
    from data import sha256

    name = f'{person}-{mount}.npz'
    ex, pair = recording(frozen, pose, person, mount, config, background=True)
    dest = work / 'examples' / name
    np.savez(dest, **ex)
    arrays = {f'{k}{h}': v for h, s in enumerate(pair) for k, v in vars(s).items()}
    np.savez(work / 'dense' / name, **arrays, frozen_sha256=sha256(dest))
    mapped = (ex['kind'] == 0) & (ex['label'] >= 0)
    negative = (ex['kind'] == 0) & (ex['label'] < 0)
    return name, np.array([(ex['valid'] & mask).sum() for mask in (mapped, negative, ex['kind'] == 1)])


def stage(args, config=BASE):
    for name in ('examples', 'dense'):
        (args.work / name).mkdir(parents=True, exist_ok=True)
    for name in ('layout.json', 'splits.json'):
        shutil.copyfile(args.frozen / 'examples' / name, args.work / 'examples' / name)
    people = json.loads((args.work / 'examples/splits.json').read_text())['train']
    tasks = ((args.frozen, args.poses, args.work, p, m, config) for p in people for m in (0, 1))
    with ProcessPoolExecutor(args.jobs) as workers:
        counts = np.zeros(3, dtype=np.int64)
        for name, row in workers.map(stage_one, tasks):
            counts += row
            print('staged', config.slug(), name, flush=True)
    inventory = dict(zip(('mapped', 'noncanonical', 'background'), map(int, counts), strict=True))
    write_json(args.work / 'stage.json', dict(config=config.slug(), validTrainWindows=inventory))
    return bool(np.all(counts > 0))


@lru_cache(maxsize=1)
def encoder_at(path):
    imports()
    from runtime import Int8Joint
    return Int8Joint(path)


def score_one(task):
    frozen, poses, weights, person, mount, config = task
    imports()
    from evaluate import encoded_stream, emitted, personal, pool_events, quick_counts
    from score import score_stream

    layout = json.loads((frozen / 'examples/layout.json').read_text())
    ex, streams = recording(frozen, poses, person, mount, config)
    pieces = []
    if weights is not None:
        encoder = encoder_at(weights)
        head = personal(encoder, ex, layout, 3)
        # Archive-defined Lane E maximum-F1 operating point, fixed for every design.
        policy = (6.0, True, 0.85, 0.040)
        for hand, stream in enumerate(streams):
            raw = encoded_stream(encoder, stream, hand, float(ex['duration']) / 2)
            if raw is not None:
                pieces.extend(arr for _, arr in emitted(raw, hand, head, [policy]))
    output = pool_events(pieces)
    aggregate = score_stream(ex, layout, person, *output)['all']
    keys = ('exact', 'keys', 'valid', 'sameFingerWrong', 'abstain', 'negativeKeys', 'negative', 'extra')
    counts = {key: int(aggregate[key]) for key in keys}
    emissions = counts['keys'] - counts['abstain'] + counts['negativeKeys'] + counts['extra']
    if not np.array_equal(quick_counts(ex, output), [counts['exact'], counts['keys'], emissions, counts['extra']]):
        raise ValueError('canonical scorer disagrees with fast one-to-one stream matching')
    return person, mount, counts


def summarize(counts):
    # Both mounts of a person are an indivisible cluster; use paired bootstrap
    # draws across configurations, keeping the pooled contact denominator.
    people = sorted({person for person, _, _ in counts})
    if len(people) != 6 or len({(p, m) for p, m, _ in counts}) != 12:
        raise ValueError('expected six held-out participants and both mounts')
    by_person = {p: {k: sum(c[k] for person, _, c in counts if person == p)
                     for k in counts[0][2]} for p in people}
    total = {k: sum(c[k] for c in by_person.values()) for k in counts[0][2]}
    if (total['keys'], total['negative']) != (3162, 3600):
        raise ValueError('unexpected held-out contact denominators')
    rng = np.random.default_rng(4271)
    draws = rng.integers(len(people), size=(10000, len(people)))
    denominator = np.array([by_person[p]['keys'] for p in people])[draws].sum(1)
    ci = {}
    for field in ('exact', 'sameFingerWrong'):
        values = np.array([by_person[p][field] for p in people])[draws].sum(1) / denominator
        ci[field] = np.quantile(values, [.025,.975]).tolist()
    return dict(counts=total, participantCounts=by_person, participantBootstrap95=ci)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def provenance(args):
    root = Path(__file__).resolve().parent
    e = root.parent
    files = [root / 'prepare.py', root / 'render.py', Path(os.environ['IK_SWEEP_RENDERER']),
             args.frozen / 'MANIFEST.json', e / 'session-score.py',
             *(e / 'joint' / (name + '.py') for name in
               ('data', 'evaluate', 'model', 'runtime', 'score', 'stream', 'train'))]
    poses = {p.stem: digest(p) for p in sorted(args.poses.glob('*.npz'))}
    if len(poses) != 30:
        raise ValueError('expected optical arrays for all frozen participants')
    hashes = {p.name: digest(p) for p in files}
    hashes['privatePoseInventory'] = hashlib.sha256(json.dumps(poses, sort_keys=True).encode()).hexdigest()
    return hashes


def designs():
    return [Config(profile, site, ref, hz) for profile, rates in RATES.items()
            for site, ref, hz in itertools.product(PLACEMENTS, REFERENCES, rates)]


def validation_choice(directory):
    candidates = {}
    seen = set()
    for path in sorted(directory.glob('*_r3109_m1703.json')):
        record = json.loads(path.read_text())
        cfg = Config(**record['config'])
        if cfg in seen or (record['renderSeed'], record['modelSeed']) != (3109, 1703):
            raise ValueError('repeated configuration or wrong seed')
        seen.add(cfg)
        if 6 * 207 * cfg.rate <= 400_000:
            val = record['splits']['val']['all']
            if val['mapped'] != 2606:
                raise ValueError('unexpected held-out validation denominator')
            candidates[cfg] = (val['exact'], val['negativeEmits'])
    if seen != set(designs()) or len(candidates) != 48:
        raise ValueError('selection requires the complete 72-configuration primary grid')
    winner = min(candidates, key=lambda c: (-candidates[c][0], candidates[c][1], c.slug()))
    proof = dict(config=winner.slug(), validationExact=candidates[winner][0], validationMapped=2606,
                 validationNegativeEmits=candidates[winner][1], primaryRenderSeed=3109,
                 primaryModelSeed=1703, eligibleConfigurations=len(candidates))
    return winner, proof


def evaluate_case(args, cfg, weights, fit_label):
    people = json.loads((args.frozen / 'examples/splits.json').read_text())['test']
    with ProcessPoolExecutor(args.jobs) as workers:
        tasks = ((args.frozen, args.poses, weights, p, m, cfg) for p in people for m in (0, 1))
        result = summarize(list(workers.map(score_one, tasks)))
    result['encoderSha256'] = digest(weights) if weights is not None else None
    result['fit'] = fit_label if weights is not None else 'no usable training windows'
    return result


def fit_case(args, cfg):
    can_fit = stage(args, cfg)
    weights = None
    if can_fit:
        # Each Lane E fit sets PyTorch inter-op parallelism once per interpreter.
        for phase in ('warm', 'dense'):
            subprocess.run([sys.executable, __file__, phase, '--frozen', str(args.frozen),
                            '--poses', str(args.poses), '--work', str(args.work)], check=True)
        weights = args.work / 'joint.npz'
    result = evaluate_case(args, cfg, weights, 'configuration-specific')
    result['validTrainWindows'] = json.loads((args.work / 'stage.json').read_text())['validTrainWindows']
    return result


def scratch_case(args, cfg):
    with TemporaryDirectory(dir=args.work / 'grid-scratch', prefix=cfg.slug() + '-') as tmp:
        sub = argparse.Namespace(**vars(args))
        sub.work = Path(tmp)
        return cfg.slug(), fit_case(sub, cfg)


def full_matched(args):
    report = json.loads((args.work / 'joint-matched.json').read_text())
    selected = json.loads((args.work / 'joint-selected.json').read_text())
    if (report['sourceHashes'] != selected['sourceHashes'] or report['sourceHashes'] != provenance(args)
            or digest(args.work / 'joint.npz') != report['baselineEncoderSha256']):
        raise ValueError('cannot reuse results across different inputs')
    report['configurations'].update(selected['configurations'])
    for slug, row in report['configurations'].items():
        training_root = args.work if slug == BASE.slug() else args.work / 'matched' / slug
        stagefile = training_root / 'stage.json'
        if stagefile.exists():
            row['validTrainWindows'] = json.loads(stagefile.read_text())['validTrainWindows']
        else:
            # A stand-alone stage created with Lane E can predate stage.json.
            nums = np.zeros(3, dtype=int)
            inputs = sorted((training_root / 'examples').glob('*.npz'))
            if len(inputs) != 40:
                raise ValueError('incomplete cached training examples')
            for src in inputs:
                with np.load(src) as ex:
                    kind, valid, labels = ex['kind'], ex['valid'], ex['label']
                    nums += [(valid & (kind == 0) & (labels >= 0)).sum(),
                             (valid & (kind == 0) & (labels < 0)).sum(), (valid & (kind == 1)).sum()]
            row['validTrainWindows'] = dict(zip(('mapped', 'noncanonical', 'background'), map(int, nums)))
    dest = args.work / 'joint-full-matched.json'
    if dest.exists():
        previous = json.loads(dest.read_text())
        if {k:v for k,v in previous.items() if k != 'configurations'} != {k:v for k,v in report.items() if k != 'configurations'}:
            raise ValueError('cannot resume a different joint hardware run')
        report['configurations'].update(previous['configurations'])
    write_json(dest, report)
    (args.work / 'grid-scratch').mkdir(exist_ok=True)
    tiers = (1, 2, 0)
    pending = sorted((c for c in designs() if c.slug() not in report['configurations']),
                     key=lambda c: (tiers.index(RATES[c.profile].index(c.rate)), c.slug()))
    with ProcessPoolExecutor(args.parallel_configs) as workers:
        futures = {workers.submit(scratch_case, args, c): c for c in pending}
        failures = []
        for future in as_completed(futures):
            try:
                slug, result = future.result()
            except Exception as exc:
                slug = futures[future].slug()
                failures.append(slug)
                print('failed joint configuration', slug, repr(exc), flush=True)
                continue
            report['configurations'][slug] = result
            write_json(dest, report)
            print('full matched', len(report['configurations']), slug, result['counts'], flush=True)
        if failures:
            raise RuntimeError('unfinished joint configurations: ' + ', '.join(failures))


def score(args, matching=False, factorial=False, selected=False):
    baseline = args.work / 'joint.npz'
    report = dict(baselineEncoderSha256=digest(baseline), trainSeed=63183, renderSeed=RENDER_SEED,
                  bootstrapSeed=4271, bootstrapDraws=10000, shots=3,
                  trainingUpdates={'sparse': 1800, 'dense': 3600},
                  policy=dict(weight=6.0, onlySupported=True, threshold=.85, refractorySeconds=.04),
                  sourceHashes=provenance(args), configurations={})
    configs = list(OFAT)
    if factorial:
        configs = list(dict.fromkeys([*configs, *designs()]))
    filename = 'joint-matched.json' if matching else ('joint-factorial.json' if factorial else 'joint-results.json')
    if selected:
        choice, report['validationChoice'] = validation_choice(args.primary)
        filename = 'joint-selected.json'
        if choice in OFAT:
            matched = json.loads((args.work / 'joint-matched.json').read_text())
            report['configurations'][choice.slug()] = matched['configurations'][choice.slug()]
            write_json(args.work / filename, report)
            return
        configs = [choice]
    dest = args.work / filename
    for cfg in configs:
        if matching and cfg != BASE:
            sub = argparse.Namespace(**vars(args))
            sub.work = args.work / 'matched' / cfg.slug()
            result = fit_case(sub, cfg)
        else:
            result = evaluate_case(args, cfg, baseline, 'configuration-specific' if matching else 'baseline transfer')
        report['configurations'][cfg.slug()] = result
        write_json(dest, report)
        print(cfg.slug(), result['counts'], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('stage', 'warm', 'dense', 'score', 'matched', 'factorial', 'selected', 'full-matched'))
    p.add_argument('--frozen', required=True, type=Path)
    p.add_argument('--poses', required=True, type=Path)
    p.add_argument('--work', required=True, type=Path)
    p.add_argument('--jobs', default=2, type=int)
    p.add_argument('--parallel-configs', type=int, default=4)
    p.add_argument('--primary', type=Path, help='complete primary results directory for the validation-chosen follow-up')
    args = p.parse_args()
    if args.action == 'selected' and args.primary is None:
        p.error('--primary is required for validation selection')
    work = args.work.resolve()
    sources = [args.frozen.resolve(), args.poses.resolve(), Path(__file__).resolve().parents[2]]
    if any(work.is_relative_to(source) or source.is_relative_to(work) for source in sources):
        p.error('use a separate private scratch directory for generated joint data')
    if args.action in ('stage', 'score', 'matched', 'factorial', 'selected', 'full-matched'):
        verify.verify(args.frozen)
    if args.action == 'stage':
        stage(args)
    elif args.action == 'full-matched':
        full_matched(args)
    elif args.action in ('warm','dense'):
        imports()
        from train import fit as fit_e
        warm = args.action == 'warm'
        evidence = fit_e(args.work, args.work / ('warm.pt' if warm else 'joint.npz'), warmup=warm)
        write_json(args.work / f'{args.action}-fit.json', evidence)
    else:
        score(args, matching=args.action in ('matched', 'selected'), factorial=args.action == 'factorial',
              selected=args.action == 'selected')


if __name__ == '__main__':
    main()
