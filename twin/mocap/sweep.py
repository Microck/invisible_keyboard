"""Run the two public CLI workflows in a Crabbox. Prints one JSON record per seed."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

FINGERS = ["thumb", "index", "middle", "ring", "pinky"]


def ownership(held, reports):
    # Use the bridge's receipt-aligned window and squared raw-count norm.
    # Check each reconstructed numerator against the actual Rust result.
    rows = {"left": [], "right": []}
    with (held / "frames.ndjson").open() as frames:
        for line in frames:
            frame = json.loads(line)
            rows[frame["hand"]].append((frame["receipt_ns"] / 1e9 - 1, frame["sensors"]))
    events = list(map(json.loads, (held / "events.ndjson").read_text().splitlines()))
    for report in reports:
        hand = report["hand"]
        times = [t for t, _ in rows[hand]]
        tally = {f: [0, 0] for f in FINGERS}
        for event in events:
            if event["hand"] != hand or event["contact"] is None:
                continue
            end = bisect_right(times, event["contact"] + .012)
            energies = [max(sum((row[k][i] - row[5][i])**2 for i in range(6))
                            for _, row in rows[hand][end-16:end]) for k in range(5)]
            count = tally[event["finger"]]
            count[0] += FINGERS[energies.index(max(energies))] == event["finger"]
            count[1] += 1
        assert sum(n[0] for n in tally.values()) == report["acting_finger"]["accepted"]
        report["byFinger"] = tally


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("seeds", nargs="+", type=int)
for seed in parser.parse_args().seeds:
    metrics = {}
    for mode in ["benchmark", "study"]:
        with TemporaryDirectory() as scratch:
            out = Path(scratch) / mode
            subprocess.run(["node", "twin/cli.mjs", mode, "--seed", str(seed), "--out", out],
                           stdout=sys.stderr, check=True)
            if mode == "study":
                metrics[mode] = json.loads((out / "report.json").read_text())
            else:
                session = json.loads((out / "fit/session.json").read_text())
                metrics.update(revision=int(session["modelRevision"].split("-")[-1]),
                               subject=session["options"]["subject"], mount=session["options"]["mount"])
                held = out / "held-out"
                metrics[mode] = json.loads((held / "decoder.json").read_text())["label_aligned"]
                ownership(held, metrics[mode])
    print(json.dumps({"seed": seed, **metrics}), flush=True)
