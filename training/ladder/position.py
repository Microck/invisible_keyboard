"""Position observables in the keyboard frame (mm, seconds, g, degrees/s).

The forward models take continuous landmarks. Only an explicit reset supplies
position or heading to the inertial estimator. None of these functions accept
a key label, an acting finger, or a press time to generate an observation.
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from sensor_features import AGGREGATE


DESK_Z = -25.0
HEEL_LEVER = np.array([-30., 0., -24.])  # body +X distal, +Z dorsal
WORKING_HEIGHT = 2.4
FLOW_PITCH = 25.4 / 1600
CAMERA_CENTER = np.array([140., -75., 350.])
CAMERA_FOCAL_PX = 640 / np.tan(np.deg2rad(35))
CAMERA_SIZE = np.array([1280., 800.])
PERIODIC_RESETS = {f"dead-{ms}ms": ms / 1000 for ms in (125, 250, 500, 1000, 2000, 4000, 8000)}
TRACKS = {"dead-once": None, **PERIODIC_RESETS, "dead-keyed": None,
          "flow-reset": None, "flow-relative": None, "flow-keyed": None}


def last_observation(clock, values, query, max_age):
    """Zero-order hold on delivery time. An unavailable reading stays missing."""
    out = np.full((len(query), *values.shape[1:]), np.nan)
    if len(clock):
        i = np.searchsorted(clock, query, side="right") - 1
        ok = (i >= 0) & (query - clock[i] < max_age)
        out[ok] = values[i[ok]]
    return out


def source_rows(clock, sampling_time):
    """A smoothed optical row requires two later raw rows in the same segment."""
    last = np.searchsorted(clock, sampling_time, side="right") - 1
    available = last.clip(0, len(clock) - 1)
    row = (available - 2).clip(0)
    segment = np.r_[0, np.cumsum(np.diff(clock) >= .008)]
    ok = ((last >= 2) & (sampling_time - clock[available] < .008)
          & (segment[available] == segment[(row - 2).clip(0)]))
    return row, ok


def dorsal_samples(work, side, profile):
    """Use the units, receipt clock and admission flags of the firmware rung."""
    fw = np.fromfile(work / f"{side}-firmware.bin", AGGREGATE)
    wire = np.ascontiguousarray(fw["wire"])
    seq = wire[:, 12:16].copy().view("<u4").ravel().astype("i8")
    boards = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
    valid = ((wire[:, 7] & 32) != 0) & ((wire[:, 8] & 6) == 0)
    t = fw["receipt_ns"][valid] / 1e9 - 1
    imu = boards[valid, 5, :6] * np.repeat([profile["accel"]["lsb"], profile["gyro"]["lsb"]], 3)
    breaks = np.ones(len(t), bool)
    breaks[1:] = (np.diff(seq[valid]) != 1) | (np.diff(t) > .012)
    return t, imu, breaks


def heading(axes):
    # The mocap/dorsal convention stores body axes as rows in world coordinates.
    return np.arctan2(axes[:, 0, 1], axes[:, 0, 0])


def turn(xy, yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    x, y = xy.T
    return np.column_stack((c*x - s*y, s*x + c*y))


def flow_counts(origin, axes, breaks, rng):
    """PMW3360 counts expressed as millimetres in the mouse's yaw frame."""
    normal = axes[:, 2]
    lens = origin + HEEL_LEVER @ axes
    h = np.divide(lens[:, 2] - DESK_Z, normal[:, 2],
                  out=np.full(len(lens), np.nan), where=normal[:, 2] > 0)
    patch = lens[:, :2] - normal[:, :2] * h[:, None]
    visible = ((h >= 2.2) & (h < WORKING_HEIGHT + 2.0)
               & (normal[:, 2] >= np.cos(np.deg2rad(20))))
    good = visible & np.r_[False, visible[:-1]] & ~breaks
    out = np.full((len(origin), 2), np.nan)
    if not good.any():
        return out
    ix = np.flatnonzero(good)
    dx = turn(patch[ix] - patch[ix-1], -heading(axes[ix]))
    # Differential pinhole scale and foreshortening are hypotheses for the
    # off-focus region. PixArt's 1% resolution figure is at nominal standoff.
    gain = WORKING_HEIGHT / ((h[ix] + h[ix-1]) / 2)
    dx *= gain[:, None] * (1 + rng.normal(0, .01, 2))
    # Project horizontal displacement onto the two tilted sensor axes.
    dx *= np.linalg.norm(axes[ix, :2, :2], axis=2)
    raw_counts = dx / FLOW_PITCH + rng.normal(0, 1, dx.shape)
    # Keep subcount motion across reads of a continuously tracked patch.
    starts = np.maximum.accumulate(np.where(np.r_[True, np.diff(ix) > 1], np.arange(len(ix)), 0))
    cumulative = np.vstack((np.zeros(2), np.cumsum(raw_counts, axis=0)))
    before = np.rint(cumulative[:-1] - cumulative[starts])
    after = np.rint(cumulative[1:] - cumulative[starts])
    out[ix] = (after - before) * FLOW_PITCH
    return out


