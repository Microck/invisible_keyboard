"""Validation-selected, participant-disjoint few-shot information ladder.

Inputs are one feature sidecar per frozen recording. Only frozen press rows,
in their original order, are used. No acquisition-validity flag from the
historical, label-dependent simulator is reused.
"""

import argparse
import hashlib
import itertools
from functools import lru_cache
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np


SHOTS = (1, 3, 5)
RUNGS = tuple(f"R{i}" for i in range(1, 7))
INVALID = -2  # Distinguish an unavailable decision from a learned negative (-1).


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


@dataclass
class Recording:
    person: str
    mount: int
    hand: np.ndarray
    finger: np.ndarray
    y: np.ndarray
    time: np.ndarray
    early: np.ndarray
    later: np.ndarray
    x: dict
    valid: dict
    common: np.ndarray
    bound: bool

    def groups(self):
        for hand in (0, 1):
            for finger in range(5):
                rows = (self.hand == hand) & (self.finger == finger)
                if rows.any():
                    yield (hand, finger), rows


def read_records(examples, sidecars, people, rungs):
    result = []
    for person in people:
        for mount in (0, 1):
            name = f"{person}-{mount}.npz"
            path = examples / name
            with np.load(path, allow_pickle=False) as ex, np.load(sidecars / name, allow_pickle=False) as side:
                press = ex["kind"] == 0
                hand, finger, y, time = [ex[k][press] for k in ("hand", "finger", "label", "time")]
                duration = float(ex["duration"])
                if np.any((finger < 0) | (finger >= 5) | (hand < 0) | (hand > 1)):
                    raise ValueError(f"unknown routing annotation in {name}")
                bound = "frozen_sha256" in side
                if not bound or str(side["frozen_sha256"]) != hashlib.sha256(path.read_bytes()).hexdigest():
                    raise ValueError(f"frozen SHA-256 mismatch in {name}")
                x, valid = {}, {}
                for rung in rungs:
                    key = rung if rung in side else rung.lower()
                    values = np.asarray(side[key], dtype=np.float32)
                    if len(values) == len(press):
                        values = values[press]
                    if len(values) != len(time):
                        raise ValueError(f"wrong contact count in {name}, {rung}")
                    values = values.reshape(len(time), -1)
                    observed = np.isfinite(values).all(1)
                    for mask_key in (f"valid_{rung}", f"valid_{key}"):
                        if mask_key in side:
                            mask = side[mask_key].astype(bool)
                            observed &= mask[press] if len(mask) == len(press) else mask
                            break
                    # A zero placeholder is permitted only behind the availability mask.
                    values[~observed] = 0
                    x[rung], valid[rung] = values, observed
                common = np.logical_and.reduce(list(valid.values()))
                result.append(Recording(str(person), mount, hand, finger, y, time,
                                        time + 0.012 < 0.4 * duration, time >= 0.5 * duration + 0.1,
                                        x, valid, common, bound))
    return result


def distance2(x, y):
    # Algebraic distance avoids a query-by-prototype-by-dimension allocation.
    return np.maximum((x*x).sum(1)[:, None] + (y*y).sum(1) - 2 * (x @ y.T), 0)


def fit_scaler(records, rung):
    rows = [r.x[rung][r.valid[rung]] for r in records if r.valid[rung].any()]
    if not rows:
        raise ValueError(f"no training observations for {rung}")
    # Equal cap per recording, independent of labels. Robust to impulse outliers.
    sample = np.concatenate([x[np.linspace(0, len(x)-1, min(512, len(x)), dtype=int)] for x in rows])
    lo, center, hi = np.percentile(sample, [16, 50, 84], axis=0)
    spread = np.maximum((hi-lo)/2, np.maximum(sample.std(0)*.1, 1e-7))
    return center.astype("f"), spread.astype("f")


def normalized(r, rung, scaler, nonlinear=None):
    center, spread = scaler
    z = np.clip((r.x[rung] - center) / spread, -20, 20)
    if nonlinear is not None:
        w, phase = nonlinear
        z = np.column_stack((z, np.cos(z @ w + phase)))
    return z


