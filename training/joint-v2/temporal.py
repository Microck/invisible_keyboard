"""Use the same 16 input vectors over a longer causal history, with no new weights."""

import numpy as np

LAGS = np.array([47, 39, 32, 26, 21, 17, 14, 11, 9, 7, 5, 4, 3, 2, 1, 0])
LONG = {"long-timing", "long-augmented"}
PERSONAL_EVENTS = ("event-shape", "event-slope")


class LongHistory:
    def __init__(self, stream):
        self.raw, self.valid, self.time, self.quiet = stream.raw, stream.valid, stream.time, stream.quiet
        idx = np.arange(len(self.time))
        # A first valid endpoint already certifies its last 16 raw frames.
        # Hold its oldest available frame until all 48 samples are observed.
        self.oldest = np.maximum.accumulate(np.where(self.valid & ~np.r_[False, self.valid[:-1]],
                                                     np.maximum(idx - 15, 0), 0))
        gaps = np.maximum.accumulate(np.where(np.r_[True, np.diff(self.time) > .008], idx, 0))
        self.oldest = np.maximum(self.oldest, gaps)

    def windows(self, end):
        end = np.asarray(end)
        if not self.valid[end].all():
            raise ValueError("invalid causal history")
        return self.raw[np.maximum(end[:, None] - LAGS, self.oldest[end, None])]


def personal_events(encoder, stream, side, contact, labels, cutoff):
    """Five 24-coefficient event discriminants fitted from the same three taps.

    Compare centers with nearby motion on this mount, without consulting other
    annotations to clean those negatives. The two fits differ only in whether
    they see an embedding or its change over the last three valid receipts.
    """
    samples, moving, owners, centers = [], [], [], []
    for shift in (0., -.055, -.030, .030, .055):
        desired = contact + .007 + shift
        end = np.searchsorted(stream.time, desired, side="right") - 1
        ok = (end >= 18) & (desired < cutoff)
        ix = np.flatnonzero(ok)
        end = end[ix]
        ok = (stream.valid[end] & stream.valid[end - 3] & (desired[ix] - stream.time[end] < .006)
              & (stream.time[end] - stream.time[end - 3] < .019))
        end, ix = end[ok], ix[ok]
        if not len(end):
            continue
        both = np.r_[end, end - 3]
        z, before = np.split(encoder(stream.windows(both), np.full(len(both), side))[2], 2)
        samples.append(z)
        moving.append(z - before)
        owners.extend(encoder.digit[labels[ix]])
        centers.extend([shift == 0] * len(ix))
    out = {m: np.zeros((5, 25), dtype="f") for m in PERSONAL_EVENTS}
    if not samples:
        return out
    owners, centers = np.asarray(owners), np.asarray(centers)
    for mode, arrays in zip(PERSONAL_EVENTS, (samples, moving)):
        x = np.concatenate(arrays)
        for d in range(5):
            pos = x[centers & (owners == d), d]
            neg = x[(~centers & (owners == d)) | (centers & (owners != d)), d]
            if len(pos) < 3 or len(neg) < 3:
                continue
            mu, bg = pos.mean(0), neg.mean(0)
            var = (pos.var(0) + neg.var(0)) / 2
            w = (mu - bg) / (0.5 * (var + var.mean()) + 1e-5)
            w *= 2 / (4 + w @ (mu - bg))
            out[mode][d, :-1], out[mode][d, -1] = w, -0.5 * w @ (mu + bg)
    return out
