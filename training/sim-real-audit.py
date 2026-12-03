"""Measure contact-scale motion. Keep source records and all per-person intermediates private."""

import argparse
from collections import defaultdict
from importlib import import_module
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy import signal

FS = 200
G = 9.80665
OFFSETS = np.arange(-40, 41)


def verified(root, name, manifest):
    path = root / name
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != manifest[name]:
            raise ValueError(f"input differs from v3 manifest: {name}")
    return path


def pulse(windows):
    """Same 405 ms event windows and offline analysis filter for all 200 Hz streams."""
    filtered = signal.sosfiltfilt(signal.butter(2, (10, 85), fs=FS, btype="bandpass", output="sos"),
                                  windows, axis=1)
    magnitude = np.linalg.norm(filtered, axis=-1)
    close = np.abs(OFFSETS) <= 5
    peak = magnitude[:, close].max(1)
    pre = np.sqrt(np.mean(magnitude[:, (OFFSETS >= -18) & (OFFSETS < -5)] ** 2, axis=1))
    # A 15 ms RMS envelope suppresses spurious single-sample crossings between cycles.
    envelope = np.sqrt((magnitude[:, :-2]**2 + magnitude[:, 1:-1]**2 + magnitude[:, 2:]**2) / 3)
    center = np.flatnonzero(close[1:-1])[0] + np.argmax(envelope[:, close[1:-1]], axis=1)
    tail = envelope[np.arange(len(center))[:, None], center[:, None] + np.arange(13)]
    crossed = tail[:, 1:] <= tail[:, :1] / np.e
    # Keep right-censored trials in this restricted time, rather than reporting
    # deceptively fast decay by dropping the trials that do not return to baseline.
    decay = np.where(crossed.any(1), crossed.argmax(1) + 1, 12) * 5
    f, p = signal.periodogram(windows[:, 24:57], fs=FS, axis=1, window="hann",
                              scaling="density", detrend="constant", nfft=128)
    bins = lambda lo, hi: p[:, (f >= lo) & (f < hi)].sum(1) * (f[1] - f[0])
    low, high = bins(10, 35), bins(35, 90)
    _, native_psd = signal.periodogram(windows[:, 24:57], fs=FS, axis=1, window="hann",
                                       scaling="density", detrend="constant")
    return {
        "peak_g": peak, "approach_g": pre, "decay_ms": decay,
        "decay_censored": ~crossed.any(1),
        "hf_fraction": high.sum(1) / (high + low).sum(1),
        **{f"psd_{axis}": high[:, j] / 55 for j, axis in enumerate("xyz")},
        **{f"spectrum_{k:02}_{axis}": native_psd[:, k, j]
           for k in range(1, native_psd.shape[1]) for j, axis in enumerate("xyz")},
    }


def narrow_power(windows):
    """Fixed index board response near the band reported by FingeRing."""
    f, p = signal.periodogram(windows[:, 24:57], fs=FS, axis=1, window="hann",
                              nfft=128, scaling="density")
    return p[:, (f >= 80) & (f < 95)].sum(axis=(1, 2)) * (f[1] - f[0])


def proximal_coupling(windows, digits):
    """Median of four non-actors' RMS / acting board RMS, for an isolated index tap."""
    selected = windows[digits == 1, :, :, :3]
    if not len(selected):
        return []
    bp = signal.sosfiltfilt(signal.butter(2, (10, 85), fs=FS, btype="bandpass", output="sos"),
                            selected, axis=1)
    rms = np.sqrt(np.mean((bp[:, 36:47] ** 2).sum(-1), axis=1))
    return np.median(rms[:, [0, 2, 3, 4]], axis=1) / rms[:, 1]


def areas(people):
    """Median of participant medians, pointwise 95% participant bootstrap."""
    keys = sorted(set.union(*(set(p) for p in people)))
    result = {}
    for key in keys:
        measured = np.array([p[key] for p in people if key in p and np.isfinite(p[key])])
        if not len(measured):
            continue
        rng = np.random.default_rng(20261202)
        draws = rng.choice(measured, (5000, len(measured)))
        result[key] = [float(np.median(measured)), *np.percentile(np.median(draws, 1), [2.5, 97.5]),
                       len(measured)]
    return result


