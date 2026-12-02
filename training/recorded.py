"""Fit the shared AKB1 encoder and a five-finger linear readout on recorded participants."""

import json
from pathlib import Path
import struct
import sys

import numpy as np

from inference import PackedEncoder


def finger_windows(counts):
    """Same time/dorsal context for each candidate digit, [N,5,16,12]."""
    dorsal = counts[:, :, 5:6].astype(np.int32)
    relative = counts[:, :, :5] - dorsal
    return np.concatenate([relative, np.broadcast_to(dorsal, relative.shape)], 3).transpose(
        0, 2, 1, 3
    )


def files(folder, split):
    people = json.loads((folder / "splits.json").read_text())[split]
    return [folder / f"{p}-{mount}.npz" for p in people for mount in [0, 1]]


def embeddings(encoder, windows):
    flat = windows.reshape(-1, 16, 12)
    return np.concatenate([encoder(flat[i : i + 256]) for i in range(0, len(flat), 256)]).reshape(
        -1, 5, 16
    )


class ActingHead:
    def __init__(self, model):
        raw = Path(model).read_bytes()
        magic, self.step, self.weight_step = struct.unpack_from("<4sff", raw)
        if magic != b"AKF1" or len(raw) != 432:
            raise ValueError("invalid acting head")
        self.weights = np.frombuffer(raw, np.int8, 400, 12).reshape(5, 80).astype(np.int32)
        self.bias = np.frombuffer(raw, "<i4", 5, 412)

    def __call__(self, z):
        q = np.rint(z.reshape(-1, 80) / self.step).clip(-127, 127).astype(np.int32)
        return (q @ self.weights.T + self.bias).argmax(1)


def fit(folder, out):
    import torch
    from torch.nn import functional as F
    from train import Encoder, export

    if out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("store derived model weights outside the checkout")
    torch.set_num_threads(1)
    torch.manual_seed(3401)
    rng = np.random.default_rng(3401)
    records, sample = [], []
    for file in files(folder, "train"):
        with np.load(file) as ex:
            keep = (ex["kind"] == 0) & ex["valid"]
            if not keep.any():
                continue
            x = finger_windows(ex["x"][keep])
            records.append(
                (
                    x,
                    ex["label"][keep],
                    ex["finger"][keep],
                    ex["hand"][keep],
                    ex["time"][keep] / ex["duration"],
                )
            )
            sample.append(x[rng.choice(len(x), min(128, len(x)), replace=False)])
    sample = np.concatenate(sample).reshape(-1, 16, 12)
    steps = np.quantile(abs(sample.reshape(-1, 2, 2, 3)), 0.999, axis=(0, 1, 3)).astype("f") / 127

    def tensor(x):
        q = np.rint(x / np.tile(np.repeat(steps, 3), 2)).clip(-127, 127)
        return torch.from_numpy((q / 127).astype("f"))

    episodes = []
    for x, labels, fingers, hands, time in records:
        actor = tensor(x[np.arange(len(x)), fingers])
        for hand in [0, 1]:
            for finger in range(5):
                rows = (hands == hand) & (fingers == finger) & (labels >= 0)
                pools = []
                for k in np.unique(labels[rows]):
                    a = np.flatnonzero(rows & (labels == k) & (time < 0.4))
                    b = np.flatnonzero(rows & (labels == k) & (time > 0.501))
                    if len(a) >= 3 and len(b):
                        pools.append((a, b))
                if len(pools) >= 2:
                    episodes.append((actor, pools))
    if not episodes:
        raise ValueError("no time-disjoint training episodes")
    model = Encoder()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    for _ in range(1200):
        x, pools = episodes[rng.integers(len(episodes))]
        a = np.concatenate([rng.choice(p, 3, replace=False) for p, _ in pools])
        b = np.concatenate([rng.choice(q, 2) for _, q in pools])
        z = model(x[np.r_[a, b]])
        means = z[: len(a)].reshape(-1, 3, 16).mean(1)
        logits = -(z[len(a) :, None] - means).square().sum(-1)
        loss = F.cross_entropy(logits, torch.arange(len(pools)).repeat_interleave(2))
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    ranges = [0.0] * 4
    with torch.no_grad():
        for chunk in np.array_split(sample, max(1, len(sample) // 128)):
            model(tensor(chunk), ranges)
    out.mkdir(exist_ok=True, parents=True)
    (out / "encoder.bin").write_bytes(export(model, steps, ranges))

    # Freeze the exact quantized representation before training the owner.
    encoder = PackedEncoder(out / "encoder.bin")
    z = np.concatenate([embeddings(encoder, r[0]) for r in records]).reshape(-1, 80)
    actors = np.concatenate([r[2] for r in records])
    zstep = np.float32(np.quantile(abs(z), 0.999) / 127)
    features = torch.tensor((np.rint(z / zstep).clip(-127, 127) * zstep).astype("f"))
    targets = torch.from_numpy(actors)
    linear = torch.nn.Linear(80, 5)
    optimizer = torch.optim.Adam(linear.parameters(), lr=0.002)
    for _ in range(1200):
        i = rng.integers(len(z), size=128)
        loss = F.cross_entropy(linear(features[i]), targets[i])
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    weights = linear.weight.detach().numpy()
    wstep = np.float32(abs(weights).max() / 127)
    bias = np.rint(linear.bias.detach().numpy() / (zstep * wstep)).astype("<i4")
    (out / "acting.bin").write_bytes(
        struct.pack("<4sff", b"AKF1", zstep, wstep)
        + np.rint(weights / wstep).astype("i1").tobytes()
        + bias.tobytes()
    )


if __name__ == "__main__":
    fit(*map(Path, sys.argv[1:]))