def scatter(records, rung, values):
    d = values[0].shape[1]
    within, between = np.zeros((d, d)), np.zeros((d, d))
    nw = nb = 0
    for r, x in zip(records, values):
        for _, group in r.groups():
            valid = group & r.valid[rung] & (r.y >= 0)
            centers = []
            for label in np.unique(r.y[valid]):
                samples = x[valid & (r.y == label)]
                if len(samples) < 2:
                    continue
                mean = samples.mean(0)
                delta = samples - mean
                within += (delta.T @ delta) / (len(delta)-1)
                nw += 1
                centers.append(mean)
            if len(centers) > 1:
                delta = np.asarray(centers) - np.mean(centers, axis=0)
                between += (delta.T @ delta) / (len(delta)-1)
                nb += 1
    if not nb or not nw:
        raise ValueError(f"insufficient training contrasts for {rung}")
    return within/nw, between/nb


@dataclass
class Encoder:
    scaler: tuple
    nonlinear: object
    transform: object

    def apply(self, record, rung):
        x = normalized(record, rung, self.scaler, self.nonlinear)
        return x if self.transform is None else x @ self.transform


def encoders(train, rung):
    scaler = fit_scaler(train, rung)
    yield "scaled", Encoder(scaler, None, None)
    d = len(scaler[0])
    rng = np.random.default_rng(7221)
    # The nonlinear coordinates are fixed. Validation decides whether they help.
    nonlinear = ((rng.standard_normal((d, 64))/np.sqrt(d)).astype("f"),
                 rng.uniform(-np.pi, np.pi, 64).astype("f"))
    for extra in (None, nonlinear):
        values = [normalized(r, rung, scaler, extra) for r in train]
        w, b = scatter(train, rung, values)
        var, vec = np.linalg.eigh(w)
        ridge = max(.12 * np.trace(w)/len(w), 1e-6)
        white = (vec * (np.maximum(var, 0) + ridge)**-.5) @ vec.T
        if extra is None:
            yield "shrinkage_lda", Encoder(scaler, None, white.astype("f"))
        eig, axes = np.linalg.eigh(white @ b @ white)
        idx = np.argsort(eig)[::-1][:min(24, len(eig))]
        projection = (white @ axes[:, idx]) * np.maximum(eig[idx], 1e-8)**.25
        name = "nonlinear_fisher" if extra is not None else "fisher"
        yield name, Encoder(scaler, extra, projection.astype("f"))


def population(records, embeddings, rung):
    # Per-record class means have equal weight, so a long recording does not
    # determine the anchor position. Class frequency is used only as a control.
    means, counts = {}, {}
    for r, z in zip(records, embeddings):
        for group, rows in r.groups():
            rows = rows & r.valid[rung]
            for key in np.unique(r.y[rows]):
                on = rows & (r.y == key)
                means.setdefault((*group, key), []).append(z[on].mean(0))
                counts[(*group, key)] = counts.get((*group, key), 0) + on.sum()
    return {k: np.mean(v, axis=0) for k, v in means.items()}, counts


def predict(record, z, rung, anchors, frequencies, head, shots, common=False, forced=False, all_early=False):
    valid = record.common if common else record.valid[rung]
    pred = np.full(len(record.y), INVALID, dtype=np.int16)
    eligible = np.zeros(len(pred), bool)
    for g, group in record.groups():
        support = group & record.early & valid
        query = np.flatnonzero(group & record.later & valid)
        if not len(query):
            continue
        cls, counts = np.unique(record.y[support], return_counts=True)
        cls = cls[(counts >= shots) & ((cls >= 0) if forced else True)]
        if len(cls) < (1 if forced else 2):
            continue
        # Time order is explicit even if an upstream sidecar changes array order.
        slots = []
        for key in cls:
            idx = np.flatnonzero(support & (record.y == key))
            chronological = idx[np.argsort(record.time[idx], kind="stable")]
            slots.append(chronological if all_early else chronological[:shots])
        eligible[query] = np.isin(record.y[query], cls)
        if head == "frequency":
            pred[query] = cls[np.argmax([frequencies.get((*g, k), 0) for k in cls])]
            continue
        if head == "nearest":
            scores = np.column_stack([distance2(z[query], z[idx]).min(1) for idx in slots])
        else:
            centers = np.stack([z[idx].mean(0) for idx in slots])
            if head == "translated":
                personal = centers.copy()
                known = np.array([(*g, k) in anchors and k >= 0 for k in cls])
                if known.any():
                    known_rows = np.flatnonzero(known)
                    prior = np.stack([anchors[(*g, cls[i])] for i in known_rows])
                    offset = (personal[known] - prior).mean(0)
                    weight = np.array([len(slots[i]) for i in known_rows])[:, None]
                    centers[known] = (weight * personal[known] + 2 * (prior + offset)) / (weight+2)
            scores = distance2(z[query], centers)
        pred[query] = cls[np.argmin(scores, axis=1)]
    later = record.later
    return (pred[later], eligible[later], valid[later])


