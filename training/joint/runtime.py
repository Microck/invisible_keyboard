"""NumPy inference and nested personal prototype fitting for the joint hand model."""

from collections.abc import Mapping
from pathlib import Path

import numpy as np


FINGERS = ("thumb", "index", "middle", "ring", "pinky")
HANDS = ("left", "right")
LAYER_NAMES = ("temporal", "board", "context", "embedding", "event", "slot")


def layout_arrays(layout):
    digit = np.array([FINGERS.index(s["finger"]) for s in layout])
    enabled = np.array([[s["hand"] == h and bool(s["key"]) for s in layout] for h in HANDS])
    return digit, enabled


def _unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-6)


def fit_personal(z, labels, hands, support_indices, layout):
    """Fit only the nested, eligible support rows selected by the caller.

    Each class contributes equally to the hand/finger center so repeated
    support labels cannot shift the cosine origin towards a frequent class.
    """
    digit, enabled = layout_arrays(layout)
    if isinstance(support_indices, Mapping):
        support_indices = [i for rows in support_indices.values() for i in rows]
    rows = np.asarray(support_indices, dtype=np.intp)
    labels, hands = np.asarray(labels), np.asarray(hands)
    centers = np.zeros((2, len(digit), z.shape[-1]), dtype=np.float32)
    origins = np.zeros((2, 5, z.shape[-1]), dtype=np.float32)
    available = np.zeros_like(enabled)
    for h, k in zip(*np.nonzero(enabled)):
        selected = rows[(hands[rows] == h) & (labels[rows] == k)]
        if len(selected):
            centers[h, k] = z[selected, digit[k]].mean(axis=0)
            available[h, k] = True
    for h in range(2):
        for d in range(5):
            selected = (digit == d) & available[h]
            if selected.any():
                origins[h, d] = centers[h, selected].mean(axis=0)
    directions = _unit(centers - origins[:, digit])
    directions[~available] = 0
    origin_step = np.maximum(np.max(np.abs(origins), axis=-1, keepdims=True) / 127, 1e-9)
    return {
        "digit": digit,
        "available": available,
        "origins": np.rint(origins / origin_step).clip(-127, 127).astype("i1"),
        "origin_step": origin_step,
        "directions": np.rint(directions * 127).clip(-127, 127).astype("i1"),
    }


def personal_scores(slots, z, hands, head, weight=2.0, only_supported=True):
    """Adjust global logits with per-slot centered cosine similarity."""
    hands = np.asarray(hands, dtype=np.intp)
    digit = head["digit"]
    delta = np.empty_like(slots)
    # Avoid materializing an [N,34,24] tensor for continuous streams.
    for h in np.unique(hands):
        rows = np.flatnonzero(hands == h)
        origin = head["origins"][h] * head["origin_step"][h]
        unit = _unit(z[rows] - origin)
        # Unit vectors use the same fixed 1/127 grid at fit and inference.
        # Float32 sums these 24 signed byte products exactly.
        queries = np.rint(unit * 127).clip(-127, 127)
        for d in range(5):
            keys = np.flatnonzero(digit == d)
            directions = head["directions"][h, keys].T.astype(np.float32)
            delta[np.ix_(rows, keys)] = (queries[:, d] @ directions) / (127 * 127)
    scores = slots + weight * delta
    if only_supported:
        scores = np.where(head["available"][hands], scores, -np.inf)
    return scores


class Int8Joint:
    """Portable int8 weights and activations with exact integer dot products.

    Packed float32 BLAS represents every integer sum exactly here. Set
    reference=True to use signed int32 multiplication and accumulation.
    """

    def __init__(self, path, reference=False):
        dtype = np.int32 if reference else np.float32
        with np.load(Path(path), allow_pickle=False) as weights:
            if str(weights["format"]) != "IK-JOINT-1":
                raise ValueError("unexpected joint export version")
            self.raw_step = weights["raw_step"]
            self.diff_step = weights["diff_step"]
            self.digit = weights["digit"]
            self.enabled = weights["enabled"]
            self.layers = {}
            for name in LAYER_NAMES:
                w = weights[name + "_weight"]
                b = weights[name + "_bias"]
                # For every output, the largest possible absolute partial sum
                # and bias fit in 24 mantissa bits, independent of sum order.
                bound = np.abs(w.astype(np.int64)).sum(axis=1) * 127 + abs(b.astype(np.int64))
                if np.any(bound >= 2**24):
                    raise ValueError("joint packed accumulator exceeds exact float32 integer range")
                self.layers[name] = (
                    np.ascontiguousarray(w.T, dtype=dtype),
                    b.astype(dtype),
                    weights[name + "_step"],
                    float(weights[name + "_out"]),
                )
        self.dtype = dtype

    def _layer(self, name, x):
        weight, bias, multiplier, out = self.layers[name]
        flat = x.reshape(-1, x.shape[-1])
        value = ((flat @ weight + bias).astype(np.float32)) * multiplier
        value = value.reshape(*x.shape[:-1], weight.shape[1])
        if out:
            low = -127 if name == "embedding" else 0
            return np.rint(value / out).clip(low, 127).astype(self.dtype, copy=False)
        return value

    def __call__(self, x, hands):
        """Return tap log odds, conditional slot logits, and per-digit embeddings."""
        x = np.asarray(x, dtype=np.float32)
        hands = np.asarray(hands, dtype=np.intp)
        if x.ndim != 4 or x.shape[1:] != (16, 6, 6) or hands.shape != (len(x),):
            raise ValueError("expected raw hand windows [N,16,6,6] and N hand indices")
        counts = x.transpose(0, 2, 1, 3)
        pose = np.rint(counts / self.raw_step).clip(-127, 127)
        motion = np.rint(np.diff(counts, axis=2) / self.diff_step).clip(-127, 127)
        features = np.concatenate((pose.reshape(len(x), 6, 96), motion.reshape(len(x), 6, 90)), -1)
        temporal = self._layer("temporal", features.astype(self.dtype, copy=False))
        boards = self._layer("board", temporal)
        fingers = boards[:, :5]
        avg = np.broadcast_to(np.rint(fingers.mean(1, keepdims=True)), fingers.shape)
        dorsal = np.broadcast_to(boards[:, 5:], fingers.shape)
        context = np.concatenate((fingers, avg, dorsal), -1).astype(self.dtype, copy=False)
        hidden = self._layer("context", context)
        event = self._layer("event", hidden)[..., 0]
        embedding = self._layer("embedding", hidden)
        all_slots = self._layer("slot", embedding)
        slots = all_slots[:, self.digit, np.arange(len(self.digit))] + event[:, self.digit]
        slots = np.where(self.enabled[hands], slots, -np.inf)
        tap = np.logaddexp.reduce(event, axis=1) - np.float32(np.log(5.0))
        return tap, slots, embedding.astype(np.float32) * self.layers["embedding"][3]
