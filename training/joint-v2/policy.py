"""Causal proposals, three-shot heads and confidence at an actual output receipt."""

from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np
from temporal import PERSONAL_EVENTS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "joint"))
from runtime import fit_personal, layout_arrays
from stream import peak_rows

HEADS = ("global", "prototype", "scaled", "bias", "open")
GATES = (0.45, 0.70, 0.85, 0.93, 0.97)
MODES = ("peak", "rise")
REFRACTORY = 0.040
UNMATCHED = -2
FEATURES = 8


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -35, 35)))


def logodds(p):
    p = np.clip(p, 0.0001, 0.9999)
    return np.log(p) - np.log1p(-p)


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-6)


def slot_prob(logits):
    arg = logits.argmax(axis=-1)
    best = np.take_along_axis(logits, arg[..., None], axis=-1)
    return arg, 1 / np.exp(logits - best).sum(axis=-1)


@dataclass
class Head:
    keys: np.ndarray
    digits: np.ndarray
    origin: np.ndarray | None
    directions: np.ndarray | None
    scale: np.ndarray | None
    bias: np.ndarray | None
    tap_center: float
    event: np.ndarray | None = None
    slope: bool = False

    def components(self, z, slots):
        base = slots[:, self.keys]
        if self.bias is not None:
            base = base + self.bias
        if self.directions is None:
            return base, None, base
        delta = (z if self.scale is None else z * self.scale) - self.origin
        query = np.rint(unit(delta) * 127).clip(-127, 127).astype(np.int8)
        scores = base.copy()
        for d in np.unique(self.digits):
            mask = self.digits == d
            dots = query[:, d].astype("f") @ self.directions[mask].T.astype("f")
            scores[:, mask] += dots * np.float32(6 / 127**2)
        return base, query, scores


def fit_head(layout, side, support, mode, event_heads=None):
    """Support contains exactly the eligible three-tap groups from this wear."""
    tap, slots, z, labels = support
    digits, enabled = layout_arrays(layout)
    if mode == "global":
        keys = np.flatnonzero(enabled[side])
        return Head(keys, digits[keys], None, None, None, None, 0.0)
    keys = np.unique(labels)
    scale = bias = None
    if len(keys) and mode == "scaled":
        residual = np.concatenate([z[labels == k, digits[k]] - z[labels == k, digits[k]].mean(0)
                                   for k in keys])
        variance = (residual ** 2).mean(axis=0)
        scale = np.clip(1 / np.sqrt(0.5 + 0.5 * variance / max(float(variance.mean()), 1e-8)), 0.5, 2)
        z = z * scale
    if len(keys) and mode == "bias":
        # A regularized intercept per supported key. Only the shared logits
        # enter this fit, so a support tap never classifies against its own mean.
        original = slots[:, keys]
        targets = np.searchsorted(keys, labels)
        bias = np.zeros(len(keys), dtype="f")
        for _ in range(32):
            values = original + bias
            p = np.exp(values - values.max(1, keepdims=True))
            p /= p.sum(1, keepdims=True)
            p[np.arange(len(p)), targets] -= 1
            bias -= 0.35 * (p.mean(0) * len(keys) + 0.2 * bias)
    head = fit_personal(z, labels, np.full(len(z), side), np.arange(len(z)), layout)
    origin = head["origins"][side] * head["origin_step"][side]
    if mode == "open" or mode in PERSONAL_EVENTS:
        keys = np.flatnonzero(enabled[side])
    return Head(keys, digits[keys], origin, head["directions"][side, keys], scale, bias,
                float(np.median(tap)) if len(tap) else 0.0,
                event_heads[mode] if mode in PERSONAL_EVENTS else None, mode == "event-slope")


def proposals(time, raw, gate, mode):
    if mode == "peak":
        receipt, _ = peak_rows(time, raw, np.arange(len(time)))
        receipt = receipt[raw[receipt - 1] >= gate]
        source = receipt - 1
    else:
        above = raw >= gate
        receipt = np.flatnonzero(above & np.r_[True, (~above[:-1]) | (np.diff(time) > 0.008)])
        source = receipt
    # Reserve the proposal even when the confidence slider later rejects it.
    # Disjoint 30 ms match intervals make its correctness threshold-independent.
    keep = []
    last = -np.inf
    for j, t in enumerate(time[receipt]):
        if t - last >= REFRACTORY:
            keep.append(j)
            last = t
    keep = np.asarray(keep, dtype=np.intp)
    return receipt[keep], source[keep]


