"""Measure complete warm batch-one scoring on a single CPU from raw hand counts."""

import os
import platform
from time import perf_counter_ns

import numpy as np

if __package__:
    from .runtime import personal_scores
else:
    from runtime import personal_scores


def measure(encoder, x, hands, head, weight=2.0, only_supported=True, decision=None):
    """Cycle observed raw windows. A caller can include its causal event decision."""
    if not len(x) or len(x) != len(hands):
        raise ValueError("benchmark needs observed windows with hand identities")
    initial_affinity = os.sched_getaffinity(0)
    core = min(initial_affinity)
    timings = []
    if decision is None:

        def decision(tap, logits, i):
            slot = logits.argmax()
            return int(slot) if tap >= 0 and np.isfinite(logits[slot]) else -1

    try:
        os.sched_setaffinity(0, {core})
        for i in range(2100):
            j = i % len(x)
            start = perf_counter_ns()
            hand = hands[j : j + 1]
            tap, scores, z = encoder(x[j : j + 1], hand)
            scores = personal_scores(scores, z, hand, head, weight, only_supported)
            decision(tap[0], scores[0], j)
            elapsed = perf_counter_ns() - start
            if i >= 100:
                timings.append(elapsed / 1e6)
    finally:
        os.sched_setaffinity(0, initial_affinity)
    return {
        "n": len(timings),
        "warmup": 100,
        "distinctWindows": len(x),
        "ms": np.percentile(timings, [50, 95, 99]).tolist(),
        "pinnedCore": core,
        "architecture": platform.machine(),
        "numpyVersion": np.__version__,
    }
