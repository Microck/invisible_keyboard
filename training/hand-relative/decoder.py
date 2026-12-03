"""A hand offset grid with uniform key priors and bounded fixed-lag smoothing."""

from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ladder"))
import evaluate as ladder

PITCH = 19.05
GRID = np.arange(-15, 16, dtype="f") * (PITCH / 2.5)
STATES = np.stack(np.meshgrid(GRID, GRID, indexing="ij"), axis=-1).reshape(-1, 2)
UNIFORM = np.full((len(GRID), len(GRID)), 1. / len(STATES), "f")
LAGS = (0, 1, 3)
VIEWS = ("none", "turn", "burst", "both")


@dataclass
class Ridge:
    center: np.ndarray
    scale: np.ndarray
    weights: np.ndarray
    offset: np.ndarray

    @classmethod
    def fit(cls, x, y):
        x, y = x.astype(float), y.astype(float)
        center = x.mean(0)
        scale = np.maximum(x.std(0), 1e-5)
        z = np.clip((x-center)/scale, -8, 8)
        offset = y.mean(0)
        weights = np.linalg.solve(z.T @ z + .08 * len(z) * np.eye(z.shape[1]), z.T @ (y-offset))
        return cls(center, scale, weights, offset)

    def __call__(self, x):
        return np.clip((x-self.center)/self.scale, -8, 8) @ self.weights + self.offset


def slots(record, group, valid):
    support = np.flatnonzero(record.early & group & valid)
    support = support[np.argsort(record.time[support], kind="stable")]
    return {k: ids[:3] for k in np.unique(record.y[support])
            if len(ids := support[record.y[support] == k]) >= 3}


def prototypes(keys, support, z, group, population):
    """Same translated centroid head as J. Class counts do not enter the logits."""
    centers = np.stack([z[support[k]].mean(0) for k in keys])
    known = np.array([k >= 0 and (*group, k) in population for k in keys])
    if known.any():
        prior = np.stack([population[(*group, k)] for k in keys[known]])
        shift = (centers[known] - prior).mean(0)
        centers[known] = (3 * centers[known] + 2 * (prior+shift)) / 5
    return centers


def dorsal_cues(r):
    # J's four signed 50 ms bins: relative acceleration, dorsal acceleration,
    # relative angular velocity, dorsal angular velocity. Acceleration changes
    # suppress sustained gravity; no integration of acceleration to position.
    phase = r.x["R6"][:, 15:63].reshape(-1, 4, 4, 3)
    rate = phase[:, :, 3] * .05
    acc = phase[:, :, 1]
    return rate.reshape(-1, 12), (acc[:, 1:] - acc[:, :-1]).reshape(-1, 9)


def cue_pairs(r, ids, view, source):
    previous, current = ids[:-1], ids[1:]
    dt = r.time[current] - r.time[previous]
    if source == "contact":
        turn, burst = dorsal_cues(r)
        cue = {"turn": turn, "burst": burst, "both": np.column_stack((turn, burst))}[view]
        x = np.column_stack((cue[previous], cue[current]))
        valid = r.valid["R6"][current] & r.valid["R6"][previous]
    else:
        # prepare.py records complete intervals in chronological order per hand.
        cue = r.cues[source][current]
        x = {"turn": cue[:, :6], "burst": cue[:, 6:], "both": cue}[view]
        valid = np.isfinite(x).all(1)
    x = np.column_stack((x, np.log1p(np.maximum(dt, 0))))
    valid &= dt <= 1.
    return x, valid


def fit_motion(train, source):
    """Predict inter-press displacement from signals, supervised only on training hands."""
    models = {}
    for h in (0, 1):
        for view in VIEWS[1:]:
            chunks, targets = [], []
            for r in train:
                ids = np.flatnonzero(r.hand == h)
                ids = ids[np.argsort(r.time[ids], kind="stable")]
                x, ok = cue_pairs(r, ids, view, source)
                delta = np.diff(r.origin[ids, :2], axis=0)
                ok &= np.isfinite(delta).all(1)
                chunks.append(x[ok])
                targets.append(delta[ok])
            models[h, view] = Ridge.fit(np.concatenate(chunks), np.concatenate(targets))
    return models


@dataclass
class Model:
    rung: str
    source: str
    encoder: object
    population: dict
    project: dict
    sigma: dict
    temperature: float
    key_xy: np.ndarray
    motion: dict