def score_runs(records, embeddings, rung, pop, head, shots, common=False, forced=False, all_early=False):
    return [predict(r, z, rung, *pop, head, shots, common, forced, all_early) for r, z in zip(records, embeddings)]


def count(r, run):
    pred, eligible, valid = run
    y = r.y[r.later]
    mapped, emit = y >= 0, pred >= 0
    return dict(mapped=int(mapped.sum()), valid=int((mapped & valid).sum()),
                eligible=int((mapped & eligible).sum()), exact=int((mapped & (pred == y)).sum()),
                wrong=int((mapped & emit & (pred != y)).sum()), abstained=int((mapped & ~emit).sum()),
                negatives=int((~mapped).sum()), negative_emits=int((~mapped & emit).sum()))


def sum_counts(rows):
    return {k: sum(row[k] for row in rows) for k in rows[0]}


def by_person(records, runs):
    groups = {}
    for r, run in zip(records, runs):
        groups.setdefault(r.person, []).append(count(r, run))
    return {person: sum_counts(v) for person, v in groups.items()}


@lru_cache(maxsize=8)
def bootstrap_indices(n):
    # Enumerate the empirical participant bootstrap for six test people:
    # every sequence of six draws has the same probability, with both mounts
    # and the complete chronological history kept together in each draw.
    if n <= 6:
        return np.array(list(itertools.product(range(n), repeat=n)), dtype=np.int16)
    return np.random.default_rng(4187).integers(n, size=(10000, n))


def cluster_interval(numerators, denominators):
    n = len(denominators)
    if n < 2 or sum(denominators) == 0:
        return None
    indices = bootstrap_indices(n)
    total = np.asarray(denominators)[indices].sum(1)
    draws = np.asarray(numerators)[indices].sum(1)[total > 0] / total[total > 0]
    return np.quantile(draws, [.025, .975]).tolist()


def summarize(records, runs):
    people = by_person(records, runs)
    counts = sum_counts(list(people.values()))
    counts["people"] = people
    for denom in ("mapped", "eligible"):
        counts[f"exact_per_{denom}_ci95"] = cluster_interval(
            [v["exact"] for v in people.values()], [v[denom] for v in people.values()])
    return counts


def select(train, val, rung):
    candidates, best, winners = [], {}, {}
    for name, encoder in encoders(train, rung):
        ztrain = [encoder.apply(r, rung) for r in train]
        zval = [encoder.apply(r, rung) for r in val]
        pop = population(train, ztrain, rung)
        heads = ["centroid", "nearest", "translated"]
        if name == "scaled":
            heads.insert(0, "frequency")
        for forced in (False, True):
            for head in heads:
                rows = {}
                for shots in SHOTS:
                    runs = score_runs(val, zval, rung, pop, head, shots, forced=forced)
                    rows[shots] = sum_counts([count(r, run) for r, run in zip(val, runs)])
                candidates.append(dict(embedding=name, head=head, forced=forced, shots=rows))
                criterion = (sum(v["exact"] for v in rows.values()),
                             0 if forced else -sum(v["negative_emits"] for v in rows.values()))
                if forced not in best or criterion > best[forced]:
                    best[forced], winners[forced] = criterion, (name, encoder, head, pop)
    return winners, candidates


