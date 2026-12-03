"""Extend Lane J with desk-referenced position sensors, using the frozen v3 data."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from poses import REPO, dorsal_frame, dorsal_offsets, observables, sha256
from poseoracle import FACTORS, POSES, oracle_inputs
from position import (DorsalTrace, TRACKS, camera, dorsal_samples, flow_counts,
                      heading, inertial_track, last_observation, rails, source_rows)
from positiongrade import grade
from sensor_features import features, streams


V3_MANIFEST = "25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07"


def frozen_inputs(root):
    source = root / "MANIFEST.json"
    if sha256(source) != V3_MANIFEST:
        raise ValueError("use the unmodified ik-recorded-sessions-v3 volume")
    manifest = json.loads(source.read_text())
    split = root / "examples/splits.json"
    if sha256(split) != manifest["files"]["examples/splits.json"]:
        raise ValueError("split differs from v3 manifest")
    return manifest, json.loads(split.read_text())


def geometry(library, person, hashes):
    for name in ("time.bin", "L.bin", "R.bin"):
        if sha256(library / person / name) != hashes[f"{person}/{name}"]:
            raise ValueError(f"{person}/{name} differs from the frozen library")
    t = np.fromfile(library / person / "time.bin", "<f8")
    hands = [np.memmap(library / person / f"{s}.bin", "<f4", "r").reshape(-1, 16, 3) for s in "LR"]
    if not np.all(np.diff(t) > 0) or any(len(h) != len(t) for h in hands):
        raise ValueError("optical clock and geometry do not align")
    return t, hands


def camera_contacts(frames, ex):
    delivery, xy = frames
    rows = np.arange(len(ex["time"]))
    actor = 5 * ex["hand"] + ex["finger"]
    return {name: last_observation(delivery + lag, xy, ex["time"], .012)[rows, actor]
            for name, lag in (("camera-tip", 0.), ("camera-tip-30ms", .020))}


def extract_hand(fields, side, points, offset, clock, rows, ex, work, profile, seed):
    ids = np.flatnonzero(ex["hand"] == side)
    press = ex["time"][ids]
    finger = ex["finger"][ids]
    contact = points[rows[ids]].astype(float)
    tip, rel, orientations = observables(contact, offset)
    actor = np.arange(len(ids)), finger
    fields["R1"][ids], fields["R2"][ids] = tip[actor], rel[actor]
    fields["j-common"][ids] &= np.isfinite(orientations).all((1, 2, 3))

    origin, axes = dorsal_frame(points.astype(float), offset)
    hand_position, hand_axes = origin[rows[ids]], axes[rows[ids]]
    truth = hand_position[:, :2]
    true_yaw = heading(hand_axes)
    oracles = oracle_inputs(hand_position, hand_axes, rel[actor])
    complete = np.isfinite(rel[actor]).all(1) & np.isfinite(tip[actor]).all(1)
    if not np.allclose(oracles[FACTORS[-1]][complete], tip[actor][complete], rtol=0., atol=1e-4):
        raise ValueError("full pose and relative tip fail to reconstruct the optical tip within 0.1 micrometre")
    for name, value in oracles.items():
        fields[name][ids] = value
    range_seed, mouse_seed, reset_seed = np.random.SeedSequence(seed).spawn(3)
    delivered, ranges = rails(clock, origin, axes, side, np.random.default_rng(range_seed))
    observed_ranges = last_observation(delivered, ranges, press, .035)
    fields["tof-rails"][ids] = observed_ranges
    fields["tof-forward"][ids] = observed_ranges[:, 1:]

    t, imu, breaks = dorsal_samples(work, "LR"[side], profile)
    if not len(t):
        return
    i, ok = source_rows(clock, t)
    p, board = origin[i], axes[i]
    p[~ok], board[~ok] = np.nan, np.nan
    flow = flow_counts(p, board, breaks, np.random.default_rng(mouse_seed))
    fields["flow-counters"] += [len(t), np.isfinite(flow).all(1).sum()]
    errors = np.random.default_rng(reset_seed).normal(size=(len(t), 3)) * [2., 2., np.deg2rad(5.)]
    trace = DorsalTrace.from_samples(t, imu, breaks)
    for name, period in TRACKS.items():
        relative = name == "flow-relative"
        xy, age, yaw = inertial_track(trace, p, board, period=period,
                                     flow=flow if name.startswith("flow") else None,
                                     relative=relative, reset_noise=errors, keyed_heading=name.endswith("-keyed"))
        estimates = last_observation(t, np.column_stack((xy, yaw)), press, .012)
        fields[name][ids] = estimates[:, :2]
        reset_ids = np.flatnonzero(age == 0)
        if not len(reset_ids):
            continue
        reset_times = t[reset_ids]
        recent = np.searchsorted(reset_times, press, side="right") - 1
        elapsed = np.where(recent >= 0, press - reset_times[recent], np.nan)
        # An arbitrary origin has no absolute XY error. For that arm only,
        # report the error in DISPLACEMENT since its first observation.
        reference = truth - p[reset_ids[0], :2] if relative else truth
        error = np.linalg.norm(estimates[:, :2] - reference, axis=1)
        delta = estimates[:, 2] - true_yaw
        yaw_error = np.rad2deg(np.arctan2(np.sin(delta), np.cos(delta)))
        fields[name + "-error"][ids] = np.column_stack((elapsed, error, yaw_error))


def extract_one(root, library, out, manifest, person, mount, clock, hands, camera_frames, generator):
    name = f"{person}-{mount}.npz"
    path = root / "examples" / name
    digest = sha256(path)
    if digest != manifest["files"]["examples/" + name]:
        raise ValueError(f"unverified contact annotations: {name}")
    with np.load(path, allow_pickle=False) as frozen:
        if str(frozen["library"]) != manifest["librarySha256"]:
            raise ValueError("example references another optical library")
        kind = frozen["kind"] == 0
        ex = {k: frozen[k][kind] for k in ("time", "hand", "finger")}
        profile_name = str(frozen["profile"]).lower()
    rows = np.searchsorted(clock, ex["time"])
    if np.any(rows == len(clock)) or not np.array_equal(clock[rows], ex["time"]):
        raise ValueError("press is absent from optical clock")
    n = len(rows)
    profile = json.loads((REPO / "twin/profiles" / (profile_name + ".json")).read_text())
    with TemporaryDirectory(dir=out) as folder:
        work = Path(folder)
        streams(library / person, person, mount, profile_name, work)
        # Generate R6 and every J admission mask from the clean continuous
        # streams. Reusing the frozen, contact-conditioned 'x' would be a leak.
        rungs = features(work, ex, profile)
        fields = {"R6": rungs["R6"], "j-common": np.logical_and.reduce(
            [np.isfinite(x).all(1) for x in rungs.values()]), "flow-counters": np.zeros(2, "i8")}
        for key in ("R1", "R2"):
            fields[key] = np.full((n, 3), np.nan, "f4")
        for key in ("tof-rails", *TRACKS):
            fields[key] = np.full((n, 2), np.nan, "f4")
        fields["tof-forward"] = np.full((n, 1), np.nan, "f4")
        for key, width in zip(POSES, (2, 4, 12)):
            fields[key] = np.full((n, width), np.nan, "f4")
        for key in FACTORS:
            fields[key] = np.full((n, 3), np.nan, "f4")
        for key in TRACKS:
            fields[key + "-error"] = np.full((n, 3), np.nan, "f4")
        fields.update(camera_contacts(camera_frames, ex))
        seed = 2*int(person) + mount
        for side, offset in enumerate(dorsal_offsets(seed)):
            extract_hand(fields, side, hands[side], offset, clock, rows, ex, work, profile,
                         [seed, side, 9157])
        for rung in ("R1", "R2"):
            fields["j-common"] &= np.isfinite(fields[rung]).all(1)
        dest = work / name
        np.savez_compressed(dest, **fields, frozen_sha256=digest, generator_sha256=generator)
        dest.replace(out / name)
    print("extracted", name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    build = cmd.add_parser("extract", help="generate private position and firmware sidecars")
    for name in ("v3", "library", "private_out"):
        build.add_argument(name, type=Path)
    build.add_argument("--split", choices=("train", "val", "test"), action="append")
    score = cmd.add_parser("score", help="fit on train, select on validation, then open test")
    for name in ("v3", "sidecars", "summary_json"):
        score.add_argument(name, type=Path)
    args = parser.parse_args()
    manifest, splits = frozen_inputs(args.v3)
    here = Path(__file__).resolve().parent
    generator = hashlib.sha256("".join(sha256(here / name) for name in (
        "position-sensing.py", "position.py", "poseoracle.py", "poses.py", "sensor_features.py",
        "reach.py", "sensors.mjs")).encode()).hexdigest()
    if args.action == "score":
        grade(args.v3 / "examples", args.sidecars, splits, args.summary_json,
              manifest["files"], V3_MANIFEST, generator)
        return
    out = args.private_out.resolve()
    if any(out.is_relative_to(p.resolve()) for p in (REPO, args.v3, args.library)):
        parser.error("put generated sidecars in separate private storage outside the checkout")
    if not os.environ.get("TWIN_FIRMWARE"):
        parser.error("set TWIN_FIRMWARE to the Lane J firmware WASM")
    expected_fw = json.loads((here / "evidence/execution.json").read_text())["firmware_wasm_sha256"]
    if sha256(Path(os.environ["TWIN_FIRMWARE"])) != expected_fw:
        parser.error("firmware bytes do not match the clean Lane J execution record")
    lib_manifest = args.library / "sha256.json"
    if sha256(lib_manifest) != manifest["librarySha256"]:
        parser.error("optical library differs from the v3 manifest")
    hashes = json.loads(lib_manifest.read_text())
    out.mkdir(parents=True, exist_ok=True)
    for split in args.split or ("train", "val", "test"):
        for person in splits[split]:
            clock, hands = geometry(args.library, person, hashes)
            camera_frames = camera(clock, hands, np.random.default_rng([int(person), 4261]), .010)
            for mount in (0, 1):
                extract_one(args.v3, args.library, out, manifest, person, mount,
                            clock, hands, camera_frames, generator)


if __name__ == "__main__":
    main()
