"""Replay the three-shot integrated detector at fixed operating points on v3."""

import hashlib
import json
from importlib import import_module
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from inference import PackedEncoder
from ownership import describe, predict
from recorded import embeddings, finger_windows

data = import_module("session-data")
slots = import_module("session-score")
V3 = "25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07"
THRESHOLDS = (0.55, 0.65, 0.70, 0.75, 0.80, 0.85, 0.875, 0.90, 0.925, 0.95)
BASE = "0.9"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Archive:
    def __init__(self, root):
        self.root = Path(root)
        manifest = self.root / "MANIFEST.json"
        if digest(manifest) != V3:
            raise ValueError("not the pinned corrected v3 manifest")
        self.files = json.loads(manifest.read_text())["files"]
        self.splits = json.loads(self.verified("examples/splits.json").read_text())
        self.layout = json.loads(self.verified("examples/layout.json").read_text())
        self.encoder = PackedEncoder(self.verified("model/encoder.bin"))

    def verified(self, name):
        path = self.root / name
        if digest(path) != self.files[name]:
            raise ValueError(f"v3 hash mismatch: {name}")
        return path

    def recording(self, name):
        with np.load(self.verified(f"examples/{name}.npz")) as a:
            ex = {k: a[k] for k in ("kind", "time", "duration", "label", "physical", "finger",
                                    "hand", "valid", "x", "exposure", "all_press", "unassigned")}
        with np.load(self.verified(f"joint/dense/{name}.npz")) as a:
            if str(a["frozen_sha256"]) != self.files[f"joint/examples/{name}.npz"]:
                raise ValueError("dense stream is bound to a different archive")
            return ex, [{k: a[f"{k}{h}"] for k in ("raw", "time", "valid")} for h in (0, 1)]


def similarity(raw, templates):
    """Best cosine before and after the product's symmetric threefold gain cap."""
    relative = raw[:, :5].astype(float) - raw[:, 5:6]
    means = sliding_window_view(relative, 4, axis=0).mean(-1)
    n = len(raw) - 15
    bins = np.stack([means[k:k+n] for k in (0, 4, 8, 12)], axis=2)
    shape = data.shape_vectors(bins)
    power = (shape * shape).sum(-1)
    cosine, capped = np.zeros(len(raw)), np.zeros(len(raw))
    for digit, reference in templates.values():
        target = reference @ reference
        dot = shape[:, digit] @ reference
        norm = np.maximum(np.sqrt(power[:, digit] * target), 1)
        cosine[15:] = np.maximum(cosine[15:], dot / norm)
        norm = np.maximum(norm, np.maximum(target, power[:, digit]) / 3)
        capped[15:] = np.maximum(capped[15:], dot / norm)
    return cosine, capped


def peaks(scores, valid):
    # The receipt is the confirming sample, one frame after the peak.
    scores = np.where(valid, scores, 0)
    return np.flatnonzero(valid[2:] & valid[1:-1] & (scores[1:-1] > scores[:-2])
                          & (scores[1:-1] >= scores[2:])) + 2


def suppress(rows, valid):
    # A rejected window resets the native segmenter's cooldown.
    reset = np.maximum.accumulate(np.where(valid, -1, np.arange(len(valid))))
    keep = []
    last = -12
    for j in rows:
        if j - last >= 12 or reset[j] > last:
            keep.append(j)
            last = j
    return np.asarray(keep, dtype=int)


def rank_events(support, raw, hand, level, encoder, owner_config):
    """Fit on early contacts; no annotated query enters the owner or slot head."""
    n = len(support["x"])
    fit_and_query = {k: np.r_[support[k], v] for k, v in
            (("kind", np.ones(len(hand), int)), ("valid", np.ones(len(hand), bool)),
             ("time", np.zeros(len(hand))), ("label", np.full(len(hand), -1)), ("hand", hand),
             ("finger", np.full(len(hand), -1)))}
    fit_and_query["duration"] = support["duration"]
    parts = [describe(support["x"])] if n else []
    parts += [describe(raw[i:i+256]) for i in range(0, len(raw), 256)]
    if not parts:
        return np.empty(0, int), np.empty((0, 0), int), np.empty(0, int)
    amp, shape = (np.concatenate(x, axis=0) for x in zip(*parts))
    owner, lead = predict(amp, shape, None, fit_and_query, 3, owner_config["method"],
                          owner_config["blend"], owner_config["strength"])
    owner = np.where(lead[n:] >= owner_config["margin"], owner[n:], -1)
    heads = slots.fit_head(embeddings(encoder, finger_windows(support["x"])), support, 3) if n else {}
    # -2 is padding. -1 is the real, supported noncanonical/negative class.
    ranked = np.full((len(raw), max((len(h[2]) for h in heads.values()), default=0)), -2)
    output = np.full(len(raw), -1)
    for (h, digit), head in heads.items():
        rows = np.flatnonzero((hand == h) & (owner == digit) & level)
        centers, variance, labels = head
        for i in range(0, len(rows), 256):
            batch = rows[i:i+256]
            z = encoder(finger_windows(raw[batch])[:, digit])
            dist = ((z[:, None] - centers) ** 2 / variance).sum(-1)
            order = np.argsort(dist, axis=1, kind="stable")
            ranked[batch, :len(labels)] = labels[order]
            near, far = np.take_along_axis(dist, order[:, :2], axis=1).T
            output[batch] = np.where(far >= 1.25 * np.maximum(near, np.finfo(float).eps),
                                     labels[order[:, 0]], -1)
    return owner, ranked, output


