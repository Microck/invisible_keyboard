"""Export an audited ordinary left IKS3 and independently aligned contact log to research arrays."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess

import numpy as np

from captures import FINGERS


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def frames(session, manifest):
    """Read an IKS3 whose container and frame checksums passed verify-session. Preserve receipt ties."""
    doc = json.loads(manifest.read_bytes())
    hand, = doc["hands"]
    if hand["hand"] != "left" or [s["role"] for s in hand["sensors"]] != FINGERS + ["dorsal"]:
        raise ValueError("expected one commissioned left hand")
    maps = np.array([s["axis_map"] for s in hand["sensors"]], dtype=int).reshape(6, 3, 3)
    identity = hashlib.sha256(hand["controller_id"].encode()).digest() + bytes.fromhex(hand["boot_id"])
    with session.open("rb") as stream:
        header = stream.read(64)
        if (header[:8] != b"IKS3\x03\0\0\0" or header[12:44].hex() != digest(manifest)
                or int.from_bytes(header[8:12], "little") != 5000):
            raise ValueError("expected original record-stream manifest and 200 Hz IKS3")
        # A clean ordinary frame occupies 192 bytes; malformed candidates are
        # retained in the source and reject export rather than silently disappearing.
        n, tail = divmod(session.stat().st_size - 80, 192)
        if tail or not 1 <= n <= 240_001:
            raise ValueError("expected finite clean recording (20 min maximum)")
        records = np.memmap(session, mode="r", offset=64, shape=(n,), dtype=(np.uint8, 192))
        stream.seek(-16, 2)
        footer = stream.read(16)
        if footer[:4] != b"END3" or int.from_bytes(footer[4:12], "little") != n:
            raise ValueError("wrong footer or record count")
    prefix = struct.pack("<4sBB2xIQ", b"REC3", 0, 0, 160, 160)
    if not (records[:, :20] == np.frombuffer(prefix, "u1")).all():
        raise ValueError("not ordinary decoded left records")
    wire = records[:, 28:188]
    if (not (wire[:, :7] == np.frombuffer(b"IKB2\2\0\6", "u1")).all()
            or not (wire[:, 24:72] == np.frombuffer(identity, "u1")).all()):
        raise ValueError("frame from wrong controller or boot")

    def field(rows, start, end, dtype):
        return rows[:, start:end].copy().view(dtype).ravel()

    receipt = field(records, 20, 28, "<u8")
    device = field(wire, 16, 24, "<u8")
    seq = field(wire, 12, 16, "<u4")
    flags = field(wire, 8, 12, "<u4")
    samples = wire[:, 72:156].copy().view("<i2").reshape(n, 6, 7)
    if np.any(device[1:] <= device[:-1]) or np.any(receipt[1:] < receipt[:-1]):
        raise ValueError("clock regressed")
    axes = np.einsum("sij,tsmj->tsmi", maps, samples[:, :, :6].reshape(n, 6, 2, 3))
    if axes.min() < -32768 or axes.max() > 32767:
        raise ValueError("axis rotation overflows signed counts")
    offsets = samples[:, :, 6].astype(np.int32)
    clean = (wire[:, 7] == 63) & ((flags & 6) == 0) & (np.ptp(offsets, axis=1) <= 5000)
    # A missing sequence or >2 controller periods breaks a window. A host
    # packet containing multiple frames makes them all available at its receipt.
    steps = np.r_[False, (np.diff(seq) == 1) & (np.diff(device) <= 10_000)]
    index = np.arange(n)
    run = index + 1 - np.maximum.accumulate(np.maximum(np.where(steps, 0, index),
                                                      np.where(clean, 0, index + 1)))
    return dict(raw0=axes.astype("<i2").reshape(n, 6, 6), time0=receipt / 1e9,
                valid0=run >= 16, receipt_ns=receipt, device_us=device, seq=seq,
                flags=flags, offsets_us=offsets, mask=wire[:, 7].copy(), run=run)


def align(stream, contacts, layout):
    by_label = {s["label"]: (i, s) for i, s in enumerate(layout) if s["hand"] == "left"}
    times = np.array([int(r["receipt_clock_ns"]) for r in contacts], dtype=np.int64)
    receipt = stream["receipt_ns"]
    if (not len(times) or np.any(times[1:] < times[:-1]) or times[0] < int(receipt[0])
            or times[-1] > int(receipt[-1])):
        raise ValueError("independent contact times outside the recording or unordered")
    labels, physical, digits = [], [], []
    for row in contacts:
        i, site = by_label[row["site"]]
        digits.append(FINGERS.index(row["actor"]))
        physical.append(i if site["key"] else -1)
        labels.append(physical[-1] if site["finger"] == row["actor"] else -1)
    ids = [row["trial_id"] for row in contacts]
    if len(set(ids)) != len(ids) or not all(ids):
        raise ValueError("duplicate or empty trial ID")

    def windows(end, width):
        k = np.searchsorted(receipt, end, side="right") - 1
        safe = np.maximum(0, k)
        length = np.where((k >= 0) & (end - receipt[safe].astype("i8") < 6_000_000),
                          np.minimum(stream["run"][safe], width), 0)
        history = np.zeros((len(k), width, 6, 6), "<i2")
        for i, n in enumerate(length):
            if n:
                stop = k[i] + 1
                history[i, -n:] = stream["raw0"][stop - n:stop]
        return history, length

    precontact, length = windows(times, 40)
    x, n = windows(times + 12_000_000, 16)
    return dict(time=times / 1e9, kind=np.zeros(len(ids), int), hand=np.zeros(len(ids), int),
                label=np.array(labels), finger=np.array(digits), physical=np.array(physical),
                trial_id=np.array(ids), block=np.array([r["block"] for r in contacts]),
                x=x, valid=n == 16, precontact=precontact, length=length,
                all_press=times / 1e9, profile="LSM6DS3TR-C")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("ikb", "manifest", "rig", "axis", "session", "alignment", "contacts", "layout", "out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    if args.out.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        p.error("write private derived data outside the checkout")
    audit = subprocess.check_output(
        [args.ikb, "verify-session", args.manifest, args.rig, args.axis, args.session], text=True)
    # verify-session intentionally reports malformed records without necessarily
    # failing the container audit. Such evidence is not a clean research tape.
    if "invalid_records=0" not in audit.splitlines():
        raise ValueError("production audit did not confirm zero invalid records")
    proof = json.loads(args.alignment.read_bytes())
    hashes = {k + "_sha256": digest(getattr(args, k)) for k in ("session", "manifest", "contacts", "layout")}
    if (any(proof.get(k) != v for k, v in hashes.items()) or
            not 0 <= proof["maximum_alignment_error_us"] <= 5000):
        raise ValueError("alignment exceeds 5 ms or identifies different input files")
    stream = frames(args.session, args.manifest)
    with args.contacts.open(newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != ["trial_id", "block", "receipt_clock_ns", "actor", "site"]:
            raise ValueError("wrong contact log header")
        ex = align(stream, list(reader), json.loads(args.layout.read_bytes()))
    with args.out.open("xb") as dest:
        np.savez_compressed(dest, **ex, **stream, **hashes, alignment_sha256=digest(args.alignment))


if __name__ == "__main__":
    main()