@dataclass
class Candidates:
    time: np.ndarray
    key: np.ndarray
    features: np.ndarray
    raw: np.ndarray
    base: np.ndarray | None
    query: np.ndarray | None


def hand_candidates(time, tap, slots, z, head, policies, start, keep_embeddings):
    if not len(head.keys):
        for policy in policies:
            yield policy, Candidates(np.empty(0), np.empty(0, int), np.empty((0, FEATURES), "f"),
                                     np.empty(0), None, None)
        return
    base, query, scores = head.components(z, slots)
    first = np.maximum.accumulate(np.where(np.r_[True, np.diff(time) > 0.008], np.arange(len(time)), 0))
    if head.event is not None:
        projected = (z * head.event[None, :, :-1]).sum(2)
        if head.slope:
            projected -= projected[np.maximum(np.arange(len(time)) - 3, first)]
        vote = np.clip(projected + head.event[:, -1], -3, 3) * 1.5
        base = base + vote[:, head.digits]
        scores = scores + vote[:, head.digits]
        tap = tap + vote[np.arange(len(tap)), head.digits[scores.argmax(1)]]
    local, conditional = slot_prob(scores)
    raw = sigmoid(tap) * conditional
    for gate, mode in policies:
        receipt, src = proposals(time, raw, gate, mode)
        later = time[receipt] >= start
        receipt, src = receipt[later], src[later]
        past = np.maximum(src - 3, first[src])
        far = np.maximum(src - 7, first[src])
        x = np.column_stack((np.ones(len(src)), tap[src] / 3, logodds(conditional[src]) / 3,
                             (tap[src] - head.tap_center) / 3, (tap[src] - tap[past]) / 2,
                             (tap[src] - tap[far]) / 2, (tap[src] - tap[receipt]) / 2,
                             raw[src] - raw[past])).clip(-5, 5).astype("f")
        yield (gate, mode), Candidates(time[receipt], head.keys[local[src]], x, raw[src],
                                       base[src] if keep_embeddings else None,
                                       query[src] if keep_embeddings and query is not None else None)


def adapt(candidates, head, coef, update_at=0.60, *, save_scores=None):
    """Predict, then update. No timestamps from the scorer or labels enter here."""
    x = candidates.features.copy()
    keys = candidates.key.copy()
    anchors = head.directions
    if not len(keys) or anchors is None:
        if save_scores is not None and len(keys):
            save_scores[:] = candidates.base
        return keys, sigmoid(x @ coef), (0, 0.0)
    directions = anchors.copy()
    updates = 0
    max_shift = 0.0
    for i, q in enumerate(candidates.query):
        dots = (q[head.digits].astype("f") * directions).sum(axis=1)
        scores = candidates.base[i] + dots * np.float32(6 / 127**2)
        if save_scores is not None:
            save_scores[i] = scores
        k, p = slot_prob(scores)
        keys[i] = head.keys[k]
        x[i, 2] = np.clip(logodds(p) / 3, -5, 5)
        if sigmoid(x[i] @ coef) < update_at or not anchors[k].any():
            continue
        # Keep an immutable three-shot anchor. Limit total displacement, not
        # just the size of one update; a long run of mistakes cannot erase it.
        origin = anchors[k].astype("f") / 127
        target = unit(0.93 * directions[k].astype("f") + 0.07 * q[head.digits[k]])
        change = target - origin
        change *= min(1., 0.30 / max(float(np.linalg.norm(change)), 1e-8))
        directions[k] = np.rint((origin + change) * 127).clip(-127, 127).astype("i1")
        max_shift = max(max_shift, float(np.linalg.norm(directions[k] / 127 - origin)))
        updates += 1
    return keys, sigmoid(x @ coef), (updates, max_shift)
