"""Select a calibrated slot classifier on validation, then evaluate the locked export."""

import argparse
import json
from collections import Counter
from hashlib import file_digest
from pathlib import Path

import discriminative
import features
import metric
import numpy as np

SHOTS = (1, 3, 5)
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
MARGINS = (0, 0.03, 0.06, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.65, 0.80)
HERE = Path(__file__).resolve().parent


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def records(examples, histories, split, ms, augment=False):
    people = json.loads((examples / "splits.json").read_text())[split]
    for p in people:
        for mount in (0, 1):
            name = f"{p}-{mount}"
            path = examples / (name + ".npz")
            with np.load(path) as ex, np.load(histories / path.name) as sidecar:
                if str(sidecar["frozen_sha256"]) != digest(path):
                    raise ValueError("history belongs to a different frozen replay")
                press = ex["kind"] == 0
                meta = {k: ex[k][press] for k in ("kind", "time", "hand", "finger", "label")}
                source = {
                    **meta,
                    "precontact": sidecar["precontact"][press],
                    "length": sidecar["length"][press],
                    "profile": str(ex["profile"]),
                }
                duration = float(ex["duration"])
            rotations = [None]
            if augment:
                rng = np.random.default_rng(7907 + 2 * int(p) + mount)
                rotations.append(features.mount_rotations(rng))
            for rotation in rotations:
                x, covered = features.reach_features(source, ms, rotations=rotation)
                yield dict(
                    **meta,
                    x=x,
                    valid=covered == ms // 5,
                    early=meta["time"] + 0.012 < 0.4 * duration,
                    later=meta["time"] >= 0.5 * duration + 0.1,
                    participant=p,
                    mount=mount,
                    augmented=rotation is not None,
                )


def subset(recs, mode, augmented):
    return [
        {**r, "x": features.select_mode(r["x"], mode)}
        for r in recs
        if augmented or not r["augmented"]
    ]


def record_predictions(model, impl, records_, embeddings, head, shots, check_personal=False):
    runs = []
    for r, z in zip(records_, embeddings):
        fitted = impl.calibrate(model, z, r, shots, mode=head)
        if check_personal:
            payload = fitted.to_bytes()
            if len(payload) != fitted.nbytes:
                raise ValueError("personal head length mismatch")
            fitted = type(fitted).from_bytes(payload)
        pred, conf = impl.classify(fitted, z, r["hand"], r["finger"], r["valid"])
        keep = r["later"]
        label = r["label"][keep]
        # Eligibility ceiling includes the same per-digit minimum of two fully supported classes.
        eligible = np.zeros(len(label), bool)
        for h in (0, 1):
            for d in range(5):
                on = (r["hand"] == h) & (r["finger"] == d) & r["valid"]
                slots, counts = np.unique(r["label"][on & r["early"]], return_counts=True)
                supported = slots[counts >= shots]
                if len(supported) >= 2:
                    eligible |= on[keep] & np.isin(label, supported)
        runs.append(
            {
                "pred": pred[keep],
                "confidence": conf[keep],
                "target": label,
                "valid": r["valid"][keep],
                "eligible": eligible,
                "hand": r["hand"][keep],
                "finger": r["finger"][keep],
                "personalParameters": np.full(keep.sum(), fitted.parameters),
                "personalBytes": np.full(keep.sum(), fitted.nbytes),
                "participant": np.full(keep.sum(), r["participant"]),
                "mount": np.full(keep.sum(), r["mount"]),
            }
        )
    return {k: np.concatenate([r[k] for r in runs]) for k in runs[0]}


def counts(data, margin, mask=slice(None)):
    y = data["target"][mask]
    out = np.where(data["confidence"][mask] >= margin, data["pred"][mask], -1)
    mapped, emitted = y >= 0, out >= 0
    return {
        "mapped": int(mapped.sum()),
        "valid": int((mapped & data["valid"][mask]).sum()),
        "eligible": int((mapped & data["eligible"][mask]).sum()),
        "exact": int((mapped & (out == y)).sum()),
        "abstain": int((mapped & ~emitted).sum()),
        "wrong": int((mapped & emitted & (out != y)).sum()),
        "negatives": int((~mapped).sum()),
        "negativeEmits": int((~mapped & emitted).sum()),
    }


def groups(data, margin, layout):
    result = {"all": counts(data, margin)}
    for field in ("finger", "participant", "mount", "hand"):
        by = {}
        for val in np.unique(data[field]):
            key = FINGERS[val] if field == "finger" else str(val)
            by[key] = counts(data, margin, data[field] == val)
        result[field] = by
    y = data["target"]
    out = np.where(data["confidence"] >= margin, data["pred"], -1)
    pairs = Counter((int(a), int(b)) for a, b in zip(y, out) if a >= 0 and b >= 0 and a != b)
    cells = {}
    for (a, b), n in sorted(pairs.items()):
        if (layout[a]["finger"], layout[a]["hand"]) != (layout[b]["finger"], layout[b]["hand"]):
            raise ValueError("emitted key outside oracle hand and finger")
        cells[f"{layout[a]['key']} -> {layout[b]['key']}"] = n
    result["sameFingerSubstitutions"] = cells
    return result


