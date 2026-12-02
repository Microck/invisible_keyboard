"""Causal event output from learned probabilities on consecutive hand receipts."""

from dataclasses import dataclass

import numpy as np


def confidence(tap, logits):
    """Maximum joint probability P(mapped tap) P(slot | tap, hand)."""
    slots = np.argmax(logits, axis=-1)
    best = np.take_along_axis(logits, slots[..., None], axis=-1)
    available = np.isfinite(best)
    normalized = logits - np.where(available, best, 0)
    conditional = 1 / np.maximum(np.exp(normalized).sum(-1), 1)
    p = np.exp(-np.logaddexp(0, -np.asarray(tap))) * conditional
    return np.where(available[..., 0], p, 0), slots


@dataclass
class Emitter:
    threshold: float
    refractory: float
    older: float = -np.inf
    previous: float = -np.inf
    previous_slot: int = -1
    receipt: float = -np.inf
    last_emission: float = -np.inf

    def step(self, t, p, slot):
        """Return an enabled slot or -1 at this receipt. Clear history across gaps."""
        if not 0 < t - self.receipt <= 0.008:
            self.older = self.previous = -np.inf
            self.last_emission = -np.inf
        emit = (
            self.previous >= self.threshold
            and self.previous > self.older
            and self.previous >= p
            and t - self.last_emission >= self.refractory
        )
        output = self.previous_slot if emit else -1
        if emit:
            self.last_emission = t
        self.older, self.previous = self.previous, p
        self.receipt, self.previous_slot = t, slot
        return output


def peak_rows(t, prob, slots):
    """Vectorize the same one-frame confirmation for dense offline replay."""
    if len(t) < 2:
        return np.array([], int), np.array([], int)
    adjacent = np.diff(t) <= 0.008
    rising = np.r_[True, (~adjacent) | (prob[1:] > prob[:-1])]
    peaked = rising[:-1] & adjacent & (prob[:-1] >= prob[1:])
    prior = np.flatnonzero(peaked)
    return prior + 1, slots[prior]


def commits(t, peak, score, threshold, refractory):
    """Indices into the peak arrays that pass the streaming output policy."""
    eligible = np.flatnonzero(score >= threshold)
    if not len(eligible):
        return eligible
    segments = np.cumsum(np.r_[False, np.diff(t) > 0.008])
    retained = []
    previous_segment, previous_time = -1, -np.inf
    for i in eligible:
        j = peak[i]
        if segments[j] != previous_segment or t[j] - previous_time >= refractory:
            retained.append(i)
            previous_time, previous_segment = t[j], segments[j]
    return np.asarray(retained, dtype=np.intp)
