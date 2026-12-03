"""Oracle-finger random-feature ridge classifier with a personal residual readout."""

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from metric import Layer, _groups, _input, _mask


def _design(z):
    # The constant int8 channel carries the readout intercept.
    return np.column_stack((z, np.full(len(z), 64, np.int8)))


def _quantize_readout(w):
    # One scale preserves class score ordering under integer comparison.
    scale = np.float32(max(abs(w).max() / 127, 1e-8))
    return np.rint(w / scale).clip(-127, 127).astype(np.int8), scale


@dataclass
class Classifier:
    center: np.ndarray
    step: np.ndarray
    hidden: Layer
    # Each class has a side, a digit and a slot (-1 for the rejection class).
    class_ids: np.ndarray
    weights: np.ndarray
    scales: np.ndarray

    def encode(self, x):
        return self.hidden(_input(x, self.center, self.step), relu=True)

    @property
    def parameters(self):
        return sum(
            a.size
            for a in (
                self.center,
                self.step,
                self.hidden.weight,
                self.hidden.bias,
                self.hidden.rescale,
                self.weights,
                self.scales,
            )
        )

    def save(self, path):
        with Path(path).open("wb") as f:
            np.savez(
                f,
                magic="KIR1",
                center=self.center,
                step=self.step,
                hidden=self.hidden.weight,
                bias=self.hidden.bias,
                rescale=self.hidden.rescale,
                class_ids=self.class_ids,
                weights=self.weights,
                scales=self.scales,
            )


@dataclass
class CalibratedClassifier:
    groups: dict

    @property
    def parameters(self):
        return sum(weight.size + 1 for _, weight, _ in self.groups.values())

    def to_bytes(self):
        width = next((w.shape[0] for _, w, _ in self.groups.values()), 0)
        chunks = [struct.pack("<4sBB", b"KIRP", width, len(self.groups))]
        for (hand, digit), (slots, weight, scale) in sorted(self.groups.items()):
            chunks.append(struct.pack("<BBBf", hand, digit, len(slots), scale))
            chunks.append(np.asarray(slots, np.int8).tobytes())
            chunks.append(weight.tobytes())
        return b"".join(chunks)

    @property
    def nbytes(self):
        return len(self.to_bytes())

    @classmethod
    def from_bytes(cls, data):
        magic, width, count = struct.unpack_from("<4sBB", data)
        if magic != b"KIRP" or count > 10 or (count and not width):
            raise ValueError("invalid personal ridge header")
        offset = 6
        groups = {}
        for _ in range(count):
            hand, digit, n, scale = struct.unpack_from("<BBBf", data, offset)
            offset += 7
            if (
                hand >= 2
                or digit >= 5
                or (hand, digit) in groups
                or n < 2
                or not np.isfinite(scale)
                or scale <= 0
            ):
                raise ValueError("invalid personal ridge group")
            slots = np.frombuffer(data, np.int8, count=n, offset=offset)
            offset += n
            weight = np.frombuffer(data, np.int8, count=width * n, offset=offset).reshape(width, n)
            offset += width * n
            groups[hand, digit] = slots, weight, np.float32(scale)
        if offset != len(data):
            raise ValueError("incorrect personal ridge file length")
        return cls(groups)


def load(path):
    with np.load(path, allow_pickle=False) as data:
        if str(data["magic"]) != "KIR1":
            raise ValueError("invalid ridge classifier archive")
        return Classifier(
            data["center"],
            data["step"],
            Layer(data["hidden"], data["bias"], data["rescale"]),
            data["class_ids"],
            data["weights"],
            data["scales"],
        )


