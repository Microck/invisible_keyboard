"""Keep the 179 base descriptors and compress extra temporal coefficients on train only."""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.decomposition import PCA

from verify import REPO


RUNGS = ('R4', 'R5', 'R6')
BASE = 179


def project(split_path, base, shapes, out):
    if out.resolve().is_relative_to(REPO) or out.resolve() in (base.resolve(), shapes.resolve()):
        raise ValueError('use a separate private directory')
    out.mkdir(parents=True, exist_ok=True)
    split = json.loads(split_path.read_text())
    fits = {}
    for rung in RUNGS:
        fit_rows = []
        for person in split['train']:
            for mount in (0, 1):
                with np.load(shapes / f'{person}-{mount}.npz') as ex:
                    full = ex[rung]
                    extra = full[np.isfinite(full).all(1), BASE:]
                    if len(extra):
                        ids = np.linspace(0, len(extra)-1, min(384, len(extra)), dtype=int)
                        fit_rows.append(extra[ids])
        matrix = np.concatenate(fit_rows)
        lo, center, hi = np.percentile(matrix, [16, 50, 84], axis=0).astype('f')
        scale = np.maximum.reduce(((hi-lo)/2, matrix.std(0)*.1, np.full_like(center, 1e-7)))
        pca = PCA(n_components=64, svd_solver='randomized', random_state=761)
        pca.fit(np.clip((matrix-center)/scale, -20, 20))
        fits[rung] = center, scale, pca
    for group in split.values():
        for person in group:
            for mount in (0, 1):
                name = f'{person}-{mount}.npz'
                with np.load(shapes / name) as full, np.load(base / name) as old:
                    if str(old['frozen_sha256']) != str(full['frozen_sha256']):
                        raise ValueError(f'frozen source mismatch in {name}')
                    fields = {'frozen_sha256': old['frozen_sha256']}
                    for rung, (center, scale, pca) in fits.items():
                        x = full[rung]
                        base_features = old[rung]
                        valid = np.isfinite(x).all(axis=1)
                        if not np.array_equal(base_features, x[:, :BASE], equal_nan=True):
                            raise ValueError(f'base descriptor mismatch in {name} {rung}')
                        if not np.array_equal(np.isfinite(base_features).all(1), valid):
                            raise ValueError(f'coverage mismatch in {name} {rung}')
                        compressed = np.full((len(x), 64), np.nan, np.float32)
                        if valid.any():
                            compressed[valid] = pca.transform(np.clip((x[valid, BASE:]-center)/scale, -20, 20))
                        fields[rung] = np.column_stack((base_features, compressed))
                    np.savez(out / name, **fields)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('split_path', 'base', 'shapes', 'out'):
        parser.add_argument(name, type=Path)
    project(**vars(parser.parse_args()))
