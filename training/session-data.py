"""Generate time-disjoint diagnostic windows and native pipeline commits."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from captures import FINGERS, HANDS, read_capture

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ["lsm6ds3tr-c", "lsm6dsv16x", "lsm6dsv80x", "bmi270"]
SURFACES = ["wood", "laminate", "glass", "metal", "lap"]


def nearest_distance(t, events):
    if not len(events):
        return np.full(len(t), np.inf)
    i = np.searchsorted(events, t)
    return np.minimum(
        abs(t - events[np.maximum(i - 1, 0)]), abs(t - events[np.minimum(i, len(events) - 1)])
    )


def threshold_masks(t, duration, valid, still, contacts):
    lo, hi = 0.4 * duration, 0.5 * duration
    threshold_rows = (t >= lo + 0.1) & (t < hi - 0.1) & valid
    annotations = contacts[(contacts >= lo) & (contacts < hi)]
    quiet = (threshold_rows & still & (t - 0.25 >= lo) & (t + 0.25 < hi)
             & (nearest_distance(t, annotations) > 0.25))
    return threshold_rows, quiet


def shape_vectors(bins):
    """Four time bins per digit. Remove its initial static acceleration."""
    bins = bins.copy()
    bins[..., :3] -= bins[..., :1, :3]
    return bins.reshape(*bins.shape[:-2], 24)


def three_shot_support(labels):
    for label in np.unique(labels[labels >= 0]):
        i = np.flatnonzero(labels == label)[:3]
        if len(i) == 3:
            yield int(label), i


def contact_templates(windows, labels, digits):
    templates = {}
    for label, i in three_shot_support(labels):
        digit = int(digits[i[0]])
        samples = windows[i, :, digit].astype(float) - windows[i, :, 5]
        shape = shape_vectors(samples.reshape(-1, 4, 4, 6).mean(2)).mean(0)
        templates[label] = (digit, shape)
    return templates


def native_commits(native, hand, threshold, labels, endpoints, full_wire, start):
    rows = [bytes([label]) + full_wire[j - 15:j + 1].tobytes()
            for label, i in three_shot_support(labels) for j in endpoints[i]]
    payload = len(rows).to_bytes(2, "little") + b"".join(rows) + full_wire[start:].tobytes()
    raw = subprocess.check_output([native, hand, str(threshold)], input=payload)
    return np.asarray(raw.split(), dtype=int)


def contact_labels(layout, events):
    slots = {s["label"]: i for i, s in enumerate(layout)}
    positions = np.array([slots.get(e["label"], -1) for e in events], dtype=int)
    keys = np.array([p if e["key"] is not None else -1 for p, e in zip(positions, events)], dtype=int)
    return positions, keys


def strict_fits(native, hand, wire, idx, positions, early, threshold_examples, idle, start):
    def window(block, label, row):
        return bytes([block, int(label)]) + wire[row - 15 : row + 1].tobytes()

    thresholds = b"".join(window(1, positions[j], idx[j]) for j in threshold_examples)
    thresholds += b"".join(window(1, 255, j) for j in idle)
    status, keys = [], []
    for shots in [1, 3, 5]:
        rows = sorted(
            j for p in set(positions[early]) for j in np.flatnonzero(early & (positions == p))[:shots]
        )
        support = b"".join(window(0, positions[j], idx[j]) for j in rows) + thresholds
        payload = len(support).to_bytes(4, "little") + support
        if shots == 3:
            payload += wire[start:].tobytes()
        fit = json.loads(subprocess.check_output([native, hand, "fit"], input=payload))
        status.append(fit["error"])
        if shots == 3:
            keys = fit["keys"]
    return status, keys


def commissioned_records(path, native):
    for hand in json.loads((path / "manifest.json").read_bytes())["hands"]:
        if any(s["axis_map"] != [1, 0, 0, 0, 1, 0, 0, 0, 1] for s in hand["sensors"]):
            raise ValueError("native segment input expects commissioned identity maps")
    return read_capture(path, native)


def extract(path, native):
    session = json.loads((path / "session.json").read_text())
    events = [json.loads(s) for s in (path / "events.ndjson").read_text().splitlines()]
    return extract_records(session, events, commissioned_records(path, native), native)


def extract_records(session, events, records, native):
    layout = session["layout"]
    ids = {s["key"]: i for i, s in enumerate(layout) if s["key"]}
    all_times = np.sort(
        [e["contact"] for e in events] + [e["time"] for e in session["motionSource"]["unassigned"]]
    )
    duration = session["duration"]
    fields = {
        k: []
        for k in [
            "x",
            "label",
            "position",
            "finger",
            "hand",
            "time",
            "kind",
            "valid",
            "level",
            "ratio",
            "owner",
            "quiet",
            "physical",
        ]
    }
    exposures = []
    calibration = []
    production_keys = []
    threshold_evidence = []
    for h, hand in enumerate(HANDS):
        selected = records[records["source"] == h]
        wire = selected["wire"].copy()
        # Prefix only the array indexing, never the evidence. An unavailable
        # endpoint gets a placeholder marked invalid and stays in the denominator.
        axes = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
        counts = axes[:, :, :6].astype(np.int32)
        relative = counts[:, :5] - counts[:, 5:6]
        t = selected["receipt"] / 1e9 - 1
        truth = [e for e in events if e["hand"] == hand]
        press = np.array([e["contact"] for e in truth])
        positions, y = contact_labels(layout, truth)
        actor = np.array([FINGERS.index(e["finger"]) for e in truth], dtype=int)
        idx = np.searchsorted(t, press + 0.012, side="right") - 1
        valid = selected["valid"]
        levels = np.zeros((len(t), 5))
        if len(t) >= 16:
            levels[15:] = sliding_window_view((relative.astype(float) ** 2).sum(2), 16, axis=0).max(
                2
            )
        energy = levels.max(1)
        # Disjoint threshold block, separate from prototype taps and query.
        still = np.zeros(len(t), bool)
        for a, b in session["motionSource"]["quiet"]["LR"[h]]:
            still[np.searchsorted(t, a) : np.searchsorted(t, b, side="right")] = True
        threshold_rows, quiet = threshold_masks(t, duration, valid, still, all_times)
        observed = np.flatnonzero((idx >= 15) & (positions >= 0))
        observed = observed[
            valid[idx[observed]] & (press[observed] + 0.012 - t[idx[observed]] < 0.006)
        ]
        early = np.zeros(len(y), dtype=bool)
        early[observed] = press[observed] + 0.012 < 0.4 * duration
        threshold_examples = observed[threshold_rows[idx[observed]]]
        start = np.searchsorted(t, 0.5 * duration)
        idle = np.flatnonzero(quiet)[::16]
        status, keys = strict_fits(native, hand, wire, idx, positions, early, threshold_examples, idle, start)
        calibration.append(status)
        production_keys.append([(t[start + frame], slot) for frame, slot in keys])
        threshold_evidence.append(dict(
            idle=len(idle), digits=np.bincount(actor[threshold_examples], minlength=5).tolist(),
            maxIdle=float(energy[idle].max()) if len(idle) else None,
            minTap=float(energy[idx[threshold_examples]].min()) if len(threshold_examples) else None))
        # The published partial-head control used only printable/Backspace taps.
        i = idx[threshold_examples[y[threshold_examples] >= 0]]
        threshold = (
            (energy[quiet].max() + energy[i].min()) / 2 if quiet.any() and len(i) else np.inf
        )
        ordered = np.sort(levels, axis=1)
        ratio = ordered[:, -1] / np.maximum(ordered[:, -2], 1)
        # Without a calibrated intent gate the segmenter can observe a tap,
        # but the diagnostic head must abstain on every one of its windows.
        gate = threshold if np.isfinite(threshold) else 1e200
        decisions = start + native_commits(native, hand, gate, y[early], idx[early], wire, start)
        kinds = [0] * len(idx) + [1] * len(decisions)
        xs, usable, owners, gates, strengths = [], [], [], [], []
        for j, end, kind in zip([*idx, *decisions], [*(press + 0.012), *t[decisions]], kinds):
            ok = j >= 15 and valid[j] and (kind == 1 or 0 <= end - t[j] < 0.006)
            xs.append(axes[j - 15 : j + 1, :, :6] if ok else np.zeros((16, 6, 6), dtype=np.int16))
            usable.append(bool(ok))
            owners.append(int(levels[j].argmax()) if ok else -1)
            gates.append(bool(ok and energy[j] >= threshold))
            strengths.append(float(ratio[j]) if ok else 0)
        values = [
            xs,
            [*y, *([-1] * len(decisions))],
            [*positions, *([-1] * len(decisions))],
            [*actor, *([-1] * len(decisions))],
            [h] * len(xs),
            [*press, *t[decisions]],
            kinds,
            usable,
            gates,
            strengths,
            owners,
            [False] * len(idx) + list(still[decisions]),
            [ids.get(e["recorded"]["symbol"], -1) for e in truth] + [-1] * len(decisions),
        ]
        for field, vals in zip(fields.values(), values):
            field.extend(vals)
        later_valid = valid & (t >= 0.5 * duration + 0.1)
        exposures.append(
            {
                "validSeconds": float(later_valid.sum() / 200),
                "quietSeconds": float(
                    (later_valid & still & (nearest_distance(t, all_times) > 0.25)).sum() / 200
                ),
                "ordinarySeconds": float(
                    (later_valid & ~still & (nearest_distance(t, all_times) > 0.25)).sum() / 200
                ),
                "threshold": float(threshold) if np.isfinite(threshold) else None,
            }
        )
    return dict(
        **{name: np.asarray(values) for name, values in fields.items()},
        duration=duration,
        all_press=all_times,
        surface=session["options"]["surface"],
        profile=session["profile"]["name"],
        exposure=json.dumps(exposures),
        calibration=json.dumps(calibration),
        production_keys=json.dumps(production_keys),
        threshold_evidence=json.dumps(threshold_evidence),
        library=session["motionSource"]["librarySha256"],
        unassigned=json.dumps(session["motionSource"]["unassigned"]),
        omitted=json.dumps(session["motionSource"]["omitted"]),
    )


def generate(cache, dest, keep_captures=False):
    if dest.resolve().is_relative_to(ROOT):
        raise ValueError("derived examples belong outside the checkout")
    dest.mkdir(exist_ok=True, parents=True)
    source_files = [
        "twin/cli.mjs",
        "twin/acquisition.mjs",
        "twin/firmware.mjs",
        "twin/motion.mjs",
        "twin/sensor.mjs",
        "twin/mocap/session.mjs",
        "twin/mocap/build-sessions.py",
        "twin/mocap/motion-fit.json",
        "twin/mocap/cycles.py",
        "twin/mocap/recordings.py",
        "training/session-data.py",
        "training/session-segments.rs",
        "src/pipeline.rs",
        "src/decoder.rs",
        "src/session.rs",
        "src/protocol.rs",
        "src/manifest.rs",
        "training/captures.py",
        "twin/bridge.rs",
        "configs/acquisition-template.example.json",
    ]
    sources = [ROOT / p for p in source_files] + sorted((ROOT / "twin/profiles").glob("*.json"))
    provenance = {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sources
    }
    binaries = {
        "firmware.wasm": os.environ.get("TWIN_FIRMWARE", ROOT / "bazel-bin/twin/firmware.wasm"),
        "twin-bridge": os.environ.get("TWIN_BRIDGE", ROOT / "bazel-bin/twin-bridge"),
        "session-segments": os.environ.get(
            "SESSION_SEGMENTS", ROOT / "bazel-bin/training/session-segments"
        ),
    }
    for name, path in binaries.items():
        with open(path, "rb") as f:
            provenance[name] = hashlib.file_digest(f, "sha256").hexdigest()
    provenance["library"] = hashlib.sha256(
        (cache / "sessions-v1/sha256.json").read_bytes()
    ).hexdigest()
    provenance_file = dest / "sources.json"
    if (any(dest.glob("*.npz")) or (dest / "captures").exists()) and (
        not provenance_file.exists() or json.loads(provenance_file.read_text()) != provenance
    ):
        raise ValueError(
            "existing examples were generated with different sources; use a fresh directory"
        )
    provenance_file.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    split = json.loads((ROOT / "twin/mocap/motion-fit.json").read_text())["split"]
    splits = {"train": split["train"][:20], "val": split["train"][20:], "test": split["heldOut"]}
    all_ids = sum(splits.values(), [])
    if len(set(all_ids)) != 30 or list(map(len, splits.values())) != [20, 4, 6]:
        raise ValueError("expected 20/4/6 participants")
    (dest / "splits.json").write_text(json.dumps(splits))
    bridge = os.environ.get("TWIN_BRIDGE", str(ROOT / "bazel-bin/twin-bridge"))
    native = os.environ.get("SESSION_SEGMENTS", str(ROOT / "bazel-bin/training/session-segments"))
    (dest / "layout.json").write_bytes(subprocess.check_output([bridge, "layout"]))
    for cohort, people in splits.items():
        for number, participant in enumerate(people):
            # Two mounts per person: a common Rev-A/wood reference plus a
            # deterministic alternate. Balance surfaces and profiles per split.
            conditions = [
                ("lsm6ds3tr-c", "wood"),
                (PROFILES[(number + 1) % 4], SURFACES[(number + 1) % 5]),
            ]
            for mount, (profile, surface) in enumerate(conditions):
                out = dest / f"{participant}-{mount}.npz"
                retained = dest / "captures" / out.stem
                if out.exists() and (not keep_captures or retained.exists()):
                    continue
                with TemporaryDirectory(dir=dest) as tmp:
                    if keep_captures and retained.exists():
                        np.savez_compressed(Path(tmp) / "examples.npz", **extract(retained, native))
                        (Path(tmp) / "examples.npz").replace(out)
                        continue
                    cap = Path(tmp) / "replay"
                    subprocess.run(
                        [
                            "node",
                            ROOT / "twin/cli.mjs",
                            "replay-session",
                            "--participant",
                            participant,
                            "--profile",
                            ROOT / f"twin/profiles/{profile}.json",
                            "--surface",
                            surface,
                            "--mount",
                            str(2 * int(participant) + mount),
                            "--boot-instance",
                            f"hwt-v3-{participant}-{mount}",
                            "--out",
                            cap,
                        ],
                        check=True,
                    )
                    np.savez_compressed(Path(tmp) / "examples.npz", **extract(cap, native))
                    if keep_captures:
                        # The binary recording contains both wire streams.
                        for duplicate in ("frames.ndjson", "left.cobs", "right.cobs"):
                            (cap / duplicate).unlink()
                        retained.parent.mkdir(exist_ok=True)
                        cap.rename(retained)
                    (Path(tmp) / "examples.npz").replace(out)
                    print(cohort, out.name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("--keep-captures", action="store_true",
                        help="retain the private IKS3 streams for segmentation studies")
    args = parser.parse_args()
    generate(Path(os.environ["TWIN_MOCAP_DIR"]), args.examples, args.keep_captures)
