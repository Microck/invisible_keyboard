"""Train a gradient-boosted query/support matcher as an independent decoder check."""

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from evaluate import (INVALID, RUNGS, SHOTS, count, distance2, dump, encoders, read_records,
                      sum_counts, summarize)


def pair_rows(r, z, rung, shots, allowed=None, common=False):
    """Candidate identities enter for every eligible key, independently of query truth."""
    valid = r.common if common else r.valid[rung]
    for (hand, finger), group in r.groups():
        support = r.early & group & valid
        live = r.later & group & valid
        if allowed is not None:
            live &= allowed
        query = np.flatnonzero(live)
        cls, counts = np.unique(r.y[support], return_counts=True)
        cls = cls[counts >= shots]
        if len(cls) < 2 or not len(query):
            continue
        supports = []
        for key in cls:
            indices = np.flatnonzero(support & (r.y == key))
            supports.append(z[indices[np.argsort(r.time[indices], kind="stable")[:shots]]])
        centers = np.stack([s.mean(0) for s in supports])
        q = z[query]
        distance = distance2(q, centers)
        nearest = np.column_stack([distance2(q, s).min(1) for s in supports])
        n, k = distance.shape
        other = np.broadcast_to(distance.min(1)[:, None], (n, k)).copy()
        winner = distance.argmin(1)
        other[np.arange(n), winner] = np.partition(distance, 1, axis=1)[:, 1]
        parts = [
            np.repeat(q[:, None, :], k, axis=1),
            np.broadcast_to(centers, (n, *centers.shape)),
            q[:, None, :] - centers,
            distance[:, :, None], nearest[:, :, None], (distance - other)[:, :, None],
        ]
        for v in (hand, finger, shots, cls):
            parts.append(np.broadcast_to(v, (n, k))[:, :, None])
        x = np.concatenate(parts, axis=2).reshape(n*k, -1).astype("f", copy=False)
        yield query, cls, x


def train_head(train, encoder, rung):
    rng = np.random.default_rng(1903)
    xx, yy = [], []
    for r in train:
        z = encoder.apply(r, rung)
        rows = np.flatnonzero(r.later & r.valid[rung])
        # Each training recording contributes at most 160 query contacts,
        # shared across budgets; all three support prefixes remain chronological.
        cap = rng.choice(rows, min(160, len(rows)), replace=False)
        allowed = np.zeros(len(r.y), bool)
        allowed[cap] = True
        for shots in SHOTS:
            for q, cls, x in pair_rows(r, z, rung, shots, allowed):
                xx.append(x)
                yy.append((r.y[q, None] == cls).ravel())
    features, matches = np.concatenate(xx), np.concatenate(yy)
    model = HistGradientBoostingClassifier(
        max_iter=64, max_leaf_nodes=15, max_bins=64, min_samples_leaf=35,
        l2_regularization=2, learning_rate=.1, random_state=1971, early_stopping=False)
    model.fit(features, matches)
    return model, len(matches)


def score(records, encoder, model, rung, shots, common=False):
    runs = []
    for r in records:
        z = encoder.apply(r, rung)
        pred = np.full(len(r.y), INVALID, dtype=int)
        eligible = np.zeros(len(r.y), bool)
        for q, cls, features in pair_rows(r, z, rung, shots, common=common):
            scores = model.predict_proba(features)[:, 1].reshape(len(q), len(cls))
            pred[q] = cls[scores.argmax(1)]
            eligible[q] = np.isin(r.y[q], cls)
        valid = r.common if common else r.valid[rung]
        runs.append((pred[r.later], eligible[r.later], valid[r.later]))
    return runs


def criterion(rows):
    return sum(v["exact"] for v in rows.values()), -sum(v["negative_emits"] for v in rows.values())


def experiment(args):
    splits = json.loads((args.examples / "splits.json").read_text())
    # The frozen primary artifact supplies validation scores only. No primary
    # test metrics or query labels enter the new comparator or the selection.
    selection = json.loads(args.primary.read_text())["validation"]
    train = read_records(args.examples, args.sidecars, splits["train"], args.rungs)
    val = read_records(args.examples, args.sidecars, splits["val"], args.rungs)
    models = {}
    results = {"validation": {}, "test": {}}
    for rung in args.rungs:
        encoder = next(enc for name, enc in encoders(train, rung) if name == "fisher")
        model, pairs = train_head(train, encoder, rung)
        models[rung] = encoder, model
        shots = {}
        for s in SHOTS:
            runs = score(val, encoder, model, rung, s)
            shots[s] = sum_counts([count(r, run) for r, run in zip(val, runs)])
        base = max((v for v in selection[rung] if not v["forced"]), key=lambda z: criterion(z["shots"]))
        results["validation"][rung] = dict(gradient_boosting=shots, primary=base["shots"],
                                           training_pairs=pairs,
                                           selected="boosted" if criterion(shots) > criterion(base["shots"])
                                           else "primary")
        print(rung, "boosted selection complete", flush=True)
    test = read_records(args.examples, args.sidecars, splits["test"], args.rungs)
    for rung, (encoder, model) in models.items():
        result = results["test"][rung] = {}
        for name, common in (("all", False), ("common_support_and_input", True)):
            result[name] = {s: summarize(test, score(test, encoder, model, rung, s, common)) for s in SHOTS}
        print(rung, [(s, result["all"][s]["exact"]) for s in SHOTS], flush=True)
        dump(args.output, results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("examples", "sidecars", "primary", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--rungs", nargs="+", choices=RUNGS, default=RUNGS)
    with threadpool_limits(limits=1):
        experiment(parser.parse_args())
