"""Join registered optical contacts and the corrected v3 pre-contact firmware archive."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "training/ladder"))
from poses import dorsal_frame, dorsal_offsets, observables
from reach import describe


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def travel_fields(xyz, axes, clock, segment, contact, early):
    """Successive same-hand contacts and a continuously observed trailing half second."""
    origin = xyz[contact]
    attitude = axes[contact]
    elapsed = np.diff(clock[contact])
    linked = (segment[contact[1:]] == segment[contact[:-1]]) & (elapsed <= 1.)
    step = np.linalg.norm(np.diff(origin[:, :2], axis=0), axis=1)
    vertical = np.abs(np.diff(origin[:, 2]))
    cosine = ((attitude[1:] * attitude[:-1]).sum(axis=(1, 2)) - 1) / 2
    turn = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
    radius = np.full(len(contact), np.nan)
    home_radius = np.full(len(contact), np.nan)
    home = np.nanmedian(origin[early, :2], axis=0) if early.any() else np.full(2, np.nan)
    for j, b in enumerate(contact):
        a = np.searchsorted(clock, clock[b] - .5, side="right") - 1
        if a < 0 or segment[a] != segment[b] or j == 0 or contact[j-1] < a:
            continue
        delta = xyz[a:b+1, :2] - xyz[a, :2]
        # A missing marker makes the complete radius unobserved, not zero.
        radius[j] = np.linalg.norm(delta, axis=1).max()
        home_radius[j] = np.linalg.norm(xyz[a:b+1, :2] - home, axis=1).max()
    return np.column_stack([np.r_[np.nan, np.where(linked, v, np.nan)]
                            for v in (step, vertical, turn)] + [radius, home_radius])


def ideal_dorsal(origin, axes, clock, segment):
    """Translation-invariant specific force and rotation rate in the dorsal frame."""
    dt = np.diff(clock)
    velocity = np.diff(origin, axis=0) / dt[:, None]
    acceleration = 2*np.diff(velocity, axis=0) / (dt[1:]+dt[:-1])[:, None]
    body = np.einsum("nij,nj->ni", axes[1:-1], acceleration/9810 + [0., 0., 1.])
    rot = axes[:-1] @ axes[1:].transpose(0, 2, 1)
    sin_axis = .5*np.stack((rot[:, 2, 1]-rot[:, 1, 2], rot[:, 0, 2]-rot[:, 2, 0],
                             rot[:, 1, 0]-rot[:, 0, 1]), axis=1)
    norm = np.linalg.norm(sin_axis, axis=1)
    angle = np.arctan2(norm, (np.trace(rot, axis1=1, axis2=2)-1)/2)
    rate = np.degrees(sin_axis * np.divide(angle, norm, out=np.ones_like(norm), where=norm>0)[:, None]) / dt[:, None]
    # Source row i uses a central acceleration difference. The optical smoother
    # itself reads two more rows; use J's four-row delay and never bridge gaps.
    clock_out = clock[5:]
    values = np.column_stack((body[:-3], rate[:-4]))
    valid = np.isfinite(values).all(1) & (segment[:-5] == segment[5:])
    return clock_out, values, valid


def interpress(clock, signal, valid, contacts, age):
    """Observe the interval between consecutive contacts of this hand, through receipt."""
    out = np.full((len(contacts), 12), np.nan, "f")
    ends = np.searchsorted(clock, contacts, side="right") - 1
    bad = np.r_[0, np.cumsum(~valid)]
    for j in range(1, len(ends)):
        a, b = ends[j-1:j+1]
        if a < 0 or b-a < 2 or contacts[j]-contacts[j-1] > 1 or bad[b+1] != bad[a]:
            continue
        if contacts[j]-clock[b] >= age or contacts[j-1]-clock[a] >= age:
            continue
        dt = np.diff(clock[a:b+1])
        if dt.max() >= .008:
            continue
        x = .5*(signal[a:b]+signal[a+1:b+1])
        dt = dt[:, None]
        # Signed and unsigned turn use rates in the board's own axes.
        # The two acceleration summaries capture direction and size of a burst
        # without giving the model velocity or double-integrated displacement.
        turn = x[:, 3:]*dt
        acc = x[:, :3]
        mid = len(acc)//2
        first = np.sum(acc[:mid]*dt[:mid], axis=0)/dt[:mid].sum()
        last = np.sum(acc[mid:]*dt[mid:], axis=0)/dt[mid:].sum()
        mean = np.sum(acc*dt, axis=0)/dt.sum()
        rms = np.sqrt(np.sum((acc-mean)**2*dt, axis=0)/dt.sum())
        out[j] = np.r_[turn.sum(0), np.abs(turn).sum(0), last-first, rms]
    return out


def prepare(frozen, library, output):
    if output.resolve().is_relative_to(ROOT):
        raise ValueError("contact-level outputs must stay outside the checkout")
    output.mkdir(parents=True, exist_ok=True)
    manifest = frozen / "MANIFEST.json"
    if digest(manifest) != "25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07":
        raise ValueError("expected the corrected v3 manifest")
    inventory = json.loads(manifest.read_bytes())["files"]
    library_manifest = library / "sha256.json"
    library_hash = digest(library_manifest)
    components = json.loads(library_manifest.read_bytes())
    split = json.loads((frozen / "examples/splits.json").read_bytes())
    for person in sum((split[k] for k in ("train", "val", "test")), []):
        for component in ("time.bin", "L.bin", "R.bin", "presses.json"):
            path = f"{person}/{component}"
            if digest(library / path) != components[path]:
                raise ValueError(f"changed optical input: {path}")
        folder = library / person
        clock = np.fromfile(folder / "time.bin", "<f8")
        segment = np.r_[0, np.cumsum(np.diff(clock) >= .008)]
        physical_key = {p["row"]: p["symbol"] for p in json.loads((folder/"presses.json").read_bytes())}
        for mount in (0, 1):
            name = f"{person}-{mount}.npz"
            example = frozen / "examples" / name
            frozen_hash = digest(example)
            if frozen_hash != inventory["examples/" + name]:
                raise ValueError(f"changed example: {name}")
            for sub in ("history", "joint/dense"):
                if digest(frozen / sub / name) != inventory[sub + "/" + name]:
                    raise ValueError(f"changed firmware input: {sub}/{name}")
            with np.load(example) as ex, np.load(frozen / "history" / name) as history:
                if str(history["frozen_sha256"]) != frozen_hash or str(ex["library"]) != library_hash:
                    raise ValueError(f"unbound examples, geometry or firmware: {name}")
                press = ex["kind"] == 0
                time, hand, finger = (ex[k][press] for k in ("time", "hand", "finger"))
                early = time + .012 < .4*float(ex["duration"])
                profile = json.loads((ROOT / "twin/profiles" / (str(ex["profile"]).lower()+".json")).read_bytes())
                good = history["length"][press] >= 40
                counts = history["precontact"][press, -40:][good]
            scale = np.array([profile["accel"]["lsb"]]*3 + [profile["gyro"]["lsb"]]*3, np.float32)
            r6 = np.full((len(time), 179), np.nan, np.float32)
            if good.any():
                r6[good] = describe(counts * scale, finger[good], .005)
            rows = np.searchsorted(clock, time)
            if np.any(rows == len(clock)) or not np.array_equal(clock[rows], time):
                raise ValueError(f"unmatched press clock: {name}")
            optical = {k: np.full((len(rows), n), np.nan, np.float32)
                       for k, n in (("R1", 3), ("R2", 3), ("R3", 45), ("origin", 3), ("travel", 5),
                                    ("ideal_cue", 12), ("firmware_cue", 12))}
            offsets = dorsal_offsets(2 * int(person) + mount)
            for h, letter in enumerate("LR"):
                points = np.memmap(folder / (letter+".bin"), "<f4", mode="r").reshape(-1, 16, 3)
                ids = np.flatnonzero(hand == h)
                ids = ids[np.argsort(time[ids], kind="stable")]
                if not len(ids):
                    continue
                at = rows[ids]
                tips, relative, rotations = observables(points[at].astype(float), offsets[h])
                actor = np.arange(len(ids)), finger[ids]
                optical["R1"][ids], optical["R2"][ids] = tips[actor], relative[actor]
                optical["R3"][ids] = rotations.reshape(-1, 45)
                origin, axes = dorsal_frame(points.astype(float), offsets[h])
                optical["origin"][ids] = origin[at]
                optical["travel"][ids] = travel_fields(origin, axes, clock, segment, at, early[ids])
                optical["ideal_cue"][ids] = interpress(*ideal_dorsal(origin, axes, clock, segment), time[ids], .008)
                with np.load(frozen / "joint/dense" / name) as dense:
                    samples = dense[f"raw{h}"][:, 5, :].astype(float)*scale
                    optical["firmware_cue"][ids] = interpress(dense[f"time{h}"], samples, dense[f"valid{h}"],
                                                             time[ids], .006)
            # Only the movement table reads this diagnostic label; inference
            # receives the optical and inertial arrays through separate fields.
            symbols = np.array([physical_key[int(row)] or "unknown" for row in rows])
            np.savez_compressed(output / name, **optical, physical_key=symbols, R6=r6, frozen_sha256=frozen_hash)
        print("Prepared", person, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("frozen", "library", "private_output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    prepare(args.frozen, args.library, args.private_output)
