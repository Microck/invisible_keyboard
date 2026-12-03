"""Authenticate the frozen input inventory and, optionally, the rebuilt optical library."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'training'))
from frozen import verify as verify_release


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(root, archive=None, library=None):
    verified = verify_release(root)
    manifest = json.loads((root / 'MANIFEST.json').read_text())
    sources = json.loads((REPO / 'training/evidence/recorded-session/sources.json').read_text())
    split = json.loads((root / 'examples/splits.json').read_text())
    if split != sources['splits'] or [len(split[s]) for s in ('train', 'val', 'test')] != [20, 4, 6]:
        raise ValueError('unexpected frozen split')
    evidence = dict(manifest_sha256=verified['manifestSha256'], payloads_verified=verified['files'], split=split,
                    layout_sha256=manifest['files']['examples/layout.json'])
    original = sources['sha256']
    if archive:
        digest = sha(archive)
        if digest != original['Motion Capture.zip']:
            raise ValueError('optical archive SHA-256 mismatch')
        evidence['archive_sha256'] = digest
    if library:
        digest = sha(library / 'sha256.json')
        if digest != original['library']:
            raise ValueError('optical library SHA-256 mismatch')
        items = json.loads((library / 'sha256.json').read_text())
        for name, expected in items.items():
            if sha(library / name) != expected:
                raise ValueError(f'optical component SHA-256 mismatch: {name}')
        evidence.update(library_sha256=digest, library_files_verified=len(items))
    return evidence


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frozen', type=Path)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--library', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.frozen, args.archive, args.library), indent=2))
