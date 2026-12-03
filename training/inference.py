"""Batch-one compatible NumPy implementation of the AKB1 little-endian format."""
from pathlib import Path
import struct

import numpy as np

LAYERS = [(12, 24, 2, 1), (24, 24, 3, 1), (24, 24, 3, 2), (24, 24, 3, 4), (24, 16, 1, 1)]


class Encoder:
    def __init__(self, path):
        blob = Path(path).read_bytes()
        if blob[:4] != b"AKB1":
            raise ValueError("unknown encoder format")
        self.input_steps = np.tile(np.repeat(struct.unpack_from("<2f", blob, 4), 3), 2)
        self.layers = []
        pos = 12
        for inputs, outputs, width, dilation in LAYERS:
            weight_step, output_step = struct.unpack_from("<2f", blob, pos)
            pos += 8
            size = outputs * inputs * width
            weights = np.frombuffer(blob, "i1", size, pos).reshape(outputs, inputs, width)
            pos += size
            bias = np.frombuffer(blob, "<i4", outputs, pos)
            pos += 4 * outputs
            self.layers.append((weights.astype(np.int32), bias, dilation, weight_step, output_step))
        if pos != len(blob):
            raise ValueError("incorrect weight file length")

    def __call__(self, windows):
        x = np.clip(np.rint(windows / self.input_steps), -127, 127).astype(np.int32)
        step = 1 / 127
        for weights, bias, dilation, weight_step, output_step in self.layers:
            width = weights.shape[2]
            if width == 1:
                return (x[:, -1] @ weights[:, :, 0].T + bias) * np.float32(step * weight_step)
            padded = np.pad(x, ((0, 0), ((width - 1) * dilation, 0), (0, 0)))
            accum = sum(padded[:, k*dilation:k*dilation + 16] @ weights[:, :, k].T for k in range(width))
            x = np.clip(np.rint((accum + bias) * (step * weight_step / output_step)), 0, 127).astype(np.int32)
            step = output_step


def baseline(windows):
    relative = windows[:, :, :6].astype(np.float64)
    norms = np.linalg.norm(relative, axis=2)
    peak = norms.argmax(1)
    row = np.arange(len(peak))
    unit = relative[row, peak] / np.maximum(norms[row, peak, None], np.finfo(float).eps)
    return np.column_stack([unit, peak / 15])


class PackedEncoder(Encoder):
    """Pack taps as contiguous matrices and compute only the final frame's ancestors."""

    def __init__(self, path):
        super().__init__(path)
        needed = np.array([15])
        stages = []
        for weights, bias, dilation, ws, os in reversed(self.layers):
            width = weights.shape[2]
            source = needed[:, None] - dilation * np.arange(width - 1, -1, -1)
            needed = np.unique(source[source >= 0])
            index = np.searchsorted(needed, source)
            if (source < 0).any():
                raise ValueError("packed kernel expects a complete receptive field")
            # Float64 matrix multiplication represents every integer partial sum
            # exactly for this fixed int8 model and its int32 biases.
            matrix = np.ascontiguousarray(weights.transpose(2, 1, 0).reshape(-1, len(bias)),
                                          dtype=np.float64)
            stages.append((index, matrix, bias, ws, os))
        self.stages = list(reversed(stages))

    def __call__(self, windows):
        x = np.clip(np.rint(windows / self.input_steps), -127, 127)
        step = 1 / 127
        for index, weights, bias, weight_step, output_step in self.stages:
            packed = x[:, index].reshape(len(x), len(index), -1)
            accum = packed @ weights + bias
            if output_step == 0:
                return accum[:, 0] * np.float32(step * weight_step)
            x = np.clip(np.rint(accum * (step * weight_step / output_step)), 0, 127)
            step = output_step
