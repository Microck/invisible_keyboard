"""Measure causal hand commits and three-shot key emissions on retained IKS3 sessions."""

import argparse
from collections import Counter, defaultdict
import hashlib
from importlib import import_module
import json
from pathlib import Path
import subprocess

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from captures import HANDS
from inference import PackedEncoder
from recorded import embeddings, files, finger_windows

session_data = import_module("session-data")
session_score = import_module("session-score")


def timing(contacts, mapped, arrivals, counts, latency):
    """Give each commit to the most recent labelled contact on its own hand."""
    counts["mapped"] += int(mapped.sum())
    counts["contacts"] += len(contacts)
    counts["commits"] += len(arrivals)
    if not len(contacts):
        return
    owner = np.searchsorted(contacts, arrivals, side="right") - 1
    elapsed = arrivals - contacts[owner]
    for ms in (15, 50):
        near = (owner >= 0) & (elapsed <= ms / 1000)
        matches = np.bincount(owner[near], minlength=len(contacts))
        once = (matches == 1) & mapped
        counts[f"allExactlyOne{ms}"] += int((matches == 1).sum())
        counts[f"exactlyOne{ms}"] += int(once.sum())
        if ms == 50:
            latency.extend(elapsed[near & once[owner]] * 1000)
    endpoint = contacts[mapped] + 0.012
    counts["publishedNear"] += int((session_data.nearest_distance(endpoint, arrivals) <= 0.015).sum())


def keys(contacts, labels, arrivals, outputs, quiet, all_contacts, counts):
    # Preserve the frozen key scorer's chronological greedy assignment, including
    # noncanonical presses, and its separate endpoint at contact plus 12 ms.
    emitted = outputs >= 0
    times, labels_out = arrivals[emitted], outputs[emitted]
    used = np.zeros(len(times), dtype=bool)
    for t, target in zip(contacts, labels):
        distance = abs(times - (t + 0.012))
        eligible = np.flatnonzero(~used & (distance <= 0.015))
        if len(eligible):
            j = eligible[np.argmin(distance[eligible])]
            used[j] = True
            counts["exactKeys"] += int(labels_out[j] == target)
    far = session_data.nearest_distance(times[~used], all_contacts) > 0.25
    still = quiet[emitted][~used]
    counts.update(quietExtra=int((far & still).sum()), ordinaryExtra=int((far & ~still).sum()),
                  nearExtra=int((~far).sum()))


def signals(relative, threshold):
    """Experiment A tracks measured energy; B looks for a sudden acceleration change."""
    level = (relative ** 2).sum(2).max(1) / threshold
    change = np.diff(relative, axis=0, prepend=relative[:1])
    jerk = (change ** 2).sum(2)
    fast = jerk + np.roll(jerk, 1, axis=0)
    # The eight previous increments exclude both samples in the numerator.
    background = np.zeros_like(jerk)
    background[9:] = sliding_window_view(jerk, 8, axis=0)[:-2].mean(2)
    burst = (fast / (2 * (background + 64 ** 2))).max(1)
    # A third difference suppresses constant velocity and acceleration ramps.
    # Compare its two-sample power with the local motion rather than quiet alone.
    high = np.diff(change, n=2, axis=0, prepend=np.repeat(change[:1], 2, axis=0))
    high_power = (high ** 2).sum(2)
    band = ((high_power + np.roll(high_power, 1, axis=0)) /
            (2 * (background + 64 ** 2))).max(1)
    return {"level": level, "burst": burst, "band": band}


def template_scores(relative, templates):
    score = np.zeros(len(relative))
    means = sliding_window_view(relative, 4, axis=0).mean(-1)
    bins = np.stack([means[k:k + len(relative) - 15] for k in (0, 4, 8, 12)], axis=2)
    vectors = session_data.shape_vectors(bins)
    power = (vectors ** 2).sum(2)
    for digit, reference in templates.values():
        reference_power = reference @ reference
        norm = np.maximum(np.sqrt(power[:, digit] * reference_power), reference_power / 3)
        norm = np.maximum(np.maximum(norm, power[:, digit] / 3), 1)
        score[15:] = np.maximum(score[15:], (vectors[:, digit] @ reference) / norm)
    return score


def peaks(signal, valid, threshold, delay, refractory):
    """Commit after observing a falling sample, with optional extra settle frames."""
    peak = np.flatnonzero((signal[1:-1] >= threshold) & (signal[1:-1] > signal[:-2])
                          & (signal[1:-1] >= signal[2:])) + 1
    last = -refractory
    commits = []
    for p in peak:
        end = p + 1 + delay
        if end - last >= refractory and end < len(valid) and valid[p:end + 1].all():
            commits.append(end)
            last = end
    return np.asarray(commits, dtype=int)