def assess(test, rung, winners):
    output = {}
    for forced, (name, encoder, head, pop) in winners.items():
        prefix = "mapped_oracle_" if forced else ""
        output[prefix+"selection"] = dict(embedding=name, head=head)
        ztest = [encoder.apply(r, rung) for r in test]
        for view, common in [("all", False), ("common_support_and_input", True)]:
            output[prefix+view] = {
                s: summarize(test, score_runs(test, ztest, rung, pop, head, s, common, forced))
                for s in SHOTS
            }
            output[prefix+view+"_all_early_3shot_candidates"] = summarize(
                test, score_runs(test, ztest, rung, pop, head, 3, common, forced, all_early=True))
    return output


BANDWIDTHS = (.25, .45, .8, 1.4, 2.5)
TEMPERATURES = (.5, .75, 1., 1.5, 2., 3.)


def density_geometry(train, rung):
    scaler = fit_scaler(train, rung)
    raw = [(r.x[rung] - scaler[0]) / scaler[1] for r in train]
    if raw[0].shape[1] != 3:
        raise ValueError("optical posterior needs a three-dimensional tip location")
    within, _ = scatter(train, rung, raw)
    eig, vec = np.linalg.eigh(within)
    metric = (vec * (np.maximum(eig, 0) + .05 * np.trace(within)/3 + 1e-8)**-.5) @ vec.T
    return scaler[0], metric / scaler[1][:, None]


def density_queries(records, rung, geometry):
    """One KDE component per early observed mapped tip, within user and digit.

    Use only heads with at least two mapped keys having >=3 early observations.
    Exclude later targets outside this support set from this conditional diagnostic.
    This intentionally uses the entire early block to estimate density overlap.
    """
    groups = []
    offset, transform = geometry
    for r in records:
        x = (r.x[rung] - offset) @ transform
        for _, group in r.groups():
            early = group & r.valid[rung] & r.early & (r.y >= 0)
            keys, counts = np.unique(r.y[early], return_counts=True)
            keys = keys[counts >= 3]
            if len(keys) < 2:
                continue
            q = np.flatnonzero(group & r.valid[rung] & r.later & np.isin(r.y, keys))
            if not len(q):
                continue
            # At prediction time each query's point and oracle routing select
            # its posterior; the true key is used only for inclusion and scoring.
            dists = [distance2(x[q], x[early & (r.y == k)]) for k in keys]
            groups.append((r.person, np.searchsorted(keys, r.y[q]), dists))
    if not groups:
        raise ValueError(f"no eligible optical KDE queries for {rung}")
    return groups


def density_logits(groups, bandwidth):
    result = []
    for person, target, distances in groups:
        columns = []
        for d in distances:
            e = -d / (2 * bandwidth**2)
            peak = e.max(1)
            # Empirical early class prior is n_c / n. It cancels the KDE's
            # 1/n_c coefficient. The common constants cancel across classes.
            columns.append(peak + np.log(np.exp(e - peak[:, None]).sum(1)))
        result.append((person, target, np.column_stack(columns)))
    return result


def posterior(logits, temperature):
    people, confidences, correctness, losses, briers = [], [], [], [], []
    for person, target, z in logits:
        z = (z - z.max(1, keepdims=True)) / temperature
        prob = np.exp(z)
        lp_norm = np.log(prob.sum(1))
        prob /= np.exp(lp_norm)[:, None]
        at_target = prob[np.arange(len(target)), target]
        losses.extend(lp_norm - z[np.arange(len(target)), target])
        briers.extend(1 - 2 * at_target + (prob*prob).sum(1))
        confidences.extend(prob.max(1))
        correctness.extend(prob.argmax(1) == target)
        people.extend([person] * len(target))
    return tuple(np.asarray(a) for a in (people, confidences, correctness, losses, briers))


