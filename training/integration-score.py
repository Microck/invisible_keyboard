"""Score the admitted Rust decoder and the partial-head control on the frozen workload."""

import argparse
from collections import Counter
import csv
import hashlib
from importlib import import_module
from itertools import product
import json
from pathlib import Path

import numpy as np

from recorded import files

onset = import_module("onset-study")
ownership = import_module("ownership-score")
match_emissions = import_module("session-score").match_emissions
session_data = import_module("session-data")
EVIDENCE = Path(__file__).parent / "evidence" / "recorded-session"
V3_MANIFEST = "25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def stream_timing(folder):
    counts, latencies = Counter(), []
    for path in files(folder, "test"):
        with np.load(path) as ex:
            later = ex["time"] >= 0.5 * ex["duration"] + 0.1
            for hand in (0, 1):
                on_hand = later & (ex["hand"] == hand)
                contact = on_hand & (ex["kind"] == 0)
                commits = on_hand & (ex["kind"] == 1)
                onset.timing(ex["time"][contact], ex["label"][contact] >= 0, ex["time"][commits],
                             counts, latencies)
    counts["latencyP95Ms"] = float(np.percentile(latencies, 95)) if latencies else None
    return counts


def metrics(report, method, timing):
    shots = (1, 3, 5)
    keys = [report["keys"][f"{method}/{n}/stream"] for n in shots]
    correct = [report["ownership"][f"{method}/{n}/mapped/decision"]["correct"] for n in shots]
    return dict(timing=timing, exactKeys=[k.get("exact", 0) for k in keys], correctOwners=correct,
                extras=[dict(quiet=k.get("quietExtra", 0), ordinary=k.get("ordinaryExtra", 0),
                             near=k["extra"] - k.get("quietExtra", 0) - k.get("ordinaryExtra", 0))
                        for k in keys])


def score_recording_set(folder, encoder, native_owner):
    frozen_selection = read(EVIDENCE / "ownership-selection.json")
    if read(folder / "splits.json") != read(EVIDENCE / "sources.json")["splits"]:
        raise ValueError("participant split changed")
    report = ownership.evaluate(folder, encoder, frozen_selection, native_owner)
    return dict(
        **metrics(report, "selected", stream_timing(folder)),
        keys=report["keys"]["selected/3/stream"],
        encoderSha256=report["encoderSha256"],
        verified=report["nativeDecisionsVerified"],
    )


def production_score(times, targets, keys):
    """Keep the original denominator even when no fitted decoder ran."""
    emitted = np.asarray(keys, dtype=float).reshape(-1, 2)
    matched = match_emissions(times, emitted[:, 0])
    predictions = np.full(len(times), -1, dtype=int)
    found = matched >= 0
    predictions[found] = emitted[matched[found], 1]
    mapped = targets >= 0
    return Counter(
        targets=int(mapped.sum()),
        exact=int((mapped & (targets == predictions)).sum()),
        wrong=int((mapped & found & (targets != predictions)).sum()),
        abstained=int((mapped & ~found).sum()),
        negatives=int((~mapped).sum()),
        negativeKeys=int((~mapped & found).sum()),
        unmatched=len(keys) - int(found.sum()),
        emitted=len(keys),
    )


def missing_taps(layout, side, labels):
    observed = Counter(labels)
    return {s["label"]: 3 - observed[i] for i, s in enumerate(layout)
            if s["hand"] == side and observed[i] < 3}


