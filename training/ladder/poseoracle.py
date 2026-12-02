"""Separate keyboard-frame hand pose from fingertip reach in the body frame."""

from math import comb

import numpy as np

from evaluate import cluster_interval, fit_scaler, normalized
from poses import unit
from position import turn


PARTS = ("xy", "yaw", "tilt", "z")
XY, YAW, TILT, Z = (1 << i for i in range(len(PARTS)))
FACTORS = tuple("tip-" + ("-".join(k for i, k in enumerate(PARTS) if mask & (1 << i)) or "neutral")
                for mask in range(16))
POSES = ("perfect-dorsal", "hand-xy-yaw", "hand-pose")
PREDICTED = "full-pose-and-imu-reach"


def oracle_inputs(p, axes, reach):
    """Axes are body basis vectors as world-space rows; reach is the optical R2 vector."""
    yaw = np.arctan2(axes[:, 0, 1], axes[:, 0, 0])
    yaw[np.linalg.norm(axes[:, 0, :2], axis=1) < 1e-8] = np.nan
    inputs = {POSES[0]: p[:, :2], POSES[1]: np.column_stack((p[:, :2], np.cos(yaw), np.sin(yaw))),
              POSES[2]: np.column_stack((p, axes.reshape(len(p), 9)))}
    # Gravity direction in body coordinates is invariant to world yaw. It
    # supplies pitch/roll to the tilt-only arm without leaking measured yaw.
    up = axes[:, :, 2]
    forward = unit(np.array([1., 0., 0.]) - up * up[:, :1])
    level = np.stack((forward, np.cross(up, forward), up), axis=1)
    leveled_reach = (level @ reach[:, :, None])[:, :, 0]
    full_reach = (axes.transpose(0, 2, 1) @ reach[:, :, None])[:, :, 0]
    for mask, name in enumerate(FACTORS):
        if (mask & (YAW | TILT)) == (YAW | TILT):
            world = full_reach.copy()
        else:
            v = leveled_reach if mask & TILT else reach
            angle = yaw if mask & YAW else np.pi/2  # neutral hand points to keyboard +Y
            world = np.column_stack((turn(v[:, :2], angle), v[:, 2]))
        if mask & XY:
            world[:, :2] += p[:, :2]
        if mask & Z:
            world[:, 2] += p[:, 2]
        inputs[name] = world
    return inputs


def fit_reach(training):
    """A fixed ridge readout per hand and digit; no key labels or test-person fits."""
    scaler = fit_scaler(training, "R6")
    grams, targets, recordings = {}, {}, {}
    for r in training:
        z = normalized(r, "R6", scaler).astype(float)
        for g, group in r.groups():
            good = group & r.valid["R2"] & r.valid["R6"]
            n = int(good.sum())
            if not n:
                continue
            x = np.column_stack((np.ones(n), z[good]))
            # Each recording gets equal total weight despite unequal durations.
            grams[g] = grams.get(g, 0.) + (x.T @ x) / n
            targets[g] = targets.get(g, 0.) + (x.T @ r.x["R2"][good]) / n
            recordings[g] = recordings.get(g, 0) + 1
    weights = {}
    for g, gram in grams.items():
        ridge = np.diag(np.r_[0., np.full(len(gram)-1, .1 * recordings[g])])
        weights[g] = np.linalg.solve(gram + ridge, targets[g])
    return scaler, weights


def predict_reach(records, readout):
    scaler, weights = readout
    for r in records:
        z = normalized(r, "R6", scaler)
        estimated = np.full((len(z), 3), np.nan)
        for g, group in r.groups():
            good = group & r.valid["R6"]
            if g in weights:
                estimated[good] = weights[g][0] + z[good] @ weights[g][1:]
        pose = r.x["hand-pose"]
        world_rotation = pose[:, 3:].reshape(-1, 3, 3).transpose(0, 2, 1)
        tip = pose[:, :3] + (world_rotation @ estimated[:, :, None])[:, :, 0]
        valid = r.valid["hand-pose"] & np.isfinite(tip).all(1)
        r.x[PREDICTED] = np.where(valid[:, None], tip, 0.).astype("f4")
        r.valid[PREDICTED] = valid


def effect(delta, den):
    return {"points": float(100 * delta.sum() / den.sum()),
            "ci95_points": [100*x for x in cluster_interval(delta, den)]}


def optical_components(hits, den):
    """Order-average paired effects on the same eligible people and presses."""
    factors = {}
    for i, part in enumerate(PARTS):
        bit = 1 << i
        # A subset of k preceding measurements has weight 1/(4 * C(3,k)).
        per_person = sum((hits[FACTORS[mask | bit]] - hits[FACTORS[mask]])
                         / (4 * comb(3, mask.bit_count()))
                         for mask in range(16) if not mask & bit)
        factors[part] = effect(per_person, den)
    return {"r1_minus_r2": effect(hits["R1"] - hits["R2"], den),
            "neutral_basis_minus_r2": effect(hits[FACTORS[0]] - hits["R2"], den),
            "pose_components": factors,
            "r1_minus_reconstructed_endpoint": effect(hits["R1"] - hits[FACTORS[-1]], den)}


def contributions(hits, den):
    return {**optical_components(hits, den),
            "relative_tip_minus_r6": effect(hits["R2"] - hits["R6"], den),
            "pose_xy_plus_r6_minus_r6": effect(hits["R6+perfect-dorsal"] - hits["R6"], den),
            "pose_xy_plus_r6_minus_pose_xy": effect(hits["R6+perfect-dorsal"] - hits["perfect-dorsal"], den),
            "pose_xy_yaw_minus_pose_xy_alone": effect(hits["hand-xy-yaw"] - hits["perfect-dorsal"], den),
            "full_pose_minus_xy_yaw_alone": effect(hits["hand-pose"] - hits["hand-xy-yaw"], den),
            "pose_xy_yaw_minus_pose_xy_with_r6": effect(hits["R6+hand-xy-yaw"] - hits["R6+perfect-dorsal"], den),
            "full_pose_minus_xy_yaw_with_r6": effect(hits["R6+hand-pose"] - hits["R6+hand-xy-yaw"], den),
            "optical_tip_minus_r6_with_full_pose": effect(hits[FACTORS[-1]] - hits["R6+hand-pose"], den),
            "optical_minus_estimated_reach_with_full_pose": effect(hits[FACTORS[-1]] - hits[PREDICTED], den)}
