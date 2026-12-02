"""Trainable causal hand-window network and portable int8 exporter."""

import math

import numpy as np
import torch
from torch import nn

if __package__:
    from .runtime import Int8Joint, LAYER_NAMES, fit_personal, layout_arrays, personal_scores
else:
    from runtime import Int8Joint, LAYER_NAMES, fit_personal, layout_arrays, personal_scores


__all__ = ["JointNet", "export", "Int8Joint", "fit_personal", "personal_scores"]


def _representative(x, limit=4096):
    """Bound quantile workspace and retain samples throughout the training array."""
    if len(x) == 0:
        raise ValueError("need representative windows from training participants")
    if len(x) > limit:
        x = x[np.linspace(0, len(x) - 1, limit, dtype=int)]
    return np.asarray(x, dtype=np.float32)


def _input_step(x):
    # Per-axis scales are shared by all six boards and both hands.
    bound = np.quantile(np.abs(x), 0.997, axis=(0, 1, 2))
    return torch.as_tensor(np.maximum(bound / 127, 1.0), dtype=torch.float32)


class JointNet(nn.Module):
    """Encode each sensor trajectory and learn competing digit and slot scores.

    All temporal samples precede or coincide with the window endpoint. The
    per-slot layout selects readout channels after all digit paths are scored.
    """

    def __init__(self, layout, sample):
        super().__init__()
        x = _representative(sample)
        self.register_buffer("raw_step", _input_step(x))
        self.register_buffer("diff_step", _input_step(np.diff(x, axis=1)))
        digit, enabled = layout_arrays(layout)
        self.register_buffer("digit", torch.from_numpy(digit))
        self.register_buffer("enabled", torch.from_numpy(enabled))
        self.register_buffer("slot_indices", torch.arange(len(layout)))
        self.temporal = nn.Linear(186, 64)
        self.board = nn.Linear(64, 40)
        self.context = nn.Linear(3 * 40, 48)
        self.embedding = nn.Linear(48, 24)
        self.event = nn.Linear(48, 1)
        self.slot = nn.Linear(24, len(layout))

    def forward(self, x, hands, ranges=None):
        counts = x.float().transpose(1, 2)
        pose = torch.round(counts / self.raw_step).clamp(-127, 127)
        motion = torch.round(torch.diff(counts, dim=2) / self.diff_step).clamp(-127, 127)
        features = torch.cat((pose.flatten(2), motion.flatten(2)), dim=2) / 127.0
        temporal = self.temporal(features).relu()
        boards = self.board(temporal).relu()
        fingers = boards[:, :5]
        avg = fingers.mean(dim=1, keepdim=True).expand_as(fingers)
        dorsal = boards[:, 5:].expand_as(fingers)
        hidden = self.context(torch.cat((fingers, avg, dorsal), dim=-1)).relu()
        embedding = self.embedding(hidden)
        if ranges is not None:
            for name, values in zip(
                ("temporal", "board", "context", "embedding"),
                (temporal, boards, hidden, embedding),
            ):
                ranges[name].append(values.detach().cpu().numpy().reshape(-1))
        votes = self.event(hidden).squeeze(-1)
        scores = self.slot(embedding)[:, self.digit, self.slot_indices] + votes[:, self.digit]
        scores = scores.masked_fill(~self.enabled[hands.long()], -torch.inf)
        tap = torch.logsumexp(votes, dim=1) - math.log(5)
        return tap, scores, embedding


def export(model, calibration_x, path):
    """Export using only windows from the training partition.

    Weights have symmetric scales per output. A shared activation step per
    tensor keeps the finger, mean-finger and dorsal features on the same grid.
    """
    sample = _representative(calibration_x)
    device = model.raw_step.device
    ranges = {name: [] for name in ("temporal", "board", "context", "embedding")}
    model.eval()
    with torch.no_grad():
        for i in range(0, len(sample), 256):
            x = torch.as_tensor(sample[i : i + 256], device=device)
            hands = torch.zeros(len(x), dtype=torch.long, device=device)
            model(x, hands, ranges)
    out = {
        name: np.float32(max(np.quantile(np.abs(np.concatenate(chunks)), 0.9999) / 127, 1e-8))
        for name, chunks in ranges.items()
    }
    inputs = {
        "temporal": 1 / 127.0,
        "board": out["temporal"],
        "context": out["board"],
        "embedding": out["context"],
        "event": out["context"],
        "slot": out["embedding"],
    }
    arrays = {"format": "IK-JOINT-1"}
    for key in ("raw_step", "diff_step", "digit", "enabled"):
        arrays[key] = getattr(model, key).detach().cpu().numpy()
    for name in LAYER_NAMES:
        layer = getattr(model, name)
        weight = layer.weight.detach().cpu().numpy()
        bias = layer.bias.detach().cpu().numpy()
        # Reserve integer headroom for the bias even in a nearly dead output.
        # The largest possible weighted sum is 186 * 127**2.
        bias_floor = np.abs(bias) / (8_000_000 * inputs[name])
        step = np.maximum(np.max(abs(weight), axis=1) / 127, np.maximum(bias_floor, 1e-10))
        multiplier = np.float32(inputs[name]) * step
        arrays[name + "_weight"] = np.rint(weight / step[:, None]).clip(-127, 127).astype("i1")
        arrays[name + "_bias"] = np.rint(bias / multiplier).astype("<i4")
        arrays[name + "_step"] = multiplier.astype("<f4")
        arrays[name + "_out"] = np.float32(out.get(name, 0))
    with open(path, "wb") as f:
        np.savez_compressed(f, **arrays)
