"""Select an owner on development participants, then score the frozen choice once."""

import argparse
from collections import Counter, defaultdict
import hashlib
from importlib import import_module
import json
from pathlib import Path
import subprocess

import numpy as np

from captures import FINGERS
from inference import PackedEncoder
from ownership import candidates, describe, early_slots, MARGINS, predict, template_scores
from recorded import embeddings, files, finger_windows

session = import_module("session-score")
EVIDENCE = Path(__file__).parent / "evidence" / "recorded-session"


def load_examples(path):
    with np.load(path) as archive:
        return {key: archive[key] for key in archive.files}


def later_presses(ex):
    return (ex["kind"] == 0) & (ex["time"] >= 0.5 * ex["duration"] + 0.1)


def confusion(ex, target, owner, accepted):
    # Column 5 retains invalid windows and every margin rejection.
    output = np.where(ex["valid"] & accepted, owner, 5)
    cells = 6 * ex["finger"][target] + output[target]
    return np.bincount(cells, minlength=30).reshape(5, 6)


def summary(matrix):
    correct = int(matrix[:, :5].trace())
    abstain = int(matrix[:, -1].sum())
    total = int(matrix.sum())
    return dict(correct=correct, wrong=total - correct - abstain, abstain=abstain, total=total)


def selection_score(row, max_wrong):
    metrics = row["decisions"]
    if metrics["wrong"] > max_wrong:
        return (False, -metrics["wrong"], metrics["correct"])
    return (True, metrics["correct"], -metrics["wrong"])


def compare(folder, split, recipes):
    matrices = defaultdict(lambda: np.zeros((5, 6), int))
    for path in files(folder, split):
        ex = load_examples(path)
        target = later_presses(ex) & (ex["label"] >= 0)
        amplitude, shape = describe(ex["x"])
        personal = template_scores(shape, ex, 3)
        matrices["energy"] += confusion(ex, target, ex["owner"], ex["ratio"] >= 1.5)
        matrices["raw-energy"] += confusion(ex, target, ex["owner"], True)
        for config, margins in recipes.items():
            owner, lead = predict(amplitude, shape, personal, ex, 3, *config)
            matrices[config] += confusion(ex, target, owner, True)
            for margin in margins:
                matrices[(*config, margin)] += confusion(ex, target, owner, lead >= margin)
    baseline = summary(matrices["energy"])
    rows = [
        dict(
            method=config[0],
            blend=config[1],
            strength=config[2],
            margin=margin,
            raw=summary(matrices[config]),
            decisions=summary(matrices[(*config, margin)]),
        )
        for config, margins in recipes.items()
        for margin in margins
    ]
    return dict(energy=baseline, rawEnergy=summary(matrices["raw-energy"]), candidates=rows)


def select(folder):
    recipes = {config: MARGINS for config in candidates()}
    training = compare(folder, "train", recipes)
    # Narrow to one setting per signal blend and family on training. The four
    # validation people decide between those finalists at their trained margins.
    finalists = defaultdict(list)
    for row in training["candidates"]:
        finalists[tuple(row["blend"]), row["method"]].append(row)
    recipes = defaultdict(list)
    shortlist = []
    for options in finalists.values():
        chosen = max(options, key=lambda row: selection_score(row, training["energy"]["wrong"]))
        shortlist.append(chosen)
        recipes[chosen["method"], tuple(chosen["blend"]), chosen["strength"]].append(
            chosen["margin"]
        )
    training["configurationsConsidered"] = len(training["candidates"])
    training["candidates"] = shortlist
    validation = compare(folder, "val", recipes)
    eligible = [
        row
        for row in validation["candidates"]
        if row["decisions"]["wrong"] <= validation["energy"]["wrong"]
    ]
    selected = max(
        eligible, key=lambda row: selection_score(row, validation["energy"]["wrong"]), default=None
    )
    return dict(shots=3, train=training, validation=validation, selected=selected)


def verify_native(ex, shots, prediction, executable):
    verified = 0
    for hand, side in enumerate(("left", "right")):
        support = [i for _, rows in early_slots(ex, hand, shots) for i in rows]
        later = ex["time"] >= 0.5 * ex["duration"] + 0.1
        query = np.flatnonzero(later & ex["valid"] & (ex["hand"] == hand))
        indices = np.r_[np.asarray(support, dtype=int), query]
        records = np.empty((len(indices), 1153), np.uint8)
        records[:, 0] = 255
        records[: len(support), 0] = ex["label"][support]
        records[:, 1:] = (
            np.ascontiguousarray(ex["x"][indices], dtype="<i2")
            .view(np.uint8)
            .reshape(len(indices), 1152)
        )
        native = subprocess.check_output([executable, side], input=records.tobytes())
        np.testing.assert_array_equal(np.frombuffer(native, np.uint8), prediction[query])
        verified += len(query)
    return verified


