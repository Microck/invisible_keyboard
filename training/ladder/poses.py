"""Read private optical landmarks at the frozen oracle contacts for rungs 1 to 3."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


REPO = Path(__file__).resolve().parents[2]
MASK32 = (1 << 32) - 1
MOUNTS_PER_HAND = 6


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def dorsal_offsets(seed):
    """The x/y mount placements drawn by twin/motion.mjs random(seed).signed()."""
    state = seed

    def signed():
        nonlocal state
        state = (state + 0x6D2B79F5) & MASK32
        n = ((state ^ (state >> 15)) * (1 | state)) & MASK32
        n ^= (n + ((n ^ (n >> 7)) * (61 | n))) & MASK32
        n ^= n >> 14
        # JS bitwise xor returns a signed int32, shifted by half a unit here.
        if n >= 1 << 31:
            n -= 1 << 32
        return (n + 0.5) / (1 << 31)

    offsets = []
    for _side in range(2):
        for _board in range(MOUNTS_PER_HAND):
            x, y = 0.25 * signed(), 0.25 * signed()
        offsets.append(np.array([x, y, 2.8]))
    return offsets


def unit(v):
    norm = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.divide(v, norm, out=np.full_like(v, np.nan), where=norm > 0)


def dorsal_frame(points, offset):
    """Dorsal die center in world mm, followed by the axes as rows."""
    wrist, middle = points[:, 0], points[:, 7]
    palm = unit(middle - wrist)
    up = unit(np.cross(palm, points[:, 4] - points[:, 13]))
    up *= np.where(up[:, 2:3] < 0, -1.0, 1.0)
    across = np.cross(palm, up)
    origin = (wrist + middle) * 0.5 + 7.0 * up
    origin += offset[0] * across + offset[1] * palm + offset[2] * up
    # mountBoard commissions carrier +X distal, +Y opposite the first
    # anatomical basis axis, +Z dorsal, for both finger and dorsal boards.
    dorsal = np.stack((palm, -across, up), axis=1)
    return origin, dorsal


def observables(points, offset):
    """Generate all five digits' optical observables without any annotations.

    points is (frame, 16 landmarks, xyz) in optical millimetres after the
    session library's label-independent segment smoothing. Rotation matrices
    have the individual coordinate axes as their rows.
    """
    origin, dorsal = dorsal_frame(points, offset)
    tips = points[:, 3::3]
    relative = np.einsum('nkj,ndj->ndk', dorsal, tips - origin[:, None])

    distal = unit(points[:, 2::3] - points[:, 1::3])
    # As in the twin, yaw and pitch follow the observed link and roll is zero.
    # atan2(0, 0) is defined by the twin for a perfectly vertical link.
    yaw = np.arctan2(distal[..., 0], distal[..., 1])
    lateral = np.stack((np.cos(yaw), -np.sin(yaw), np.zeros_like(yaw)), axis=-1)
    axes = np.stack((distal, -lateral, np.cross(lateral, distal)), axis=2)
    rotations = np.einsum('ndaj,nbj->ndab', axes, dorsal)
    return tips, relative, rotations


ANCHORS = ('dorsal_contact_xy', 'fingertip_start_xy', 'dorsal_start_xy')


def reach_anchors(points, clock, run_id, rows, hand, finger, offsets):
    """External XY observations used to quantify the price of unknown position."""
    anchors = {k: np.full((len(rows), 2), np.nan, np.float32) for k in ANCHORS}
    start = clock[rows] - .2
    available = np.searchsorted(clock, start, side='right') - 1
    # The centered five-frame smoother reads two future optical rows. Its latest
    # contributing row must have been available by press minus 200 ms.
    observed = np.maximum(0, available - 2)
    past = np.maximum(0, available - 4)
    valid_start = ((available >= 4) & (start - clock[available.clip(0)] < .008)
                   & (run_id[past] == run_id[rows]))
    for side in (0, 1):
        ids = np.flatnonzero(hand == side)
        frame = points[side][rows[ids]].astype(float)
        anchors['dorsal_contact_xy'][ids] = dorsal_frame(frame, offsets[side])[0][:, :2]
        ids = np.flatnonzero((hand == side) & valid_start)
        frame = points[side][observed[ids]].astype(float)
        anchors['dorsal_start_xy'][ids] = dorsal_frame(frame, offsets[side])[0][:, :2]
        all_tips = frame[:, 3::3, :2]
        anchors['fingertip_start_xy'][ids] = all_tips[np.arange(len(ids)), finger[ids]]
    return anchors


def extract_person(examples, library, out, person, manifest, library_sha, frames_early, anchors):
    def checked(name):
        key = f'{person}/{name}'
        path = library / key
        if sha256(path) != manifest[key]:
            raise ValueError(f'optical SHA-256 mismatch for {key}')
        return path

    clock = np.fromfile(checked('time.bin'), '<f8')
    if not np.all(np.diff(clock) > 0):
        raise ValueError(f'non-monotone optical clock for {person}')
    # A shifted pose control cannot cross a recording discontinuity.
    run_id = np.r_[0, np.cumsum(np.diff(clock) >= 0.008)]
    points = [np.memmap(checked(f'{side}.bin'), '<f4', mode='r').reshape(-1, 16, 3)
              for side in 'LR']
    if any(len(p) != len(clock) for p in points):
        raise ValueError(f'landmark/clock mismatch for {person}')
    # Only time and acting marker are used for this cross-source alignment audit.
    # No key, including the physical key stored in the source, enters features.
    source = json.loads(checked('presses.json').read_text())
    actors = {p['row']: p['actor'] for p in source}
    for condition in (0, 1):
        path = examples / f'{person}-{condition}.npz'
        with np.load(path, allow_pickle=False) as frozen:
            if str(frozen['library']) != library_sha:
                raise ValueError(f'optical library differs from frozen {path.name}')
            select = frozen['kind'] == 0
            times = frozen['time'][select]
            hand = frozen['hand'][select]
            finger = frozen['finger'][select]
        if not np.all((hand >= 0) & (hand < 2) & (finger >= 0) & (finger < 5)):
            raise ValueError(f'invalid frozen oracle routing for {path.name}')
        rows = np.searchsorted(clock, times)
        if np.any(rows >= len(clock)) or not np.array_equal(clock[rows], times):
            raise ValueError(f'oracle timestamp has no exact optical row in {path.name}')
        if any(actors.get(int(row)) != f'Hands_{"LR"[h]}_{"TIMRL"[f]}4'
               for row, h, f in zip(rows, hand, finger)):
            raise ValueError(f'oracle acting marker differs across sources for {path.name}')
        pose_rows = np.maximum(0, rows - frames_early)
        aligned = (rows >= frames_early) & (run_id[rows] == run_id[pose_rows])
        measures = {f'R{i}': np.full((len(times), size), np.nan, np.float32)
                    for i, size in ((1, 3), (2, 3), (3, 45))}
        offsets = dorsal_offsets(2 * int(person) + condition)
        for side in (0, 1):
            ids = np.flatnonzero((hand == side) & aligned)
            tips, relative, rotations = observables(points[side][pose_rows[ids]].astype(float), offsets[side])
            # Apply the permitted oracle finger only after generating all candidates.
            actor = np.arange(len(ids)), finger[ids]
            measures['R1'][ids] = tips[actor]
            measures['R2'][ids] = relative[actor]
            measures['R3'][ids] = rotations.reshape(len(ids), 45)
        if anchors:
            measures.update(reach_anchors(points, clock, run_id, rows, hand, finger, offsets))
        with TemporaryDirectory(dir=out) as tmp:
            dest = Path(tmp) / path.name
            np.savez_compressed(dest, **measures, optical_sha256=library_sha,
                                frozen_sha256=sha256(path), frames_early=frames_early)
            dest.replace(out / path.name)
        print(path.name, {k: int(np.isfinite(x).all(1).sum()) for k, x in measures.items()}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('examples', type=Path, help='frozen examples directory')
    parser.add_argument('library', type=Path, help='private sessions-v1 directory')
    parser.add_argument('out', type=Path, help='private directory for optical sidecars')
    parser.add_argument('--split', choices=('train', 'val', 'test'), action='append')
    parser.add_argument('--frames-early', type=int, default=0,
                        help='timing control: observe poses this many optical rows before the press')
    parser.add_argument('--anchors', action='store_true', help='include three external XY oracle controls')
    args = parser.parse_args()
    if args.anchors and args.frames_early:
        parser.error('anchor controls require contact-aligned geometry')
    if args.frames_early < 0:
        parser.error('--frames-early must be nonnegative')
    if (args.out.resolve().is_relative_to(REPO)
            or args.out.resolve() in (args.examples.resolve(), args.library.resolve())):
        raise ValueError('optical sidecars require their own private directory outside the checkout')
    args.out.mkdir(parents=True, exist_ok=True)
    manifest_path = args.library / 'sha256.json'
    manifest = json.loads(manifest_path.read_text())
    library_sha = sha256(manifest_path)
    splits = json.loads((args.examples / 'splits.json').read_text())
    for split in args.split or splits:
        for person in splits[split]:
            extract_person(args.examples, args.library, args.out, person, manifest, library_sha,
                           args.frames_early, args.anchors)


if __name__ == '__main__':
    main()