def initial_attitude(force, yaw):
    """Gravity sets tilt and the stated heading sets yaw; acceleration pollutes tilt."""
    up = force / np.maximum(np.linalg.norm(force, axis=1, keepdims=True), 1e-12)
    xh = np.array([1., 0., 0.]) - up * up[:, :1]
    length = np.linalg.norm(xh, axis=1, keepdims=True)
    xh = np.divide(xh, length, out=np.full_like(xh, np.nan), where=length > 1e-4)
    leveled = np.stack((xh, np.cross(up, xh), up), axis=1)
    yaw_rotation = Rotation.from_rotvec(np.column_stack((np.zeros((len(yaw), 2)), yaw))).as_matrix()
    return yaw_rotation @ leveled


def gyro_prefix(imu, dt):
    steps = np.broadcast_to(np.eye(3), (len(dt), 3, 3)).copy()
    if len(dt) > 1:
        rate = np.deg2rad((imu[:-1, 3:] + imu[1:, 3:]) / 2)
        steps[1:] = Rotation.from_rotvec(rate * dt[1:, None]).as_matrix()
    # Associative prefix product; relative rotations cancel everything before
    # the explicit reset. A missing interval has zero dt and invalidates pose.
    stride = 1
    while stride < len(steps):
        steps[stride:] = steps[:-stride] @ steps[stride:]
        stride *= 2
    return steps


@dataclass
class DorsalTrace:
    time: np.ndarray
    imu: np.ndarray
    breaks: np.ndarray
    dt: np.ndarray
    rotation: np.ndarray

    @classmethod
    def from_samples(cls, t, imu, breaks):
        dt = np.diff(t, prepend=t[:1])
        dt[breaks] = 0.
        return cls(t, imu, breaks, dt, gyro_prefix(imu, dt))


def inertial_track(trace, origin, axes, *, period, flow, relative, reset_noise, keyed_heading=False):
    """Return estimated XY, reset age and estimated yaw.

    With no starting reset (`relative=True`), origin is the arbitrary zero
    and yaw is the nominal keyboard heading. No absolute landmark is consumed.
    """
    t, imu, breaks, dt = trace.time, trace.imu, trace.breaks, trace.dt
    n = len(t)
    xy = np.full((n, 2), np.nan)
    age = np.full(n, np.nan)
    good_flow = np.zeros(n, bool)
    estimated_yaw = np.full(n, np.nan)
    if not n:
        return xy, age, estimated_yaw
    idx = np.arange(n)
    can_start = np.linalg.norm(imu[:, :3], axis=1) > 1e-4
    if not relative:
        can_start &= np.isfinite(origin[:, :2]).all(1)
    if keyed_heading:
        can_start &= np.isfinite(axes).all((1, 2))
    start = np.flatnonzero(can_start)
    if not len(start):
        return xy, age, estimated_yaw
    first = start[0]
    resets = idx == first
    if period is not None:
        slot = np.floor((t - t[first]) / period + 1e-10)
        tick_age = t - (t[first] + period * slot)
        resets |= (idx > first) & (slot > np.r_[slot[0], slot[:-1]]) & (tick_age < .012)
    resets &= can_start
    anchor = np.maximum.accumulate(np.where(resets, idx, -1))
    k = anchor.clip(0)
    age[anchor >= 0] = (t - t[k])[anchor >= 0]
    last_break = np.maximum.accumulate(np.where(breaks, idx, 0))
    valid = anchor >= last_break
    ids = np.flatnonzero(resets)
    offset = np.zeros((n, 2))
    if not relative:
        offset[ids] = origin[ids, :2] + reset_noise[ids, :2]
    rot = trace.rotation
    # A position fix cannot reset yaw. Initialize from the nominal keyboard
    # direction once per new segment, then preserve gyro heading across XY fixes.
    # The explicitly keyed fixture is the only arm that observes absolute yaw.
    att = ids if keyed_heading else ids[np.r_[True, np.diff(last_break[ids]) != 0]]
    yaw = heading(axes[att]) + reset_noise[att, 2] if keyed_heading else np.full(len(att), np.pi/2)
    registration = np.zeros_like(rot)
    registration[att] = initial_attitude(imu[att, :3], yaw) @ rot[att].transpose(0, 2, 1)
    att_index = np.zeros(n, int)
    att_index[att] = att
    world = registration[np.maximum.accumulate(att_index)] @ rot
    acceleration = (world @ imu[:, :3, None])[:, :2, 0] * 9806.65
    dv = np.zeros((n, 2))
    dv[1:] = (acceleration[:-1] + acceleration[1:]) * (.5 * dt[1:, None])
    # An unobservable orientation is a missing estimate, not a velocity impulse
    # that poisons cumulative sums after the next independent registration.
    valid &= np.isfinite(acceleration).all(1)
    integrated = np.cumsum(np.nan_to_num(dv), axis=0)
    correction = np.zeros((n, 2))
    measured = np.zeros((n, 2))
    if flow is not None:
        good_flow = np.isfinite(flow).all(1) & valid & ~resets & ~breaks
        # A tilted camera tracks the surface patch, not the die. Use the
        # estimated attitude to remove the calibrated die-to-patch lever arm.
        lever = HEEL_LEVER - np.array([0., 0., WORKING_HEIGHT])
        patch_offset = (world @ lever)[:, :2]
        ix = np.flatnonzero(good_flow)
        theta = np.arctan2(world[ix, 1, 0], world[ix, 0, 0])
        measured[ix] = turn(flow[ix], theta) - (patch_offset[ix] - patch_offset[ix-1])
        correction[ix] = measured[ix] / dt[ix, None]
    last_speed = np.maximum.accumulate(np.where(good_flow | resets, idx, 0))
    velocity = integrated - integrated[last_speed] + correction[last_speed]
    disp = np.zeros_like(velocity)
    disp[1:] = (velocity[:-1] + .5 * dv[1:]) * dt[1:, None]
    disp[good_flow] = measured[good_flow]
    length = np.cumsum(np.nan_to_num(disp), axis=0)
    xy[valid] = (offset[k] + length - length[k])[valid]
    estimated_yaw[valid] = np.arctan2(world[valid, 1, 0], world[valid, 0, 0])
    return xy, age, estimated_yaw


