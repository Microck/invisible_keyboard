"""Generate geometry-only continuous streams, then join frozen oracle contacts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from reach import describe, shape_features

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ADC = np.dtype([("t", "<f8"), ("count", "<i2", 6), ("valid", "u1")])
AGGREGATE = np.dtype([("receipt_ns", "<u8"), ("wire", "u1", 160)])
RUNGS = ("R4", "R5", "R6")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def streams(geometry, person, mount, profile, out):
    subprocess.run(["node", HERE / "sensors.mjs", geometry, person, str(mount), profile, out],
                   check=True)


def history(clock, press, width, valid, max_age, breaks=None):
    """Return a causal source index matrix and complete contiguous window mask."""
    if len(clock) == 0:
        return None, np.zeros(len(press), bool)
    if np.any(np.diff(clock) <= 0):
        raise ValueError("nonmonotone sensor clock")
    k = np.searchsorted(clock, press, side="right") - 1
    indices = k[:, None] + np.arange(1 - width, 1)
    ok = indices[:, 0] >= 0
    indices = np.clip(indices, 0, len(clock) - 1)
    ok &= (press - clock[indices[:, -1]]) < max_age
    ok &= np.all(valid[indices], axis=1)
    if breaks is not None:
        ok &= ~breaks[indices[:, 1:]].any(axis=1)
    return indices, ok


def features(work, ex, profile, temporal_shape=False):
    width = 179 + (432 if temporal_shape else 0)
    y = {rung: np.full((len(ex["time"]), width), np.nan, "f4") for rung in RUNGS}

    def summarize(signal, ids, dt):
        reach = describe(signal, ex["finger"][ids], dt)
        return np.hstack((reach, shape_features(signal))) if temporal_shape else reach
    # Native units throughout. ADC and aggregate counts receive the identical
    # physical-unit conversion. Every r5 conversion is available before firmware.
    scales = np.array([profile["accel"]["lsb"]] * 3 + [profile["gyro"]["lsb"]] * 3, "f4")
    optical = np.fromfile(work / "optical-time.bin", "<f8")
    rate = profile["odrHz"]
    for h, side in enumerate("LR"):
        ids = np.flatnonzero(ex["hand"] == h)
        press = ex["time"][ids]
        ideal = np.fromfile(work / (side + "-ideal.bin"), "<f4").reshape(-1, 6, 6)
        cut = np.r_[False, np.diff(optical) >= 0.008]
        ij, valid = history(optical, press, 48, np.isfinite(ideal).all(axis=(1, 2)), 0.008, cut)
        if valid.any():
            chosen = ids[valid]
            y["R4"][chosen] = summarize(ideal[ij[valid]], chosen, 1 / 240)
        # Different boards convert at independent phases. Align by sample order
        # backward from each board's last edge by the oracle contact, retaining
        # all floor(0.2*ODR) native samples per board. At most one edge of skew.
        adc = [np.fromfile(work / f"{side}-adc-{d}.bin", ADC) for d in range(6)]
        histories = [history(a["t"], press, int(0.2 * rate), a["valid"], 1.01 / rate,
                             np.r_[False, np.diff(a["t"]) > 1.5 / rate]) for a in adc]
        valid = np.logical_and.reduce([ok for _, ok in histories])
        if valid.any():
            chosen = ids[valid]
            clipped = np.stack([a["count"][index[valid]] for a, (index, _) in zip(adc, histories)], axis=2)
            y["R5"][chosen] = summarize(clipped * scales, chosen, 1 / rate)
        # The frozen Lane I scorer uses the latest aggregate received by contact,
        # 40 clean frames, a 6-ms freshness limit, and 5-ms inter-board skew.
        fw = np.fromfile(work / (side + "-firmware.bin"), AGGREGATE)
        wire = np.ascontiguousarray(fw["wire"])
        times = fw["receipt_ns"] / 1e9 - 1
        seq = wire[:, 12:16].copy().view("<u4").ravel()
        sensors = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
        clean = (wire[:, 7] == 63) & ((wire[:, 8] & 6) == 0)
        clean &= np.ptp(sensors[:, :, 6].astype(int), axis=1) <= 5000
        ij, valid = history(times, press, 40, clean, 0.006, np.r_[False, np.diff(seq) != 1])
        if valid.any():
            chosen = ids[valid]
            y["R6"][chosen] = summarize(sensors[ij[valid], :, :6] * scales, chosen, 0.005)
    return y


def audit(geometry, person, mount, name, out):
    """Re-encode identical measured movement with real, conflicting and absent labels."""
    clock = np.fromfile(geometry / "time.bin", "<f8")
    source = json.loads((geometry / "presses.json").read_text())
    # Seek an actual, tracked tap in a continuous two-second fragment.
    candidates = [p for p in source if p["actor"] and p["row"] >= 240 and p["row"] + 240 < len(clock)]
    points = [np.memmap(geometry / (s + ".bin"), "<f4", mode="r").reshape(-1, 48) for s in "LR"]
    for p in candidates:
        lo, hi = p["row"] - 240, p["row"] + 241
        if np.diff(clock[lo:hi]).max() < .008 and any(np.isfinite(a[lo:hi]).all() for a in points):
            break
    else:
        raise ValueError("No continuously observed tap available for injection audit")
    with TemporaryDirectory(dir=out) as tmp:
        private = Path(tmp)
        raw = private / "geometry"
        raw.mkdir()
        (clock[lo:hi] - clock[lo]).tofile(raw / "time.bin")
        for side, a in zip("LR", points):
            a[lo:hi].tofile(raw / (side + ".bin"))
        original = [{**a, "row": a["row"] - lo, "time": a["time"] - clock[lo]}
                    for a in source if lo <= a["row"] < hi]
        conflict = [{**a, "symbol": "Q" if a["symbol"] != "Q" else "P",
                     "actor": "Hands_R_L4" if a["actor"] != "Hands_R_L4" else "Hands_L_T4"}
                    for a in original]
        by_case = {}
        for case, annotation in [("recorded", original), ("conflicting", conflict), ("absent", None)]:
            annotation_path = raw / "presses.json"
            if annotation is None:
                annotation_path.unlink()
            else:
                annotation_path.write_text(json.dumps(annotation))
            scratch = private / case
            scratch.mkdir()
            streams(raw, person, mount, name, scratch)
            hashes = {f.name: sha(f) for f in sorted(scratch.iterdir())}
            if len(hashes) != 17 or any(f.stat().st_size == 0 for f in scratch.iterdir()):
                raise ValueError("audit failed to produce all three nonempty rungs on both hands")
            by_case[case] = hashes
        if by_case["recorded"] != by_case["conflicting"] or by_case["recorded"] != by_case["absent"]:
            raise ValueError("labels changed sensor stream bytes")
        recorded = private / "recorded"
        # A change at raw optical row c+1 can influence the symmetric 5-tap
        # smoother from c-1 onwards. Perturb that *entire* smoothed suffix,
        # then verify all outputs available through c stay byte-identical.
        cut = p["row"] - lo
        cut_time = clock[p["row"]] - clock[lo]
        for side, a in zip("LR", points):
            movement = a[lo:hi].copy().reshape(-1, 16, 3)
            tail = movement[cut-1:]
            tail[:, :, 0] += (4 * np.cos(0.3 * np.arange(len(tail))))[:, None]
            movement.tofile(raw / (side + ".bin"))
        changed = private / "future-poses-changed"
        changed.mkdir()
        streams(raw, person, mount, name, changed)
        causal = {r: {"unchanged_precontact_records": 0, "changed_later_streams": 0} for r in RUNGS}

        def compare_prefix(path, dtype, shape, times, rung):
            before = np.fromfile(recorded / path, dtype).reshape(shape)
            after = np.fromfile(changed / path, dtype).reshape(shape)
            n = np.searchsorted(times, cut_time, side="right")
            if n == 0 or len(before) != len(after) or before[:n].tobytes() != after[:n].tobytes():
                raise ValueError(f"precontact {path} depends on future optical data")
            causal[rung]["unchanged_precontact_records"] += int(n)
            causal[rung]["changed_later_streams"] += int(before[n:].tobytes() != after[n:].tobytes())

        active = []
        matched = 0
        for hand, side in enumerate("LR"):
            ideal = np.fromfile(recorded / (side + "-ideal.bin"), "<f4").reshape(-1, 6, 6)
            fw = np.fromfile(recorded / (side + "-firmware.bin"), AGGREGATE)
            adc = np.fromfile(recorded / (side + "-adc-1.bin"), ADC)
            compare_prefix(side + "-ideal.bin", "<f4", (-1, 6, 6),
                           np.fromfile(recorded / "optical-time.bin", "<f8"), "R4")
            compare_prefix(side + "-firmware.bin", AGGREGATE, (-1,), fw["receipt_ns"] / 1e9 - 1, "R6")
            counts = fw["wire"][:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
            if (np.nanmax(np.abs(ideal[..., 3:])) > 1 and
                    np.ptp(adc["count"][adc["valid"] == 1], axis=0).max() > 0 and
                    np.ptp(counts[:, :, :6].astype(int), axis=0).max() > 0):
                active.append(side)
            # Bind the firmware observations to the measured pre-firmware ADC
            # records. The frozen controller uses these per-hand epochs/ppm.
            device_us = fw["wire"][:, 16:24].copy().view("<u8").ravel().astype(np.int64)
            epoch, ppm = [(80000, -19), (137000, 32)][hand]
            for digit in range(6):
                board = np.fromfile(recorded / f"{side}-adc-{digit}.bin", ADC)
                compare_prefix(f"{side}-adc-{digit}.bin", ADC, (-1,), board["t"], "R5")
                edge = board["t"] * (1 + ppm / 1e6) * 1e6 + epoch
                target = device_us + counts[:, digit, 6]
                # Source edge is truncated to integer microseconds by firmware.
                near = np.searchsorted(edge, target - 1e-6).clip(0, len(board) - 1)
                keep = (fw["wire"][:, 7] & (1 << digit)) != 0
                if (np.any(np.abs(edge[near][keep] - target[keep]) > 1.000001)
                        or not np.array_equal(board["count"][near][keep], counts[keep, digit, :6])):
                    raise ValueError("an emitted sensor row differs from its pre-firmware conversion")
                matched += int(keep.sum())
        if not active:
            raise ValueError("audit compared static or invalid streams")
        if not all(summary["changed_later_streams"] > 0 for summary in causal.values()):
            raise ValueError("future-perturbation control produced no signal difference")
        return dict(participant=person, mount=int(mount), rows=hi-lo, press_count=len(original),
                    changed_actors=len(conflict), changed_symbols=len(conflict),
                    sample_seconds=float(clock[hi-1] - clock[lo]), active_hands=active,
                    firmware_sensor_rows_matched_to_adc=matched,
                    future_pose_perturbation=causal,
                    byte_identical_cases=list(by_case), trace_sha256=by_case["recorded"])


def extract(path, library, out, hashes, library_sha, perform_audit, temporal_shape):
    person, mount = path.stem.split("-")
    geometry = library / person
    for file in ("L.bin", "R.bin", "time.bin"):
        if sha(geometry / file) != hashes[f"{person}/{file}"]:
            raise ValueError(f"optical hash mismatch at {person}/{file}")
    with np.load(path, allow_pickle=False) as frozen:
        if str(frozen["library"]) != library_sha:
            raise ValueError("wrong optical library for frozen examples")
        name = str(frozen["profile"]).lower()
    if perform_audit:
        result = audit(geometry, person, mount, name, out)
        (out / "annotation-audit.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    profile = json.loads((ROOT / "twin" / "profiles" / (name + ".json")).read_text())
    with TemporaryDirectory(dir=out) as private:
        work = Path(private)
        streams(geometry, person, mount, name, work)
        with np.load(path, allow_pickle=False) as frozen:
            press = frozen["kind"] == 0
            ex = {k: frozen[k][press] for k in ("time", "hand", "finger")}
        arrays = features(work, ex, profile, temporal_shape)
        dest = work / path.name
        np.savez_compressed(dest, **arrays, optical_sha256=library_sha, frozen_sha256=sha(path))
        dest.replace(out / path.name)
        print(path.name, {k: int(np.isfinite(v).all(1).sum()) for k, v in arrays.items()}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("examples", type=Path)
    parser.add_argument("library", type=Path, help="private sessions-v1 directory")
    parser.add_argument("out", type=Path)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--split", action="append", choices=("train", "val", "test"))
    parser.add_argument("--person", action="append", help="limit extraction to selected frozen participant(s)")
    parser.add_argument("--audit", action="store_true", help="run annotation byte-invariance check on first file")
    parser.add_argument("--temporal-shape", action="store_true",
                        help="write 611 features including native-window cosine coefficients and residual energy")
    args = parser.parse_args()
    if args.out.resolve().is_relative_to(ROOT) or args.out.resolve() in {
            args.examples.resolve(), args.library.resolve()}:
        raise ValueError("private session sidecars need their own directory outside the checkout")
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = args.library / "sha256.json"
    hashes, library_sha = json.loads(manifest.read_text()), sha(manifest)
    split = json.loads((args.examples / "splits.json").read_text())
    paths = [args.examples / f"{person}-{mount}.npz" for cohort in (args.split or split)
             for person in split[cohort] if not args.person or person in args.person for mount in (0, 1)]
    if not paths:
        parser.error("no selected recordings")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(extract, path, args.library, args.out, hashes, library_sha,
                               args.audit and i == 0, args.temporal_shape) for i, path in enumerate(paths)]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()