def calibration_summary(posterior_rows):
    people, conf, correct, nll, briers = posterior_rows
    bins = []
    bin_number = np.minimum((conf*10).astype(int), 9)
    for i in np.unique(bin_number):
        keep = bin_number == i
        bins.append(dict(lower=float(i/10), n=int(keep.sum()), posterior=float(conf[keep].mean()),
                         observed=float(correct[keep].mean())))
    persons = []
    for person in np.unique(people):
        keep = people == person
        persons.append(dict(person=str(person), n=int(keep.sum()), exact=int(correct[keep].sum()),
                            confidence_sum=float(conf[keep].sum())))
    ns = [p["n"] for p in persons]
    return dict(n=len(conf), exact=int(correct.sum()), estimated_bayes_top1=float(conf.mean()),
                empirical_top1=float(correct.mean()), nll=float(nll.mean()), brier=float(briers.mean()),
                ece10=sum(b["n"]*abs(b["posterior"]-b["observed"]) for b in bins)/len(conf),
                estimated_top1_cluster_ci95=cluster_interval([p["confidence_sum"] for p in persons], ns),
                empirical_top1_cluster_ci95=cluster_interval([p["exact"] for p in persons], ns),
                bins=bins, participants=persons)


def choose_density(train, val, rung):
    geometry = density_geometry(train, rung)
    queries = density_queries(val, rung, geometry)
    best = None
    for bandwidth in BANDWIDTHS:
        logits = density_logits(queries, bandwidth)
        for temp in TEMPERATURES:
            rows = posterior(logits, temp)
            nll = float(rows[3].mean())
            if best is None or nll < best[0]:
                best = nll, bandwidth, temp, rows
    return geometry, dict(bandwidth=best[1], temperature=best[2],
                          validation=calibration_summary(best[3]))


def paired_drops(results, rungs):
    output = {}
    for a, b in zip(rungs, rungs[1:]):
        edge = {}
        for panel, denominator in (("all", "mapped"), ("common_support_and_input", "eligible"),
                                   ("mapped_oracle_common_support_and_input", "eligible")):
            rows = {}
            for shots in SHOTS:
                a_people = results[a][panel][shots]["people"]
                b_people = results[b][panel][shots]["people"]
                denominators, delta = [], []
                for p in a_people:
                    if a_people[p][denominator] != b_people[p][denominator]:
                        raise ValueError("paired contact denominator mismatch")
                    denominators.append(a_people[p][denominator])
                    delta.append(a_people[p]["exact"] - b_people[p]["exact"])
                rows[shots] = dict(a_minus_b=sum(delta), denominator=sum(denominators),
                                   ci95=cluster_interval(delta, denominators))
            edge[panel] = rows
        output[f"{a}_minus_{b}"] = edge
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("sidecars", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rungs", nargs="+", choices=RUNGS, default=RUNGS)
    args = parser.parse_args()
    rungs = args.rungs
    if len(set(rungs)) != len(rungs):
        parser.error("repeated rung")
    splits = json.loads((args.examples / "splits.json").read_text())
    flat = [p for block in ("train", "val", "test") for p in splits[block]]
    if len(flat) != len(set(flat)):
        raise ValueError("participant split overlap")
    train = read_records(args.examples, args.sidecars, splits["train"], rungs)
    val = read_records(args.examples, args.sidecars, splits["val"], rungs)
    output = dict(rungs=list(rungs), split=splits, validation={}, test={}, optical_posterior={})
    winners, density = {}, {}
    # Freeze both observation metrics and all model choices before loading any test rows.
    for rung in rungs:
        winners[rung], output["validation"][rung] = select(train, val, rung)
        if rung in ("R1", "R2"):
            geometry, config = choose_density(train, val, rung)
            density[rung] = geometry, config
        print(f"{rung} selection completed", flush=True)
    test = read_records(args.examples, args.sidecars, splits["test"], rungs)
    output["digest_bound_sidecars"] = sum(r.bound for r in [*train, *val, *test])
    for rung in rungs:
        output["test"][rung] = assess(test, rung, winners[rung])
        if rung in density:
            geometry, config = density[rung]
            logits = density_logits(density_queries(test, rung, geometry), config["bandwidth"])
            config["test"] = calibration_summary(posterior(logits, config["temperature"]))
            output["optical_posterior"][rung] = config
        print(rung, [(s, output["test"][rung]["all"][s]["exact"],
                      output["test"][rung]["all"][s]["mapped"]) for s in SHOTS], flush=True)
        dump(args.output, output)
    output["paired_drops"] = paired_drops(output["test"], rungs)
    dump(args.output, output)


if __name__ == "__main__":
    main()