def replay(archive, name, config, settings):
    ex, streams = archive.recording(name)
    start = float(ex["duration"]) / 2 + 0.1
    fit = (ex["kind"] == 0) & ex["valid"] & (ex["time"] + 0.012 < 0.4 * ex["duration"])
    support = {k: ex[k][fit] for k in ("x", "kind", "valid", "hand", "time", "label", "finger")}
    support["duration"] = ex["duration"]
    truth = np.flatnonzero((ex["kind"] == 0) & (ex["time"] >= start))
    truth = truth[np.argsort(ex["time"][truth], kind="stable")]
    contacts = {k: ex[k][truth] for k in ("time", "hand", "finger", "label", "physical")}
    unknown = np.sort([e["time"] for e in json.loads(str(ex["unassigned"])) if e["time"] >= start])
    np.testing.assert_array_equal(np.sort(np.r_[contacts["time"], unknown]),
                                  ex["all_press"][ex["all_press"] >= start])
    selection = {s: [] for s in settings}
    windows, times, hands, levels, diagnostics = [], [], [], [], []
    for h, stream in enumerate(streams):
        lo = np.searchsorted(stream["time"], float(ex["duration"]) / 2)
        raw, t, valid = (stream[k][lo:] for k in ("raw", "time", "valid"))
        valid[:15] = False
        f = support["hand"] == h
        templates = data.contact_templates(support["x"][f], support["label"][f], support["finger"][f])
        loose, score = similarity(raw, templates)
        p = peaks(score, valid)
        strong = p[score[p-1] >= 0.90]
        end = {s: suppress(p[score[p-1] >= float(s)], valid) for s in settings}
        end = {s: r[t[r] >= start] for s, r in end.items()}
        native = (ex["kind"] == 1) & (ex["time"] >= start) & (ex["hand"] == h)
        np.testing.assert_array_equal(t[end[BASE]], ex["time"][native])
        valid_pair = np.flatnonzero(valid[1:] & valid[:-1]) + 1
        valid_pair = valid_pair[t[valid_pair] >= start]
        diagnostics.append(dict(
            supported=list(templates), valid=t[valid_pair], cosine=t[valid_pair[loose[valid_pair-1] >= .9]],
            gain=t[valid_pair[score[valid_pair-1] >= .9]], peak=t[strong[t[strong] >= start]],
            receipt=t[end[BASE]]))
        union = np.unique(np.concatenate(list(end.values())))
        raw_windows = raw[union[:, None] + np.arange(-15, 1)]
        np.testing.assert_array_equal(raw_windows[np.searchsorted(union, end[BASE])], ex["x"][native])
        for s in settings:
            selection[s].append(sum(map(len, times)) + np.searchsorted(union, end[s]))
        relative = raw_windows[:, :, :5].astype(float) - raw_windows[:, :, 5:6]
        energy = (relative * relative).sum(-1).max(axis=(1, 2))
        threshold = json.loads(str(ex["exposure"]))[h]["threshold"]
        levels.append(energy >= (threshold if threshold is not None else np.inf))
        times.append(t[union])
        hands.append(np.full(len(union), h, int))
        windows.append(raw_windows)
    hand, level = np.concatenate(hands), np.concatenate(levels)
    owner, ranked, output = rank_events(support, np.concatenate(windows), hand, level, archive.encoder, config)
    events = dict(time=np.concatenate(times), hand=hand, owner=owner, ranked=ranked,
                  output=output, level=level)
    return contacts, unknown, events, {s: np.concatenate(rows) for s, rows in selection.items()}, \
        diagnostics, float(ex["duration"]) - start
