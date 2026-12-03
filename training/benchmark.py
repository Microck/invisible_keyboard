"""Measure batch-one inference on one core with alternating hand streams."""
import argparse
import json
import multiprocessing
import os
from pathlib import Path
import platform
from time import perf_counter_ns, process_time_ns

import numpy as np
from captures import recording
from evaluate import personal_head, rank
from generate import DEVELOPMENT_USERS
from inference import Encoder, PackedEncoder


def classify(window, encoder, head, slots):
    relative = window[:, :5] - window[:, 5:6]
    levels = np.square(relative, dtype=np.float64).sum(2).max(0)
    owner = np.array([levels.argmax()])
    x = np.concatenate((relative[:, owner[0]], window[:, 5]), axis=1)
    winner, confident = rank(encoder(x[None]), owner, head)
    return slots[winner[0]]["key"] if confident[0] else None


def first_call(encoder_class, weights, window, head, slots):
    start = perf_counter_ns()
    encoder = encoder_class(weights)
    loaded = perf_counter_ns()
    classify(window, encoder, head, slots)
    return dict(load=(loaded - start) / 1000, inference=(perf_counter_ns() - loaded) / 1000)


def bench(cohort, examples, weights, output, encoder_class=Encoder):
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    # Use the Rev-A profile. The 400 Hz profile can have no admissible windows.
    user = f"user-{DEVELOPMENT_USERS + 1:02d}"
    streams = recording(cohort / user / "query")
    layout = json.loads((examples / "layout.json").read_text())
    encoder = encoder_class(weights)
    with np.load(examples / (user + ".npz")) as archive:
        fitting = archive["block"] <= 1
        ex = {k: archive[k][fitting] for k in archive.files}
    features = encoder(ex["x"])
    heads = [personal_head(ex, features, layout, h, 3) for h in (0, 1)]
    indices = [np.flatnonzero(s["valid"] & (s["levels"][:, 1] >= head.threshold)
                              & (s["levels"][:, 1] >= 1.5 * s["levels"][:, 0]))
               for s, head in zip(streams, heads)]

    def score(hand, i):
        frames = streams[hand]["vectors"]
        return classify(frames[i:i+16], encoder, heads[hand], layout)

    with multiprocessing.get_context("spawn").Pool(1) as pool:
        i = indices[0][0]
        cold = pool.apply(first_call, (encoder_class, weights, streams[0]["vectors"][i:i+16], heads[0], layout))

    durations, bursts = [], []
    for n in range(2100):
        hand = n % 2
        i = indices[hand][(n // 2) % len(indices[hand])]
        start = perf_counter_ns()
        score(hand, i)
        durations.append((perf_counter_ns() - start) / 1000)
        if n >= 100 and n % 8 in (0, 1) and i + 3 < len(streams[hand]["x"]):
            start = perf_counter_ns()
            for k in range(4):
                score(hand, i + k)
            bursts.append((perf_counter_ns() - start) / 1000)
    start = process_time_ns()
    for hand in (0, 1):
        for i in indices[hand]:
            score(hand, i)
    cpu_seconds = (process_time_ns() - start) / 1e9
    seconds = max(s["time"][-1] for s in streams)
    report = dict(encoder=encoder_class.__name__, user=user, unit="us", warm_n=2000, fresh_process=cold,
                  warm_p50_p95_p99=np.percentile(durations[100:], [50, 95, 99]).tolist(),
                  burst_n=len(bursts), four_windows_p50_p95_p99=np.percentile(bursts, [50, 95, 99]).tolist(),
                  active_windows=sum(map(len, indices)), replay_seconds=seconds,
                  active_scoring_cpu_seconds=cpu_seconds, architecture=platform.machine(),
                  cpu=Path("/proc/cpuinfo").read_text().splitlines()[:8])
    if encoder_class is PackedEncoder:
        reference = Encoder(weights)
        checked = 0
        for stream in streams:
            for start in range(0, len(stream["x"]), 128):
                batch = stream["x"][start:start + 128]
                np.testing.assert_array_equal(encoder(batch), reference(batch))
                checked += len(batch)
        report["identical_embeddings"] = checked
    output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cohort", "examples", "weights", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--packed", action="store_true")
    args = parser.parse_args()
    bench(args.cohort, args.examples, args.weights, args.output, PackedEncoder if args.packed else Encoder)
