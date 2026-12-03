"""Fit the timing of a peak against the shoulders of the same physical movement."""

import json
import math
from time import monotonic

import numpy as np
import torch
import torch.nn.functional as F

from archive import PARAMETERS, admit, digest
from pretrain import JointNet, SEED, export, start_from_export
from data import load_streams, nearest
from temporal import LONG, LongHistory

STEPS = 3600


class TimedSampler:
    def __init__(self, root, people, wide):
        self.rng = np.random.default_rng(SEED + 7)
        self.streams = []
        pools = [[], [], [], []]
        pairs = []
        for person in people:
            for mount in (0, 1):
                name = f"{person}-{mount}.npz"
                path = root / "joint/examples" / name
                with np.load(path) as f:
                    times, kind, side, labels = (f[k] for k in ("time", "kind", "hand", "label"))
                for h, s in enumerate(load_streams(root / "joint/dense" / name, path)):
                    sid = len(self.streams)
                    self.streams.append(LongHistory(s) if wide else s)
                    mask = (kind == 0) & (side == h)
                    # The next 5 ms receipt confirms this peak and enters the scorer.
                    t, y = times[mask] + .007, labels[mask]
                    dist = nearest(s.time, np.sort(t))
                    center = np.searchsorted(s.time, t, side="right") - 1
                    ok = (center >= 15) & s.valid[center] & (t - s.time[center] <= .006)
                    center, y = center[ok], y[ok]
                    def append(pool, ends, target):
                        pool.append(np.column_stack((np.full(len(ends), sid), ends,
                                                     np.broadcast_to(target, ends.shape))).astype("i4"))
                    for j, mapped in enumerate((True, False)):
                        keep = (y >= 0) == mapped
                        append(pools[j], center[keep], y[keep])
                    for j, mask in enumerate(((dist >= .018) & (dist <= .075), dist > .075)):
                        append(pools[j + 2], np.flatnonzero(s.valid & mask), -1)
                    pos, target = center[y >= 0], y[y >= 0]
                    for shift in (-6, -4, 4, 6):
                        other = pos + shift
                        ok = (other >= 15) & (other < len(s.time))
                        p, o, labels_ = pos[ok], other[ok], target[ok]
                        ok = s.valid[o] & (abs(s.time[o] - s.time[p]) < .036) & (dist[o] > .014)
                        pairs.append(np.column_stack((np.full(ok.sum(), sid), p[ok], labels_[ok], o[ok])).astype("i4"))
        self.pools = [np.concatenate(p) for p in pools]
        self.pairs = np.concatenate(pairs)

    def raw(self, rows):
        x = np.empty((len(rows), 16, 6, 6), dtype=np.int16)
        for s in np.unique(rows[:, 0]):
            mask = rows[:, 0] == s
            x[mask] = self.streams[s].windows(rows[mask, 1])
        return x

    def batch(self, factor=1):
        rows = np.concatenate([p[self.rng.integers(len(p), size=n * factor)]
                               for p, n in zip(self.pools, (96, 24, 48, 24))])
        return self.raw(rows), rows[:, 0] % 2, rows[:, 2]

    def shoulders(self):
        p = self.pairs[self.rng.integers(len(self.pairs), size=48)]
        return self.raw(p), self.raw(p[:, [0, 3]]), p[:, 0] % 2, p[:, 2]


def fit_timing(root, output, treatment):
    start = monotonic()
    people = admit(root, "train")
    sampler = TimedSampler(root, people, treatment in LONG)
    sample, _, _ = sampler.batch(20)
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    layout = json.loads((root / "joint/examples/layout.json").read_bytes())
    model = JointNet(layout, sample)
    if sum(p.numel() for p in model.parameters()) != PARAMETERS:
        raise ValueError("encoder no longer fits the registered parameter budget")
    start_from_export(model, root / "model/joint.bin")
    opt = torch.optim.AdamW(model.parameters(), lr=.0006, weight_decay=.001)
    rng = np.random.default_rng(SEED + 2)
    for step in range(STEPS):
        x, h, y = sampler.batch()
        if treatment == "long-augmented":
            # Jitter in the uniformly sampled 80 ms reference experiment includes
            # warp and lever arm. Here the 16 inputs have different spacings; use
            # axis/noise/bias transformations only, without pretending they are 5 ms apart.
            x = augment_spaced(x, rng)
        y = torch.from_numpy(y).long()
        mapped = y >= 0
        tap, slots, _ = model(torch.from_numpy(x), torch.from_numpy(h))
        loss = F.binary_cross_entropy_with_logits(tap, mapped.float()) + F.cross_entropy(slots[mapped], y[mapped])
        if step % 2 == 0:
            center, shoulder, h, key = sampler.shoulders()
            tt, logits, _ = model(torch.from_numpy(np.concatenate([center, shoulder])), torch.from_numpy(np.tile(h, 2)))
            k = torch.from_numpy(np.tile(key, 2)).long()
            score = F.logsigmoid(tt) + F.log_softmax(logits, dim=1)[torch.arange(len(k)), k]
            positive, other = score.chunk(2)
            loss += 0.6 * F.softplus(1 + other - positive).mean()
        opt.param_groups[0]["lr"] = .00006 + .00054 * (1 + math.cos(math.pi * step / STEPS)) / 2
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=4)
        opt.step()
        if step % 900 == 0:
            print(treatment, step, float(loss.detach()), flush=True)
    export(model, sample, output)
    return dict(treatment=treatment, sha256=digest(output), exportBytes=output.stat().st_size,
                parameters=PARAMETERS, steps=STEPS, batch=192, trainPeople=len(people),
                seconds=round(monotonic() - start, 2), seed=SEED)


def augment_spaced(x, rng):
    # A true fixed remount rotation must be the same at every time step and
    # must rotate both triads together. A random signed axis angle is a rotation.
    n = len(x)
    angle = rng.uniform(-np.pi / 18, np.pi / 18, (n, 1, 6, 1)).astype("f")
    axis = rng.normal(size=(n, 1, 6, 3)).astype("f")
    axis /= np.maximum(np.linalg.norm(axis, axis=-1, keepdims=True), 1e-8)
    x = x.astype("f")
    for signal, noise, bias in ((x[..., :3], 5, 80), (x[..., 3:], 1, 20)):
        signal[:] = (np.cos(angle) * signal + np.sin(angle) * np.cross(axis, signal)
                     + (1 - np.cos(angle)) * (axis * signal).sum(-1, keepdims=True) * axis)
        signal += rng.uniform(-bias, bias, (n, 1, 6, 3)).astype("f")
        signal += rng.standard_normal(signal.shape, dtype=np.float32) * noise
    return np.rint(x).clip(-32768, 32767).astype("i2")
