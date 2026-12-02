"""Causal reach descriptors from canonical IMU counts. All outputs are float32."""

import itertools
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

SAMPLE_SECONDS = 0.005
MODES = {"pose": 36, "angles": 15, "actor": 63, "tilt": 56, "reach": 179}


def select_mode(full, mode):
    """Return a view of one feature family from the cached fused descriptor."""
    if full.shape[-1] != MODES["reach"]:
        raise ValueError("expected fused reach features")
    locations = {
        "angles": 0,
        "actor": 0,
        "pose": MODES["actor"],
        "tilt": MODES["actor"],
        "reach": 0,
    }
    start = locations[mode]
    return full[..., start : start + MODES[mode]]


@lru_cache(maxsize=1)
def _profile_steps():
    profiles = Path(__file__).resolve().parents[2] / "twin" / "profiles"
    steps = {}
    for path in profiles.glob("*.json"):
        profile = json.loads(path.read_text())
        steps[profile["name"]] = (profile["accel"]["lsb"], profile["gyro"]["lsb"])
    return steps


def mount_rotations(rng, degrees=6):
    """One independent fixed rigid rotation per hand and sensor, including dorsal."""
    axes = rng.normal(size=(2, 6, 3))
    axes /= np.linalg.norm(axes, axis=-1, keepdims=True)
    angles = np.deg2rad(rng.uniform(-degrees, degrees, size=(2, 6)))
    x, y, z = np.moveaxis(axes, -1, 0)
    skew = np.zeros((2, 6, 3, 3))
    skew[..., 0, 1], skew[..., 0, 2] = -z, y
    skew[..., 1, 0], skew[..., 1, 2] = z, -x
    skew[..., 2, 0], skew[..., 2, 1] = -y, x
    return (
        np.eye(3)
        + np.sin(angles)[..., None, None] * skew
        + (1 - np.cos(angles))[..., None, None] * (skew @ skew)
    ).astype(np.float32)


def _compose(a, b):
    w = a[..., :1] * b[..., :1] - (a[..., 1:] * b[..., 1:]).sum(-1, keepdims=True)
    xyz = a[..., :1] * b[..., 1:] + b[..., :1] * a[..., 1:] + np.cross(a[..., 1:], b[..., 1:])
    return np.concatenate((w, xyz), axis=-1)


def _turn(gyro, cuts):
    """Component-wise relative arc per quarter and net relative quaternion vector."""
    step_degrees = (gyro[:, 1:] + gyro[:, :-1]) * (SAMPLE_SECONDS / 2)
    delta = step_degrees[:, :, 0] - step_degrees[:, :, 1]
    arcs = np.stack([delta[:, a:b].sum(1) for a, b in itertools.pairwise(cuts)], axis=1)

    # Compose each board's body-frame increments in time order. Both start
    # at identity, defining a change from nominal alignment, not absolute pose.
    half = np.deg2rad(step_degrees) * 0.5
    norm = np.linalg.norm(half, axis=-1, keepdims=True)
    q = np.concatenate((np.cos(norm), half * np.sinc(norm / np.pi)), axis=-1)
    while q.shape[1] > 1:
        n = q.shape[1] // 2 * 2
        pairs = _compose(q[:, :n:2], q[:, 1:n:2])
        q = np.concatenate((pairs, q[:, n:]), axis=1)
    if not q.shape[1]:
        return np.zeros((len(gyro), 15), np.float32)
    finger, dorsal = q[:, 0, 0], q[:, 0, 1].copy()
    dorsal[:, 1:] *= -1
    relative = _compose(dorsal, finger)
    sign = np.where(relative[:, :1] < 0, -1.0, 1.0)
    return np.concatenate((arcs.reshape(len(gyro), 12), relative[:, 1:] * sign), axis=1)


def _flexion(acc, gyro):
    # Session replay constructs digit bases from link heading and pitch plus
    # zero roll. During yaw, the body Y and Z rates project the vertical axis.
    # Align those observations to terminal pitch using the intervening X rate.
    acc, gyro = acc[:, :, :5], gyro[:, :, :5]
    dx = (gyro[:, 1:, :, 0] + gyro[:, :-1, :, 0]) * np.deg2rad(SAMPLE_SECONDS / 2)
    pitch = np.zeros(gyro.shape[:-1], dtype=np.float32)
    pitch[:, :-1] = np.cumsum(dx[:, ::-1], axis=1)[:, ::-1]
    c, s = np.cos(pitch), np.sin(pitch)
    y = c * gyro[..., 1] + s * gyro[..., 2]
    z = c * gyro[..., 2] - s * gyro[..., 1]
    # Cap the contribution of an individual large rotation. Components of
    # the unsigned principal axis represent pitch continuously modulo pi.
    weight = 1 / np.maximum(y * y + z * z, 15.0**2)
    u = ((z * z - y * y) * weight).mean(1)
    v = (2 * y * z * weight).mean(1)
    ay = (c * acc[..., 1] + s * acc[..., 2]).mean(1)
    az = (c * acc[..., 2] - s * acc[..., 1]).mean(1)
    return np.stack((u, v, ay, az), axis=-1).reshape(len(acc), 20)