def evaluate(folder, encoder_path, selected, executable):
    config = selected["selected"]
    encoder = PackedEncoder(encoder_path)
    layout = json.loads((folder / "layout.json").read_text())
    matrices = defaultdict(lambda: np.zeros((5, 6), int))
    participants = defaultdict(lambda: np.zeros((5, 6), int))
    streams = defaultdict(lambda: defaultdict(Counter))
    verified = 0
    for path in files(folder, "test"):
        ex = load_examples(path)
        ex["condition"] = "reference" if path.stem.endswith("-0") else "alternate"
        annotated = later_presses(ex)
        amplitude, shape = describe(ex["x"])
        z = embeddings(encoder, finger_windows(ex["x"]))
        for shots in (1, 3, 5):
            heads = session.fit_head(z, ex, shots)
            personal = template_scores(shape, ex, shots) if config["method"] == "template" else None
            owner, lead = predict(
                amplitude,
                shape,
                personal,
                ex,
                shots,
                config["method"],
                config["blend"],
                config["strength"],
            )
            verified += verify_native(
                ex, shots, np.where(lead >= config["margin"], owner, 255), executable
            )
            for method, digit, margin_ok in [
                ("energy", ex["owner"], ex["ratio"] >= 1.5),
                ("selected", owner, lead >= config["margin"]),
            ]:
                for subset, target in [
                    ("mapped", annotated & (ex["label"] >= 0)),
                    ("annotated", annotated),
                ]:
                    for stage, accepted in [("raw", True), ("decision", margin_ok)]:
                        key = f"{method}/{shots}/{subset}/{stage}"
                        matrix = confusion(ex, target, digit, accepted)
                        matrices[key] += matrix
                        if shots == 3 and subset == "mapped":
                            participants[f'{path.stem.split("-")[0]}/{method}/{stage}'] += matrix
                output = np.full(len(z), -1)
                allowed = ex["valid"] & ex["level"] & margin_ok
                for (hand, d), head in heads.items():
                    rows = np.flatnonzero(allowed & (ex["hand"] == hand) & (digit == d))
                    output[rows] = session.rank(z[rows, d], head)
                for mode in ("aligned", "stream"):
                    session.score(
                        streams[f"{method}/{shots}/{mode}"],
                        ex,
                        output,
                        digit,
                        layout,
                        mode,
                        path.stem.split("-")[0],
                    )
    return dict(
        selected=config,
        digitOrder=[*FINGERS, "abstain"],
        nativeDecisionsVerified=verified,
        encoderSha256=hashlib.sha256(encoder_path.read_bytes()).hexdigest(),
        ownership={
            key: dict(**summary(matrix), confusion=matrix.tolist())
            for key, matrix in matrices.items()
        },
        threeShotByParticipant={key: summary(matrix) for key, matrix in participants.items()},
        keys={key: groups["all"] for key, groups in streams.items()},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["select", "test"])
    parser.add_argument("examples", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--encoder", type=Path)
    parser.add_argument("--native-owner", type=Path)
    args = parser.parse_args()
    frozen = json.loads((EVIDENCE / "sources.json").read_text())
    if json.loads((args.examples / "splits.json").read_text()) != frozen["splits"]:
        parser.error("Examples do not match the recorded 20/4/6 split")
    source = json.loads((args.examples / "sources.json").read_text())
    for name in ("library", "firmware.wasm"):
        if source[name] != frozen["sha256"][name]:
            parser.error(f"Examples do not match the frozen {name}")
    if args.stage == "select":
        report = select(args.examples)
    else:
        if not (args.encoder and args.selection and args.native_owner):
            parser.error("test requires --encoder, --native-owner and a frozen --selection")
        historical = json.loads((EVIDENCE / "results.json").read_text())
        expected = historical["sha256"]["encoder.bin"]
        if hashlib.sha256(args.encoder.read_bytes()).hexdigest() != expected:
            parser.error("Encoder does not match the published recorded-session head")
        selection = json.loads(args.selection.read_text())
        if selection["selected"] is None:
            parser.error("No validation candidate satisfied the wrong-finger bound")
        report = evaluate(args.examples, args.encoder, selection, args.native_owner)
        for shots in (1, 3, 5):
            for mode in ("aligned", "stream"):
                actual = report["keys"][f"energy/{shots}/{mode}"]
                reference = historical["test"][f"{mode}/encoder/{shots}"]["all"]
                for metric in ("keys", "owner", "exact", "abstain", "extra"):
                    if actual.get(metric, 0) != reference.get(metric, 0):
                        raise ValueError(f"Energy baseline differs at {mode}/{shots}/{metric}")
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
