"""Build pooled full-cycle templates and independent participant summaries in a Crabbox."""
import csv
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
import pandas as pd
from cycles import DIGITS, PHASES, cycles, landmarks, metrics, resample

archive, output = map(Path, sys.argv[1:])
with archive.open("rb") as source:
    checksum = hashlib.md5()
    for chunk in iter(lambda: source.read(1 << 20), b""):
        checksum.update(chunk)
if checksum.hexdigest() != "03e27cb33b946b66217c93915babd68f":
    raise ValueError("Archive differs from Zenodo record 4047775")

split = {"train": [], "heldOut": []}
donors = []
samples = {}
summaries = {}


def anatomy(marker):
    def length(a, b):
        return np.nanmedian(np.linalg.norm(a[::24]-b[::24], axis=1))
    links = [[length(marker(d+str(j)), marker(d+str(j+1))) for j in range(1,4)] for d in DIGITS]
    return dict(links=links, palm=length((marker("Win")+marker("Wout"))/2, marker("M1")),
                knuckleSpan=length(marker("I1"), marker("L1")))


with zipfile.ZipFile(archive) as z:
    for n, name in enumerate(sorted(f for f in z.namelist() if f.endswith("_matched.csv"))):
        uid = Path(name).name.split("_")[0]
        cohort = "heldOut" if n%5 == 4 else "train"
        split[cohort].append(uid)
        print(uid, flush=True)
        with z.open(name) as f:
            if b"240.000000" not in f.readline():
                raise ValueError("Expected 240 Hz markers")
            table = pd.read_csv(f, sep="\t", quoting=csv.QUOTE_NONE, low_memory=False)
        hands = []
        for side in "LR":
            marker, points = landmarks(table, side)
            hands.append(anatomy(marker))
            for k, _, bounds in cycles(table, side, points):
                row = metrics(points, bounds, k)
                summaries.setdefault((cohort,k,side,uid), []).append(row)
                if cohort == "train":
                    path = points[bounds[0]:bounds[-1]+1] - points[bounds[0]]
                    samples.setdefault((k,side), []).append((bounds-bounds[0], path.astype("f"), row))
        if cohort == "train" and all(np.isfinite(h["links"]).all() for h in hands):
            donors.append(dict(participant=uid, hands=hands))


def pooled_phase(pieces, digit, phase_index, target):
    """Preserve measured low-frequency curvature lost in positional averaging."""
    pooled = np.mean(pieces, axis=0)
    heights = np.stack(pieces)[:,:,digit,2]
    n = len(pooled)-1
    u = np.arange(n+1)/n
    # An odd extension of the deviation from a straight segment yields a
    # sine series with zero endpoints. Estimate power separately from sign:
    # phase jitter reduces mean coefficients even when every stroke moves.
    harmonics = np.arange(1,n)
    basis = np.sin(np.pi*u[:,None]*harmonics)
    residuals = heights-heights[:,-1,None]*u
    coeff = (2/n)*residuals@basis
    mean = coeff.mean(axis=0)
    frequency = harmonics*120/n
    response = np.cos(np.pi*frequency/240)**4
    # Compensate one known binomial observation filter only in its passband.
    # Higher frequencies retain the pooled curve and never acquire extra gain.
    supported = frequency <= 31
    restored = mean.copy()
    restored[supported] = (np.sign(mean[supported]) *
        np.sqrt(np.mean(coeff[:,supported]**2,axis=0))/response[supported])
    correction = basis@(restored-mean)
    correction[[0,-1]] = 0
    z = pooled[:,digit,2]
    best_error = np.inf
    for fraction in (0,.25,.5,.75,1):
        candidate = z + fraction*correction
        # Keep each observed rest or apex extremum and the single connected
        # contact interval. The contact proxy itself permits marker movement.
        if phase_index != 2 and (candidate.min()<z.min()-1e-8 or candidate.max()>z.max()+1e-8):
            continue
        # Reflect through the endpoints, preserving the end-to-end motion
        # when applying the same optical response used for validation.
        extended = np.pad(candidate, 2, mode="reflect", reflect_type="odd")
        measured = np.convolve(extended,[1/16,4/16,6/16,4/16,1/16],mode="valid")
        speed = (measured[2:]-measured[:-2])*120
        accel = (speed[2:]-speed[:-2])*120
        rms = np.array([np.mean(speed**2), np.mean(accel**2)])**.5
        error = np.sum(np.log(np.maximum(rms,1e-6)/np.maximum(target,1e-6))**2)
        if error < best_error:
            best_error, best_height = error, candidate
    pooled[:,digit,2] = best_height
    return pooled