def twin_profiles(root, manifest):
    split = json.loads(verified(root, "examples/splits.json", manifest).read_text())
    people, taps, eligible, idle_seconds = [], 0, 0, 0
    for person in split["test"]:
        session = f"{person}-0.npz"
        row = defaultdict(list)
        with (np.load(verified(root, "joint/dense/" + session, manifest)) as dense,
              np.load(verified(root, "examples/" + session, manifest)) as examples):
            if str(examples["profile"]) != "LSM6DS3TR-C":
                raise ValueError("expected the common Rev-A mount")
            press = examples["all_press"]
            query = press[press >= .5 * examples["duration"] + .1]
            iki = np.diff(query)
            row["iki_ms"].append(1000 * iki[(iki > 0) & (iki <= 5)])
            for h in range(2):
                time = dense[f"time{h}"]
                raw = dense[f"raw{h}"]
                valid = dense[f"valid{h}"]
                quiet = dense[f"quiet{h}"] & valid
                truth = (examples["kind"] == 0) & (examples["hand"] == h)
                presses = examples["time"][truth]
                later = presses >= .5 * examples["duration"] + .1
                labelled = examples["finger"][truth]
                # Exclude another contact on this hand inside the feature window, not
                # the full filter padding (which would preferentially drop fluent typing).
                separation = np.minimum(np.diff(presses, prepend=-np.inf),
                                        np.diff(presses, append=np.inf))
                pick = later & (separation >= .1)
                taps += int(later.sum())
                idx = np.searchsorted(time, presses[pick])
                idx = np.clip(idx, 1, len(time) - 1)
                idx -= (presses[pick] - time[idx - 1] < time[idx] - presses[pick]).astype(int)
                endpoints = idx[:, None] + OFFSETS
                ok = (endpoints[:, 0] >= 0) & (endpoints[:, -1] < len(time))
                endpoints, digits = endpoints[ok], labelled[pick][ok]
                ok = np.all(valid[endpoints], axis=1) & (np.diff(time[endpoints], axis=1) < .006).all(1)
                endpoints, digits = endpoints[ok], digits[ok]
                eligible += len(digits)
                if len(digits):
                    windows = raw[endpoints].astype(float) * np.array([.000122]*3 + [.035]*3)
                    for site, w in (("actor", windows[np.arange(len(digits)), :, digits]),
                                    ("dorsal", windows[:, :, 5]),
                                    ("index", windows[digits == 1, :, 1])):
                        if not len(w):
                            continue
                        for k, v in pulse(w[:, :, :3]).items():
                            row[f"{site}_{k}"].append(v)
                        row[f"{site}_gyro95"].append(np.percentile(
                            np.linalg.norm(w[:, 20:36, 3:], axis=-1), 95, axis=1))
                    row["index_coupling"].append(proximal_coupling(windows, digits))
                    power = narrow_power(windows[:, :, 1, :3])
                    for own, tag in ((True, "self"), (False, "other")):
                        row[f"90_{tag}"].append(power[(digits == 1) == own])
                # Optical quiet is a worn-hand proxy, not a sensor noise measurement.
                late_quiet = quiet & (time >= .5 * examples["duration"] + .1)
                near = np.searchsorted(press, time)
                nearest = np.minimum(abs(time - press[np.maximum(near-1, 0)]),
                                     abs(time - press[np.minimum(near, len(press)-1)]))
                mask = late_quiet & (nearest > .25)
                consecutive = np.flatnonzero(mask[1:] & mask[:-1] & (np.diff(time) < .006))
                idle_seconds += len(consecutive) / FS
                if len(consecutive):
                    delta = (raw[consecutive+1, 5].astype(float) - raw[consecutive, 5])
                    # Adjacent-difference RMS divided by sqrt(2), over all three axes.
                    row["quiet_diff_g"].append([np.sqrt(np.mean(delta[:, :3]**2) / 2) * .000122])
                    row["quiet_diff_dps"].append([np.sqrt(np.mean(delta[:, 3:]**2) / 2) * .035])
        med = {k:(np.mean if k.endswith("censored") else np.median)(np.concatenate(v)) for k,v in row.items()
               if v and any(len(x) for x in v)}
        if "90_self" in med and "90_other" in med:
            med["index_self_other_db"] = 10 * np.log10(med["90_self"] / med["90_other"])
        people.append(med)
    return {"people": len(people), "later_annotated": taps, "isolated_supported": eligible,
            "quiet_hand_seconds": idle_seconds, "metrics": areas(people)}


