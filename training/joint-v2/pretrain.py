"""Fit two matched continuations of the released, training-only v3 joint encoder."""

import argparse
import json
import math
from pathlib import Path
import sys
from time import monotonic

import numpy as np
import torch
import torch.nn.functional as F

from archive import PARAMETERS, admit, digest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "joint"))
from data import TrainingSampler
from model import JointNet, export
from runtime import LAYER_NAMES
from train import BATCH_SIZE, Episodes, SEED

UPDATES = 2400


def augment(x, rng):
    """Perturb a random subset; every transformed value uses this window's past."""
    take = rng.random(len(x)) < 0.75
    windows = x[take].astype(np.float32)
    n, steps, boards, _ = windows.shape
    if not n:
        return x
    # Speed variation and uneven sensor ticks. Both clocks are shared by all
    # boards. Anchor the endpoint and never extrapolate from a later receipt.
    u = np.linspace(0, 1, steps, dtype="f")
    speed = rng.uniform(-0.15, 0.15, (n, 1)) * np.sin(np.pi * u)
    tick = rng.uniform(0.94, 1.06, (n, steps - 1))
    clock = np.c_[np.zeros(n), np.cumsum(tick, axis=1)]
    clock /= clock[:, -1:]
    coord = steps - 1 - (1 - clock - speed) * rng.uniform(0.90, 1.0, (n, 1)) * (steps - 1)
    coord = np.clip(coord, 0, steps - 1)
    left = coord.astype(np.intp)
    mix = (coord - left).astype("f")[:, :, None, None]
    rows = np.arange(n)[:, None]
    windows = windows[rows, left] * (1 - mix) + windows[rows, np.minimum(left + 1, steps - 1)] * mix
    acc, gyro = windows[..., :3], windows[..., 3:]

    # Rigid-board displacement in metres changes sensed acceleration. Nominal
    # Rev-A raw units set the perturbation size, not the decoder's input scale.
    r = rng.uniform(-0.002, 0.002, (n, 1, boards, 3)).astype("f")
    omega = gyro * np.float32(math.radians(0.035))
    alpha = np.diff(omega, axis=1, prepend=omega[:, :1]) * 200
    acc += (np.cross(alpha, r) + np.cross(omega, np.cross(omega, r))) / (9.80665 * 0.000122)
    axis = rng.normal(size=(n, 1, boards, 3)).astype("f")
    axis /= np.maximum(np.linalg.norm(axis, axis=-1, keepdims=True), 1e-8)
    angle = rng.uniform(-np.pi / 18, np.pi / 18, size=(n, 1, boards, 1)).astype("f")
    for signal, bias_counts, noise_counts in ((acc, 80, 5), (gyro, 20, 1)):
        signal[:] = (signal * np.cos(angle) + np.cross(axis, signal) * np.sin(angle)
                     + axis * (axis * signal).sum(-1, keepdims=True) * (1 - np.cos(angle)))
        signal += rng.uniform(-bias_counts, bias_counts, size=(n, 1, boards, 3)).astype("f")
        signal += rng.standard_normal(signal.shape, dtype=np.float32) * noise_counts
    x[take] = np.rint(windows).clip(-32768, 32767).astype(np.int16)
    return x


def start_from_export(model, path):
    """Recover the float values represented by Lane E's actual int8 checkpoint."""
    with np.load(path) as a, torch.no_grad():
        for name in ("raw_step", "diff_step"):
            getattr(model, name).copy_(torch.from_numpy(a[name]))
        incoming = dict(temporal=1 / 127, board=a["temporal_out"], context=a["board_out"],
                        embedding=a["context_out"], event=a["context_out"], slot=a["embedding_out"])
        for name in LAYER_NAMES:
            layer = getattr(model, name)
            multiplier = a[name + "_step"]
            layer.weight.copy_(torch.from_numpy(a[name + "_weight"] * (multiplier / incoming[name])[:, None]))
            layer.bias.copy_(torch.from_numpy(a[name + "_bias"] * multiplier))


def fit(root, output, treatment):
    started = monotonic()
    people = admit(root, "train")
    examples = root / "joint/examples"
    layout = json.loads((examples / "layout.json").read_bytes())
    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    rng = np.random.default_rng(SEED + 2)
    sampler = TrainingSampler(examples, root / "joint/dense", seed=SEED + 3)
    calibration, _, _ = sampler.batch(4096)
    model = JointNet(layout, calibration)
    if sum(p.numel() for p in model.parameters()) != PARAMETERS:
        raise ValueError("encoder no longer fits the registered parameter budget")
    start_from_export(model, root / "model/joint.bin")
    episodes = Episodes(examples, model.digit.numpy(), people)
    opt = torch.optim.AdamW(model.parameters(), lr=0.00045, weight_decay=0.001)
    for step in range(UPDATES):
        x, h, y = sampler.batch(BATCH_SIZE)
        if treatment == "augmented":
            x = augment(x, rng)
        y = torch.from_numpy(y).long()
        mapped = y >= 0
        tap, slot, _ = model(torch.from_numpy(x), torch.from_numpy(h))
        loss = F.binary_cross_entropy_with_logits(tap, mapped.float()) + F.cross_entropy(slot[mapped], y[mapped])
        if step % 4 == 0:
            loss += 0.4 * episodes.loss(model)
        opt.param_groups[0]["lr"] = 0.000045 + 0.000405 * (1 + math.cos(math.pi * step / UPDATES)) / 2
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=4)
        opt.step()
        if step % 600 == 0:
            print(treatment, step, float(loss.detach()), flush=True)
    export(model, calibration, output)
    return dict(treatment=treatment, sha256=digest(output), exportBytes=output.stat().st_size,
                parameters=PARAMETERS, steps=UPDATES, batch=BATCH_SIZE, trainPeople=len(people),
                seconds=round(monotonic() - started, 2), seed=SEED)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("treatment", choices=("continued", "augmented"))
    a = p.parse_args()
    print(json.dumps(fit(a.archive, a.output, a.treatment)))