def score_f1(c):
    return 2 * c["exact"] / max(1, c["mapped"] + c["exact"] + c["wrong"] + c["negativeEmits"])


def backend(method):
    return discriminative if method == "ridge" else metric


def select(args):
    trials, best = [], None
    for ms in (65, 100, 200, 300):
        train = list(records(args.examples, args.histories, "train", ms, augment=True))
        val = list(records(args.examples, args.histories, "val", ms))
        modes = ["pose", "angles", "actor", "tilt", "reach"] if ms == 200 else ["reach"]
        for mode in modes:
            augs = (False, True) if mode == "reach" else (False,)
            for aug in augs:
                fit_data = subset(train, mode, aug)
                val_data = subset(val, mode, False)
                for method in ("fisher", "episodic", "ridge"):
                    impl = backend(method)
                    model = (
                        impl.fit(fit_data, method=method) if impl is metric else impl.fit(fit_data)
                    )
                    heads = ("strict", "personal", "shrink") if impl is metric else ("strict",)
                    embeddings = [model.encode(r["x"]) for r in val_data]
                    for head in heads:
                        config = {
                            "ms": ms,
                            "features": mode,
                            "augmentation": aug,
                            "method": method,
                            "head": head,
                        }
                        outputs = {
                            str(n): record_predictions(model, impl, val_data, embeddings, head, n)
                            for n in SHOTS
                        }
                        c = {k: counts(v, 0) for k, v in outputs.items()}
                        trial = {"config": config, "shots": c, "sharedParameters": model.parameters}
                        trials.append(trial)
                        # Same model and head for all support budgets. Exact counts come first.
                        criterion = (
                            sum(x["exact"] for x in c.values()),
                            -sum(x["negativeEmits"] for x in c.values()),
                            -model.parameters,
                        )
                        if best is None or criterion > best:
                            best = criterion
                            winner = model
                            margins = {
                                k: max(MARGINS, key=lambda m: (score_f1(counts(v, m)), -m))
                                for k, v in outputs.items()
                            }
                            chosen = dict(trial, margins=margins)
                    print(ms, mode, aug, method, "complete", flush=True)
    # Publish the selection only after every candidate has seen validation.
    export = args.work / "selected.npz"
    winner.save(export)
    chosen.update(sha256=digest(export), bytes=export.stat().st_size)
    save(args.work / "validation.json", trials)
    save(args.work / "selection.json", chosen)


def evaluate(args):
    chosen = json.loads((args.work / "selection.json").read_text())
    if digest(args.work / "selected.npz") != chosen["sha256"]:
        raise ValueError("selected model checksum mismatch")
    cfg = chosen["config"]
    impl = backend(cfg["method"])
    model = impl.load(args.work / "selected.npz")
    layout = json.loads((args.examples / "layout.json").read_text())
    results = {"selection": chosen, "splits": {}}
    # Count parity checks on each frozen press clip. This reads audit fields only.
    splits = json.loads((args.examples / "splits.json").read_text())
    matched = {}
    for partition, people in splits.items():
        count = 0
        for person in people:
            for mount in (0, 1):
                with np.load(args.histories / f"{person}-{mount}.npz") as history:
                    count += int(history["matched"])
        matched[partition] = count
    results["validFrozenClipsMatched"] = matched
    results["frozenManifestSha256"] = digest(args.examples.parent / "MANIFEST.json")
    for split in ("val", "test"):
        recs = subset(
            records(args.examples, args.histories, split, cfg["ms"]), cfg["features"], False
        )
        result = {}
        embeddings = [model.encode(r["x"]) for r in recs]
        for n in SHOTS:
            run = record_predictions(
                model, impl, recs, embeddings, cfg["head"], n, check_personal=True
            )
            result[str(n)] = {
                "maxPersonalParameters": int(run["personalParameters"].max()),
                "maxPersonalBytes": int(run["personalBytes"].max()),
                "maxExact": groups(run, 0, layout),
                "selective": groups(run, chosen["margins"][str(n)], layout),
                "marginSweep": {str(m): counts(run, m) for m in MARGINS},
            }
            if split == "val" and counts(run, 0) != chosen["shots"][str(n)]:
                raise ValueError("validation replay differs from locked selection")
        results["splits"][split] = result
    save(args.work / "results.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("select", "evaluate"))
    for name in ("examples", "histories", "work"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.work.resolve().is_relative_to(HERE.parents[1]):
        raise ValueError("store fitted exports in private storage outside the checkout")
    args.work.mkdir(exist_ok=True, parents=True)
    (select if args.command == "select" else evaluate)(args)
