"""Replay the released E and I weights and measure modeled correction cost on v3."""

import argparse
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

TRAINING = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TRAINING / "joint"), str(TRAINING / "key-identity"), str(TRAINING)]
import evaluate as joint
import experiment as identity
import metric
from frozen_audit import audit
from usability.score import effective_wpm, efficiency


def joint_rows(root, people):
    examples = root / "joint/examples"
    layout = json.loads((examples / "layout.json").read_text())
    encoder = joint.Int8Joint(root / "model/joint.bin")
    # Both policies were chosen before the v3 test replay.
    policies = json.loads((TRAINING / "joint/results.json").read_text())
    selected, cautious = (tuple(policy[k] for k in joint.CONFIG_FIELDS)
                          for policy in (policies["selected"], policies["conservative"]["selected"]))
    for person in people:
        for mount in (0, 1):
            name = f"{person}-{mount}.npz"
            with np.load(examples / name) as archive:
                ex = dict(archive)
            ex["condition"] = "alternate" if mount else "reference"
            streams = joint.load_streams(root / "joint/dense" / name, examples / name)
            encoded = [joint.encoded_stream(encoder, s, h, float(ex["duration"]) / 2)
                       for h, s in enumerate(streams)]
            seconds = float(ex["duration"]) / 2 - .1
            for shots in (1, 3, 5):
                head = joint.personal(encoder, ex, layout, shots)
                operating_points = (selected, cautious) if shots == 3 else (selected,)
                events = defaultdict(list)
                for hand, z in enumerate(encoded):
                    if z is not None:
                        for policy, emissions in joint.emitted(z, hand, head, operating_points):
                            events[policy].append(emissions)
                for policy in operating_points:
                    emitted = joint.pool_events(events[policy])
                    row = joint.score_stream(ex, layout, person, *emitted)["all"]
                    c, a, n = row["exact"], row["abstain"], row["keys"]
                    x = row["extra"] + row["negativeKeys"]
                    yield ("E conservative" if policy == cautious else "E", shots), person, (
                        c, n-c-a, a, x, row["extra"], seconds)


def oracle_rows(root):
    model = metric.load(root / "model/identity.npz")
    records = identity.subset(identity.records(root / "examples", root / "history", "test", 200),
                              "reach", False)
    for rec in records:
        person = rec["participant"]
        with np.load(root / "examples" / f"{person}-{rec['mount']}.npz") as ex:
            seconds = float(ex["duration"]) / 2 - .1
        z = model.encode(rec["x"])
        for shots in (1, 3, 5):
            predictions = identity.record_predictions(model, metric, [rec], [z], "shrink", shots)
            row = identity.counts(predictions, 0)
            yield ("I oracle", shots), person, (row["exact"], row["wrong"], row["abstain"],
                                               row["negativeEmits"], 0, seconds)


def summarize(per_person):
    rows = np.array(list(per_person.values()))
    c, w, a, x, u, t = rows.sum(axis=0)
    n = c+w+a
    # Resample whole typists, retaining both mounts and their clocks.
    samples = np.array(list(product(range(len(rows)), repeat=len(rows))))
    bc, bw, ba, bx, _, bt = rows[samples].sum(axis=1).T
    bn = bc+bw+ba
    wpm = 12 * bn / bt * bc / (bn + bw + bx)
    return dict(correct=int(c), wrong=int(w), abstained=int(a), extra=int(x), unmatched=int(u),
                targets=int(n), seconds=t, retainedPercent=100*efficiency(c, n, c+w+x),
                exactPercent95=np.percentile(100*bc/bn, [2.5, 97.5]).tolist(),
                effectiveWpm=effective_wpm(c, n, c+w+x, t),
                effectiveWpm95=np.percentile(wpm, [2.5, 97.5]).tolist())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path)
    args = parser.parse_args()
    root = args.frozen
    report = audit(root)
    people = json.loads((root / "examples/splits.json").read_text())["test"]
    groups = defaultdict(lambda: defaultdict(lambda: np.zeros(6)))
    for source in (joint_rows(root, people), oracle_rows(root)):
        for (name, shots), person, counts in source:
            groups[f"{name}/{shots}"][person] += counts
    report["scores"] = {}
    for name, counts in groups.items():
        row = summarize(counts)
        if (set(counts) != set(people) or row["targets"] != report["test"]["mapped"]
                or not np.isclose(row["seconds"], report["test"]["scoredSeconds"], rtol=0, atol=1e-8)):
            raise ValueError(f"{name}: scoring clock or cohort differs from the release")
        report["scores"][name] = row
    print(json.dumps(report, indent=2, allow_nan=False))