def crossings(signal, valid, threshold, delay, refractory):
    """A low crossing arms the next high crossing. A quality break cancels a trigger."""
    high = signal >= threshold
    starts = np.flatnonzero(high & ~np.r_[False, high[:-1]] & valid)
    lows = np.flatnonzero((signal < threshold * 0.5) | ~valid)
    commits = []
    last = -refractory - 1
    for start in starts:
        end = start + delay
        reset = np.searchsorted(lows, start) - 1
        if start - last < refractory or (last >= 0 and (reset < 0 or lows[reset] <= last)):
            continue
        if end < len(valid) and valid[start:end + 1].all():
            commits.append(end)
            last = end
    return np.asarray(commits, dtype=int)


def candidate_grid():
    for method, thresholds in [("level", [0.5, 1, 2, 4, 8]),
                               ("burst", [2, 4, 8, 16, 32, 64]),
                               ("band", [2, 4, 8, 16, 32, 64]),
                               ("template", [0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95])]:
        for threshold in thresholds:
            for delay in (0, 1, 2):
                for refractory in (6, 12):
                    yield method, threshold, delay, refractory


def trial_name(trial):
    return "-".join(map(str, trial))


def score_session(path, captures, encoder, trials, native, counters, latencies):
    capture = captures / path.stem
    records = session_data.read_capture(capture, native)
    session = json.loads((capture / "session.json").read_text())
    with np.load(path) as a:
        ex = {k: a[k] for k in a.files}
    cutoff = ex["duration"] * 0.5 + 0.1
    annotated = ex["kind"] == 0
    early = annotated & ex["valid"] & (ex["time"] + 0.012 < 0.4 * ex["duration"])
    support = {k: ex[k][early] for k in ("kind", "valid", "hand", "time", "label", "finger")}
    support["duration"] = ex["duration"]
    heads = {}
    if early.any():
        z = embeddings(encoder, finger_windows(ex["x"][early]))
        heads = session_score.fit_head(z, support, 3)
    # The original helper could retain a pre-commit classification. Its frozen
    # example rows already hold the exact selected windows for that baseline.
    baseline = ~annotated & (ex["time"] >= cutoff)
    old = {k: ex[k][baseline] for k in ("valid", "level", "ratio", "hand", "owner")}
    old_out = np.full(baseline.sum(), -1)
    if baseline.any():
        old_out = session_score.predict(embeddings(encoder, finger_windows(ex["x"][baseline])),
                                        old, old["owner"], heads)
    for h, hand in enumerate(HANDS):
        truth = annotated & (ex["hand"] == h) & (ex["time"] >= cutoff)
        press, labels = ex["time"][truth], ex["label"][truth]
        prior = old["hand"] == h
        old_t = ex["time"][baseline][prior]
        timing(press, labels >= 0, old_t, counters["baseline"], latencies["baseline"])
        keys(press, labels, old_t, old_out[prior], ex["quiet"][baseline][prior],
             ex["all_press"], counters["baseline"])

        selected = records[records["source"] == h]
        full_t = selected["receipt"] / 1e9 - 1
        # The production study starts separate pipelines at the midpoint.
        start = np.searchsorted(full_t, 0.5 * ex["duration"])
        t = full_t[start:]
        wire = selected["wire"][start:]
        axes = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
        valid = selected["valid"][start:].copy()
        valid[:15] = False  # The scored pipeline starts empty at the midpoint.
        counts = axes[:, :, :6]
        relative = counts[:, :5].astype(float) - counts[:, 5:6]
        threshold = json.loads(str(ex["exposure"]))[h]["threshold"]
        values = signals(relative, threshold or np.inf) if trials else {}
        on_hand = early & (ex["hand"] == h)
        templates = session_data.contact_templates(ex["x"][on_hand], ex["label"][on_hand],
                                                   ex["finger"][on_hand])
        values["template"] = template_scores(relative, templates)
        values["template"][~valid] = 0
        choices = {}
        for trial in trials:
            detect = peaks if trial[0] == "template" else crossings
            choices[trial_name(trial)] = detect(values[trial[0]], valid, *trial[1:])
        if native:
            # A missing personal intent threshold still permits observing segmentation
            # timing. It disables every key in the personal head below.
            binary, contract = native
            ends = np.searchsorted(full_t, ex["time"][on_hand] + 0.012, side="right") - 1
            j = session_data.native_commits(binary, hand, threshold or 1e200, ex["label"][on_hand],
                                            ends, selected["wire"], start)
            reference = peaks(values["template"], valid, *contract)
            if not np.array_equal(j, reference):
                raise ValueError(f"{path.stem}/{hand}: Rust and reference differ on "
                                 f"{len(np.setxor1d(j, reference))} commit indices")
            choices["native"] = j
        choices = {k: j[t[j] >= cutoff] for k, j in choices.items()}
        unique = np.unique(np.concatenate(list(choices.values())))
        predicted = np.full(len(t), -1)
        if len(unique):
            windows = counts[unique[:, None] + np.arange(-15, 1)]
            x = finger_windows(windows)
            energy = (x[:, :, :, :6].astype(float) ** 2).sum(3).max(2)
            owner = energy.argmax(1)
            ordered = np.sort(energy, axis=1)
            gates = dict(valid=valid[unique], hand=np.full(len(unique), h),
                         level=ordered[:, -1] >= (threshold or np.inf),
                         ratio=ordered[:, -1] / np.maximum(ordered[:, -2], 1))
            for digit in range(5):
                if (h, digit) not in heads:
                    continue
                chosen = np.flatnonzero((owner == digit) & gates["valid"] & gates["level"]
                                        & (gates["ratio"] >= 1.5))
                for start in range(0, len(chosen), 256):
                    i = chosen[start:start + 256]
                    predicted[unique[i]] = session_score.rank(encoder(x[i, digit]), heads[h, digit])
        quiet = np.zeros(len(t), dtype=bool)
        for a, b in session["motionSource"]["quiet"]["LR"[h]]:
            quiet[np.searchsorted(t, a):np.searchsorted(t, b, side="right")] = True
        for method, j in choices.items():
            timing(press, labels >= 0, t[j], counters[method], latencies[method])
            keys(press, labels, t[j], predicted[j], quiet[j], ex["all_press"], counters[method])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--split", choices=("val", "test"), default="val")
    parser.add_argument("--native", type=Path)
    parser.add_argument("--captures", type=Path, help="directory of retained participant-mount IKS3 sessions")
    args = parser.parse_args()
    if args.split == "test" and not args.native:
        parser.error("test scoring requires the selected production segmenter")
    evidence = Path(__file__).parent / "evidence" / "recorded-session"
    published = json.loads((evidence / "sources.json").read_text())
    provenance = json.loads((args.examples / "sources.json").read_text())
    if json.loads((args.examples / "splits.json").read_text()) != published["splits"]:
        raise ValueError("examples do not use the frozen 20/4/6 split")
    for key in ("src/pipeline.rs", "src/decoder.rs", "training/session-segments.rs", "session-segments",
                "twin-bridge", "library", "firmware.wasm"):
        if provenance[key] != published["sha256"][key]:
            raise ValueError(f"baseline examples differ from the frozen source for {key}")
    model = args.model / "encoder.bin"
    frozen_model = json.loads((evidence / "results.json").read_text())["sha256"]["encoder.bin"]
    with model.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != frozen_model:
            raise ValueError("expected the frozen recorded-session encoder")
    trials = list(candidate_grid()) if args.split == "val" else []
    encoder = PackedEncoder(model)
    native = None
    if args.native:
        native = (args.native, json.loads(subprocess.check_output([args.native, "contract"])))
    counters, latencies = defaultdict(Counter), defaultdict(list)
    for path in files(args.examples, args.split):
        score_session(path, args.captures or args.examples / "captures", encoder, trials,
                      native, counters, latencies)
        print(path.stem, flush=True)
    for name in counters:
        samples = latencies[name]
        counters[name]["latencyP95Ms"] = float(np.percentile(samples, 95)) if samples else None
        row = counters[name]
        row["f1At15Ms"] = 2 * row["allExactlyOne15"] / (row["contacts"] + row["commits"])
    report = {"split": args.split, "results": counters}
    if trials:
        def extras(row):
            return sum(row[k] for k in ("quietExtra", "ordinaryExtra", "nearExtra"))

        base = counters["baseline"]
        choices = [trial_name(t) for t in trials]
        eligible = [name for name in choices if counters[name]["exactKeys"] >= base["exactKeys"]
                    and extras(counters[name]) <= extras(base)]
        if eligible:
            report["selection"] = max(eligible, key=lambda n: (
                counters[n]["f1At15Ms"], counters[n]["exactlyOne50"],
                counters[n]["exactKeys"], -counters[n]["latencyP95Ms"]))
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
