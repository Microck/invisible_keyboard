"""Score frozen int8 heads with nested early support and later query presses."""

from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np
from captures import FINGERS
from inference import Encoder, PackedEncoder, baseline
from recorded import ActingHead, embeddings, files, finger_windows

METHODS = ["centroid", "encoder", "acting"]
SHOTS = [1, 3, 5]


def fit_head(z, ex, shots):
    heads = {}
    for hand in range(2):
        groups, ordered = [], []
        for digit in range(5):
            early = (
                (ex["time"] + 0.012 < 0.4 * ex["duration"])
                & (ex["kind"] == 0)
                & ex["valid"]
                & (ex["hand"] == hand)
                & (ex["finger"] == digit)
            )
            for label in sorted(set(ex["label"][early])):
                indices = np.flatnonzero(early & (ex["label"] == label))[:shots]
                if len(indices) == shots:
                    groups.append(z[indices, digit])
                    ordered.append((digit, label))
        if groups:
            groups = np.array(groups)
            centers = groups.mean(1)
            variance = np.maximum(((groups - centers[:, None]) ** 2).mean((0, 1)), 0.0025)
            for digit in range(5):
                use = np.array([d == digit for d, _ in ordered])
                if use.sum() >= 2:
                    heads[hand, digit] = (
                        centers[use],
                        variance,
                        np.array([s for _, s in ordered])[use],
                    )
    return heads


def rank(z, head):
    centers, variance, labels = head
    dist = ((z[:, None] - centers) ** 2 / variance).sum(-1)
    order = np.argsort(dist, axis=1, kind="stable")[:, :2]
    near, far = np.take_along_axis(dist, order, axis=1).T
    return np.where(far >= 1.25 * np.maximum(near, np.finfo(float).eps), labels[order[:, 0]], -1)


def predict(z, ex, owner, heads):
    out = np.full(len(z), -1)
    gate = ex["valid"] & ex["level"] & (ex["ratio"] >= 1.5)
    for (hand, digit), head in heads.items():
        i = np.flatnonzero(gate & (ex["hand"] == hand) & (owner == digit))
        out[i] = rank(z[i, digit], head)
    return out


def stream_coverage(ex):
    later = ex["time"] >= 0.5 * ex["duration"] + 0.1
    mapped = later & (ex["kind"] == 0) & (ex["label"] >= 0)
    commits = later & (ex["kind"] == 1)
    near_commit = 0
    for hand in range(2):
        on_hand = ex["hand"] == hand
        targets = ex["time"][mapped & on_hand] + 0.012
        arrivals = ex["time"][commits & on_hand]
        near_commit += int(np.any(abs(targets[:, None] - arrivals) <= 0.015, axis=1).sum())
    above = mapped & ex["valid"] & ex["level"]
    return {
        "handsWithThreshold": sum(
            h["threshold"] is not None for h in json.loads(str(ex["exposure"]))
        ),
        "mapped": int(mapped.sum()),
        "alignedAboveThreshold": int(above.sum()),
        "alignedPassEnergyRatio": int((above & (ex["ratio"] >= 1.5)).sum()),
        "commits": int(commits.sum()),
        "mappedNearCommit": near_commit,
    }


def match_emissions(contacts, emissions):
    """Same-hand, one-to-one assignment in contact order, including negative presses."""
    assigned = np.full(len(contacts), -1, dtype=int)
    used = np.zeros(len(emissions), dtype=bool)
    for i, t in enumerate(contacts):
        distance = abs(emissions - t - 0.012)
        eligible = np.flatnonzero(~used & (distance <= 0.015))
        if len(eligible):
            j = eligible[np.argmin(distance[eligible])]
            assigned[i], used[j] = j, True
    return assigned


