"""Bind per-rung descriptors to their common frozen oracle contact rows."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from verify import REPO, sha


def combine(examples, poses, sensors, out):
    if out.resolve().is_relative_to(REPO) or out.resolve() in {p.resolve() for p in (examples, poses, sensors)}:
        raise ValueError('use a separate private output directory')
    out.mkdir(parents=True, exist_ok=True)
    split = json.loads((examples / 'splits.json').read_text())
    for people in split.values():
        for person in people:
            for mount in (0, 1):
                name = f'{person}-{mount}.npz'
                digest = sha(examples / name)
                with np.load(examples / name, allow_pickle=False) as ex:
                    rows = (ex['kind'] == 0).sum()
                with TemporaryDirectory(dir=out) as tmp:
                    fields = {}
                    for directory, rungs in ((poses, ('R1', 'R2', 'R3')), (sensors, ('R4', 'R5', 'R6'))):
                        with np.load(directory / name, allow_pickle=False) as source:
                            if str(source['frozen_sha256']) != digest:
                                raise ValueError(f'stale {directory / name}')
                            if directory == poses and int(source.get('frames_early', 0)) != 0:
                                raise ValueError(f'lagged control substituted for contact pose in {name}')
                            for rung in rungs:
                                data = source[rung]
                                if data.ndim != 2 or len(data) != rows:
                                    raise ValueError(f'{name}: {rung} contact row mismatch')
                                fields[rung] = data
                    temp = Path(tmp) / name
                    np.savez(temp, **fields, frozen_sha256=digest)
                    temp.replace(out / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('examples', 'poses', 'sensors', 'out'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    combine(**vars(args))
