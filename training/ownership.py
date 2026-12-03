"""Causal finger ownership candidates for the recorded-session comparison."""

import numpy as np


def describe(counts):
    # Widen before subtracting. A finger and the dorsal board can sit at
    # opposite int16 limits even in an otherwise valid window.
    raw = counts.astype(np.float64)
    rel = raw[:, :, :5] - raw[:, :, 5:6]
    peak = np.sqrt((rel**2).sum(-1).max(1))
    # A quiet triad must not get amplified to a full-strength vote merely
    # because the other triad carries this particular tap.
    floor = np.maximum(1, 0.1 * peak.max(axis=1, keepdims=True))
    step = np.diff(rel, axis=1)
    impact = np.sqrt((step[:, -6:, :, :3] ** 2).sum(-1).max(1))
    rotation = np.sqrt((rel[:, -8:, :, 3:] ** 2).sum(-1).mean(1))
    # The scale of each modality varies with the IMU profile and the tap.
    # Keep direction and the relative contributions of the five boards.
    blocks = []
    for frames in np.array_split(rel, 4, axis=1):
        mean = frames.mean(axis=1)
        for triad in (mean[:, :, :3], mean[:, :, 3:]):
            v = triad.reshape(len(rel), 15)
            blocks.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), floor))
    amplitudes = [
        v / np.maximum(v.max(axis=1, keepdims=True), floor) for v in (peak, impact, rotation)
    ]
    return np.stack(amplitudes, axis=1), np.concatenate(blocks, axis=1)


def early_slots(ex, hand, shots):
    early = (
        (ex["kind"] == 0)
        & ex["valid"]
        & (ex["hand"] == hand)
        & (ex["label"] >= 0)
        & (ex["time"] + 0.012 < 0.4 * ex["duration"])
    )
    for slot in np.unique(ex["label"][early]):
        rows = np.flatnonzero(early & (ex["label"] == slot))[:shots]
        if len(rows) == shots:
            yield int(ex["finger"][rows[0]]), rows


def template_scores(shape, ex, shots):
    scores = np.zeros((len(shape), 5))
    for hand in range(2):
        slots = list(early_slots(ex, hand, shots))
        if not slots:
            continue
        # Equal samples per supported slot prevent the most frequently typed
        # letter from defining this hand's reference posture.
        centers = np.stack([shape[rows].mean(axis=0) for _, rows in slots])
        posture = centers.mean(axis=0)
        centers -= posture
        on_hand = ex["hand"] == hand
        relative = shape[on_hand] - posture
        # Subtracting the squared distance to the common posture assigns zero
        # evidence to a digit with no support. The common query norm cancels.
        evidence = (2 * relative @ centers.T - (centers**2).sum(axis=1)) / 8
        digits = np.array([d for d, _ in slots])
        for d in np.unique(digits):
            scores[on_hand, d] = evidence[:, digits == d].max(axis=1)
    return scores


def ridge_scores(shape, amplitude_scores, ex, shots, regularization):
    """Learn a linear correction to the physical score from labelled slot means."""
    correction = np.zeros_like(amplitude_scores)
    for hand in range(2):
        slots = list(early_slots(ex, hand, shots))
        if not slots:
            continue
        # Solve the dual system, at most 17 rows per hand. Centering the
        # features gives shared resting orientation no discriminating power.
        design = np.stack([shape[rows].mean(axis=0) for _, rows in slots]) / np.sqrt(8)
        posture = design.mean(axis=0)
        design -= posture
        residual = np.stack(
            [np.eye(5)[d] - amplitude_scores[rows].mean(axis=0) for d, rows in slots]
        )
        gram = design @ design.T
        gram.flat[:: len(slots) + 1] += regularization
        coefficients = design.T @ np.linalg.solve(gram, residual)
        on_hand = ex["hand"] == hand
        correction[on_hand] = (shape[on_hand] / np.sqrt(8) - posture) @ coefficients
    return correction


def calibrated_transient(scores, ex, shots):
    # A weaker board can still belong to the striking finger. Estimate the
    # typical acting amplitude per finger, giving each slot equal weight and
    # retaining two unit-amplitude prior observations for sparse calibrations.
    adjusted = scores.copy()
    for hand in range(2):
        counts = np.full(5, 2.0)
        total = counts.copy()
        for digit, rows in early_slots(ex, hand, shots):
            counts[digit] += 1
            total[digit] += scores[rows, digit].mean()
        adjusted[ex["hand"] == hand] *= counts / total
    return adjusted


# Vary impact, peak and rotation emphasis. A pure rotation and a pure
# acceleration are both valid IMU inputs to the production decoder.
BLENDS = [(0.1, 0.8, 0.1), (0.25, 0.5, 0.25), (0.5, 0.25, 0.25), (0.25, 0.25, 0.5)]
TEMPLATE_WEIGHTS = [0.5, 1.0, 2.0, 4.0]
MARGINS = [0.025, 0.05, 0.1, 0.15, 0.2, 0.3, 0.45, 0.6, 0.8]


def candidates():
    for blend in BLENDS:
        yield "transient", blend, 0.0
        for weight in TEMPLATE_WEIGHTS:
            yield "template", blend, weight
        for regularization in (0.03, 0.1, 0.3):
            yield "ridge", blend, regularization


def predict(amplitude, shape, personal, ex, shots, method, blend, strength):
    score = np.einsum("b,nbd->nd", blend, amplitude)
    score /= np.maximum(score.max(axis=1, keepdims=True), np.finfo(float).eps)
    if method == "transient":
        score = calibrated_transient(score, ex, shots)
    elif method == "template":
        score += strength * personal
    elif method == "ridge":
        score += ridge_scores(shape, score, ex, shots, strength)
    order = np.argsort(-score, axis=1, kind="stable")[:, :2]
    first, second = np.take_along_axis(score, order, axis=1).T
    # A fitted posture alone cannot identify a contact when all boards agree.
    return order[:, 0], np.where(amplitude[:, 0].max(axis=1) > 0, first - second, 0)
