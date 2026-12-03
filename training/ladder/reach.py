"""Lane I reach descriptors generalized to each rung's native sample interval.

Derived from training/key-identity/features.py on feat/key-identity. Inputs are
(n, samples, board, channel) in g and deg/s. Row-specific oracle digits enter
only here, after all six sensor streams have been generated without labels.
"""
import itertools
from functools import lru_cache
import numpy as np


def _compose(a, b):
    w = a[..., :1] * b[..., :1] - (a[..., 1:] * b[..., 1:]).sum(-1, keepdims=True)
    xyz = a[..., :1] * b[..., 1:] + b[..., :1] * a[..., 1:] + np.cross(a[..., 1:], b[..., 1:])
    return np.concatenate((w, xyz), axis=-1)


def _turn(gyro, cuts, dt):
    """Component-wise relative arc per quarter and net relative quaternion vector."""
    step_degrees = (gyro[:, 1:] + gyro[:, :-1]) * (dt / 2)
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


def _flexion(acc, gyro, dt):
    # Session replay constructs digit bases from link heading and pitch plus
    # zero roll. During yaw, the body Y and Z rates project the vertical axis.
    # Align those observations to terminal pitch using the intervening X rate.
    acc, gyro = acc[:, :, :5], gyro[:, :, :5]
    dx = (gyro[:, 1:, :, 0] + gyro[:, :-1, :, 0]) * np.deg2rad(dt / 2)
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


def describe(signal, digits, dt):
    n, width = signal.shape[:2]
    acc, gyro = signal[..., :3], signal[..., 3:]
    cuts = np.rint(np.linspace(0, width - 1, 5)).astype(int)
    # Four 200 Hz firmware frames represent 20 ms at the end of the reach.
    terminal = max(1, round(0.020 / dt))
    pose = np.concatenate((acc.mean(1), acc[:, -terminal:].mean(1)), axis=1).reshape(n, 36)
    tilt = _flexion(acc, gyro, dt)

    rows = np.arange(n)
    local_gyro = np.stack((gyro[rows, :, digits], gyro[:, :, 5]), axis=2)
    angles = _turn(local_gyro, cuts, dt)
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

    # Complement the acting board with a coarse dynamic description of all
    # five digits. A common dorsal component cancels in each difference.
    parts = []
    for section in (slice(0, max(1, width // 2)), slice(width // 2, width)):
        for signal in (acc, gyro):
            avg = signal[:, section].mean(1)
            parts.append((avg[:, :5] - avg[:, 5:6]).reshape(n, 15))
    return np.concatenate((actor, pose, tilt, *parts), axis=1)


@lru_cache(maxsize=8)
def cosine_basis(width):
    # Orthonormal DCT-II with an extra 1/sqrt(width) factor: squared
    # coefficients sum to mean-square signal power, independent of native ODR.
    sample = (np.arange(width) + 0.5) / width
    basis = np.cos(np.pi * np.arange(width)[:, None] * sample[None]) * (np.sqrt(2) / width)
    basis[0] = 1 / width
    return basis.astype("f4")


def shape_features(signal):
    """All-board waveform summary in native units, no fitted parameters."""
    coeff = np.einsum("kt,ntbc->nkbc", cosine_basis(signal.shape[1]), signal, optimize=True)
    midband = np.sqrt(np.sum(coeff[:, 10:20] ** 2, axis=1))
    highband = np.sqrt(np.sum(coeff[:, 20:] ** 2, axis=1))
    bands = np.concatenate((coeff[:, :10], midband[:, None], highband[:, None]), axis=1)
    return bands.reshape(len(signal), 12 * 36)
