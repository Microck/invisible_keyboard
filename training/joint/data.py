"""Build private dense replay sidecars and sample raw, causal hand windows."""

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

TRAINING = Path(__file__).resolve().parents[1]
WINDOW = 16
END_OFFSET = 0.012


def sha256(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def nearest(times, events):
    if not len(events):
        return np.full(len(times), np.inf)
    i = np.searchsorted(events, times)
    return np.minimum(
        abs(times - events[np.maximum(i - 1, 0)]),
        abs(times - events[np.minimum(i, len(events) - 1)]),
    )


@dataclass
class HandStream:
    raw: np.ndarray
    time: np.ndarray
    valid: np.ndarray
    quiet: np.ndarray

    def windows(self, indices):
        """Select only observed, consecutive endpoints. Rows run oldest to newest."""
        i = np.asarray(indices, dtype=np.intp)
        if np.any(i < WINDOW - 1) or np.any(i >= len(self.raw)) or not self.valid[i].all():
            raise ValueError("requested an invalid causal window")
        return self.raw[i[:, None] + np.arange(1 - WINDOW, 1)]


def stream_from_wires(records, still_intervals):
    wire = records["wire"].copy()
    seq = wire[:, 12:16].copy().view("<u4").ravel()
    axes = wire[:, 72:156].copy().view("<i2").reshape(-1, 6, 7)
    clean = (
        (wire[:, 7] == 63)
        & ((wire[:, 8] & 6) == 0)
        & (np.ptp(axes[:, :, 6].astype(np.int32), axis=1) <= 5000)
    )
    valid = np.zeros(len(wire), dtype=bool)
    if len(wire) >= WINDOW:
        valid[WINDOW - 1 :] = sliding_window_view(clean, WINDOW).all(1) & (
            seq[WINDOW - 1 :] - seq[: 1 - WINDOW] == WINDOW - 1
        )
    time = records["receipt"] / 1e9 - 1
    if (np.diff(time) <= 0).any():
        raise ValueError("nonmonotone hand receipt times")
    still = np.zeros(len(time), dtype=bool)
    for start, end in still_intervals:
        still[np.searchsorted(time, start) : np.searchsorted(time, end, side="right")] = True
    return HandStream(axes[:, :, :6].copy(), time, valid, still)


def verify_replay(streams, session, events, frozen):
    """Bind dense observations to every available frozen aligned window and exposure."""
    if str(frozen["library"]) != session["motionSource"]["librarySha256"]:
        raise ValueError("optical library digest differs from frozen replay")
    if (
        session["duration"] != frozen["duration"]
        or session["options"]["surface"] != str(frozen["surface"])
        or session["profile"]["name"] != str(frozen["profile"])
    ):
        raise ValueError("session conditions differ from frozen replay")
    labels = {s["key"]: i for i, s in enumerate(session["layout"]) if s["key"]}
    all_times = np.sort(
        [e["contact"] for e in events] + [p["time"] for p in session["motionSource"]["unassigned"]]
    )
    np.testing.assert_array_equal(all_times, frozen["all_press"])
    exposure = json.loads(str(frozen["exposure"]))
    for h, (hand, stream) in enumerate(zip(("left", "right"), streams, strict=True)):
        truth = [e for e in events if e["hand"] == hand]
        contacts = np.flatnonzero((frozen["kind"] == 0) & (frozen["hand"] == h))
        times = frozen["time"][contacts]
        np.testing.assert_array_equal(times, [e["contact"] for e in truth])
        np.testing.assert_array_equal(
            frozen["label"][contacts], [labels.get(e["key"], -1) for e in truth]
        )
        digits = ["thumb", "index", "middle", "ring", "pinky"]
        np.testing.assert_array_equal(
            frozen["finger"][contacts], [digits.index(e["finger"]) for e in truth]
        )
        ends = times + END_OFFSET
        endpoints = np.searchsorted(stream.time, ends, side="right") - 1
        ok = endpoints >= WINDOW - 1
        ok[ok] &= stream.valid[endpoints[ok]] & (ends[ok] - stream.time[endpoints[ok]] < 0.006)
        np.testing.assert_array_equal(ok, frozen["valid"][contacts])
        np.testing.assert_array_equal(stream.windows(endpoints[ok]), frozen["x"][contacts[ok]])

        commits = np.flatnonzero((frozen["kind"] == 1) & (frozen["hand"] == h))
        commit_rows = np.searchsorted(stream.time, frozen["time"][commits])
        np.testing.assert_array_equal(stream.time[commit_rows], frozen["time"][commits])
        np.testing.assert_array_equal(stream.quiet[commit_rows], frozen["quiet"][commits])
        # Each native commit stores the last active window from its four-frame delay.
        for j, row in zip(commits, commit_rows, strict=True):
            if not frozen["valid"][j]:
                continue
            candidates = np.arange(max(WINDOW - 1, row - 3), row + 1)
            candidates = candidates[stream.valid[candidates]]
            if not (stream.windows(candidates) == frozen["x"][j]).all(axis=(1, 2, 3)).any():
                raise ValueError("frozen decoder window differs from dense replay")
        later = stream.valid & (stream.time >= 0.5 * session["duration"] + 0.1)
        far = nearest(stream.time, all_times) > 0.25
        counts = {
            "validSeconds": later.sum(),
            "quietSeconds": (later & stream.quiet & far).sum(),
            "ordinarySeconds": (later & ~stream.quiet & far).sum(),
        }
        for key, count in counts.items():
            if count / 200 != exposure[h][key]:
                raise ValueError(f"{key} differs from frozen replay")


def extract_sidecar(capture, frozen_npz, output):
    capture, frozen_npz, output = map(Path, (capture, frozen_npz, output))
    if output.resolve().is_relative_to(TRAINING.parent) or output.resolve() == frozen_npz.resolve():
        raise ValueError(
            "write private dense sidecars outside the checkout, separate from frozen data"
        )
    compact = capture / "wire.bin"
    if compact.is_file():
        records = np.memmap(compact, mode="r", dtype=[("receipt", "<u8"), ("wire", "u1", (160,))])
        source = records["wire"][:, 5]
        if not np.isin(source, [0, 1]).all():
            raise ValueError("unexpected hand ID in firmware frame")
    else:
        # The production extractor lives in a script with a hyphenated name.
        sys.path.insert(0, str(TRAINING))
        try:
            read_capture = runpy.run_path(str(TRAINING / "session-data.py"))["read_capture"]
        finally:
            sys.path.pop(0)
        records = read_capture(capture)
        source = records["source"]
    session = json.loads((capture / "session.json").read_text())
    events = [json.loads(row) for row in (capture / "events.ndjson").read_text().splitlines()]
    streams = [
        stream_from_wires(records[source == h], session["motionSource"]["quiet"][side])
        for h, side in enumerate("LR")
    ]
    with np.load(frozen_npz) as ex:
        # Decompress each member once while comparing many native commits.
        required = [
            "library",
            "duration",
            "surface",
            "profile",
            "all_press",
            "exposure",
            "kind",
            "hand",
            "time",
            "label",
            "finger",
            "valid",
            "x",
            "quiet",
        ]
        verify_replay(streams, session, events, {k: ex[k] for k in required})
    arrays = {f"{k}{h}": v for h, stream in enumerate(streams) for k, v in vars(stream).items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".npz", delete=False) as tmp:
        try:
            np.savez_compressed(tmp, **arrays, frozen_sha256=sha256(frozen_npz))
            tmp.close()
            os.replace(tmp.name, output)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def load_streams(sidecar, frozen_npz=None):
    with np.load(sidecar) as data:
        if frozen_npz is not None and str(data["frozen_sha256"]) != sha256(frozen_npz):
            raise ValueError("sidecar does not belong to this frozen NPZ")
        return [
            HandStream(**{k: data[f"{k}{h}"] for k in ("raw", "time", "valid", "quiet")})
            for h in range(2)
        ]


class TrainingSampler:
    """Sample all training sessions, mixing contact and near/far background windows."""

    def __init__(self, examples, streams, seed=3401):
        self.rng = np.random.default_rng(seed)
        examples, streams = map(Path, (examples, streams))
        splits = json.loads((examples / "splits.json").read_text())
        people = sum(splits.values(), [])
        if len(set(people)) != len(people) or [
            len(splits[k]) for k in ("train", "val", "test")
        ] != [20, 4, 6]:
            raise ValueError("expected frozen participant-disjoint 20/4/6 split")
        self.streams = []
        positives, unmapped, near, far = [], [], [], []
        for p in splits["train"]:
            for mount in (0, 1):
                name = f"{p}-{mount}.npz"
                path = examples / name
                pair = load_streams(streams / name, path)
                with np.load(path) as ex:
                    time, kind, hand, target = (ex[k] for k in ("time", "kind", "hand", "label"))
                for h, stream in enumerate(pair):
                    s = len(self.streams)
                    self.streams.append(stream)
                    mask = (kind == 0) & (hand == h)
                    t = time[mask] + END_OFFSET
                    slot = target[mask]
                    j = np.searchsorted(stream.time, t, side="right") - 1
                    ok = j >= WINDOW - 1
                    ok[ok] &= stream.valid[j[ok]] & (t[ok] - stream.time[j[ok]] < 0.006)
                    for shift in (-1, 0, 1):
                        end = j[ok] + shift
                        within = (end >= WINDOW - 1) & (end < len(stream.time))
                        end, y, origin = end[within], slot[ok][within], t[ok][within]
                        legal = stream.valid[end] & (abs(stream.time[end] - origin) <= 0.012)
                        for label, pool in ((True, positives), (False, unmapped)):
                            pick = legal & ((y >= 0) == label)
                            pool.append(self._rows(s, end[pick], y[pick]))
                    d = nearest(stream.time, np.sort(t))
                    for mask, pool in (((d > 0.02) & (d <= 0.15), near), (d > 0.15, far)):
                        ends = np.flatnonzero(mask & stream.valid)
                        pool.append(self._rows(s, ends, -1))
        self.positive, self.unmapped, self.near, self.far = (
            np.concatenate(rows) for rows in (positives, unmapped, near, far)
        )
        if not all(map(len, (self.positive, self.unmapped, self.near, self.far))):
            raise ValueError("training split lacks a required example category")

    @staticmethod
    def _rows(stream_id, ends, labels):
        rows = np.empty((len(ends), 3), dtype=np.int32)
        rows[:, 0], rows[:, 1], rows[:, 2] = stream_id, ends, labels
        return rows

    def batch(self, n):
        # Include natural key frequencies and deliberately sample motion around
        # a contact. Unmapped annotated taps explicitly train the no-tap class.
        counts = [n // 2, n // 8, n // 4]
        counts.append(n - sum(counts))
        rows = np.concatenate(
            [
                pool[self.rng.integers(len(pool), size=k)]
                for pool, k in zip(
                    (self.positive, self.unmapped, self.near, self.far), counts, strict=True
                )
            ]
        )
        self.rng.shuffle(rows)
        ids, ends, labels = rows.T
        x = np.empty((n, WINDOW, 6, 6), dtype=np.int16)
        for s in np.unique(ids):
            chosen = ids == s
            x[chosen] = self.streams[s].windows(ends[chosen])
        return x, ids % 2, labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("frozen_npz", type=Path)
    parser.add_argument("output_npz", type=Path)
    args = parser.parse_args()
    extract_sidecar(args.capture, args.frozen_npz, args.output_npz)
