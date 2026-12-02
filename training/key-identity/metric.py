"""Train and export within-finger metrics. All fitting records must be training people."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np


def _mask(record):
    keep = np.asarray(record["valid"], dtype=bool).copy()
    if "kind" in record:
        keep &= record["kind"] == 0
    return keep & (record["finger"] >= 0)


def _input(x, center, step):
    return np.clip(np.rint((x - center) / step), -127, 127).astype(np.int8)


def _quantile(values, q):
    return max(float(np.quantile(values, q)), 1e-6)


@dataclass
class Layer:
    weight: np.ndarray
    bias: np.ndarray
    rescale: np.ndarray

    def __call__(self, q, relu):
        # Widen before multiplication. At most 16129 * input_width per sum.
        acc = q.astype(np.int32) @ self.weight.astype(np.int32) + self.bias
        return np.rint(acc * self.rescale).clip(0 if relu else -127, 127).astype(np.int8)


@dataclass
class Metric:
    center: np.ndarray
    step: np.ndarray
    layers: list
    # One train-population centroid per observed (hand, finger, slot).
    class_ids: np.ndarray
    anchors: np.ndarray
    population_variance: np.ndarray

    def encode(self, x):
        q = _input(x, self.center, self.step)
        for i, layer in enumerate(self.layers):
            q = layer(q, relu=i < len(self.layers) - 1)
        return q

    @property
    def parameters(self):
        return int(
            self.center.size
            + self.step.size
            + self.anchors.size
            + self.population_variance.size
            + sum(l.weight.size + l.bias.size + l.rescale.size for l in self.layers)
        )

    def save(self, path):
        arrays = {
            "magic": np.array("KIM1"),
            "center": self.center,
            "step": self.step,
            "class_ids": self.class_ids,
            "anchors": self.anchors,
            "population_variance": self.population_variance,
            "n_layers": np.int32(len(self.layers)),
        }
        for i, layer in enumerate(self.layers):
            for name in ("weight", "bias", "rescale"):
                arrays[f"{name}{i}"] = getattr(layer, name)
        with Path(path).open("wb") as stream:
            np.savez(stream, **arrays)


def load(path):
    with np.load(path, allow_pickle=False) as data:
        if str(data["magic"]) != "KIM1":
            raise ValueError("invalid metric archive")
        layers = [
            Layer(*(data[f"{name}{i}"] for name in ("weight", "bias", "rescale")))
            for i in range(int(data["n_layers"]))
        ]
        return Metric(
            data["center"],
            data["step"],
            layers,
            data["class_ids"],
            data["anchors"],
            data["population_variance"],
        )


def _groups(record):
    valid = _mask(record)
    for hand in range(2):
        for finger in range(5):
            rows = np.flatnonzero(valid & (record["hand"] == hand) & (record["finger"] == finger))
            if len(rows):
                yield hand, finger, rows


def _fisher(records, inputs, width):
    """Regularized Fisher directions from within-recording, within-finger scatter."""
    dim = inputs[0].shape[1]
    within = np.zeros((dim, dim))
    between = np.zeros_like(within)
    n_within = n_between = 0
    for record, x in zip(records, inputs):
        for _, _, rows in _groups(record):
            means = []
            labels = record["label"][rows]
            for label in np.unique(labels):
                values = x[rows[labels == label]]
                if len(values) < 2:
                    continue
                mean = values.mean(0)
                residual = values - mean
                within += residual.T @ residual / (len(values) - 1)
                n_within += 1
                means.append(mean)
            if len(means) >= 2:
                offsets = np.asarray(means) - np.mean(means, axis=0)
                between += offsets.T @ offsets / (len(offsets) - 1)
                n_between += 1
    if not n_between:
        raise ValueError("no within-finger training contrasts")
    within /= n_within
    between /= n_between
    ridge = max(float(np.trace(within) / dim) * 0.15, 1e-4)
    eig, vec = np.linalg.eigh(within)
    whiten = (vec * (1 / np.sqrt(np.maximum(eig, 0) + ridge))) @ vec.T
    scores, axes = np.linalg.eigh(whiten @ between @ whiten)
    use = np.argsort(scores)[::-1][:width]
    weight = (whiten @ axes[:, use]) * np.sqrt(np.maximum(scores[use], 0))
    return [(weight.astype(np.float32), np.zeros(len(use), np.float32))]


def _pools(records):
    pools = []
    for r, record in enumerate(records):
        for _, _, rows in _groups(record):
            labels = record["label"][rows]
            early = record["early"][rows]
            later = record["later"][rows]
            choices = []
            for label in np.unique(labels):
                a = rows[early & (labels == label)]
                b = rows[later & (labels == label)]
                if len(a) and len(b):
                    choices.append((a, b))
            if len(choices) >= 2:
                pools.append((r, choices))
    if not pools:
        raise ValueError("no early-support/later-query training episodes")
    return pools


def _episodic(records, inputs, width, rng, steps):
    """Differentiate cross entropy through a fresh personal prototype head per episode."""
    dim = inputs[0].shape[1]
    # Leave room for per-coordinate quantization, population and personal heads.
    hidden = min(64, 21000 // (dim + width + 2))
    if hidden < 2:
        raise ValueError("input too wide for a tiny decoder")

    def init(a, b):
        return (rng.standard_normal((a, b)) * np.sqrt(2 / a)).astype(np.float32)

    w1, b1 = init(dim, hidden), np.zeros(hidden, np.float32)
    w2, b2 = init(hidden, width) * 0.25, np.zeros(width, np.float32)
    params = [w1, b1, w2, b2]
    first_moment = [np.zeros_like(p) for p in params]
    second_moment = [np.zeros_like(p) for p in params]
    pools = _pools(records)
    for update in range(1, steps + 1):
        batch = []
        episodes = []
        cursor = 0
        for pool_id in rng.integers(len(pools), size=8):
            r, choices = pools[pool_id]
            shots = int(rng.choice([1, 3, 5]))
            support = [rng.choice(a, min(len(a), shots), replace=False) for a, _ in choices]
            query = np.concatenate([rng.choice(b, 3, replace=len(b) < 3) for _, b in choices])
            indices = np.concatenate([*support, query])
            batch.append(inputs[r][indices])
            episodes.append((cursor, [len(a) for a in support], len(indices)))
            cursor += len(indices)

        x = np.concatenate(batch)
        activation = np.maximum(x @ w1 + b1, 0)
        z = activation @ w2 + b2
        dz = np.zeros_like(z)
        for offset, counts, length in episodes:
            sizes = np.array(counts)
            starts = np.r_[0, sizes.cumsum()[:-1]]
            support_end = offset + sizes.sum()
            centers = np.add.reduceat(z[offset:support_end], starts, axis=0) / sizes[:, None]
            query = z[support_end : offset + length]
            delta = query[:, None] - centers
            logits = -np.sum(delta * delta, axis=2)
            prob = np.exp(logits - logits.max(1, keepdims=True))
            prob /= prob.sum(1, keepdims=True)
            prob[np.arange(len(query)), np.arange(len(sizes)).repeat(3)] -= 1
            prob /= len(query) * len(episodes)
            grad = -2 * delta * prob[:, :, None]
            dz[support_end : offset + length] = grad.sum(1)
            dz[offset:support_end] = np.repeat(-grad.sum(0) / sizes[:, None], sizes, axis=0)
        da = (dz @ w2.T) * (activation > 0)
        gradients = [x.T @ da, da.sum(0), activation.T @ dz, dz.sum(0)]
        for p, g, m, v in zip(params, gradients, first_moment, second_moment):
            np.clip(g, -2, 2, out=g)
            m *= 0.9
            m += 0.1 * g
            v *= 0.999
            v += 0.001 * g**2
            p -= (0.001 * np.sqrt(1 - 0.999**update) / (1 - 0.9**update)) * m / (np.sqrt(v) + 1e-8)
    return [(w1, b1), (w2, b2)]


def fit(records, method="episodic", seed=1703, steps=700):
    """Fit on annotated training people. Supply each augmented mount as another record.

    Each record has x [N,D], valid/early/later masks, hand, finger, label, and
    optionally kind (0 for contact). Each early/later pair must be time disjoint.
    """
    rng = np.random.default_rng(seed)
    samples = []
    for record in records:
        rows = np.flatnonzero(_mask(record))
        if len(rows):
            rows = rng.choice(rows, min(256, len(rows)), replace=False)
            samples.append(record["x"][rows])
    sample = np.concatenate(samples)
    center = np.median(sample, axis=0).astype(np.float32)
    step = np.maximum(np.quantile(abs(sample - center), 0.995, axis=0) / 127, 1e-7).astype("f")
    inputs = [_input(r["x"], center, step).astype(np.float32) / 32 for r in records]
    width = min(16, sample.shape[1])
    if method == "fisher":
        weights = _fisher(records, inputs, width)
    elif method == "episodic":
        weights = _episodic(records, inputs, width, rng, steps)
    else:
        raise ValueError("unknown metric method")
    q = _input(sample, center, step)
    value_step = 1 / 32
    layers = []
    for i, (weight, bias) in enumerate(weights):
        wstep = np.maximum(abs(weight).max(0) / 127, 1e-9)
        wq = np.rint(weight / wstep).clip(-127, 127).astype(np.int8)
        bq = np.rint(bias / (wstep * value_step)).astype(np.int32)
        acc = q.astype(np.int32) @ wq.astype(np.int32) + bq
        val = acc * (wstep * value_step)
        relu = i < len(weights) - 1
        next_step = _quantile(np.maximum(val, 0) if relu else abs(val), 0.9995) / 127
        layer = Layer(wq, bq, (wstep * value_step / next_step).astype(np.float32))
        layers.append(layer)
        q = layer(q, relu)
        value_step = next_step

    model = Metric(
        center,
        step,
        layers,
        np.empty((0, 3), np.int16),
        np.empty((0, width), np.int8),
        np.ones((2, 5, width), np.float32),
    )
    means = {}
    within_ss = np.zeros_like(model.population_variance, dtype=np.float64)
    within_df = np.zeros((2, 5, 1))
    for record in records:
        z = model.encode(record["x"])
        for hand, finger, rows in _groups(record):
            labels = record["label"][rows]
            for label in np.unique(labels):
                idx = rows[labels == label]
                values = z[idx]
                mean = values.mean(0)
                means.setdefault((hand, finger, label), []).append(mean)
                within_ss[hand, finger] += ((values - mean) ** 2).sum(0)
                within_df[hand, finger] += len(values) - 1
    model.class_ids = np.array(sorted(means), np.int16)
    model.anchors = np.array(
        [np.rint(np.mean(means[tuple(k)], axis=0)) for k in model.class_ids], dtype=np.int8
    )
    model.population_variance = np.maximum(within_ss / np.maximum(within_df, 1), 1).astype(
        np.float32
    )
    if model.parameters + (44 + 10) * width >= 30000:
        raise ValueError("shared model and personal centroids exceed parameter budget")
    return model


@dataclass
class SlotGroup:
    labels: np.ndarray
    centers: np.ndarray
    weights: np.ndarray | None


@dataclass
class CalibratedMetric:
    """KIP1 stores only the state needed between oracle contacts.

    Header: ASCII KIP1, one-byte width, one-byte weighted flag, then 10 uint8
    class counts in hand-major, digit-minor order. Each populated group follows
    with signed int8 labels (negative class -1), row-major int8 centroids, and
    one optional uint8 diagonal weight vector. Margin is a shared setting.
    """

    width: int
    weighted: bool
    groups: dict

    @property
    def parameters(self):
        return sum(
            group.centers.size + (group.weights.size if self.weighted else 0)
            for group in self.groups.values()
        )

    @property
    def nbytes(self):
        # Includes routing and slot IDs. All payload scalars have one-byte dtypes.
        return 16 + self.parameters + sum(len(group.labels) for group in self.groups.values())

    def to_bytes(self):
        counts = bytearray(10)
        payload = bytearray()
        for (hand, finger), group in sorted(self.groups.items()):
            counts[5 * hand + finger] = len(group.labels)
            payload.extend(group.labels.tobytes())
            payload.extend(group.centers.tobytes())
            if self.weighted:
                payload.extend(group.weights.tobytes())
        return b"KIP1" + bytes((self.width, int(self.weighted))) + counts + payload

    @classmethod
    def from_bytes(cls, data):
        if len(data) < 16 or data[:4] != b"KIP1" or not data[4] or data[5] > 1:
            raise ValueError("invalid calibrated metric header")
        result = cls(int(data[4]), bool(data[5]), {})
        offset = 16
        for channel, n in enumerate(data[6:16]):
            if not n:
                continue
            width = result.width
            labels = np.frombuffer(data, np.int8, n, offset)
            offset += n
            centers = np.frombuffer(data, np.int8, n * width, offset).reshape(n, width)
            offset += n * width
            weights = None
            if result.weighted:
                weights = np.frombuffer(data, np.uint8, width, offset)
                offset += width
                if np.any((weights < 4) | (weights > 64)):
                    raise ValueError("invalid diagonal weight")
            if n < 2 or (np.diff(labels.astype(int)) <= 0).any():
                raise ValueError("invalid calibrated group")
            result.groups[divmod(channel, 5)] = SlotGroup(labels, centers, weights)
        if offset != len(data):
            raise ValueError("unexpected trailing calibrated metric bytes")
        return result


def calibrate(model, z, record, shots, mode="strict"):
    """Use chronological prefixes of early labeled contacts to fit a personal head.

    A support-only caller can omit the early mask. Strict requires a complete
    prefix for every candidate. Personal adapts the within-finger diagonal
    weights. Shrink pools centers with a population estimate translated to the
    wearer. Every mode requires a complete prefix for each eligible slot.
    """
    if shots < 1:
        raise ValueError("shots must be positive")
    if mode not in ("strict", "personal", "shrink"):
        raise ValueError("unknown calibration mode")
    z = np.asarray(z)
    if z.dtype != np.int8 or z.ndim != 2 or not 0 < z.shape[1] < 256:
        raise ValueError("expected signed int8 support embeddings [N,D], 0 < D < 256")
    early = _mask(record)
    if "early" in record:
        early &= record["early"]
    calibrated = CalibratedMetric(z.shape[1], mode == "personal", {})
    for channel in range(10):
        hand, finger = divmod(channel, 5)
        support = np.flatnonzero(early & (record["hand"] == hand) & (record["finger"] == finger))
        if "time" in record:
            support = support[np.argsort(record["time"][support], kind="stable")]
        by_slot = {}
        support_ss = np.zeros(z.shape[1])
        support_df = 0
        labels = record["label"][support]
        for label in np.unique(labels):
            selected = support[labels == label][:shots]
            if len(selected) == shots:
                values = z[selected]
                by_slot[label] = values.mean(0)
                if mode == "personal":
                    support_ss += ((values - by_slot[label]) ** 2).sum(0)
                    support_df += len(values) - 1
        if mode == "shrink":
            take = (model.class_ids[:, 0] == hand) & (model.class_ids[:, 1] == finger)
            anchors = dict(zip(model.class_ids[take, 2], model.anchors[take].astype(float)))
            overlap = [k for k in by_slot if k in anchors]
            if overlap:
                shift = np.mean([by_slot[k] - anchors[k] for k in overlap], axis=0)
                for k in overlap:
                    by_slot[k] = (shots * by_slot[k] + 2 * (anchors[k] + shift)) / (shots + 2)
        if len(by_slot) < 2:
            continue
        keys = np.array(sorted(by_slot), dtype=np.int8)
        centers = np.rint([by_slot[k] for k in keys]).clip(-127, 127).astype(np.int8)
        weights = None
        if mode == "personal":
            # Eight prior degrees of freedom regularize the wearer's variance.
            reference = model.population_variance[hand, finger]
            variance = (8 * reference + support_ss) / (8 + support_df)
            weights = np.rint(16 * reference / variance).clip(4, 64).astype(np.uint8)
        calibrated.groups[hand, finger] = SlotGroup(keys, centers, weights)
    return calibrated


def classify(heads, z, hand, finger, valid, margin=0.0):
    """Score one or more int8 embeddings. No labels, history or clock are inputs.

    Returns one prediction and confidence per row, also for a single 1D embedding.
    Confidence is (second - first)/(second + first) in squared-distance units.
    """
    if not 0 <= margin <= 1:
        raise ValueError("margin must be in [0,1]")
    z = np.atleast_2d(z)
    if z.dtype != np.int8 or z.ndim != 2 or z.shape[1] != heads.width:
        raise ValueError("query embeddings must match the calibrated int8 width")
    n = len(z)
    hand, finger, valid = [np.broadcast_to(v, (n,)) for v in (hand, finger, valid)]
    output = np.full(n, -1, dtype=int)
    confidence = np.zeros(n, dtype=np.float32)
    for (h, d), group in heads.groups.items():
        rows = np.flatnonzero(valid & (hand == h) & (finger == d))
        if not len(rows):
            continue
        delta = z[rows, None].astype(np.int32) - group.centers
        squared = delta * delta
        if group.weights is not None:
            squared *= group.weights
        distance = squared.sum(-1, dtype=np.int32)
        order = np.argsort(distance, axis=1, kind="stable")[:, :2]
        d1, d2 = np.take_along_axis(distance, order, axis=1).T
        confidence[rows] = (d2 - d1) / np.maximum(d2 + d1, 1)
        output[rows] = np.where(
            (d1 < d2) & (confidence[rows] >= margin), group.labels[order[:, 0]], -1
        )
    return output, confidence


def predict(model, z, record, shots, mode="strict", margin=0.0):
    heads = calibrate(model, z, record, shots, mode)
    return classify(heads, z, record["hand"], record["finger"], _mask(record), margin)
