"""Select a stream operating point on validation, then replay the six held-out people."""

import argparse
from collections import defaultdict
import itertools
import json
from pathlib import Path

import numpy as np

from data import load_streams, sha256
from latency import measure
from runtime import Int8Joint, fit_personal, personal_scores
from score import score_stream, support_indices
from stream import Emitter, commits, confidence, peak_rows

# Choose one configuration at 3 shots and keep it fixed for all test shot counts.
WEIGHTS = (1.0, 3.0, 6.0)
MASKS = (False, True)
THRESHOLDS = (0.10, 0.16, 0.24, 0.34, 0.45, 0.58, 0.72, 0.85)
CONSERVATIVE_THRESHOLDS = THRESHOLDS + (0.93, 0.97, 1.0)
REFRACTORY = (0.04, 0.075)
CONFIG_FIELDS = ("weight", "onlySupported", "threshold", "refractorySeconds")


def encode(encoder, x, hands):
    if not len(x):
        raise ValueError("no windows to encode")
    return tuple(
        np.concatenate(values)
        for values in zip(
            *(encoder(x[i : i + 256], hands[i : i + 256]) for i in range(0, len(x), 256)),
            strict=True,
        )
    )


def personal(encoder, ex, layout, shots):
    groups = support_indices(ex, shots)
    rows = np.array([i for rr in groups.values() for i in rr], dtype=np.intp)
    labels, hands = ex["label"][rows], ex["hand"][rows]
    z = encode(encoder, ex["x"][rows], hands)[2] if len(rows) else np.empty((0, 5, 24), "f")
    return fit_personal(z, labels, hands, np.arange(len(rows)), layout)


