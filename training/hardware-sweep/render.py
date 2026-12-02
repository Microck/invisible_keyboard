"""Label-independent recorded poses to six-board firmware frames and Lane I histories."""

import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FRAME = np.dtype([("receipt", "<u8"), ("wire", "u1", (160,))])
WIDTH = 40
RATES = {"lsm6ds3tr-c": (104, 208, 416), "bmi270": (100, 200, 400),
         "lsm6dsv16x": (120, 240, 480), "lsm6dsv80x": (120, 240, 480)}
PLACEMENTS = ("proximal", "middle", "distal")
REFERENCES = ("dorsum", "wrist")


def _unit(vector):
    norm = np.linalg.norm(vector, axis=-1, keepdims=True)
    return vector / np.where(norm > 1e-9, norm, np.nan)


def _mount_offsets(person, mount, hand):
    """Preserve both mounts' original in-plane displacements and die height."""
    state = (2 * int(person) + int(mount)) & 0xffffffff

    def draw():
        nonlocal state
        state = (state + 0x6d2b79f5) & 0xffffffff
        n = ((state ^ (state >> 15)) * (1 | state)) & 0xffffffff
        n ^= (n + (n ^ (n >> 7)) * (61 | n)) & 0xffffffff
        u = ((n ^ (n >> 14) ^ 0x80000000) + 0.5) / 2**32
        return 0.25 * (2 * u - 1)

    offsets = np.array([[draw(), draw(), radius + 2.8] for _ in range(2)
                        for radius in (8.3, 7.3, 7.6, 7, 5.8, 0)])
    return offsets.reshape(2, 6, 3)[hand]


def _board_motion(times, origin, xaxis, yaxis, zaxis, offset):
    """Same nominal 240 Hz centered derivatives and commissioned axes as the twin."""
    center = origin + xaxis * offset[0] + yaxis * offset[1] + zaxis * offset[2]
    axes = np.stack((yaxis, -xaxis, zaxis), axis=1)
    result = np.full((len(times), 6), np.nan, dtype="<f4")
    world_acc = (center[2:] - 2 * center[1:-1] + center[:-2]) * (240**2 / 9806.65)
    world_acc[:, 2] += 1
    world_gyro = np.cross(axes[1:-1], axes[2:] - axes[:-2]).sum(1) * (120 * 90 / np.pi)
    mid = result[1:-1]
    mid[:, :3] = np.einsum("tij,tj->ti", axes[1:-1], world_acc)
    mid[:, 3:] = np.einsum("tij,tj->ti", axes[1:-1], world_gyro)
    dt = np.diff(times)
    mid[(dt[1:] >= 0.008) | (dt[:-1] >= 0.008) | ~np.isfinite(mid).all(axis=1)] = np.nan
    return result


def board_signals(times, points, placement, reference, offsets):
    """Use only ordered optical marker coordinates and the camera clock."""
    if placement not in PLACEMENTS or reference not in REFERENCES:
        raise ValueError("unknown board placement")
    if points.shape not in ((len(times), 22, 3), (len(times), 26, 3)):
        raise ValueError("expected wrist pair, five digits and optional arm and carpal pairs")
    if reference == "wrist" and points.shape[1] != 26:
        raise ValueError("wrist placement requires the measured Ain/Aout forearm markers")
    points = np.asarray(points, dtype=np.float64)
    wrist = (points[:, 0] + points[:, 1]) / 2
    digit_points = points[:, 2:22].reshape(len(times), 5, 4, 3)
    # The thumb has two phalanges. Keep T2-T3 for the middle-finger-site
    # comparison and move to T3-T4 for the nail condition.
    motions = []
    for digit in range(5):
        start = {"proximal": int(digit == 0), "middle": 1, "distal": 2}[placement]
        a = digit_points[:, digit, start]
        link = digit_points[:, digit, start + 1] - a
        long = _unit(link)
        side = _unit(np.stack((link[:, 1], -link[:, 0], np.zeros(len(times))), axis=1))
        normal = np.cross(side, long)
        # Standardize the carrier offset. Distal uses a nail-side site 70%
        # from DIP to terminal marker, other sites use the twin's 48% midpoint.
        center = a + (0.70 if placement == "distal" else 0.48) * link
        motions.append(_board_motion(times, center, side, long, normal, offsets[digit]))
    middle = digit_points[:, 2, 0]
    palm = _unit(middle - wrist)
    across = digit_points[:, 1, 0] - digit_points[:, 4, 0]
    if reference == "wrist":
        # The authors' marker diagram places Ain/Aout on the distal forearm.
        # This strap follows the distal forearm through the wrist midpoint.
        # Its lateral axis uses Win/Wout without borrowing any digit or hand tilt.
        arm = (points[:, 22] + points[:, 23]) / 2
        palm = _unit(wrist - arm)
        across = points[:, 0] - points[:, 1]
    normal = _unit(np.cross(palm, across))
    normal = np.where(normal[:, 2:3] < 0, -normal, normal)
    side = np.cross(palm, normal)
    center = wrist if reference == "wrist" else (wrist + middle) / 2
    motions.append(_board_motion(times, center + 7 * normal, side, palm, normal, offsets[5]))
    return np.stack(motions, axis=1)


@lru_cache(maxsize=4)
def _profile(slug):
    if slug not in RATES:
        raise ValueError("unknown IMU profile")
    return json.loads((ROOT / "twin/profiles" / f"{slug}.json").read_text())


