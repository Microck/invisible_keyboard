"""Replay held receipts, label proposals after inference, and pool whole typists."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

from policy import Candidates, FEATURES, Head, UNMATCHED, adapt, fit_head, hand_candidates, sigmoid
from temporal import LongHistory, PERSONAL_EVENTS, personal_events

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "joint"))
import evaluate as lane_e
from data import load_streams
from score import score_stream, support_indices

E_POLICIES = ((6., True, .85, .04), (6., False, .97, .04))
FIELDS = ("correct", "substituted", "missed", "inserted", "unmatched", "effectiveWpm")


def match(times, contact, labels):
    """Canonical source-order, same-hand match, with labels inaccessible to inference."""
    truth = np.full(len(times), UNMATCHED, dtype=int)
    assigned = times.copy()
    lo = np.searchsorted(times, contact + .012 - .015 - 1e-12)
    hi = np.searchsorted(times, contact + .012 + .015 + 1e-12, side="right")
    for i in np.flatnonzero(hi > lo):
        js = np.arange(lo[i], hi[i])
        distance = abs(times[js] - contact[i] - .012)
        accept = (truth[js] == UNMATCHED) & (distance <= .015)
        if accept.any():
            j = js[accept][distance[accept].argmin()]
            truth[j], assigned[j] = labels[i], contact[i]
    return truth, assigned


@dataclass
class Trial:
    person: int
    wear: int
    side: int
    obs: Candidates
    head: Head | None
    truth: np.ndarray
    quarter: np.ndarray


def support(encoder, ex, side, stream, ix):
    if not len(ix):
        return np.empty(0), np.empty((0, len(encoder.digit))), np.empty((0, 5, 24), "f"), np.empty(0, int)
    endpoints = np.searchsorted(stream.time, ex["time"][ix] + .012, side="right") - 1
    return (*lane_e.encode(encoder, stream.windows(endpoints), np.full(len(ix), side)), ex["label"][ix])


def collect(root, encoder, people, configs, *, wide=False, detailed=False, baseline=False):
    """No cross-mount state. A recording contributes wall time exactly once."""
    layout = json.loads((root / "joint/examples/layout.json").read_bytes())
    trials = {cfg: [] for cfg in configs}
    exposure = np.zeros((len(people), 4, 2))  # targets, wall seconds
    official = np.zeros((len(E_POLICIES), len(people), 4), dtype=int)  # C, W, negative, unmatched
    checked_prefix = set()
    for person, name in enumerate(people):
        for mount in (0, 1):
            file = f"{name}-{mount}.npz"
            example = root / "joint/examples" / file
            with np.load(example) as f:
                fields = f.files if baseline else ("kind", "valid", "time", "hand", "label", "duration")
                ex = {k: f[k] for k in fields}
            ex["condition"] = "reference" if mount == 0 else "alternate"
            end = float(ex["duration"])
            start = end / 2 + .1
            def quarter(t):
                return np.clip(((t - start) * 4 / (end - start)).astype(int), 0, 3)
            contacts = (ex["kind"] == 0) & (ex["time"] >= start)
            targets = contacts & (ex["label"] >= 0)
            exposure[person, :, 0] += np.bincount(quarter(ex["time"][targets]), minlength=4)
            exposure[person, :, 1] += (end - start) / 4
            pair = load_streams(root / "joint/dense" / file, example)
            groups = support_indices(ex, 3)
            emissions = defaultdict(list)
            if baseline:
                official_head = lane_e.personal(encoder, ex, layout, 3)
            for h, stream in enumerate(pair):
                if wide:
                    stream = LongHistory(stream)
                encoded = lane_e.encoded_stream(encoder, stream, h, end / 2)
                if encoded is None:
                    continue
                time, _, tap, slots, z = encoded
                if baseline:
                    for cfg, arr in lane_e.emitted(encoded, h, official_head, E_POLICIES):
                        emissions[cfg].append(arr)
                ix = np.array([i for (side, _), inds in groups.items() if side == h for i in inds], dtype=int)
                early = support(encoder, ex, h, stream, ix)
                event_heads = (personal_events(encoder, stream, h, ex["time"][ix], ex["label"][ix], end * .4)
                               if any(c[0] in PERSONAL_EVENTS for c in configs) else None)
                onhand = contacts & (ex["hand"] == h)
                for mode in sorted({cfg[0] for cfg in configs}):
                    head = fit_head(layout, h, early, mode, event_heads)
                    policies = [cfg[1:] for cfg in configs if cfg[0] == mode]
                    for policy, obs in hand_candidates(time, tap, slots, z, head, policies, start, detailed):
                        if detailed and (mode, policy) not in checked_prefix and len(obs.time) >= 8:
                            # Cut exactly at a real receipt midway through the
                            # proposals. Neither a later peak nor future motion
                            # may change an already visible timestamp, key or score.
                            cut = np.searchsorted(time, obs.time[len(obs.time) // 2], side="right")
                            _, prefix = next(hand_candidates(time[:cut], tap[:cut], slots[:cut], z[:cut],
                                                            head, [policy], start, False))
                            n = np.searchsorted(obs.time, time[cut - 1], side="right")
                            np.testing.assert_array_equal(prefix.time, obs.time[:n])
                            np.testing.assert_array_equal(prefix.key, obs.key[:n])
                            np.testing.assert_allclose(prefix.features, obs.features[:n], rtol=0, atol=1e-5)
                            checked_prefix.add((mode, policy))
                        truth, at = match(obs.time, ex["time"][onhand], ex["label"][onhand])
                        trials[(mode, *policy)].append(
                            Trial(person, mount, h, obs, head if detailed else None, truth, quarter(at))
                        )
            if baseline:
                for j, cfg in enumerate(E_POLICIES):
                    arr = lane_e.pool_events(emissions[cfg])
                    row = score_stream(ex, layout, name, *arr)["all"]
                    c, w = row["exact"], row["keys"] - row["exact"] - row["abstain"]
                    official[j, person] += [c, w, row["negativeKeys"], row["extra"]]
    return trials, exposure, official


def fit_confidence(x, correct):
    """Ridge logistic regression on emitted proposals, including all unmatched ones."""
    x = x.astype(float)
    n = len(x)
    coef = np.zeros(FEATURES)
    penalty = np.full(FEATURES, 0.002)
    penalty[0] = 1e-6
    for _ in range(24):
        p = sigmoid(x @ coef)
        grad = x.T @ (p - correct) / n + penalty * coef
        hess = (x.T * (p * (1 - p))) @ x / n + np.diag(penalty)
        step = np.linalg.solve(hess, grad)
        coef -= step / max(1., np.linalg.norm(step) / 2)
        if np.max(abs(step)) < 1e-6:
            break
    return coef.astype("f")


def crossfit(trials, people):
    x = np.concatenate([r.obs.features for r in trials])
    correct = np.concatenate([r.obs.key == r.truth for r in trials])
    owner = np.concatenate([np.full(len(r.truth), r.person) for r in trials])
    leave_out = [fit_confidence(x[owner != i], correct[owner != i]) for i in range(people)]
    return leave_out, fit_confidence(x, correct)


def counts(trials, coefs, n_people, online=False, update_at=.60):
    bins = np.zeros((n_people, 4, 102, 4), dtype=int)
    audit = dict(updates=0, changedKeys=0, maxDirectionShift=0., raw=[], calibrated=[], exact=[])
    for r in trials:
        coef = coefs[r.person]
        if online:
            key, p, (updates, shift) = adapt(r.obs, r.head, coef, update_at)
            audit["updates"] += updates
            audit["changedKeys"] += int(np.sum(key != r.obs.key))
            audit["maxDirectionShift"] = max(audit["maxDirectionShift"], shift)
        else:
            key, p = r.obs.key, sigmoid(r.obs.features @ coef)
        bucket = np.rint(100 * p).astype(int)
        outcome = np.select((key == r.truth, r.truth >= 0, r.truth == -1), (0, 1, 2), default=3)
        index = (r.quarter * 102 + bucket) * 4 + outcome
        bins[r.person] += np.bincount(index, minlength=4 * 102 * 4).reshape(4, 102, 4)
        audit["raw"].append(r.obs.raw)
        audit["calibrated"].append(p)
        audit["exact"].append(key == r.truth)
    for k in ("raw", "calibrated", "exact"):
        audit[k] = np.concatenate(audit[k])
    return bins[:, :, ::-1].cumsum(axis=2)[:, :, ::-1], audit


def reliability(conf, exact):
    b = np.minimum((conf * 10).astype(int), 9)
    n = np.bincount(b, minlength=10)
    c = np.bincount(b, weights=exact, minlength=10)
    sums = np.bincount(b, weights=conf, minlength=10)
    return dict(brier=float(np.mean((conf - exact) ** 2)), ece=float(abs(sums - c).sum() / len(b)),
                bins=[[int(k), int(hit), round(float(s / k), 5) if k else None]
                      for k, hit, s in zip(n, c, sums)])


def metrics(raw, exposure):
    c, w, neg, extra = np.moveaxis(raw, -1, 0)
    n, t = np.moveaxis(exposure, -1, 0)
    inserted = neg + extra
    return np.stack((c, w, n - c - w, inserted, extra,
                     12 * n / t * c / np.maximum(n + w + inserted, 1)), axis=-1)


def point(row):
    return {k: (round(float(v), 5) if k == "effectiveWpm" else int(v)) for k, v in zip(FIELDS, row)}


def thresholds(grid, exposure):
    raw = grid.sum(axis=(0, 1))
    curve = metrics(raw, exposure.sum(axis=(0, 1)))
    primary = max(range(102), key=lambda k: (curve[k, -1], curve[k, 0], -curve[k, 3]))
    cautious = max((k for k in range(102) if curve[k, 4] <= 201),
                   key=lambda k: (curve[k, 0], -curve[k, 4], -curve[k, 3]))
    return primary, cautious, curve


def cohort_weights(n):
    # 6^6 possible ordered resamples; enumerate them instead of adding seed noise.
    ids = np.asarray(list(product(range(n), repeat=n)), dtype=np.int8)
    return np.column_stack([(ids == i).sum(1) for i in range(n)])


def interval(raw_by_person, exposure_by_person, weights):
    exp = weights @ exposure_by_person
    rows = metrics(weights @ raw_by_person, exp)
    # Express count intervals at the original number of targets. Otherwise the
    # low end of a count CI mostly says a resampled person typed fewer characters.
    rows[:, :5] *= exposure_by_person[:, 0].sum() / exp[:, :1]
    lo, hi = np.percentile(rows, [2.5, 97.5], axis=0)
    return {k: ([round(float(a), 4), round(float(b), 4)] if k == "effectiveWpm" else
                [int(np.floor(a)), int(np.ceil(b))]) for k, a, b in zip(FIELDS, lo, hi)}


def quartiles(grid, exposure, tau):
    return [point(v) for v in metrics(grid[:, :, tau].sum(0), exposure.sum(0))]
