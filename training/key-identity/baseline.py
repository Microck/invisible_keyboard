"""Reproduce the 3fe183d6 aligned head and isolate its slot-ranking stage."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from importlib import import_module
from pathlib import Path

import numpy as np

TRAINING = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TRAINING))
from inference import PackedEncoder
from recorded import embeddings, files, finger_windows

historical = import_module("session-score")


def training_frequencies(folder):
    """Count one reference replay per training participant, including off-layout presses."""
    counts = defaultdict(Counter)
    for path in files(folder, "train"):
        if not path.stem.endswith("-0"):
            continue
        with np.load(path, allow_pickle=False) as data:
            keep = (data["kind"] == 0) & data["valid"]
            hand, digit, label = (data[key][keep] for key in ("hand", "finger", "label"))
            for side, finger, slot in zip(hand, digit, label):
                counts[int(side), int(finger)][int(slot)] += 1
    return counts


def frequency_outputs(ex, counts, shots):
    """Predict the most frequent training class among personally supported classes."""
    out = np.full(len(ex["kind"]), -1)
    early = ex["valid"] & (ex["kind"] == 0) & (ex["time"] + 0.012 < 0.4 * ex["duration"])
    for (hand, digit), priors in counts.items():
        rows = ex["valid"] & (ex["hand"] == hand) & (ex["finger"] == digit)
        labels, n = np.unique(ex["label"][rows & early], return_counts=True)
        supported = labels[n >= shots]
        if len(supported):
            # np.unique sorts labels. Ties prefer the negative bucket, then layout order.
            winner = max(supported, key=lambda slot: priors[int(slot)])
            out[rows] = winner
    return out


def oracle_outputs(z, ex, heads, use_margin):
    """At the frozen endpoint, an oracle supplies the hand, digit and contact."""
    out = np.full(len(z), -1)
    for (hand, digit), head in heads.items():
        rows = np.flatnonzero(ex["valid"] & (ex["hand"] == hand) & (ex["finger"] == digit))
        features = z[rows, digit]
        if use_margin:
            out[rows] = historical.rank(features, head)
        else:
            centers, variance, labels = head
            distance = ((features[:, None] - centers) ** 2 / variance).sum(-1)
            out[rows] = labels[distance.argmin(axis=1)]
    return out


def evaluate(folder, encoder_path, split, histories=None):
    encoder = PackedEncoder(encoder_path)
    layout = json.loads((folder / "layout.json").read_text())
    counts = training_frequencies(folder)
    groups = defaultdict(lambda: defaultdict(Counter))
    for path in files(folder, split):
        with np.load(path, allow_pickle=False) as data:
            keep = data["kind"] == 0
            ex = {
                key: data[key][keep]
                for key in (
                    "kind",
                    "finger",
                    "hand",
                    "time",
                    "label",
                    "valid",
                    "physical",
                    "level",
                    "ratio",
                    "owner",
                )
            }
            for field in ("duration", "profile", "surface"):
                ex[field] = data[field].item()
            ex["condition"] = "reference" if path.stem.endswith("-0") else "alternate"
            z = embeddings(encoder, finger_windows(data["x"][keep]))
        if histories is not None:
            with np.load(histories / path.name, allow_pickle=False) as history:
                if str(history["frozen_sha256"]) != sha256(path.read_bytes()).hexdigest():
                    raise ValueError("causal sidecar and example hashes differ")
                causal = {**ex, "valid": history["length"][keep] >= 16}
                pre_z = embeddings(encoder, finger_windows(history["precontact"][keep, -16:]))
        for shots in historical.SHOTS:
            heads = historical.fit_head(z, ex, shots)
            predictions = [
                ("aligned", ex, ex["owner"], historical.predict(z, ex, ex["owner"], heads)),
                ("oracle", ex, ex["finger"], oracle_outputs(z, ex, heads, True)),
                ("oracle-ungated-rank", ex, ex["finger"], oracle_outputs(z, ex, heads, False)),
                ("frequency", ex, ex["finger"], frequency_outputs(ex, counts, shots)),
            ]
            if histories is not None:
                pre_heads = historical.fit_head(pre_z, causal, shots)
                for name, use_margin in (
                    ("oracle-at-contact", True),
                    ("oracle-rank-at-contact", False),
                ):
                    predictions.append(
                        (
                            name,
                            causal,
                            causal["finger"],
                            oracle_outputs(pre_z, causal, pre_heads, use_margin),
                        )
                    )
            for name, record, owner, outputs in predictions:
                historical.score(
                    groups[f"{name}/{shots}"],
                    record,
                    outputs,
                    owner,
                    layout,
                    "aligned",
                    path.stem.split("-")[0],
                )
    archived = json.loads((TRAINING / "evidence/recorded-session/results.json").read_text())
    return {
        "split": split,
        "encoderSha256": sha256(encoder_path.read_bytes()).hexdigest(),
        "archivedEncoderSha256": archived["sha256"]["encoder.bin"],
        "archivedAlignedTotalsMatch": {
            str(n): groups[f"aligned/{n}"]["all"] == archived[split][f"aligned/encoder/{n}"]["all"]
            for n in historical.SHOTS
        },
        "results": groups,
    }


def compact(split):
    """Present aggregate counters and each confusion cell in 1/3/5-shot order."""
    results = split["results"]
    methods = sorted({name.split("/")[0] for name in results})
    report = {}
    keys = ("keys", "valid", "exact", "abstain", "sameFingerWrong", "negative", "negativeKeys")
    for method in methods:
        rows = [results[f"{method}/{n}"] for n in historical.SHOTS]
        groups = {}
        for group in ["all", *["finger/" + finger for finger in historical.FINGERS]]:
            groups[group] = {key: [r[group][key] for r in rows] for key in keys}
        pairs = set().union(*(r["confusion/same-finger"] for r in rows))
        groups["sameFingerConfusions"] = {
            pair: [r["confusion/same-finger"][pair] for r in rows] for pair in sorted(pairs)
        }
        report[method] = groups
    return {"archivedAlignedTotalsMatch": split["archivedAlignedTotalsMatch"], "methods": report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("encoder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--split", choices=("val", "test", "both"), default="test")
    parser.add_argument("--histories", type=Path, help="include the contact-time AKB1 controls")
    args = parser.parse_args()
    if args.split == "both":
        manifest = args.examples.parent / "MANIFEST.json"
        report = {
            "shots": historical.SHOTS,
            "baseCommit": "3fe183d6fe79271a89a1a9c48bf6d52c421f5704",
            "encoderSha256": sha256(args.encoder.read_bytes()).hexdigest(),
            "manifestSha256": sha256(manifest.read_bytes()).hexdigest(),
            "splits": {
                s: compact(evaluate(args.examples, args.encoder, s, args.histories))
                for s in ("val", "test")
            },
        }
    else:
        report = evaluate(args.examples, args.encoder, args.split, args.histories)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