def fit(records, seed=651):
    rng = np.random.default_rng(seed)
    sample = []
    classes = set()
    for r in records:
        rows = np.flatnonzero(_mask(r))
        if len(rows):
            sample.append(r["x"][rng.choice(rows, min(len(rows), 256), replace=False)])
        for hand, digit, rows in _groups(r):
            classes.update((hand, digit, int(slot)) for slot in np.unique(r["label"][rows]))
    sample = np.concatenate(sample)
    ids = np.array(sorted(classes), dtype=np.int16)
    dim = sample.shape[1]
    # Includes one global AND one personal readout, with a spare row for unseen classes.
    width = min(96, (29000 - 2 * dim - 100) // (dim + len(ids) + 44 + 2))
    if width < 2:
        raise ValueError("feature dimension exceeds the random-feature model budget")
    center = np.median(sample, axis=0).astype(np.float32)
    step = np.maximum(np.quantile(abs(sample - center), 0.995, axis=0) / 127, 1e-7).astype("f")
    # Fixed random ReLU basis, followed by supervised readouts. Integer bias jitters
    # the thresholds so the basis can distinguish trajectories with similar directions.
    weight = rng.normal(0, 32, size=(dim, width)).round().clip(-127, 127).astype(np.int8)
    q = _input(sample, center, step).astype(np.int32)
    products = q @ weight.astype(np.int32)
    bias = np.rint(rng.normal(0, 0.4, width) * products.std(axis=0)).astype(np.int32)
    mag = np.maximum(np.quantile(np.maximum(products + bias, 0), 0.995, axis=0), 1)
    hidden = Layer(weight, bias, (127 / mag).astype("f"))
    model = Classifier(
        center,
        step,
        hidden,
        ids,
        np.zeros((len(ids), width + 1), np.int8),
        np.ones((2, 5), np.float32),
    )
    # Accumulate class-conditional sufficient statistics once. Sqrt-frequency
    # balancing tempers the prevalence of off-layout contacts and common letters.
    n = np.zeros(len(ids), np.int64)
    cross = np.zeros((len(ids), width + 1, width + 1))
    sums = np.zeros((len(ids), width + 1))
    indices = {tuple(key): i for i, key in enumerate(ids)}
    for r in records:
        z = model.encode(r["x"])
        for hand, digit, rows in _groups(r):
            for slot in np.unique(r["label"][rows]):
                chosen = rows[r["label"][rows] == slot]
                j = indices[hand, digit, slot]
                x = _design(z[chosen]).astype(float) / 64
                n[j] += len(x)
                cross[j] += x.T @ x
                sums[j] += x.sum(axis=0)
    for hand, digit in sorted(set(map(tuple, ids[:, :2]))):
        which = (ids[:, 0] == hand) & (ids[:, 1] == digit)
        weights = 1 / np.sqrt(n[which])
        gram = np.einsum("i,ijk->jk", weights, cross[which])
        ridge = 0.03 * np.trace(gram) / len(gram)
        w = np.linalg.solve(gram + ridge * np.eye(len(gram)), (weights[:, None] * sums[which]).T)
        model.weights[which], model.scales[hand, digit] = _quantize_readout(w.T)
    if model.parameters + 44 * (width + 1) + 10 >= 30000:
        raise ValueError("global and personal readout exceed the parameter budget")
    return model


def calibrate(model, z, record, shots, mode="strict"):
    """Fit a personal ridge correction using the first valid early taps per slot."""
    if mode != "strict":
        raise ValueError("personal ridge heads require a full support prefix per class")
    heads = {}
    for hand, digit, rows in _groups(record):
        early = rows[record["early"][rows]]
        if "time" in record:
            early = early[np.argsort(record["time"][early], kind="stable")]
        support = [
            early[record["label"][early] == k][:shots] for k in np.unique(record["label"][early])
        ]
        support = [idx for idx in support if len(idx) == shots]
        if len(support) < 2:
            continue
        slots = np.array([record["label"][idx[0]] for idx in support])
        which = (model.class_ids[:, 0] == hand) & (model.class_ids[:, 1] == digit)
        ws = model.weights[which].astype(float) * model.scales[hand, digit]
        population = dict(zip(model.class_ids[which, 2], ws))
        prior = np.array([population.get(k, np.zeros(z.shape[1] + 1)) for k in slots]).T
        # Dual solve is at most 7 * shots square on an index finger. It runs at
        # setup. The frozen personal matrix below is sufficient for live prediction.
        idx = np.concatenate(support)
        x = _design(z[idx]).astype(float) / 64
        target = (record["label"][idx, None] == slots).astype(float)
        gram = x @ x.T
        ridge = max(float(np.trace(gram)) / len(x) * 0.25, 1e-4)
        correction = x.T @ np.linalg.solve(gram + np.eye(len(x)) * ridge, target - x @ prior)
        weight, scale = _quantize_readout(prior + correction)
        heads[hand, digit] = (slots, weight, scale)
    return CalibratedClassifier(heads)


def classify(heads, z, hand, finger, valid, margin=0.0):
    """Score one or more encoded queries using only the frozen personal readouts."""
    z = np.atleast_2d(z)
    hand, finger, valid = (np.broadcast_to(a, len(z)) for a in (hand, finger, valid))
    out = np.full(len(z), -1)
    confidence = np.zeros(len(z), dtype=np.float32)
    for (side, digit), (slots, weight, scale) in heads.groups.items():
        rows = np.flatnonzero((hand == side) & (finger == digit) & valid)
        scores = _design(z[rows]).astype(np.int32) @ weight.astype(np.int32)
        order = np.argsort(-scores, axis=1, kind="stable")[:, :2]
        top, second = np.take_along_axis(scores, order, axis=1).T
        confidence[rows] = (top - second) * (scale / 64)
        out[rows] = np.where(confidence[rows] >= margin, slots[order[:, 0]], -1)
    return out, confidence


def predict(model, z, record, shots, mode="strict", margin=0.0):
    heads = calibrate(model, z, record, shots, mode)
    return classify(heads, z, record["hand"], record["finger"], _mask(record), margin)