def admission_audit(folder, captures, native, manifest, split, layout):
    rows, counts = [], Counter()
    for path in files(folder, split):
        if digest(path) != manifest["files"][f"examples/{path.name}"]:
            raise ValueError(f"published example differs: {path.name}")
        ex = session_data.extract(captures / path.stem, native)
        with np.load(path) as old:
            # A different fitter may change the admission result, never the scored
            # press or any counts, timing or labels of the frozen diagnostic control.
            for name in old.files:
                if name != "calibration":
                    np.testing.assert_array_equal(ex[name], old[name], err_msg=f"{path.name}:{name}")
            before, after = [json.loads(str(a["calibration"])) for a in (old, ex)]
            by_hand = json.loads(str(ex["production_keys"]))
            threshold = json.loads(str(ex["threshold_evidence"]))
            both_fitted = all(errors[1] is None for errors in after)
            cutoff = 0.5 * ex["duration"] + 0.1
            early = (ex["kind"] == 0) & (ex["time"] + 0.012 < 0.4 * ex["duration"])
            person, mount = path.stem.split("-")
            for h, side in enumerate(("left", "right")):
                on_hand = ex["hand"] == h
                available = early & on_hand
                fit = available & ex["valid"]
                was = missing_taps(layout, side, ex["label"][fit])
                now = missing_taps(layout, side, ex["position"][fit])
                without_faults = missing_taps(layout, side, ex["position"][available])
                error = after[h][1]
                if error is not None and by_hand[h]:
                    raise ValueError(f"{path.name} {side}: keys from a rejected fit")
                query = on_hand & (ex["kind"] == 0) & (ex["time"] >= cutoff)
                keys = [k for k in by_hand[h] if both_fitted and k[0] >= cutoff]
                score = production_score(ex["time"][query], ex["label"][query], keys)
                block = threshold[h]
                idle_short = max(0, 3 - block["idle"])
                digits_short = block["digits"].count(0)
                gap = (block["minTap"] - block["maxIdle"]
                       if block["minTap"] is not None and block["maxIdle"] is not None else None)
                rows.append(dict(person=person, mount=mount, hand=side,
                                 before=before[h][1], after=error,
                                 beforeFirstPosition=next(iter(was), ""),
                                 afterFirstPosition=next(iter(now), ""),
                                 beforeFirstMissing=next(iter(was.values()), 0),
                                 afterFirstMissing=next(iter(now.values()), 0),
                                 beforeDeficit=sum(was.values()), afterDeficit=sum(now.values()),
                                 completePositions=sum(s["hand"] == side for s in layout) - len(now),
                                 physicalShortfall=sum(without_faults.values()),
                                 idleShort=idle_short, thresholdDigitsShort=digits_short,
                                 energyGapSquaredCounts=gap,
                                 beforeMissingByPosition=json.dumps(was),
                                 afterMissingByPosition=json.dumps(now), **score))
                counts.update(score)
                counts.update(hands=1, acceptedBefore=int(before[h][1] is None),
                              acceptedAfter=int(error is None), missingBefore=sum(was.values()),
                              missingAfter=sum(now.values()), missingWithoutFaults=sum(without_faults.values()),
                              knownReservedTaps=int((fit & (ex["position"] >= 0) & (ex["label"] < 0)).sum()),
                              completePairs=int(h == 0 and both_fitted), idleShortHands=int(idle_short > 0),
                              thresholdDigitShortHands=int(digits_short > 0), measuredEnergyGaps=int(gap is not None),
                              overlappingEnergyHands=int(gap is not None and gap <= 0))
    return counts, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="published examples, model and MANIFEST.json")
    parser.add_argument("owner", type=Path, help="native ownership-replay binary")
    parser.add_argument("output", type=Path)
    parser.add_argument("--captures", type=Path, required=True, help="private retained IKS3 captures")
    parser.add_argument("--segmenter", type=Path, required=True, help="native session-segments binary")
    parser.add_argument("--hand-table", type=Path, help="private held-out per-hand CSV outside the checkout")
    args = parser.parse_args()
    if args.hand_table and args.hand_table.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("keep per-hand margins outside the checkout")
    if digest(args.root / "MANIFEST.json") != V3_MANIFEST:
        parser.error("expected the published leak-free v3 manifest")
    manifest = read(args.root / "MANIFEST.json")
    folder = args.root / "examples"
    required = ["model/encoder.bin", "examples/splits.json", "examples/layout.json",
                "examples/sources.json"]
    for name in required:
        if digest(args.root / name) != manifest["files"][name]:
            raise ValueError(f"published input differs: {name}")
    production = {}
    layout = read(folder / "layout.json")
    for split in ("train", "val", "test"):
        counts, rows = admission_audit(folder, args.captures, args.segmenter, manifest, split, layout)
        production[split] = dict(counts)
        for stage in ("before", "after"):
            production[split][f"{stage}FirstPositionDeficits"] = dict(Counter(
                f"{r[stage + 'FirstPosition']}/{r[stage + 'FirstMissing']}"
                for r in rows if r[stage + "FirstPosition"]))
        if split == "test":
            # The two hands and both virtual mounts share a person's recording.
            people = read(folder / "splits.json")[split]
            means = np.array([np.mean([r["afterDeficit"] for r in rows if r["person"] == p])
                              for p in people])
            samples = np.array(list(product(range(len(people)), repeat=len(people))))
            production[split]["missingTapsPerHand95CI"] = np.quantile(
                means[samples].mean(axis=1), [.025, .975]).tolist()
            if args.hand_table:
                with args.hand_table.open("w", newline="") as output:
                    table = csv.DictWriter(output, fieldnames=rows[0].keys())
                    table.writeheader()
                    table.writerows(rows)
    report = dict(productionThreeShot=production, partialDiagnostic=score_recording_set(
        folder, args.root / "model/encoder.bin", args.owner))
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