def score(report, ex, outputs, owner, layout, mode, person):
    query = ex["time"] >= 0.5 * ex["duration"] + 0.1
    contacts = np.flatnonzero(query & (ex["kind"] == 0))
    commits = np.flatnonzero(query & (ex["kind"] == 1))
    matched = {}
    if mode == "stream":
        for hand in (0, 1):
            presses = contacts[ex["hand"][contacts] == hand]
            keys = commits[(ex["hand"][commits] == hand) & (outputs[commits] >= 0)]
            for i, j in zip(presses, match_emissions(ex["time"][presses], ex["time"][keys])):
                if j >= 0:
                    matched[i] = keys[j]
    used = set(matched.values())
    surface, profile = str(ex["surface"]), str(ex["profile"])

    def groups(d):
        return [
            "all",
            "mount/" + str(ex["condition"]),
            "finger/" + FINGERS[d],
            "surface/" + surface,
            "imu/" + profile,
            "participant/" + person,
        ]

    def add(d, count):
        for group in groups(d):
            report[group].update(count)

    for i in contacts:
        true = ex["label"][i]
        digit = int(ex["finger"][i])
        predicted = outputs[i]
        if mode == "stream":
            predicted = outputs[matched[i]] if i in matched else -1
        add(
            digit,
            {
                "annotatedPresses": 1,
                "validAnnotated": int(ex["valid"][i]),
                "correctAnnotatedOwner": int(ex["valid"][i] and owner[i] == digit),
            },
        )
        physical = ex["physical"][i]
        if physical >= 0:
            add(digit, {"physicalCore": 1, "physicalExact": int(predicted == physical)})
        if true < 0:
            add(digit, {"negative": 1, "negativeKeys": int(predicted >= 0)})
            continue
        same_finger_wrong = (
            predicted >= 0 and predicted != true and layout[predicted]["finger"] == FINGERS[digit]
        )
        if same_finger_wrong:
            pair = f"{layout[true]['key']} -> {layout[predicted]['key']}"
            report["confusion/same-finger"][pair] += 1
        add(
            digit,
            {
                "keys": 1,
                "valid": int(ex["valid"][i]),
                "owner": int(ex["valid"][i] and owner[i] == digit),
                "exact": int(predicted == true),
                "abstain": int(predicted < 0),
                "sameFingerWrong": int(same_finger_wrong),
            },
        )
    if mode == "stream":
        press = ex["all_press"]
        for j in commits:
            if j in used or outputs[j] < 0:
                continue
            far = np.min(abs(press - ex["time"][j])) > 0.25
            add(
                int(owner[j]),
                {
                    "extra": 1,
                    "quietExtra": int(far and ex["quiet"][j]),
                    "ordinaryExtra": int(far and not ex["quiet"][j]),
                },
            )
        for e in json.loads(str(ex["exposure"])):
            for group in [
                "all",
                "mount/" + str(ex["condition"]),
                "surface/" + surface,
                "imu/" + profile,
                "participant/" + person,
            ]:
                report[group].update(
                    {k: e[k] for k in ("validSeconds", "quietSeconds", "ordinarySeconds")}
                )


def measure(counts, personal, encoder, actor):
    # Pin, warm, then time complete scoring of one observed hand window.
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    common = []
    for hand, row in counts:
        x = finger_windows(row[None])[0]
        energy_owner = int((x[:, :, :6].astype(float) ** 2).sum(2).max(1).argmax())
        learned_owner = int(actor(encoder(x)[None])[0])
        if (
            (hand, energy_owner) in personal["centroid"]
            and (hand, energy_owner) in personal["encoder"]
            and (hand, learned_owner) in personal["acting"]
        ):
            common.append((hand, row))
    if not common:
        raise ValueError("no comparable warm benchmark windows")
    report = {}
    for method in METHODS:
        head = personal[method]
        timings = []
        for i in range(2100):
            hand, row = common[i % len(common)]
            start = perf_counter_ns()
            x = finger_windows(row[None])[0]
            energies = (x[:, :, :6].astype(float) ** 2).sum(2).max(1)
            d = int(energies.argmax())
            if method == "centroid":
                z = baseline(x[d : d + 1])
            elif method == "encoder":
                z = encoder(x[d : d + 1])
            else:
                zs = encoder(x)
                d = int(actor(zs[None])[0])
                z = zs[d : d + 1]
            rank(z, head[hand, d])
            if i >= 100:
                timings.append((perf_counter_ns() - start) / 1e6)
        report[method] = {
            "n": len(timings),
            "distinctWindows": len(common),
            "ms": np.percentile(timings, [50, 95, 99]).tolist(),
        }
    return report