def camera(clock, hands, rng, latency):
    """Project all ten nail marks; assign neither a key nor an acting digit."""
    exposure = np.arange(rng.uniform(0, .01), clock[-1], .01)
    i, ok = source_rows(clock, exposure)
    tips = np.concatenate([h[i, 3::3] for h in hands], axis=1).astype(float)
    depth = CAMERA_CENTER[2] - tips[..., 2]
    px = (tips[..., :2] - CAMERA_CENTER[:2]) * CAMERA_FOCAL_PX / depth[..., None]
    visible = ((abs(px) < CAMERA_SIZE/2 - 3).all(2) & (depth > 0)
               & np.isfinite(tips).all(2) & ok[:, None])
    # Two unresolved marks cannot both claim the same image blob. Missing
    # anatomy cannot establish that a mark was visible; see the rig caveats.
    for d in range(10):
        distance = np.linalg.norm(px - px[:, d:d+1], axis=2)
        distance[:, d] = np.inf
        visible[:, d] &= ~np.any(distance < 6, axis=1)
    noisy_px = np.rint(px + rng.normal(0, .8, px.shape))
    xy = CAMERA_CENTER[:2] + noisy_px * CAMERA_CENTER[2] / CAMERA_FOCAL_PX
    xy[~visible] = np.nan
    return exposure + latency, xy


def rails(clock, origin, axes, side, rng):
    """Two hand-mounted ToF beams aimed at perpendicular, fixed matte rails."""
    duration = .033
    end = np.arange(duration + rng.uniform(0, .002), clock[-1], duration)
    xwall = -60. if side == 0 else 340.
    ywall = 70.
    traces = []
    for moment in (end-duration, end-duration/2, end):
        i, ok = source_rows(clock, moment)
        p = origin[i]
        rays = (axes[i, 1] * (1 if side == 0 else -1), axes[i, 0])
        distances = []
        for axis, (plane, direction) in enumerate(zip((xwall, ywall), rays)):
            cosine = direction[:, axis]
            r = np.divide(plane - p[:, axis], cosine, out=np.full(len(end), np.nan),
                          where=abs(cosine) >= .5)
            hit = p + direction*r[:, None]
            # Conservative full-cone footprint grows on an oblique plane.
            radius = r * np.tan(np.deg2rad(9)) / np.maximum(abs(cosine), 1e-8)
            lower, upper = (-250., ywall) if axis == 0 else (-60., 340.)
            transverse = hit[:, 1-axis]
            visible = (ok & (r >= 1.) & (r <= 1200.) & (hit[:, 2]-radius >= DESK_Z)
                       & (hit[:, 2]+radius <= 125.) & (transverse-radius >= lower)
                       & (transverse+radius <= upper))
            distances.append(np.where(visible, r, np.nan))
        traces.append(np.column_stack(distances))
    truth = (traces[0] + 4*traces[1] + traces[2]) / 6
    # ST's full-target 90% envelope includes part offsets and reading noise.
    # Split variance equally between a static device bias and per-read jitter.
    envelope = np.where(truth <= 100, 7., np.where(truth <= 200, 8., .03*truth))
    noise = rng.normal(size=2) + rng.normal(size=truth.shape)
    return end + .002, np.rint(truth + noise * envelope / (1.645*np.sqrt(2)))