def encoded_stream(encoder, stream, h, start):
    rows = np.flatnonzero(stream.valid & (stream.time >= start))
    if not len(rows):
        return None
    chunks = (
        encoder(stream.windows(r), np.full(len(r), h))
        for r in np.array_split(rows, (len(rows) + 255) // 256)
    )
    tap, slots, z = (np.concatenate(v) for v in zip(*chunks, strict=True))
    return stream.time[rows], stream.quiet[rows], tap, slots, z


def emitted(stream, h, head, configs):
    """Group shared personal scoring and threshold several policies on validation only."""
    time, quiet, tap, slots, z = stream
    hands = np.full(len(z), h)
    for (weight, mask), group in itertools.groupby(sorted(configs), lambda c: c[:2]):
        adjusted = personal_scores(slots, z, hands, head, weight, mask)
        p, keys = confidence(tap, adjusted)
        peaks, peak_keys = peak_rows(time, p, keys)
        strength = p[peaks - 1]
        for config in group:
            idx = commits(time, peaks, strength, *config[2:])
            rows = peaks[idx]
            yield config, (time[rows], hands[rows], peak_keys[idx], quiet[rows])


def pool_events(pieces):
    if not pieces:
        return (np.empty(0), np.empty(0, int), np.empty(0, int), np.empty(0, bool))
    return tuple(np.concatenate(arr) for arr in zip(*pieces, strict=True))


def quick_counts(ex, emissions):
    """Exact keys, mapped targets, total emitted keys and unmatched emissions."""
    time, hand, key, _ = emissions
    start = float(ex["duration"]) / 2 + 0.1
    contacts = (ex["kind"] == 0) & (ex["time"] >= start)
    exact = 0
    unmatched = 0
    for h in range(2):
        keep = (hand == h) & (time >= start)
        arrivals, keys = time[keep], key[keep]
        used = np.zeros(len(arrivals), bool)
        rows = np.flatnonzero(contacts & (ex["hand"] == h))
        times = ex["time"][rows]
        lo = np.searchsorted(arrivals, times + 0.012 - 0.015 - 1e-12)
        hi = np.searchsorted(arrivals, times + 0.012 + 0.015 + 1e-12, side="right")
        for i in np.flatnonzero(hi > lo):
            eligible = np.arange(lo[i], hi[i])
            delta = abs(arrivals[eligible] - times[i] - 0.012)
            good = (~used[eligible]) & (delta <= 0.015)
            if good.any():
                j = eligible[good][delta[good].argmin()]
                used[j] = True
                exact += int(keys[j] == ex["label"][rows[i]])
        unmatched += (~used).sum()
    return np.array(
        [exact, (contacts & (ex["label"] >= 0)).sum(), (time >= start).sum(), unmatched]
    )


def f1(counts):
    exact, targets, emissions = counts[:3]
    return float(2 * exact / (targets + emissions))


def verify_selection(examples, layout, people, candidates, emissions, selection):
    reports = {cfg: {} for cfg in candidates}
    for person in people:
        for mount in (0, 1):
            stem = f"{person}-{mount}"
            with np.load(examples / (stem + ".npz")) as frozen:
                ex = {k: frozen[k] for k in frozen.files if k != "x"}
            ex["condition"] = "alternate" if mount else "reference"
            for cfg, report in reports.items():
                score_stream(ex, layout, person, *emissions[stem, cfg], report=report)
    for cfg, report in reports.items():
        c = report["all"]
        np.testing.assert_array_equal(
            selection[cfg],
            [
                c["exact"],
                c["keys"],
                c["keys"] - c["abstain"] + c["negativeKeys"] + c["extra"],
                c["extra"],
            ],
        )
    return reports


def evaluate(examples, dense, weights, output):
    encoder = Int8Joint(weights)
    reference = Int8Joint(weights, reference=True)
    layout = json.loads((examples / "layout.json").read_text())
    splits = json.loads((examples / "splits.json").read_text())
    grid = list(itertools.product(WEIGHTS, MASKS, CONSERVATIVE_THRESHOLDS, REFRACTORY))
    selection = defaultdict(lambda: np.zeros(4, np.int64))
    results, delays = {}, defaultdict(list)
    val_emissions = {}
    parity = 0
    winner = conservative = None
    baseline_path = Path(__file__).resolve().parents[1] / "evidence/recorded-session/results.json"
    baseline = json.loads(baseline_path.read_text())
    budget = baseline["val"][f"stream/{baseline['selected']}/3"]["all"]["extra"]
    conservative_report = {"baselineValidationExtras": budget, "shots": 3, "test": {}}
    conservative_delays = []
    report = {"weightsSha256": sha256(weights), "split": splits}
    for phase in ("val", "test"):
        for person in splits[phase]:
            for mount in (0, 1):
                stem = f"{person}-{mount}"
                path = examples / (stem + ".npz")
                with np.load(path) as frozen:
                    ex = {k: frozen[k] for k in frozen.files}
                ex["condition"] = "alternate" if mount else "reference"
                streams = load_streams(dense / path.name, path)
                start = float(ex["duration"]) / 2
                shots_list = (3,) if phase == "val" else (1, 3, 5)
                heads = {n: personal(encoder, ex, layout, n) for n in shots_list}
                configs = dict.fromkeys(shots_list, grid)
                if phase == "test":
                    configs = dict.fromkeys(shots_list, (winner,))
                    configs[3] = tuple(dict.fromkeys((winner, conservative)))
                emissions = defaultdict(list)
                for h, stream in enumerate(streams):
                    encoded = encoded_stream(encoder, stream, h, start)
                    if encoded is None:
                        continue
                    for n in shots_list:
                        for cfg, arr in emitted(encoded, h, heads[n], configs[n]):
                            emissions[n, cfg].append(arr)
                    # Check packed-vs-integer equivalence on actual stream data.
                    observed = np.flatnonzero(stream.valid & (stream.time >= start))
                    rr = observed[
                        np.linspace(0, len(observed) - 1, min(32, len(observed)), dtype=int)
                    ]
                    raw, side = stream.windows(rr), np.full(len(rr), h)
                    for a, b in zip(encoder(raw, side), reference(raw, side), strict=True):
                        np.testing.assert_array_equal(a, b)
                    parity += len(raw)

                    if phase == "test":
                        # Verify the offline vectorization against frame-at-a-time state changes.
                        time, _, tap, slots, z = encoded
                        hh = np.full(len(tap), h)
                        for cfg in configs[3]:
                            policy = Emitter(*cfg[2:])
                            p, key = confidence(
                                tap, personal_scores(slots, z, hh, heads[3], *cfg[:2])
                            )
                            out = np.fromiter(
                                (policy.step(t, q, k) for t, q, k in zip(time, p, key)),
                                dtype=np.intp,
                                count=len(time),
                            )
                            actual = emissions[3, cfg][-1]
                            np.testing.assert_array_equal(time[out >= 0], actual[0])
                            np.testing.assert_array_equal(out[out >= 0], actual[2])
                    if phase == "test" and "latency" not in report:
                        # One contiguous sequence repeated for timing with the normal output code.
                        rr = observed[:128]
                        raw, hh = stream.windows(rr), np.full(len(rr), h)
                        policy = Emitter(*winner[2:])

                        def decision(tap, logits, j):
                            p, key = confidence(tap, logits)
                            return policy.step(stream.time[rr[j]], p, key)

                        report["latency"] = measure(
                            encoder, raw, hh, heads[3], *winner[:2], decision
                        )
                        report["latency"].update(capture=stem, hand=h)

                for n in shots_list:
                    for cfg in configs[n]:
                        arr = pool_events(emissions[n, cfg])
                        if phase == "val":
                            selection[cfg] += quick_counts(ex, arr)
                            val_emissions[stem, cfg] = arr
                        else:
                            if cfg == winner:
                                score_stream(
                                    ex,
                                    layout,
                                    person,
                                    *arr,
                                    results.setdefault(str(n), {}),
                                    matched_delay_ms=delays[n],
                                )
                            if n == 3 and cfg == conservative:
                                score_stream(
                                    ex,
                                    layout,
                                    person,
                                    *arr,
                                    conservative_report["test"],
                                    matched_delay_ms=conservative_delays,
                                )
                print(phase, stem, flush=True)

        if phase == "val":
            winner = max(
                (c for c in grid if c[2] in THRESHOLDS),
                key=lambda c: (f1(selection[c]), selection[c][0], -selection[c][2]),
            )
            conservative = max(
                (c for c in grid if selection[c][3] <= budget),
                key=lambda c: (selection[c][0], -selection[c][3], -selection[c][2]),
            )
            report["selected"] = dict(zip(CONFIG_FIELDS, winner, strict=True))
            conservative_report["selected"] = dict(zip(CONFIG_FIELDS, conservative, strict=True))
            report["validationGrid"] = [
                dict(
                    config=list(c),
                    counts=selection[c][:3].tolist(),
                    unmatchedExtras=int(selection[c][3]),
                    exactKeyF1=f1(selection[c]),
                )
                for c in grid
            ]
            verified = verify_selection(
                examples, layout, splits["val"], (winner, conservative), val_emissions, selection
            )
            report["validation"] = verified[winner]
            conservative_report["validation"] = verified[conservative]
            print(
                "validation selected",
                winner,
                selection[winner],
                "conservative",
                conservative,
                selection[conservative],
                flush=True,
            )
            val_emissions.clear()
    report["test"] = results
    conservative_report["exactPressToReceiptMs"] = (
        np.percentile(conservative_delays, [50, 95, 99]).tolist() if conservative_delays else []
    )
    report["conservative"] = conservative_report
    report["parityWindows"] = parity
    report["exactPressToReceiptMs"] = {
        str(n): (np.percentile(d, [50, 95, 99]).tolist() if d else []) for n, d in delays.items()
    }
    output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("examples", "dense", "weights", "output"):
        parser.add_argument(arg, type=Path)
    evaluate(**vars(parser.parse_args()))
