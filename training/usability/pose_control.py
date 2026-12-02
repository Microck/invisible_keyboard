"""Render both test mounts, compare label manipulations, then attach independent scoring truth."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np


REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'training'))
from captures import read_capture

GEOMETRY = ('time.bin', 'L.bin', 'R.bin')


def sha(path):
    with path.open('rb') as src:
        return file_digest(src, 'sha256').hexdigest()


def run_mount(task):
    person, mount, frozen, library, hashes, lib_sha, destination = task
    stem = f'{person}-{mount}'
    source = library / person
    for name in (*GEOMETRY, 'presses.json', 'quiet.json'):
        if sha(source / name) != hashes[f'{person}/{name}']:
            raise ValueError(f'optical hash mismatch for {person}/{name}')
    with np.load(frozen / 'examples' / (stem + '.npz'), allow_pickle=False) as ex:
        surface, profile = str(ex['surface']), str(ex['profile'])
        if str(ex['library']) != lib_sha:
            raise ValueError(f'optical identity for {stem} differs from frozen recording')
    if (destination / stem).exists():
        raise FileExistsError(destination / stem)
    presses = json.loads((source / 'presses.json').read_text())
    with TemporaryDirectory(dir=destination) as scratch:
        scratch = Path(scratch)
        changed = scratch / 'sessions-v1' / person
        changed.mkdir(parents=True)
        for name in GEOMETRY:
            (changed / name).symlink_to(source / name)
        # Clear all annotation rows on reference mounts. On alternates exchange
        # the keys/actors among times, and shift every row/time as a second test.
        tampered = [] if mount == 0 else [
            {**press, 'actor': presses[i-1]['actor'], 'symbol': presses[i-1]['symbol'],
             'row': press['row'] + 1, 'time': press['time'] + 0.5}
            for i, press in enumerate(presses)
        ]
        if tampered == presses:
            raise ValueError('control did not change the event annotations')
        (changed / 'presses.json').write_text(json.dumps(tampered))
        (changed / 'quiet.json').write_text('{"L": [], "R": []}')
        changed_hashes = {**hashes, **{f'{person}/{n}': sha(changed / n)
                                      for n in ('presses.json', 'quiet.json')}}
        (changed.parent / 'sha256.json').write_text(json.dumps(changed_hashes))
        original, other = scratch / 'original', scratch / 'other'
        for cache, out in ((library.parent, original), (scratch, other)):
            subprocess.run(['node', REPO / 'twin/cli.mjs', 'replay-session', '--participant', person,
                            '--mount', str(2 * int(person) + mount), '--boot-instance', 'hwt-v3-' + stem,
                            '--profile', REPO / 'twin/profiles' / (profile.lower() + '.json'),
                            '--surface', surface, '--out', out],
                           env={**os.environ, 'TWIN_MOCAP_DIR': str(cache)}, check=True)
        records = read_capture(original)
        if not len(records) or not np.array_equal(records, read_capture(other)):
            raise ValueError(f'annotation changes affected sensor bytes for {stem}')
        frames = {side: int((records['source'] == i).sum()) for i, side in enumerate('LR')}
        receipt = dict(frames=frames, admittedRecordsSha256=sha256(records.tobytes()).hexdigest(),
                       truthMutation='cleared' if mount == 0 else 'shifted and permuted',
                       firmwareSha256=sha(Path(os.environ['TWIN_FIRMWARE'])), librarySha256=lib_sha)
        (original / 'control.json').write_text(json.dumps(receipt, indent=2))
        for duplicate in ('frames.ndjson', 'left.cobs', 'right.cobs'):
            (original / duplicate).unlink()
        original.rename(destination / stem)
        print(stem, frames, receipt['truthMutation'], 'byte-identical', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('frozen', 'library', 'destination'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    frozen, library, dest = (p.resolve() for p in (args.frozen, args.library, args.destination))
    if any(p.is_relative_to(REPO) for p in (frozen, library, dest)):
        parser.error('keep licensed inputs and tapes outside the checkout')
    dest.mkdir(parents=True, exist_ok=True)
    sources = json.loads((REPO / 'training/evidence/recorded-session/sources.json').read_text())
    lib_sha = sha(library / 'sha256.json')
    if lib_sha != sources['sha256']['library']:
        raise ValueError('expected original optical library digest')
    hashes = json.loads((library / 'sha256.json').read_text())
    tasks = [(p, m, frozen, library, hashes, lib_sha, dest)
             for p in sources['splits']['test'] for m in (0, 1)]
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(run_mount, tasks))
