"""Time matching, first-pass edit distance and person-cluster intervals."""

from itertools import combinations_with_replacement
from functools import lru_cache
from math import factorial, prod

import numpy as np
from rapidfuzz.distance import Levenshtein

from language import BACK, NULL
from score import effective_wpm


IDENTITY = np.arange(NULL + 1)


def event_time(r, source):
    return r["e_time"] if source == "E" else r["time"]


def match(r, source, emitted):
    """Return contact indices or -1. Ignore suppressed events before matching."""
    if source != "E":
        return np.arange(len(emitted))
    assign = np.full(len(emitted), -1)
    for hand in (0, 1):
        events = np.flatnonzero(emitted & (r["e_hand"] == hand))
        time = r["e_time"][events]
        used = np.zeros(len(time), bool)
        for i in np.flatnonzero(r["hand"] == hand):
            anchor = r["time"][i] + .012
            a, b = np.searchsorted(time, (anchor - .015 - 1e-12, anchor + .015 + 1e-12))
            choices = np.flatnonzero((~used[a:b]) & (abs(time[a:b] - anchor) <= .015)) + a
            if len(choices):
                j = choices[np.argmin(abs(time[choices] - anchor))]
                assign[events[j]], used[j] = i, True
    return assign


def visible(symbols, editing):
    text = bytearray()
    for k in symbols:
        if k == BACK and editing:
            if text:
                text.pop()
        elif k != NULL:
            text.append(k)
    return bytes(text)


def observation(r, source, decoded, groups=IDENTITY, edit=True, release=None):
    actual = groups[r["target"]]
    emitted = decoded != NULL
    assign = match(r, source, emitted)
    y = np.full(len(decoded), NULL)
    y[assign >= 0] = actual[assign[assign >= 0]]
    cells = np.zeros((NULL + 1, NULL + 1), dtype=np.int64)
    np.add.at(cells, (y[emitted], decoded[emitted]), 1)
    intended = np.bincount(actual[actual != NULL], minlength=NULL)
    cells[:NULL, NULL] = intended - cells[:NULL].sum(1)
    ref = visible(actual, edit)
    hyp = visible(decoded, edit)
    elapsed = float(r["end"] - r["start"])
    time = event_time(r, source)
    delay = (release[emitted] - time[emitted])*1000 if release is not None else []
    until_end = int((release[emitted] == r["end"]).sum()) if release is not None else 0
    return cells, Levenshtein.distance(ref, hyp), len(ref), elapsed, delay, until_end


@lru_cache
def cluster_weights(n):
    # Enumerate the empirical bootstrap exactly (6**6 equally likely ordered
    # samples) using only 462 unordered multiplicity vectors for six people.
    counts = np.array([np.bincount(ix, minlength=n) for ix in
                       combinations_with_replacement(range(n), n)])
    weight = [factorial(n) // prod(factorial(int(v)) for v in ns) for ns in counts]
    return counts, weight


def interval(point, boot, weight):
    lo, hi = np.quantile(np.repeat(boot, weight), [.025, .975])
    return [round(float(x), 5) for x in (point, lo, hi)]


def pooled_draws(by_person):
    counts, weights = cluster_weights(len(by_person))
    return np.vstack([np.ones(len(by_person), int), counts]) @ by_person, weights


def event_counts(joint):
    return [joint[:NULL, :NULL].trace(), joint[:NULL].sum(), joint[:, :NULL].sum()]


def report(observations, matrix=False):
    person = sorted({p for p, _ in observations})
    stats, hists, latencies, matrices = [], [], [], []
    aggregate = np.zeros((NULL+1, NULL+1), int)
    for p in person:
        obs = [item for key, item in observations if key == p]
        joint = sum(item[0] for item in obs)
        aggregate += joint
        matrices.append(joint[:NULL])
        hists.append(joint[:NULL].sum(1))
        c, n, m = event_counts(joint)
        stats.append([c, n, m, sum(o[1] for o in obs), sum(o[2] for o in obs), sum(o[3] for o in obs)])
        latencies.extend(v for item in obs for v in item[4])
    sample, weights = cluster_weights(len(person))
    sample = np.vstack([np.ones(len(person), dtype=int), sample])
    c, n, m, errors, ref, t = (sample @ stats).T
    speed = np.array([effective_wpm(int(cc), int(nn), int(mm), tt) for cc, nn, mm, tt in zip(c, n, m, t)])
    probs = (sample @ hists) / n[:, None]
    # Corrected useful payload at the observed symbol mix; individual letters
    # in natural prose are correlated, so this is not Shannon text capacity.
    entropy = -(probs * np.log2(np.maximum(probs, 1e-300))).sum(1)
    metrics = dict(accuracy=100*c/n, cer=100*errors/ref, wpm=speed, bits=entropy*speed/12)
    row = {k: interval(v[0], v[1:], weights) for k, v in metrics.items()}
    if matrix:
        # This second rate gives the receiver the target clock and removes
        # insertions. It measures separability, not continuous throughput.
        cm = (sample @ np.array(matrices).reshape(len(person), -1)).reshape(-1, NULL, NULL+1)
        pxy = cm / n[:,None,None]
        independent = pxy.sum(1,keepdims=True) * pxy.sum(2,keepdims=True)
        with np.errstate(divide="ignore", invalid="ignore"):
            mi = np.where(pxy > 0, pxy*np.log2(pxy/independent), 0).sum(axis=(1,2))
        mi *= n/t
        row["synchronizedMutualBits"] = interval(mi[0], mi[1:], weights)
        accepted = cm[:, :, :NULL].sum(axis=(1, 2))
        keep = accepted[1:] > 0
        row["matchedEmissionAccuracy"] = interval(100*c[0]/accepted[0],
            100*c[1:][keep]/accepted[1:][keep], np.asarray(weights)[keep])
    row.update(correct=int(c[0]), wrong=int(aggregate[:NULL, :NULL].sum() - c[0]),
               missed=int(aggregate[:NULL, NULL].sum()), extras=int(aggregate[NULL, :NULL].sum()),
               targets=int(n[0]), emitted=int(m[0]), edits=int(errors[0]), seconds=float(t[0]))
    if latencies:
        row["releaseMsP50P95Max"] = np.percentile(latencies, [50, 95, 100]).round(2).tolist()
        row["releasedAtEnd"] = sum(o[5] for _, o in observations)
    if matrix:
        row["confusion"] = [[int(a), int(b), int(aggregate[a,b])] for a,b in zip(*aggregate.nonzero())]
    return row
