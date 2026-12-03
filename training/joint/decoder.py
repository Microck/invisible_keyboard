"""Online batch-one inference for one hand, from decoded sensor counts to a slot."""

import operator

import numpy as np

if __package__:
    from .runtime import fit_personal, layout_arrays, personal_scores
    from .stream import Emitter, confidence
else:
    from runtime import fit_personal, layout_arrays, personal_scores
    from stream import Emitter, confidence


class HandDecoder:
    """Keep one instance for each hand. Share its Int8Joint encoder across hands."""

    def __init__(self, encoder, head, hand, policy):
        if hand not in (0, 1):
            raise ValueError("hand must be 0 (left) or 1 (right)")
        self.encoder = encoder
        self.head = head
        self.side = np.array([hand], dtype=np.intp)
        self.weight = float(policy["weight"])
        self.only_supported = bool(policy["onlySupported"])
        self.threshold = float(policy["threshold"])
        self.refractory = float(policy["refractorySeconds"])
        if (
            not np.isfinite(self.weight)
            or not 0 < self.threshold <= 1
            or not np.isfinite(self.refractory)
            or self.refractory < 0
        ):
            raise ValueError(
                "expected a finite personal weight, probability threshold and refractory time"
            )
        self._buffer = np.empty((32, 6, 6), dtype=np.int16)
        self.reset()

    @classmethod
    def calibrate(cls, encoder, layout, hand, windows, labels, shots, policy):
        """Use ordered, valid calibration tap windows from this hand and wear.

        The first complete prefix of the requested size per enabled class
        supplies its prototype. A -1 label marks an unmapped calibration tap.
        policy is the selected configuration written by evaluate.py.
        """
        labels, windows = np.asarray(labels), np.asarray(windows)
        if hand not in (0, 1) or shots not in (1, 3, 5):
            raise ValueError("expected hand 0 or 1 and a shot count of 1, 3, or 5")
        if (
            labels.ndim != 1
            or labels.dtype.kind not in "iu"
            or windows.shape != (len(labels), 16, 6, 6)
        ):
            raise ValueError("expected ordered raw calibration windows and integer slot IDs")
        digit, enabled = layout_arrays(layout)
        if not np.array_equal(digit, encoder.digit) or not np.array_equal(enabled, encoder.enabled):
            raise ValueError("layout does not match the shared encoder")
        groups = []
        for label in np.unique(labels):
            if label == -1:
                continue
            if not 0 <= label < len(layout) or not encoder.enabled[hand, label]:
                raise ValueError("calibration label must be enabled on this hand")
            indices = np.flatnonzero(labels == label)
            if len(indices) >= shots:
                groups.extend(indices[:shots])
        indices = np.asarray(groups, dtype=np.intp)
        hands = np.full(len(indices), hand)
        z = encoder(windows[indices], hands)[2] if len(indices) else np.empty((0, 5, 24), "f")
        head = fit_personal(z, labels[indices], hands, np.arange(len(indices)), layout)
        return cls(encoder, head, hand, policy)

    def reset(self):
        """Start fresh after a stream interruption, retaining the fitted personal head."""
        self._count = 0
        self._write = 0
        self._sequence = None
        self._receipt = None
        self._emitter = Emitter(self.threshold, self.refractory)

    def push(self, frame, receipt_seconds, sequence, clean):
        """Return a layout slot ID or -1 at this receipt.

        The frame contains canonical signed int16 counts. Rows run thumb, index,
        middle, ring, pinky, dorsal. Each row holds ax, ay, az, gx, gy, gz.
        clean means all six sensors valid, flags & 6 == 0 and source-edge skew
        <= 5000 us. sequence is the per-hand uint32 wire counter. Repeats remain
        usable in a clean snapshot. The emitter times gaps and rearming by receipt.
        """
        receipt = float(receipt_seconds)
        seq = operator.index(sequence)
        if not np.isfinite(receipt) or not 0 <= seq < 2**32:
            self.reset()
            raise ValueError("expected finite receipt seconds and a uint32 sequence")
        if not clean:
            self.reset()
            return -1
        if self._sequence is not None and (
            seq != (self._sequence + 1) % 2**32 or receipt <= self._receipt
        ):
            self.reset()
        frame = np.asarray(frame)
        if frame.shape != (6, 6) or frame.dtype.kind != "i" or frame.dtype.itemsize != 2:
            self.reset()
            raise ValueError("expected raw signed int16 sensor counts with shape [6,6]")
        self._sequence, self._receipt = seq, receipt
        # Two copies make the most recent 16 frames contiguous at any write index.
        self._buffer[self._write] = self._buffer[self._write + 16] = frame
        self._write = (self._write + 1) % 16
        self._count = min(self._count + 1, 16)
        if self._count < 16:
            return -1
        x = self._buffer[None, self._write : self._write + 16]
        tap, logits, z = self.encoder(x, self.side)
        scores = personal_scores(logits, z, self.side, self.head, self.weight, self.only_supported)
        p, slot = confidence(tap[0], scores[0])
        return int(self._emitter.step(receipt, p, slot))