def fit(train, rung, key_table, motion, source):
    name = {"R2": "shrinkage_lda", "R6": "fisher"}[rung]
    encoder = next(e for n, e in ladder.encoders(train, rung) if n == name)
    emb = [encoder.apply(r, rung) for r in train]
    pop, _ = ladder.population(train, emb, rung)
    # The study's factory geometry is registered with training contacts only.
    # In particular this accounts for where a thumb lands on the long spacebar.
    centers = key_table.copy()
    for k in np.flatnonzero(np.isfinite(key_table).all(1)):
        samples = np.concatenate([r.x["R1"][(r.y == k) & r.valid["R1"], :2] for r in train])
        if len(samples):
            centers[k] = np.median(samples, axis=0)
    project, sigma, true_distance = {}, {}, []
    for h in (0, 1):
        for f in range(5):
            group = h, f
            xs, targets, residual_targets = [], [], []
            for r, z in zip(train, emb):
                sel = (r.hand == h) & (r.finger == f)
                good = sel & r.valid[rung] & r.valid["R1"] & np.isfinite(r.origin).all(1)
                xs.append(r.x[rung][good])
                targets.append(r.x["R1"][good, :2] - r.origin[good, :2])
                iy = r.y[good]
                expected = np.full((len(iy), 2), np.nan)
                mapped = iy >= 0
                expected[mapped] = centers[iy[mapped]] - r.origin[good, :2][mapped]
                residual_targets.append(expected)
                support = slots(r, sel, r.valid[rung])
                keys = np.array(list(support), int)
                if len(keys) >= 2:
                    c = prototypes(keys, support, z, group, pop)
                    for j, k in enumerate(keys):
                        q = good & r.later & (r.y == k)
                        if q.any():
                            true_distance.extend(ladder.distance2(z[q], c[j:j+1])[:, 0])
            x = np.concatenate(xs)
            if not len(x):
                raise ValueError(f"no training reach for {group}")
            project[group] = Ridge.fit(x, np.concatenate(targets))
            err = np.concatenate(residual_targets) - project[group](x)
            finite = np.isfinite(err).all(1)
            # Median radial error of an isotropic 2D Gaussian is 1.177 sigma.
            sigma[group] = (np.clip(np.median(np.linalg.norm(err[finite], axis=1)) / 1.177, 6, 40)
                            if finite.any() else PITCH)
    return Model(rung, source, encoder, pop, project, sigma, max(np.median(true_distance), 1e-6), centers, motion)


@dataclass
class Event:
    idx: int
    rank: int
    keys: np.ndarray
    local: np.ndarray
    shape: np.ndarray


@dataclass
class Hand:
    ids: np.ndarray
    time: np.ndarray
    events: list
    initial: np.ndarray
    cue_delta: dict
    center: np.ndarray