def evaluate(folder, weights, output):
    layout = json.loads((folder / "layout.json").read_text())
    encoder = PackedEncoder(weights / "encoder.bin")
    reference = Encoder(weights / "encoder.bin")
    actor = ActingHead(weights / "acting.bin")
    report = {}
    parity = 0
    for split in ["val", "test"]:
        results = defaultdict(lambda: defaultdict(Counter))
        for path in files(folder, split):
            with np.load(path) as archive:
                ex = {k: archive[k] for k in archive.files}
            ex["condition"] = "reference" if path.stem.endswith("-0") else "alternate"
            windows = finger_windows(ex["x"])
            early = (ex["time"] + 0.012 < 0.4 * ex["duration"]) & (ex["kind"] == 0) & ex["valid"]
            audit = {}
            for shots in SHOTS:
                audit[str(shots)] = sum(
                    int(np.sum(early & (ex["label"] == i)) >= shots)
                    for i, slot in enumerate(layout)
                    if slot["key"]
                )
            report.setdefault("coverage", {})[path.stem] = {
                "eligibleEnabledSlots": audit,
                "stream": stream_coverage(ex),
                "observedReservedSlots": len(set(ex["position"][early & (ex["position"] >= 0) &
                                                                   (ex["label"] < 0)])),
                "strictFitErrorsByHandAndShot": json.loads(str(ex["calibration"])),
                "unknownFingerLater": sum(
                    bool(p["time"] >= 0.5 * ex["duration"] + 0.1)
                    for p in json.loads(str(ex["unassigned"]))
                ),
                "omittedFrames": json.loads(str(ex["omitted"])),
            }
            z = embeddings(encoder, windows)
            sample = windows[:32].reshape(-1, 16, 12)
            if not np.array_equal(encoder(sample), reference(sample)):
                raise ValueError("packed encoder differs from int32 reference")
            parity += len(sample)
            features = baseline(windows.reshape(-1, 16, 12)).reshape(len(z), 5, 7)
            learned = actor(z)
            personal = {}
            for shots in SHOTS:
                h7 = fit_head(features, ex, shots)
                h16 = fit_head(z, ex, shots)
                for method, values, owner, head in zip(
                    METHODS, [features, z, z], [ex["owner"], ex["owner"], learned], [h7, h16, h16]
                ):
                    predicted = predict(values, ex, owner, head)
                    for mode in ["aligned", "stream"]:
                        score(
                            results[f"{mode}/{method}/{shots}"],
                            ex,
                            predicted,
                            owner,
                            layout,
                            mode,
                            path.name.split("-")[0],
                        )
                    if shots == 3:
                        personal[method] = head
            if split == "test" and "latency" not in report and all(personal.values()):
                idx = np.flatnonzero(
                    ex["valid"] & (ex["kind"] == 0) & (ex["time"] > 0.5 * ex["duration"])
                )[:128]
                if len(idx):
                    report["latency"] = measure(
                        list(zip(ex["hand"][idx], ex["x"][idx])), personal, encoder, actor
                    )
                    report["latencyCapture"] = path.stem
            report.setdefault("librarySha256", str(ex["library"]))
            if str(ex["library"]) != report["librarySha256"]:
                raise ValueError("mixed library revisions")
        report[split] = results
        if split == "val":
            report["selected"] = max(
                ["encoder", "acting"],
                key=lambda m: (
                    results[f"stream/{m}/3"]["all"]["exact"],
                    -results[f"stream/{m}/3"]["all"]["extra"],
                ),
            )
    report["packedParity"] = parity
    report["sha256"] = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in [weights / "encoder.bin", weights / "acting.bin"]
    }
    source_dir = Path(__file__).resolve().parent
    for name in ["recorded.py", "inference.py", "train.py", "session-score.py"]:
        report["sha256"][name] = hashlib.sha256((source_dir / name).read_bytes()).hexdigest()
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    evaluate(*map(Path, sys.argv[1:]))
