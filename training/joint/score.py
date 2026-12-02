"""Score actual joint-model emissions with the recorded-session stream metric."""

from collections import Counter, defaultdict
import argparse
import importlib
import json
from pathlib import Path
import sys

import numpy as np


TRAINING = Path(__file__).resolve().parents[1]
# session-score.py uses absolute imports of its sibling modules.
if str(TRAINING) not in sys.path:
    sys.path.append(str(TRAINING))
reference = importlib.import_module("session-score")


def support_indices(ex, shots):
    """Return the same nested prefix of usable calibration taps for each enabled slot."""
    if shots not in reference.SHOTS:
        raise ValueError("expected 1, 3 or 5 support taps per slot")
    early = (
        (ex["time"] + 0.012 < 0.4 * ex["duration"])
        & (ex["kind"] == 0)
        & ex["valid"]
        & (ex["label"] >= 0)
    )
    groups = {}
    for hand in range(2):
        on_hand = early & (ex["hand"] == hand)
        for slot in np.unique(ex["label"][on_hand]):
            rows = np.flatnonzero(on_hand & (ex["label"] == slot))[:shots]
            if len(rows) == shots:
                groups[hand, int(slot)] = rows
    return groups


def _exact_delays(contacts, time, hands, slots, start):
    """Signed receipt minus recorded press, in ms, for exact matches only."""
    available = time >= start
    delay = []
    for t, hand, label in zip(contacts["time"], contacts["hand"], contacts["label"]):
        if t < start:
            continue
        distance = abs(time - t - 0.012)
        candidates = np.flatnonzero(available & (hands == hand) & (distance <= 0.015))
        if candidates.size:
            j = candidates[np.argmin(distance[candidates])]
            available[j] = False  # Includes matched negative and wrong-key targets.
            if label == slots[j]:
                delay.append(float(1000 * (time[j] - t)))
    return delay


def score_stream(
    ex,
    layout,
    person,
    emission_times,
    emission_hands,
    emission_slots,
    emission_quiet,
    report=None,
    matched_delay_ms=None,
):
    """Pool one participant-condition. Emission times are actual receipt times in seconds.

    The caller supplies no-tap-filtered emissions and their optical quiet flags.
    Quiet is an offline annotation used only for exposure accounting. The caller
    adds condition ("reference" or "alternate") to the frozen example metadata.
    If supplied, matched_delay_ms accumulates press-to-receipt delays on exact keys.
    """
    times = np.asarray(emission_times, dtype=np.float64)
    hands = np.asarray(emission_hands, dtype=np.intp)
    slots = np.asarray(emission_slots, dtype=np.intp)
    quiet = np.asarray(emission_quiet, dtype=bool)
    if times.ndim != 1 or not all(x.shape == times.shape for x in (hands, slots, quiet)):
        raise ValueError("emissions need one time, hand, slot and quiet flag per event")
    if not np.isfinite(times).all() or (slots < 0).any() or (slots >= len(layout)).any():
        raise ValueError("invalid emission time or slot")
    slot_hands = {"left": 0, "right": 1}
    if any(
        not layout[s]["key"] or slot_hands[layout[s]["hand"]] != h for h, s in zip(hands, slots)
    ):
        raise ValueError("an emission must be an enabled slot on its own hand")

    # Keep the original contact rows in source order, including noncanonical and
    # invalid targets. Replace every native commit with a joint-model emission.
    contact = ex["kind"] == 0
    contacts = {k: ex[k][contact] for k in ("time", "hand", "label", "finger", "valid", "physical")}
    n, m = int(contact.sum()), len(times)
    metadata = ("condition", "duration", "surface", "profile", "all_press", "exposure")
    score_input = {k: ex[k] for k in metadata}
    for k in ("label", "finger", "physical"):
        score_input[k] = np.concatenate((contacts[k], np.full(m, -1)))
    score_input.update(
        time=np.concatenate((contacts["time"], times)),
        hand=np.concatenate((contacts["hand"], hands)),
        kind=np.repeat([0, 1], [n, m]),
        valid=np.concatenate((contacts["valid"], np.ones(m, dtype=bool))),
        quiet=np.concatenate((np.zeros(n, dtype=bool), quiet)),
    )
    outputs = np.concatenate((np.full(n, -1), slots))
    # The reference uses owner at emission time to group extras by finger.
    # The joint model's emitted slot identifies that finger. It supplies no
    # independent ownership prediction at a privileged annotated endpoint.
    emitted_digits = [reference.FINGERS.index(layout[s]["finger"]) for s in slots]
    owner = np.concatenate((np.full(n, -1), np.asarray(emitted_digits, dtype=int)))
    counts = defaultdict(Counter)
    reference.score(counts, score_input, outputs, owner, layout, "stream", person)
    if matched_delay_ms is not None:
        delays = _exact_delays(contacts, times, hands, slots, 0.5 * ex["duration"] + 0.1)
        if len(delays) != counts["all"]["exact"]:
            raise ValueError("delay match count differs from reference scorer")
        matched_delay_ms.extend(delays)

    if report is None:
        report = {}
    for group, row in counts.items():
        row.pop("owner", None)
        row.pop("correctAnnotatedOwner", None)
        if not group.startswith("confusion/"):
            row["nearExtra"] = row["extra"] - row["quietExtra"] - row["ordinaryExtra"]
        report.setdefault(group, Counter()).update(row)
    return report