def templates(rows, digit):
    # Partition by the broadest remaining spread in phase timing and speed.
    # All 18 coordinates travel together in millimetres. No unit-height
    # normalization or separately estimated displacement/acceleration scales.
    feature = np.log(np.maximum(np.stack([r[2][:,[0,1]] for r in rows]), 1e-6)).reshape(len(rows),-1)
    feature /= np.maximum(feature.std(axis=0), 1e-6)
    groups = [np.arange(len(rows))]
    for _ in range(6):
        leaves = []
        for group in groups:
            if len(group) < 12:
                leaves.append(group)
                continue
            axis = feature[group].var(axis=0).argmax()
            leaves.extend(np.array_split(group[np.argsort(feature[group,axis], kind="stable")], 2))
        groups = leaves
    # Sample empirical *joint* phase durations. Averaging the duration and
    # length separately narrows tails and changes acceleration as 1/time².
    # Pool phase displacements among strokes with similar duration, motion
    # and vertical shape. The published knots are never an individual trace.
    rng = np.random.default_rng(8093)
    phase_features = []
    for p in range(len(PHASES)):
        profiles = []
        for bounds, path, measures in rows:
            a,b = bounds[p:p+2]
            z = path[a:b+1, digit, 2]
            shape = np.interp(np.linspace(a,b,9), np.arange(a,b+1), z-z[0])
            profiles.append([*np.log(np.maximum(measures[p,:3],1e-6)), *shape])
        profiles = np.stack(profiles)
        phase_features.append(profiles / np.maximum(profiles.std(axis=0),1e-6))

    fitted = []
    for group in groups:
        for anchor in rng.choice(group, size=min(2,len(group)), replace=False):
            frames = np.diff(rows[anchor][0])
            path = [np.zeros((6,3))]
            for p, n in enumerate(frames):
                # Use the same donors on each side of contact: preparation
                # and descent (and lift and return) share a measured apex.
                paired = (0,1) if p < 2 else (3,4) if p > 2 else (2,)
                dist = sum(np.sum((phase_features[q]-phase_features[q][anchor])**2, axis=1)
                           for q in paired)
                neighbors = np.argsort(dist)[:3]
                pieces = []
                for i in neighbors:
                    bounds, positions, _ = rows[i]
                    segment = resample(positions,bounds[p:p+2],[n])
                    pieces.append(segment-segment[0])
                phase = pooled_phase(pieces, digit, p, rows[anchor][2][p,1:3])
                path.extend(path[-1]+phase[1:])
            fitted.append(dict(weight=len(group)/(len(rows)*min(2,len(group))), frames=frames.tolist(),
                               paths=np.round(np.array(path).transpose(1,0,2),3).tolist()))
    return fitted


def validation(k, side):
    def people(cohort):
        return [np.stack(rows) for (c,d,h,_),rows in summaries.items() if (c,d,h)==(cohort,k,side)]
    train, held = people("train"), people("heldOut")
    def quantiles(rows):
        return np.nanquantile(np.concatenate(rows), [.1,.5,.9], axis=0)
    # Each resampled participant contributes all their eligible cycles.
    draws = np.random.default_rng(4271).integers(len(train), size=(400,len(held)))
    bands = np.quantile([quantiles([train[i] for i in draw]) for draw in draws], [.025,.975],axis=0)
    return dict(train=sum(map(len,train)), held=sum(map(len,held)), people=[len(train),len(held)],
                training=quantiles(train).round(4).tolist(), observed=quantiles(held).round(4).tolist(), bands=bands.round(4).tolist())


fits = [{hand:templates(samples[k,side], k) for side,hand in zip("LR",["left","right"])} for k in range(5)]
rest = [float(np.median([r[1][0,k,2]-r[1][r[0][2],k,2] for side in "LR" for r in samples[k,side]])) for k in range(5)]
checks = [{hand:validation(k,side) for side,hand in zip("LR",["left","right"])} for k in range(5)]
output.write_text(json.dumps(dict(citation="Feit, Weir & Oulasvirta, CHI 2016, doi:10.1145/2858036.2858233",
    license="CC BY-NC 4.0", split=split, donors=donors, restHeight=rest, phases=PHASES,
    strokes=fits, validation=checks), allow_nan=False, separators=(",",":"))+"\n")