def _describe(counts, hands, digits, steps, rotations, mode):
    n, width = counts.shape[:2]
    signal = counts.astype(np.float32).reshape(n, width, 6, 2, 3)
    if rotations is not None:
        signal = np.einsum("nbij,ntbmj->ntbmi", rotations[hands], signal)
    acc = signal[:, :, :, 0] * steps[0]
    gyro = signal[:, :, :, 1] * steps[1]
    cuts = np.rint(np.linspace(0, width - 1, 5)).astype(int)
    if mode in ("pose", "tilt", "reach"):
        # Specific-force averages retain both projected gravity and movement.
        pose = np.concatenate((acc.mean(1), acc[:, -min(4, width) :].mean(1)), axis=1).reshape(
            n, 36
        )
        if mode == "pose":
            return pose
        tilt = _flexion(acc, gyro)
        if mode == "tilt":
            return np.concatenate((pose, tilt), axis=1)

    rows = np.arange(n)
    local_gyro = np.stack((gyro[rows, :, digits], gyro[:, :, 5]), axis=2)
    angles = _turn(local_gyro, cuts)
    if mode == "angles":
        return angles
    local_acc = np.stack((acc[rows, :, digits], acc[:, :, 5]), axis=2)
    local_acc[:, :, 0] -= local_acc[:, :, 1]
    local_gyro[:, :, 0] -= local_gyro[:, :, 1]
    # Four signed phase averages within the available pre-contact interval.
    bins = np.rint(np.linspace(0, width, 5)).astype(int)
    parts = []
    for a, b in itertools.pairwise(bins):
        a = min(a, width - 1)
        section = slice(a, max(a + 1, b))
        parts.extend((local_acc[:, section].mean(1), local_gyro[:, section].mean(1)))
    actor = np.concatenate((angles, np.stack(parts, axis=1).reshape(n, 48)), axis=1)
    if mode == "actor":
        return actor

    # Complement the acting board with a coarse dynamic description of all
    # five digits. A common dorsal component cancels in each difference.
    parts = []
    for section in (slice(0, max(1, width // 2)), slice(width // 2, width)):
        for signal in (acc, gyro):
            avg = signal[:, section].mean(1)
            parts.append((avg[:, :5] - avg[:, 5:6]).reshape(n, 15))
    return np.concatenate((actor, pose, tilt, *parts), axis=1)


def reach_features(ex, milliseconds=100, rotations=None, mode="reach"):
    """Return descriptors and observed frame counts indexed like the input NPZ.

    Supplemental precontact[N,T,6,6] is right-aligned at the last receipt at
    or before the press. length[N] counts consecutive admitted frames there.
    The original x has a press + 12 ms endpoint. If the supplement is absent,
    discard its final three 5 ms frames to guarantee pre-contact samples.
    Native commit rows have no oracle acting digit and are always unusable.
    """
    if mode not in MODES or milliseconds <= 0 or milliseconds % 5:
        raise ValueError("expected a feature mode and positive multiple of 5 ms")
    if ("precontact" in ex) != ("length" in ex):
        raise ValueError("supply both precontact and length")
    if "precontact" in ex:
        history, lengths = ex["precontact"], ex["length"]
    else:
        history = ex["x"][:, :-3]
        lengths = np.where(ex["valid"], history.shape[1], 0)
    n = len(ex["kind"])
    if (
        history.ndim != 4
        or history.shape[0] != n
        or history.shape[2:] != (6, 6)
        or lengths.shape != (n,)
        or np.any(lengths < 0)
        or np.any(lengths > history.shape[1])
    ):
        raise ValueError("invalid pre-contact history dimensions or coverage")
    if rotations is not None and rotations.shape != (2, 6, 3, 3):
        raise ValueError("expected one 3x3 rotation per hand and board")
    valid = (ex["kind"] == 0) & (ex["finger"] >= 0) & (ex["finger"] < 5)
    covered = np.where(valid, np.minimum(lengths, milliseconds // 5), 0).astype(np.int32)
    steps = _profile_steps()[str(ex["profile"])]
    out = np.zeros((n, MODES[mode]), dtype=np.float32)
    for width in np.unique(covered[covered > 0]):
        rows = np.flatnonzero(covered == width)
        for offset in range(0, len(rows), 128):
            i = rows[offset : offset + 128]
            out[i] = _describe(
                history[i, -width:], ex["hand"][i], ex["finger"][i], steps, rotations, mode
            )
    return out, covered
