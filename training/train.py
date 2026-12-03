"""Train one shared encoder. Only development users enter this process."""
import io
import json
from pathlib import Path
import struct
import sys

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from generate import DEVELOPMENT_USERS
from inference import LAYERS


class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.ModuleList(nn.Conv1d(i, o, k, dilation=d) for i, o, k, d in LAYERS[:-1])
        self.projection = nn.Linear(24, 16)

    def forward(self, windows, ranges=None):
        x = windows.transpose(1, 2)
        for i, conv in enumerate(self.conv):
            left = (conv.kernel_size[0] - 1) * conv.dilation[0]
            x = F.relu(conv(F.pad(x, (left, 0))))
            if ranges is not None:
                ranges[i] = max(ranges[i], x.max().item())
        return self.projection(x[:, :, -1])


def run(folder):
    rng = np.random.default_rng(3401)
    torch.manual_seed(3401)
    torch.set_num_threads(1)
    layout = json.loads((folder / "layout.json").read_text())
    users = []
    for user in range(DEVELOPMENT_USERS):
        with np.load(folder / f"user-{user:02d}.npz") as archive:
            users.append({k: archive[k] for k in ("x", "label", "block", "valid")})
    train_windows = np.concatenate([s["x"][s["valid"]] for s in users])
    # Four triads are relative accel/gyro and dorsal accel/gyro.
    magnitudes = np.abs(train_windows.reshape(-1, 2, 2, 3)).transpose(2, 0, 1, 3).reshape(2, -1)
    steps = np.quantile(magnitudes, .999, axis=1).astype(np.float32) / 127
    channel_steps = np.tile(np.repeat(steps, 3), 2)

    def tensor(x):
        return torch.from_numpy((np.rint(x / channel_steps).clip(-127, 127) / 127).astype("f"))

    episodes = []
    for s in users:
        x = tensor(s["x"])
        for hand in ["left", "right"]:
            for finger in ["thumb", "index", "middle", "ring", "pinky"]:
                pools = []
                for i, slot in enumerate(layout):
                    if (slot["hand"], slot["finger"]) != (hand, finger):
                        continue
                    valid = s["valid"] & (s["label"] == i)
                    support = np.flatnonzero(valid & (s["block"] == 0))
                    query = np.flatnonzero(valid & (s["block"] >= 2))
                    if len(support) >= 3 and len(query):
                        pools.append((support, query))
                if len(pools) >= 2:
                    episodes.append((x, pools))
    model = Encoder()
    optimizer = torch.optim.Adam(model.parameters(), lr=.001)
    for _ in range(1200):
        x, classes = episodes[rng.integers(len(episodes))]
        support = [rng.choice(s, 3, replace=False) for s, _ in classes]
        query = [rng.choice(q, 2) for _, q in classes]
        z = model(x[np.concatenate([np.ravel(support), np.ravel(query)])])
        means = z[:3*len(classes)].reshape(-1, 3, 16).mean(1)
        logits = -(z[3*len(classes):, None] - means).square().sum(-1)
        loss = F.cross_entropy(logits, torch.arange(len(classes)).repeat_interleave(2))
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

    ranges = [0.] * 4
    with torch.no_grad():
        for start in range(0, len(train_windows), 128):
            model(tensor(train_windows[start:start+128]), ranges)
    return export(model, steps, ranges)


def export(model, steps, ranges):
    blob = io.BytesIO()
    blob.write(b"AKB1" + struct.pack("<2f", *steps))
    input_step = 1 / 127
    for layer, act_max in zip([*model.conv, model.projection], [*ranges, 0]):
        w = layer.weight.detach().numpy()
        weight_step = np.float32(np.abs(w).max() / 127)
        output_step = np.float32(act_max / 127)
        blob.write(struct.pack("<2f", weight_step, output_step))
        blob.write(np.rint(w / weight_step).astype("i1").tobytes())
        blob.write(np.rint(layer.bias.detach().numpy() / (input_step * weight_step)).astype("<i4").tobytes())
        input_step = output_step
    return blob.getvalue()


if __name__ == "__main__":
    Path(sys.argv[2]).write_bytes(run(Path(sys.argv[1])))
