"""Score the fixed three-shot integrated decoder on independent continuous firmware wires."""

import argparse
from collections import Counter, defaultdict
from importlib import import_module
import json
from pathlib import Path
import sys

import numpy as np

TRAINING = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TRAINING))
from inference import PackedEncoder
from ownership import describe, predict
from recorded import embeddings, finger_windows

session_data = import_module("session-data")
owners = import_module("ownership-score")
session_score = import_module("session-score")


def decode(ex, config, encoder, owner_binary):
    amplitude, shape = describe(ex["x"])
    owner, lead = predict(amplitude, shape, None, ex, 3, config["method"], config["blend"],
                          config["strength"])
    accepted = lead >= config["margin"]
    checked = owners.verify_native(ex, 3, np.where(accepted, owner, 255), owner_binary)
    z = embeddings(encoder, finger_windows(ex["x"]))
    output = np.full(len(owner), -1)
    stream = (ex["kind"] == 1) & (ex["time"] >= 0.5 * ex["duration"] + 0.1)
    allowed = stream & ex["valid"] & ex["level"] & accepted
    for (hand, digit), head in session_score.fit_head(z, ex, 3).items():
        take = np.flatnonzero(allowed & (ex["hand"] == hand) & (owner == digit))
        output[take] = session_score.rank(z[take, digit], head)
    return stream, output[stream], owner[stream], checked


def one(folder, frozen_npz, config, encoder, segments, owner_binary):
    with np.load(frozen_npz) as frozen:
        annotated = frozen["kind"] == 0
        truth = {key: frozen[key][annotated] for key in ("time", "finger", "hand", "label", "physical")}
    session = json.loads((folder / "session.json").read_text())
    events = [json.loads(line) for line in (folder / "events.ndjson").read_text().splitlines()]
    records = session_data.commissioned_records(folder, segments)
    midpoint = session["duration"] / 2
    # The primary inference run has no access to future contact times, hands, keys or digits.
    source = dict(session["motionSource"])
    source["unassigned"] = [r for r in source["unassigned"] if r["time"] < midpoint]
    fit = session_data.extract_records(dict(session, motionSource=source),
                                       [r for r in events if r["contact"] < midpoint], records, segments)
    stream, output, owner, checked = decode(fit, config, encoder, owner_binary)
    # Restore the labels on the same wires to check thresholds and emissions.
    full = session_data.extract_records(session, events, records, segments)
    annotated = full["kind"] == 0
    for key, values in truth.items():
        np.testing.assert_array_equal(values, full[key][annotated], err_msg=folder.name + "/" + key)
    full_stream, full_output, _, _ = decode(full, config, encoder, owner_binary)
    def emissions(ex, mask, prediction):
        return set(zip(ex["hand"][mask][prediction >= 0], ex["time"][mask][prediction >= 0],
                       prediction[prediction >= 0], strict=True))
    changed = emissions(fit, stream, output) ^ emissions(full, full_stream, full_output)
    thresholds = lambda ex: [h["threshold"] for h in json.loads(str(ex["exposure"]))]
    changed_hands = sum(a != b for a, b in zip(thresholds(fit), thresholds(full), strict=True))

    # Attach independent contact truth only after preserving the emitted key stream.
    scored = {k: full[k] for k in ("duration", "exposure", "all_press", "profile", "surface")}
    for k in ("kind", "time", "finger", "hand", "label", "physical", "valid", "quiet"):
        scored[k] = np.concatenate((full[k][annotated], fit[k][stream]))
    scored["condition"] = "alternate" if folder.name.endswith("-1") else "reference"
    empty = np.full(annotated.sum(), -1)
    report = defaultdict(Counter)
    session_score.score(report, scored, np.r_[empty, output], np.r_[empty, owner], session["layout"],
                        "stream", folder.name.split("-")[0])
    row = report["all"]
    fits = json.loads(str(fit["calibration"]))
    return Counter(correct=row["exact"], targets=row["keys"], abstained=row["abstain"],
                   wrong=row["keys"] - row["exact"] - row["abstain"], unmatched=row["extra"],
                   negativeContacts=row["negative"], strictHandsAdmitted=sum(h[1] is None for h in fits),
                   negativeEmits=row["negativeKeys"], ordinary=row["ordinaryExtra"],
                   quiet=row["quietExtra"], nativeDecisions=checked, commits=int(stream.sum()),
                   thresholdHandsChanged=changed_hands, emissionSymmetricDifference=len(changed))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("recordings", "frozen", "segments", "owner"):
        p.add_argument(name, type=Path)
    p.add_argument("--recording", help="one participant-mount stem for a partial run")
    args = p.parse_args()
    evidence = TRAINING / "evidence/recorded-session"
    config = json.loads((evidence / "ownership-selection.json").read_text())["selected"]
    encoder = PackedEncoder(args.frozen / "model/encoder.bin")
    test = json.loads((args.frozen / "examples/splits.json").read_text())["test"]
    stems = [f"{person}-{mount}" for person in test for mount in (0, 1)]
    if args.recording:
        if args.recording not in stems:
            p.error("requested recording is outside the frozen test split")
        stems = [args.recording]
    totals = Counter()
    recordings = {}
    for stem in stems:
        row = one(args.recordings / stem, args.frozen / "examples" / (stem + ".npz"),
                  config, encoder, args.segments, args.owner)
        totals.update(row)
        recordings[stem] = row
        print(stem, file=sys.stderr, flush=True)
    print(json.dumps(dict(recordings=recordings, totals=totals), indent=2))


if __name__ == "__main__":
    main()