def _acquire(times, signals, participant, mount, profile, rate, seed, hand, *, force_real_bus=False):
    spec = _profile(profile)
    if rate not in RATES[profile]:
        raise ValueError(f"unsupported native ODR {rate} for {profile}")
    if not (0 <= seed < 2**32 and hand in (0, 1) and mount in (0, 1)):
        raise ValueError("invalid simulation identity")
    if len(times) < 3 or not np.isfinite(times).all() or times[0] != 0 or (np.diff(times) <= 0).any():
        raise ValueError("expected the complete increasing optical clock, starting at zero")
    # 6 sensors x 207 SCL clocks x ODR. Only over-budget tiers get ideal service.
    ideal = 6 * 207 * rate > 400_000 and not force_real_bus
    rev208 = profile == "lsm6ds3tr-c" and rate == 208
    # Non-Rev-A register points use the twin's equivalent-noise-bandwidth
    # approximation, keeping each profile's nominal ENBW/ODR ratio.
    bandwidth = spec["bandwidthHz"] * rate / spec["odrHz"]
    channels = np.array([[spec[group][key] for key in
                          ("range", "lsb", "noiseDensity", "offset", "offsetPerC", "gainPerC")]
                         for group in ("accel", "gyro")], dtype="<f8")
    for group in ("accel", "gyro"):
        for key in ("biasInstability", "biasRandomWalk", "crossAxis", "nonlinearity", "sensitivityTolerance"):
            if spec[group].get(key, 0):
                raise ValueError(f"unsupported profile term {group}.{key}")
    runner = os.environ["IK_SWEEP_RENDERER"]
    arguments = (len(times), seed, int(participant), mount, hand, rate, bandwidth, int(rev208), int(ideal))
    source = b"".join((channels.tobytes(), np.asarray(times, dtype="<f8").tobytes(), signals.tobytes()))
    result = subprocess.run([runner, *map(str, arguments)], input=source, stdout=subprocess.PIPE, check=True)
    return np.frombuffer(result.stdout, dtype=FRAME)


def render_continuous(times, points, participant, mount, profile, placement, reference, rate, seed, hand):
    """Return continuous receipt and 160-byte firmware-frame records. No labels are accepted.

    points is the prepare.py [T,2,M,3] array, or the selected hand's [T,M,3].
    Unobservable spans (including the 100 ms warmup) create packet sequence gaps.
    """
    hand_points = points[:, hand] if points.ndim == 4 else points
    motion = board_signals(times, hand_points, placement, reference, _mount_offsets(participant, mount, hand))
    return _acquire(times, motion, participant, mount, profile, rate, seed, hand)


def _windows(frames, press_times):
    """Mirror Lane I's causal freshness, continuity, mask, flag and skew gates."""
    history = np.zeros((len(press_times), WIDTH, 6, 6), dtype="<i2")
    lengths = np.zeros(len(press_times), dtype=np.uint8)
    if not len(frames):
        return history, lengths
    wire = frames["wire"]
    t = frames["receipt"] / 1e9 - 1
    sequence = wire[:, 12:16].copy().view("<u4").ravel()
    readings = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
    if (np.diff(t) <= 0).any():
        raise ValueError("nonincreasing firmware receipts")
    clean = (wire[:, 7] == 63) & ((wire[:, 8] & 6) == 0)
    clean &= np.ptp(readings[:, :, 6].astype(np.int32), axis=1) <= 5000
    ix = np.arange(len(frames))
    breaks = np.r_[True, np.diff(sequence) != 1]
    first = np.maximum.accumulate(np.maximum(np.where(breaks, ix, 0), np.where(clean, 0, ix + 1)))
    run = ix + 1 - first
    last = np.searchsorted(t, press_times, side="right") - 1
    fresh = (last >= 0) & (press_times - t[np.maximum(0, last)] < 0.006)
    lengths[fresh] = np.minimum(WIDTH, run[last[fresh]])
    for width in np.unique(lengths[lengths > 0]):
        selected = np.flatnonzero(lengths == width)
        index = last[selected, None] - np.arange(int(width) - 1, -1, -1)
        history[selected, -int(width):] = readings[index, :, :6]
    return history, lengths


@lru_cache(maxsize=1)
def _load_person(folder, participant):
    with np.load(Path(folder) / f"{participant}.npz", allow_pickle=False) as data:
        if set(data.files) != {"time", "points"}:
            raise ValueError("only time and optical points may enter the renderer")
        return data["time"], data["points"]


def render_session(pose_folder, frozen_ex, participant, mount, profile, placement, reference, rate, seed):
    """Route press-only frozen time and hand metadata to already rendered streams."""
    times, points = _load_person(str(pose_folder), participant)
    presses, hands = frozen_ex["time"], frozen_ex["hand"]
    if len(presses) != len(hands) or np.any((hands < 0) | (hands > 1)):
        raise ValueError("expected press-only hand and clock metadata")
    history = np.zeros((len(presses), WIDTH, 6, 6), dtype="<i2")
    lengths = np.zeros(len(presses), dtype=np.uint8)
    for hand in (0, 1):
        frames = render_continuous(times, points, participant, mount, profile, placement, reference, rate, seed, hand)
        mask = hands == hand
        history[mask], lengths[mask] = _windows(frames, presses[mask])
    return {"precontact": history, "length": lengths, "profile": _profile(profile)["name"]}