def baseline_table(baseline):
    """Historical energy-owner CNN selected on the four validation participants."""
    method = baseline["selected"]
    rows = {}
    for shots in reference.SHOTS:
        row = baseline["test"][f"stream/{method}/{shots}"]["all"].copy()
        row["nearExtra"] = row["extra"] - row["quietExtra"] - row["ordinaryExtra"]
        rows[str(shots)] = row
    return {"method": method, "byShot": rows, "latency": baseline["latency"][method]}


def check_baseline(folder, baseline):
    """Replay frozen emissions through the adapter and verify every comparable group."""
    examples = folder / "examples"
    layout = json.loads((examples / "layout.json").read_text())
    encoder = reference.PackedEncoder(folder / "model/encoder.bin")
    reports = {n: {} for n in reference.SHOTS}
    delays = {n: [] for n in reference.SHOTS}
    for path in reference.files(examples, "test"):
        with np.load(path) as frozen:
            ex = {k: frozen[k] for k in frozen.files}
        person, mount = path.stem.split("-")
        ex["condition"] = "reference" if mount == "0" else "alternate"
        z = reference.embeddings(encoder, reference.finger_windows(ex["x"]))
        for shots in reference.SHOTS:
            heads = reference.fit_head(z, ex, shots)
            slot = reference.predict(z, ex, ex["owner"], heads)
            i = (ex["kind"] == 1) & (slot >= 0)
            score_stream(
                ex,
                layout,
                person,
                ex["time"][i],
                ex["hand"][i],
                slot[i],
                ex["quiet"][i],
                reports[shots],
                delays[shots],
            )
    for shots, report in reports.items():
        expected = baseline["test"][f"stream/encoder/{shots}"]
        if report.keys() != expected.keys():
            raise ValueError("baseline grouping differs")
        for group, counts in expected.items():
            compare = Counter(counts)
            compare.pop("correctAnnotatedOwner", None)
            compare.pop("owner", None)
            observed = report[group].copy()
            near = observed.pop("nearExtra", 0)
            if near != compare["extra"] - compare["quietExtra"] - compare["ordinaryExtra"]:
                raise ValueError(f"near count differs in {group}, {shots} shots")
            if observed.keys() != compare.keys():
                raise ValueError(f"count fields differ in {group}, {shots} shots")
            np.testing.assert_allclose(
                [observed[k] for k in compare], list(compare.values()), rtol=0, atol=1e-8
            )
    return {str(n): np.percentile(x, [50, 95, 99]).tolist() for n, x in delays.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-baseline", type=Path, metavar="FROZEN_FOLDER")
    parser.add_argument(
        "--baseline-report", type=Path, default=TRAINING / "evidence/recorded-session/results.json"
    )
    args = parser.parse_args()
    baseline = json.loads(args.baseline_report.read_text())
    summary = baseline_table(baseline)
    if args.check_baseline:
        summary["exactPressToReceiptMs"] = check_baseline(args.check_baseline, baseline)
    print(json.dumps(summary, indent=2))