def prepare_hand(r, h, model, z, common):
    """Fit on early labels; subsequent rows contribute only observations and routing."""
    rung = model.rung
    valid = r.common if common else r.valid[rung]
    later = np.flatnonzero(r.later)
    order = later[np.argsort(r.time[later], kind="stable")]
    ranks = np.full(len(r.y), -1, int)
    ranks[order] = np.arange(len(order))
    ids = order[r.hand[order] == h]
    if not len(ids):
        return None
    blocks, origins = {}, []
    for f in range(5):
        g = h, f
        group = (r.hand == h) & (r.finger == f)
        support = slots(r, group, valid)
        if len(support) < 2:
            continue
        keys = np.asarray(list(support))
        centers = prototypes(keys, support, z, g, model.population)
        for k in keys[keys >= 0]:
            origins.extend(model.key_xy[k] - model.project[g](r.x[rung][support[k]]))
        q = ids[(r.finger[ids] == f) & valid[ids]]
        if not len(q):
            continue
        d = ladder.distance2(z[q], centers)
        prob = np.exp(np.maximum(-(d - d.min(1, keepdims=True))/model.temperature, -60))
        prob /= prob.sum(1, keepdims=True)
        reach = model.project[g](r.x[rung][q])
        for j, row in enumerate(q):
            blocks[row] = keys, prob[j], reach[j], model.sigma[g]
    # A finite working region is centered with labeled calibration taps, never
    # with a test position. A hand with no supported mapped slots cannot emit.
    center = np.median(origins, axis=0) if origins else np.zeros(2)
    states = STATES + center
    events = []
    for row in ids:
        if row not in blocks:
            events.append(Event(row, ranks[row], np.array([ladder.INVALID]), np.ones(1, "f"),
                                np.ones((1, len(states)), "f")))
            continue
        keys, q, reach, sigma = blocks[row]
        shape = np.ones((len(keys), len(states)), "f")
        for i, k in enumerate(keys):
            if k < 0:
                continue  # An unmodeled key supplies no surface constraint.
            pos = model.key_xy[k] - reach
            d2 = np.sum((states - pos)**2, axis=1)
            # Unit mean likelihood under a uniform initial hand location,
            # apart from the finite operating region's boundary.
            area = len(states) * (GRID[1] - GRID[0])**2
            shape[i] = area/(2*np.pi*sigma*sigma) * np.exp(-.5*d2/(sigma*sigma))
        events.append(Event(row, ranks[row], keys, q, shape))
    initial = None
    if np.isfinite(r.origin[ids[0], :2]).all():
        d2 = np.sum((states-r.origin[ids[0], :2])**2, axis=1)
        weight = np.exp(-.5*(d2-d2.min()) / (GRID[1]-GRID[0])**2).reshape(UNIFORM.shape)
        initial = (weight/weight.sum()).astype("f")
    cue_delta = {"none": np.zeros((len(ids)-1, 2), "f")}
    for view in VIEWS[1:]:
        x, ok = cue_pairs(r, ids, view, model.source)
        delta = np.zeros((len(x), 2), "f")
        delta[ok] = np.clip(model.motion[h, view](x[ok]), -100, 100)
        cue_delta[view] = delta
    return Hand(ids, r.time[ids], events, initial, cue_delta, center)


def transition(delta, dt, step):
    # The diffuse part allows relocation. A long pause removes memory, but it
    # never reveals the true position at the start of the next phrase.
    reset = 1. if dt > 1 else .025 + .1*dt
    sd = max(3., step * np.sqrt(max(.035, min(dt, 1.))/.25))
    dist = GRID[None, :] - GRID[:, None]
    def axis(mu):
        t = np.exp(-.5*((dist - mu)/sd)**2)
        return t / t.sum(axis=1, keepdims=True)
    return axis(delta[0]), axis(delta[1]), reset


def decode(hand, *, step, weight, view, known, lags=LAGS, fixed_gate=False, location=None):
    """Forward grid posterior; future messages stop at the specified global press."""
    initial = hand.initial if known and hand.initial is not None else UNIFORM
    n = len(hand.events)
    out = {lag: np.empty(n, int) for lag in lags}
    if weight == 0 and location is None:
        raw = np.array([e.keys[e.local.argmax()] for e in hand.events])
        return {lag: raw.copy() for lag in lags}
    transitions = [None] + [transition(d, t, step) for d, t in zip(hand.cue_delta[view], np.diff(hand.time))]
    ranks = np.asarray([e.rank for e in hand.events])
    likelihood = [((1-weight) + weight*e.shape) * e.local[:, None] for e in hand.events]
    evidence = [ll.sum(0).reshape(UNIFORM.shape) for ll in likelihood]
    posterior = initial
    for j, (e, ll) in enumerate(zip(hand.events, likelihood)):
        if j:
            tx, ty, reset = transitions[j]
            prior = (1-reset) * (tx.T @ posterior @ ty) + reset * UNIFORM
        else:
            prior = initial
        joint = ll * prior.ravel()
        posterior = (prior * evidence[j])
        posterior /= posterior.sum()
        if location is not None:
            location[e.idx] = hand.center + [posterior.sum(1) @ GRID, posterior.sum(0) @ GRID]
        for lag in lags:
            end = np.searchsorted(ranks, e.rank+lag, side="right") - 1
            if end == j:
                masses = joint.sum(1)
            else:
                beta = np.ones_like(UNIFORM)
                for k in range(end, j, -1):
                    tx, ty, reset = transitions[k]
                    b = evidence[k] * beta
                    beta = (1-reset) * (tx @ b @ ty.T) + reset * b.mean()
                    beta /= beta.max()
                masses = joint @ beta.ravel()
            if fixed_gate and e.keys[e.local.argmax()] < 0:
                out[lag][j] = e.keys[e.local.argmax()]
            else:
                out[lag][j] = e.keys[np.argmax(np.where(e.keys >= 0, masses, -np.inf)) if fixed_gate
                                     else masses.argmax()]
    return out
