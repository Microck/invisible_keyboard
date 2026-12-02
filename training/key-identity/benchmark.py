"""Time the selected three-shot decoder on complete, contact-ending validation counts."""

import argparse
import json
import os
import platform
from pathlib import Path
from time import perf_counter_ns

# Configure newly created NumPy workers before loading the numerical libraries.
if __name__ == "__main__":
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np
from experiment import backend, digest, records, save, subset
from features import reach_features


def measure(examples, histories, work):
    selection = json.loads((work / "selection.json").read_text())
    path = work / "selected.npz"
    if digest(path) != selection["sha256"]:
        raise ValueError("selected model checksum mismatch")
    cfg = selection["config"]
    impl = backend(cfg["method"])
    model = impl.load(path)
    ms, mode = cfg["ms"], cfg["features"]
    margin = selection["margins"]["3"]

    def decode(heads, source):
        x, coverage = reach_features(source, ms, mode=mode)
        return impl.classify(
            heads, model.encode(x), source["hand"], source["finger"], coverage == ms // 5, margin
        )

    samples = []
    conditions = []
    for r in subset(records(examples, histories, "val", ms), mode, False):
        z = model.encode(r["x"])
        heads = impl.calibrate(model, z, r, 3, cfg["head"])
        heads = type(heads).from_bytes(heads.to_bytes())
        active = np.zeros(len(z), bool)
        for h, d in heads.groups:
            active |= (r["hand"] == h) & (r["finger"] == d)
        rows = np.flatnonzero(r["valid"] & r["later"] & active)
        if not len(rows):
            continue
        # Sample by recording order and availability before examining any output.
        rows = rows[np.linspace(0, len(rows) - 1, min(16, len(rows)), dtype=int)]
        name = f"{r['participant']}-{r['mount']}.npz"
        pred, conf = impl.classify(heads, z[rows], r["hand"][rows], r["finger"][rows], True, margin)
        with np.load(examples / name) as ex, np.load(histories / name) as history:
            press_indices = np.flatnonzero(ex["kind"] == 0)[rows]
            raw = history["precontact"][press_indices]
            lengths = history["length"][press_indices]
            profile = str(ex["profile"])
        for i, row in enumerate(rows):
            source = {
                "precontact": raw[i : i + 1],
                "length": lengths[i : i + 1],
                "profile": profile,
                "kind": r["kind"][row : row + 1],
                "hand": r["hand"][row : row + 1],
                "finger": r["finger"][row : row + 1],
            }
            p, c = decode(heads, source)
            if p[0] != pred[i] or c[0] != conf[i]:
                raise ValueError("single contact inference differs from batch scorer")
            samples.append((heads, source))
        conditions.append(
            {
                "recording": name,
                "contacts": len(rows),
                "personalBytes": heads.nbytes,
                "personalParameters": heads.parameters,
            }
        )
    if not samples:
        raise ValueError("no complete validation reach with a calibrated three-shot head")

    calls = 1000
    for i in range(calls):
        decode(*samples[i % len(samples)])
    durations = np.empty(calls, dtype=np.int64)
    for i in range(calls):
        heads, source = samples[i % len(samples)]
        start = perf_counter_ns()
        decode(heads, source)
        durations[i] = perf_counter_ns() - start
    cpuinfo = Path("/proc/cpuinfo").read_text().splitlines()
    cpu = next(
        (s.split(":", 1)[1].strip() for s in cpuinfo if s.startswith("model name")),
        platform.machine(),
    )
    save(
        work / "latency.json",
        {
            "config": cfg,
            "shots": 3,
            "margin": margin,
            "batch": 1,
            "sharedBytes": path.stat().st_size,
            "sharedParameters": model.parameters,
            "sharedSha256": selection["sha256"],
            "split": "val",
            "contacts": len(samples),
            "conditions": conditions,
            "warmupCalls": calls,
            "measuredCalls": calls,
            "milliseconds": dict(
                zip(("p50", "p95", "p99"), np.percentile(durations / 1e6, [50, 95, 99]))
            ),
            "machine": {
                "cpu": cpu,
                "arch": platform.machine(),
                "kernel": platform.release(),
                "pinnedCPUs": sorted(os.sched_getaffinity(0)),
                "python": platform.python_version(),
                "numpy": np.__version__,
            },
            "timed": "Causal feature extraction from in-memory hand counts, shared integer encoding and personal slot ranking.",
            "excluded": [
                "acquisition and window buffering",
                "oracle contact and finger",
                "calibration",
                "OS output",
            ],
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("examples", "histories", "work"):
        parser.add_argument(key, type=Path)
    measure(**vars(parser.parse_args()))
