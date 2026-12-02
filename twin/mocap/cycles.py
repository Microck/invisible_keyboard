"""Segment complete optical cycles. Positions are world-space millimetres at 240 Hz."""
import numpy as np

RATE = 240
DIGITS = "TIMRL"
PHASES = ("preparation", "descent", "contact", "release", "return")


def marker_reader(table, side):
    def marker(code):
        cols = [f"Hands_{side}_{code}_{axis}" for axis in "xzy"]
        return table.reindex(columns=cols).to_numpy(dtype=float) * 1000
    return marker


def smooth_markers(points):
    # About 31 Hz at half power. Filter before segmentation so a marker
    # jitter extremum cannot define a phase.
    padded = np.pad(points, ((2, 2), (0, 0), (0, 0)), mode="edge")
    return sum(w * padded[j:j+len(points)] for j, w in enumerate([1,4,6,4,1])) / 16


def landmarks(table, side):
    marker = marker_reader(table, side)
    wrist = (marker("Win") + marker("Wout")) / 2
    points = np.stack([*(marker(d+"4") for d in DIGITS), wrist], axis=1)
    return marker, smooth_markers(points)

def cycles(table, side, points):
    times = table.time.to_numpy()
    for digit, code in enumerate(DIGITS):
        z = points[:, digit, 2]
        presses = np.flatnonzero(table.finger == f"Hands_{side}_{code}4")
        for n, press in enumerate(presses):
            # Midpoints between same-digit presses bound the search. Other
            # fingers are free to move in the window, as in the recordings.
            lo = max(2, press-72, (press+presses[n-1])//2 if n else 0)
            hi = min(len(z)-3, press+72, (press+presses[n+1])//2 if n+1<len(presses) else len(z))
            if lo >= press-8 or hi <= press+8 or not np.isfinite(z[lo:hi+1]).all():
                continue
            bottom = press-8 + np.argmin(z[press-8:press+9])
            # Contiguous near-bottom dwell around the matched label. Reject
            # incomplete descents/lifts rather than filling missing phases.
            floor = z[bottom] + 1
            above = np.flatnonzero(z[lo:bottom] > floor)
            after = np.flatnonzero(z[bottom+1:hi+1] > floor)
            if not len(above) or not len(after):
                continue
            contact = lo + above[-1] + 1
            release = bottom + after[0]
            left = max(lo, contact-36)
            right = min(hi, release+36)
            # An earlier or later dip below this contact height belongs to a
            # different excursion. A global apex across it splices two lifts.
            earlier = np.flatnonzero(z[left:contact] <= floor)
            later = np.flatnonzero(z[release+1:right+1] <= floor)
            if len(earlier):
                left += earlier[-1] + 1
            if len(later):
                right = release + later[0]
            apex = left + np.argmax(z[left:contact+1])
            peak = release + np.argmax(z[release:right+1])
            before = np.flatnonzero(z[lo:apex] <= floor)
            beyond = np.flatnonzero(z[peak+1:hi+1] <= floor)
            first = lo + before[-1] + 1 if len(before) else lo
            final = peak + beyond[0] if len(beyond) else hi
            start = first + np.argmin(z[first:apex+1])
            end = peak + np.argmin(z[peak:final+1])
            bounds = np.array([start, apex, contact, release, peak, end])
            durations = np.diff(bounds)
            # Two non-overlapping two-frame slopes need four frame intervals.
            if min(durations) < 4 or max(durations) > 60:
                continue
            if not (2 < z[apex]-z[contact] < 45 and 2 < z[peak]-z[release] < 45):
                continue
            dt = np.diff(times[start-2:end+3])
            if min(dt) <= 0 or max(dt) > .008 or not np.isfinite(points[start:end+1]).all():
                continue
            yield digit, press, bounds


def metrics(points, bounds, digit):
    rows = []
    for phase,(a,b) in enumerate(zip(bounds, bounds[1:])):
        z = points[a:b+1, :5, 2]
        speed = (z[2:]-z[:-2])*RATE/2
        accel = (speed[2:]-speed[:-2])*RATE/2
        # Signed co-motion gain over simultaneous samples (dimensionless).
        # Near-stationary phases cannot resolve a gain for a stationary actor.
        energy = speed[:,digit] @ speed[:,digit]
        gain = speed[:,digit] @ speed / energy if energy else np.full(5,np.nan)
        if phase < 2:
            height = z[0,digit]-points[bounds[2],digit,2]
        elif phase > 2:
            height = z[-1,digit]-points[bounds[3],digit,2]
        else:
            height = np.max(np.linspace(z[0,digit],z[-1,digit],len(z)) - z[:,digit])
        rows.append([(b-a)/RATE, np.sqrt(np.mean(speed[:,digit]**2)),
                     np.sqrt(np.mean(accel[:,digit]**2)), *(z[-1]-z[0]), *gain, height])
    return np.array(rows)


def resample(points, bounds, frames):
    # Interpolate in physical length units. Every channel shares the phase
    # clock and every phase endpoint occurs exactly once in the output.
    t = np.concatenate([np.linspace(a,b,n+1)[:-1] for a,b,n in
                        zip(bounds,bounds[1:],frames)] + [[bounds[-1]]])
    i = t.astype(int)
    u = (t-i)[:,None,None]
    return points[i]*(1-u) + points[np.minimum(i+1,len(points)-1)]*u
