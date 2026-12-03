"""Check and time the frame-at-a-time API against dense replay on a training hand."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from data import sha256, stream_from_wires
from decoder import HandDecoder
from runtime import Int8Joint, personal_scores
from stream import commits, confidence, peak_rows


def check(examples, staged, weights, results):
    policy = json.loads(results.read_text())["selected"]
    encoder = Int8Joint(weights)
    layout = json.loads((examples / "layout.json").read_text())
    person = json.loads((examples / "splits.json").read_text())["train"][0]
    stem, hand = f"{person}-0", 0
    with np.load(examples / (stem + ".npz")) as ex:
        early = (
            (ex["hand"] == hand)
            & (ex["kind"] == 0)
            & ex["valid"]
            & (ex["time"] + 0.012 < 0.4 * ex["duration"])
        )
        decoder = HandDecoder.calibrate(
            encoder, layout, hand, ex["x"][early], ex["label"][early], 3, policy
        )
        start = float(ex["duration"]) / 2
    path = staged / stem / "wire.bin"
    raw = np.memmap(path, mode="r", dtype=[("receipt", "<u8"), ("wire", "u1", (160,))])
    selected = (raw["wire"][:, 5] == hand) & (raw["receipt"] / 1e9 - 1 >= start)
    records = raw[selected][:2401].copy()
    if len(records) != 2401:
        raise ValueError("need 2,401 receipts from this training hand")

    # Exercise a dropped packet, a dirty frame and a uint32 rollover on these
    # same recorded counts. The altered wire headers exist only in this check.
    records = np.delete(records, 801)
    wire = records["wire"]
    seq = wire[:, 12:16].copy().view("<u4").ravel()
    seq = (seq.astype(np.uint64) - np.uint64(seq[0]) + (2**32 - 25)).astype("<u4")
    wire[:, 12:16] = seq.view("u1").reshape(-1, 4)
    wire[1601, 7] = 0
    stream = stream_from_wires(records, ())
    axes = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
    clean = (
        (wire[:, 7] == 63)
        & ((wire[:, 8] & 6) == 0)
        & (np.ptp(axes[:, :, 6].astype(np.int32), axis=1) <= 5000)
    )

    observed = np.flatnonzero(stream.valid)
    pieces = []
    for offset in range(0, len(observed), 256):
        ix = observed[offset : offset + 256]
        hands = np.full(len(ix), hand)
        tap, scores, z = encoder(stream.windows(ix), hands)
        personal = personal_scores(
            scores, z, hands, decoder.head, decoder.weight, decoder.only_supported
        )
        pieces.append(confidence(tap, personal))
    probabilities, slots = (np.concatenate(col) for col in zip(*pieces, strict=True))
    times = stream.time[observed]
    peaks, keys = peak_rows(times, probabilities, slots)
    keep = commits(times, peaks, probabilities[peaks - 1], decoder.threshold, decoder.refractory)
    expected = np.full(len(records), -1)
    expected[observed[peaks[keep]]] = keys[keep]

    # Observe whether the public API actually ran a network call on each row,
    # so silent startup and quality faults are checked even when logits abstain.
    class CountingEncoder:
        calls = 0

        def __call__(self, x, h):
            self.calls += 1
            return encoder(x, h)

    counting = CountingEncoder()
    decoder.encoder = counting
    actual = np.empty_like(expected)
    invoked = np.zeros(len(actual), dtype=bool)
    for i in range(len(actual)):
        before = counting.calls
        actual[i] = decoder.push(stream.raw[i], stream.time[i], seq[i], clean[i])
        invoked[i] = before != counting.calls
    np.testing.assert_array_equal(invoked, stream.valid)
    np.testing.assert_array_equal(actual, expected)
    decoder.reset()
    decoder.encoder = encoder

    elapsed = []
    initial_affinity = os.sched_getaffinity(0)
    core = min(initial_affinity)
    try:
        os.sched_setaffinity(0, {core})
        for i in range(len(actual)):
            begin = perf_counter_ns()
            slot = decoder.push(stream.raw[i], stream.time[i], seq[i], clean[i])
            delay = (perf_counter_ns() - begin) / 1e6
            if slot != expected[i]:
                raise ValueError("online result changed after explicit reset")
            if i >= 100 and stream.valid[i] and len(elapsed) < 2000:
                elapsed.append(delay)
    finally:
        os.sched_setaffinity(0, initial_affinity)
    if len(elapsed) != 2000:
        raise ValueError("insufficient valid windows for the warm online benchmark")
    return {
        "capture": stem,
        "hand": hand,
        "weightsSha256": sha256(weights),
        "receipts": len(actual),
        "validWindows": int(invoked.sum()),
        "emissions": int(np.sum(actual >= 0)),
        "verifiedAfterReset": True,
        "injectedDroppedFrames": 1,
        "injectedDirtyFrames": 1,
        "injectedSequenceRollovers": 1,
        "pinnedCore": core,
        "warmCalls": len(elapsed),
        "pushMsP50P95P99": np.percentile(elapsed, [50, 95, 99]).tolist(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("examples", "staged", "weights", "results"):
        parser.add_argument(name, type=Path)
    print(json.dumps(check(**vars(parser.parse_args())), indent=2))