def tapid_profiles(folder, rate=1266):
    people, taps = [], 0
    for path in sorted(folder.glob("*.npz")):
        with np.load(path) as a:
            raw, peaks, finger, sessions = a["data"], a["peaks"], a["labels"], a["sessions"]
        scales = np.median(np.linalg.norm(raw[:, :, ::100].astype(float), axis=1), axis=1)
        # Released arrays are integer counts. Each band has measurable gravity.
        # This supplies an approximate g/count, not a factory calibration.
        to_g = raw.astype(float) / scales[:, None, None]
        from math import gcd
        g = gcd(rate, FS)
        samples = signal.resample_poly(to_g, FS//g, rate//g, axis=-1).transpose(2, 0, 1)
        separation = np.minimum(np.diff(peaks.astype(float), prepend=-np.inf),
                                np.diff(peaks.astype(float), append=np.inf)) / rate
        centers = np.rint(peaks * FS / rate).astype(int)
        keep = (finger < 10) & (separation >= .1) & (centers >= 40) & (centers + 40 < len(samples))
        # A session change is also a discontinuity in this concatenated release.
        for i in np.flatnonzero(np.diff(sessions)):
            keep[i:i+2] = False
        w = samples[centers[keep, None] + OFFSETS]
        taps += len(w)
        # The four simultaneous channels are different locations on the same wrist.
        # Summarize within-device first; they are not independent participants.
        sensors = [pulse(w[:, :, d]) for d in range(4)]
        people.append({k:np.median([np.mean(p[k]) if k == "decay_censored" else np.median(p[k])
                                    for p in sensors]) for k in sensors[0]} |
                      {"counts_per_g": np.median(scales)})
    if len(people) != 18:
        raise ValueError(f"expected all 18 TapID participants, got {len(people)}")
    return {"people": len(people), "isolated_supported": taps, "rate": rate, "metrics": areas(people)}


def register_sensitivity(root, manifest):
    """Re-score unchanged outputs with a different assumed skin-to-key time."""
    from ownership import describe, predict
    from inference import PackedEncoder
    from recorded import embeddings, finger_windows
    score = import_module("session-score")
    source = Path(__file__).parent
    config = json.loads((source / "evidence/recorded-session/ownership-selection.json").read_text())["selected"]
    if config["method"] != "ridge":
        raise ValueError("expected frozen v3 ridge owner")
    model = PackedEncoder(verified(root, "model/encoder.bin", manifest))
    split = json.loads(verified(root, "examples/splits.json", manifest).read_text())
    trials = []
    for p in split["test"]:
        counts = np.zeros((3, 3), int)
        for mount in [0, 1]:
            with np.load(verified(root, f"examples/{p}-{mount}.npz", manifest)) as a:
                ex = dict(a)
            amp, shape = describe(ex["x"])
            owner, lead = predict(amp, shape, None, ex, 3, config["method"], config["blend"], config["strength"])
            z = embeddings(model, finger_windows(ex["x"]))
            outputs = np.full(len(z), -1)
            for (hand, d), head in score.fit_head(z, ex, 3).items():
                i = np.flatnonzero((lead >= config["margin"]) & ex["valid"] & ex["level"]
                                   & (ex["hand"] == hand) & (owner == d))
                outputs[i] = score.rank(z[i, d], head)
            late = ex["time"] >= .5 * ex["duration"] + .1
            contacts = np.flatnonzero(late & (ex["kind"] == 0))
            emissions = np.flatnonzero(late & (ex["kind"] == 1) & (outputs >= 0))
            for j, shift in enumerate((-.010, 0, .010)):
                free = np.ones(len(emissions), bool)
                for i in contacts:
                    error = np.abs(ex["time"][emissions] - ex["time"][i] - .012 - shift)
                    matches = np.flatnonzero(free & (ex["hand"][emissions] == ex["hand"][i]) & (error <= .015))
                    counts[j, 0] += ex["label"][i] >= 0
                    if len(matches):
                        best = matches[error[matches].argmin()]
                        free[best] = False
                        counts[j, 1] += outputs[emissions[best]] == ex["label"][i]
                counts[j, 2] += free.sum()
        trials.append(counts)
    total = np.sum(trials, axis=0)
    official = json.loads(verified(root, "results/integrated.json", manifest).read_text())["keys"]
    if tuple(total[1]) != (official["keys"], official["exact"], official["extra"]):
        raise ValueError(f"baseline differs from published score: {total[1]} vs {official}")
    rng = np.random.default_rng(20261202)
    draws = np.array(trials)[rng.integers(len(trials), size=(5000, len(trials)))].sum(1)
    rates = 100 * draws[:, :, 1] / draws[:, :, 0]
    return {"offset_ms": [-10, 0, 10], "mapped_exact_extras": total.tolist(),
            "rate_ci_pct": np.percentile(rates, [2.5, 97.5], axis=0).T.tolist(),
            "paired_delta_ci_pp": np.percentile(rates - rates[:, 1:2], [2.5, 97.5], axis=0).T.tolist()}


def ownership_sensitivity(root, manifest):
    """Reduce only the usable acceleration bandwidth, before extracting any windows."""
    from ownership import describe, predict

    evidence = Path(__file__).parent / "evidence/recorded-session/ownership-selection.json"
    cfg = json.loads(evidence.read_text())["selected"]
    split = json.loads(verified(root, "examples/splits.json", manifest).read_text())
    sos = signal.butter(2, 35, fs=FS, output="sos")
    steady = signal.sosfilt_zi(sos)[:, :, None, None]
    people = []
    for participant in split["test"]:
        counts = np.zeros((2,3), int)
        for mount in (0,1):
            name = f"{participant}-{mount}.npz"
            with (np.load(verified(root, "examples/" + name, manifest)) as ex0,
                  np.load(verified(root, "joint/dense/" + name, manifest)) as dense):
                annotated = ex0["kind"] == 0
                ex = {k:ex0[k][annotated] for k in ("kind","hand","valid","label","finger","time")}
                ex["duration"] = float(ex0["duration"])
                baseline = ex0["x"][annotated]
                limited = baseline.copy()
                for h in range(2):
                    raw = dense[f"raw{h}"]
                    time = dense[f"time{h}"]
                    acc = raw[..., :3].astype(float)
                    # The optical exporter omits frames across gaps. Never filter
                    # across a time jump. DC initialization preserves gravity.
                    cuts = np.r_[0,np.flatnonzero(np.diff(time) > .006) + 1,len(time)]
                    for lo,hi in zip(cuts[:-1],cuts[1:]):
                        acc[lo:hi], _ = signal.sosfilt(sos, acc[lo:hi], axis=0, zi=steady*acc[lo])
                    i = np.flatnonzero(ex["valid"] & (ex["hand"] == h))
                    end = np.searchsorted(time, ex["time"][i] + .012, side="right") - 1
                    ix = end[:, None] + np.arange(-15,1)
                    np.testing.assert_array_equal(raw[ix], baseline[i])
                    limited[i, ..., :3] = np.rint(acc[ix]).clip(-32768,32767).astype("<i2")
                query = (ex["label"] >= 0) & (ex["time"] >= .5*ex["duration"]+.1)
                for j, w in enumerate((baseline, limited)):
                    amplitude, shape = describe(w)
                    owner, lead = predict(amplitude, shape, None, ex, 3, cfg["method"],
                                          cfg["blend"], cfg["strength"])
                    accepted = query & ex["valid"] & (lead >= cfg["margin"])
                    counts[j] += [query.sum(), (accepted & (owner == ex["finger"])).sum(), accepted.sum()]
        people.append(counts)
    total = np.sum(people,axis=0)
    official = json.loads(verified(root,"results/integrated.json",manifest).read_text())
    if total[0,1] != official["correctOwners"][1] or total[0,0] != official["keys"]["keys"]:
        raise ValueError(f"baseline differs from published ownership: {total[0]}")
    draws = np.array(people)[np.random.default_rng(20261202).integers(6,size=(5000,6))].sum(1)
    rates = 100*draws[:,:,1]/draws[:,:,0]
    return {"mapped_correct_accepted":total.tolist(), "cutoff_hz":35,
            "rate_ci_pct":np.percentile(rates,[2.5,97.5],axis=0).T.tolist(),
            "paired_delta_ci_pp":np.percentile(rates[:,1]-rates[:,0],[2.5,97.5]).tolist()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("twin", "tapid", "tapid-nominal", "registration", "ownership"))
    parser.add_argument("--v3", type=Path, default=Path("/v3"))
    parser.add_argument("--physical", type=Path, default=Path("/physical"))
    opts = parser.parse_args()
    files = json.loads((opts.v3 / "MANIFEST.json").read_text())["files"]
    if opts.task == "twin":
        result = twin_profiles(opts.v3, files)
    elif opts.task.startswith("tapid"):
        result = tapid_profiles(opts.physical / "tapid", 1344 if opts.task.endswith("nominal") else 1266)
    elif opts.task == "registration":
        result = register_sensitivity(opts.v3, files)
    else:
        result = ownership_sensitivity(opts.v3, files)
    print(json.dumps(result, indent=2, allow_nan=False))
