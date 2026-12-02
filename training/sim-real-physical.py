"""Physical comparators for the v3 audit. Source files live on the private volume."""

import argparse
from collections import defaultdict
from importlib import import_module
import io
import json
from pathlib import Path
import zipfile

import numpy as np
from scipy import signal

audit = import_module("sim-real-audit")


def sens3(root):
    results = defaultdict(list)
    n_taps = 0
    for path in sorted((root / "sens3").rglob("forces.csv")):
        accel = np.loadtxt(path.with_name("accelerations.csv"), delimiter=",")
        force = np.loadtxt(path, delimiter=",")[:, 2]
        if len(force) != len(accel):
            raise ValueError(f"{path}: force and acceleration length differ")
        fs = 10000
        z = np.abs(force - np.median(force[:250]))
        smoothed = signal.sosfiltfilt(signal.butter(2, 120, fs=fs, output="sos"), z)
        peaks, _ = signal.find_peaks(smoothed, height=.12, prominence=.10, distance=int(.25*fs))
        anchors = []
        for peak in peaks:
            preceding = np.flatnonzero(smoothed[max(0, peak-2500):peak] <= .05)
            if len(preceding):
                anchors.append(max(0, peak-2500) + preceding[-1] + 1)
        if len(anchors) != 6:
            raise ValueError(f"{path}: found {len(anchors)} distinct contacts; expected 6")
        reduced = signal.resample_poly(accel, 1, 50, axis=0)
        centers = np.rint(np.array(anchors)/50).astype(int)
        ix = centers[:,None] + audit.OFFSETS
        if ix.min() < 0 or ix.max() >= len(reduced):
            raise ValueError(f"{path}: incomplete contact window")
        metrics = audit.pulse(reduced[ix])
        metrics["force_peak_n"] = smoothed[peaks]
        # Native bandwidth control. Do not alias the >100 Hz energy into Rev-A.
        original = accel[np.array(anchors)[:,None] + np.arange(-800, 801)]
        f, p = signal.periodogram(original, fs=fs, axis=1, window="hann", detrend="constant")
        metrics["power_above_100_fraction"] = (p[:, (f>=100) & (f<500)].sum((1,2))
                                                / p[:, (f>=10) & (f<500)].sum((1,2)))
        # Native acceleration peak uses the same event search, but at 10–500 Hz.
        bp = signal.sosfiltfilt(signal.butter(2, (10,500), fs=fs, btype="bandpass", output="sos"),
                                accel, axis=0)
        metrics["native_peak_g"] = np.linalg.norm(bp[np.array(anchors)[:,None]+np.arange(-250,251)],
                                                   axis=2).max(1)
        n_taps += len(anchors)
        material = path.relative_to(root / "sens3").parts[0]
        for name, val in metrics.items():
            for force_group, selection in (("all", slice(None)), ("light", slice(3)), ("strong", slice(3,6))):
                results[material, force_group, name].append(float(np.median(val[selection])))
    if n_taps != 24:
        raise ValueError(f"expected 24 source taps, got {n_taps}")
    return {"people": 2, "taps": n_taps,
            "metrics": {"/".join(key): [np.mean(v), min(v), max(v)]
                        for key, v in results.items()}}


def skinsource(root):
    # Source geometry: face-normal index-pad input 7. These are one-based
    # locations from the authors' maps. The local tangent axes are not aligned.
    pads = np.load(root / "skinsource/pad-inputs.npy")
    if pads.shape != (4,5,522,72,3):
        raise ValueError("unexpected impulse-response array")
    sites = np.array([42, 33, 24, 15, 6, 26, 28, 29]) - 1
    resampled = signal.resample_poly(pads[:, 1, :, :, :][:, :, sites], 2, 13, axis=1)
    filt = signal.sosfiltfilt(signal.butter(2, (10,85), fs=200, btype="bandpass", output="sos"),
                              resampled, axis=1)
    # Authors' Fig. 1C places the stimulus at ~0.05 s. Each actor uses its
    # own local maximum in the first 100 ms as the comparison center.
    actor = np.linalg.norm(filt[:, :20, 1], axis=2).argmax(1)
    ix = actor[:, None] + np.arange(-4,7)
    if ix.min() < 0:
        raise ValueError("edge-truncated impulse")
    rms = np.sqrt(np.mean((filt[np.arange(4)[:,None], ix] ** 2).sum(-1), axis=1))
    ratio = rms / rms[:,1:2]
    # All five input impulses were normalized to unit force. The power ratio
    # of the fixed index output is a mechanical transfer ratio only.
    f, p = signal.periodogram(pads[:, :, :, 32, :], fs=1300, axis=2, window="boxcar",
                              scaling="density", detrend="constant")
    band = p[:, :, (f >= 80) & (f < 95), :].sum((2,3))
    contrast = 10*np.log10(band[:,1] / np.median(band[:,[0,2,3,4]],axis=1))
    return {"people": 4, "metrics": audit.areas([
        {"other4_actor":np.median(row[[0,2,3,4]]), "dorsal_actor":row[5],
         "proximal_distal":1/np.mean(row[6:]), "index_self_other_db":db}
        for row,db in zip(ratio,contrast)])}


def slow_motion(values, fs):
    """Pool 1–8 Hz samples, excluding both ends of each contiguous segment."""
    filtered = signal.sosfiltfilt(signal.butter(2,(1,8), fs=fs, btype="bandpass", output="sos"),
                                  values, axis=0)
    return np.linalg.norm(filtered[5:-5], axis=1)


def slow_spectra(blocks, key):
    """Weight Welch windows equally inside each wearer; never cross recording gaps."""
    psd = np.zeros((21,3))
    total = 0
    for values in blocks:
        _, spectrum = signal.welch(values,fs=20,axis=0,nperseg=40,noverlap=20,
                                   detrend="constant",window="hann",scaling="density")
        n = 1 + (len(values)-40)//20
        psd += spectrum*n
        total += n
    return {f"{key}_spectrum_{k:02}_{axis}":psd[k,j]/total
            for k in range(1,21) for j,axis in enumerate("xyz")}


def reference_motion(v3, manifest):
    people = json.loads(audit.verified(v3, "examples/splits.json", manifest).read_text())["test"]
    obs = []
    for person in people:
        name = f"{person}-0.npz"
        with (np.load(audit.verified(v3,"examples/" + name,manifest)) as ex,
              np.load(audit.verified(v3,"joint/dense/" + name,manifest)) as d):
            t, valid, raw = d["time1"], d["valid1"], d["raw1"][:,5].astype(float)
            p = ex["all_press"]
            idx = np.searchsorted(p, t)
            nearest = np.minimum(abs(t - p[np.maximum(idx-1,0)]), abs(t-p[np.minimum(idx,len(p)-1)]))
            right = valid & (t >= .5*ex["duration"]+.1) & (nearest < .5)
            right[1:] &= np.diff(t) < .006
            blocks = np.flatnonzero(np.diff(np.r_[False,right,False])).reshape(-1,2)
            vals = defaultdict(list)
            for lo, hi in blocks:
                if hi-lo < 400:
                    continue
                sub = signal.resample_poly(raw[lo:hi],1,10,axis=0)
                vals["accel_g"].append(sub[:,:3]*.000122)
                vals["gyro_dps"].append(sub[:,3:]*.035)
            summary = {}
            for k, blocks in vals.items():
                summary[k] = np.percentile(np.concatenate([slow_motion(b,20) for b in blocks]),95)
                summary.update(slow_spectra(blocks,k))
            obs.append(summary)
    return audit.areas(obs)


def wisdm(root, v3, manifest):
    summaries = defaultdict(dict)
    rows = defaultdict(int)
    with zipfile.ZipFile(root / "wisdm/archive.zip") as outer:
        with zipfile.ZipFile(io.BytesIO(outer.read("wisdm-dataset.zip"))) as z:
            for sensor, key, scale in (("accel","accel_g",1/audit.G),("gyro","gyro_dps",180/np.pi)):
                for path in sorted(z.namelist()):
                    if not path.startswith(f"wisdm-dataset/raw/watch/{sensor}/data_") or not path.endswith(".txt"):
                        continue
                    person = Path(path).name.split("_")[1]
                    with z.open(path) as f:
                        vals = np.array([np.fromstring(line.strip().rstrip(b";").split(b",",2)[2].decode(),
                                                       sep=",") for line in f if b",F," in line])
                    if len(vals) < 40:
                        continue
                    t = (vals[:,0]-vals[0,0])*1e-9
                    borders = np.r_[0,np.flatnonzero((np.diff(t) <= 0) | (np.diff(t) > .125))+1,len(t)]
                    chunks = []
                    for lo, hi in zip(borders[:-1],borders[1:]):
                        if t[hi-1]-t[lo] < 2:
                            continue
                        grid = np.arange(t[lo],t[hi-1],.05)
                        xyz = np.stack([np.interp(grid,t[lo:hi],vals[lo:hi,i]) for i in [1,2,3]],axis=1)
                        chunks.append(xyz*scale)
                    if chunks:
                        valid = np.concatenate([slow_motion(b,20) for b in chunks])
                        rows[key] += len(valid)
                        summaries[person][key] = np.percentile(valid,95)
                        summaries[person].update(slow_spectra(chunks,key))
    return {"physical":audit.areas(list(summaries.values())), "twin":reference_motion(v3, manifest),
            "physical_samples":dict(rows), "physical_unique_people":len(summaries)}


def palm(root):
    rows, total, excluded = [], 0, 0
    for path in sorted((root/"palm").glob("*/imu_data.csv")):
        imu = np.loadtxt(path, delimiter=",", skiprows=1)
        events = np.loadtxt(path.with_name("voltage_touch.csv"), delimiter=",", skiprows=1)
        inside = (events[:,0] >= imu[0,0]) & (events[:,0] <= imu[-1,0]) & (events[:,1] == 1)
        if inside.mean() < .95:
            excluded += 1
            continue
        times = events[inside,0]
        total += len(times)
        iki = np.diff(times)
        rows.append({"touch_interval_ms":np.median(iki[(iki>0) & (iki<=5)])*1000,
                     "samples_per_second": (len(imu)-1) / np.ptp(imu[:,0]),
                     "arrival_period_p10_ms": np.percentile(np.diff(imu[:,0]),10)*1000,
                     "arrival_period_p90_ms": np.percentile(np.diff(imu[:,0]),90)*1000})
    # Participant identities are not disclosed. A six-session range is not a six-person CI.
    return {"valid_sessions":len(rows), "excluded_sessions":excluded, "touches":total,
            "metrics":{k:[np.median([r[k] for r in rows]), min(r[k] for r in rows), max(r[k] for r in rows)]
                       for k in rows[0]}}


def spectra(root):
    def read(name):
        return json.loads((root / "aggregates" / (name+".json")).read_text())

    def columns(table, prefix, n):
        return {axis:[float(f"{table[f'{prefix}spectrum_{k:02}_{axis}'][0]:.6g}") for k in range(1,n+1)]
                for axis in "xyz"}

    twin = read("twin")["metrics"]
    real = read("sens3")["metrics"]
    wrist = read("wisdm")
    return {
        "description":"Cohort median per-axis one-sided power spectral densities. Native axes are not registered across instruments.",
        "contact_acceleration_g2_per_hz":{
            "hz":[round(k*200/33,4) for k in range(1,17)],
            "sensors":{
                "sens3_wood_nail":columns(real,"wood/all/",16), "sens3_metal_nail":columns(real,"metal/all/",16),
                "replay_index":columns(twin,"index_",16), "tapid_wrist":columns(read("tapid")["metrics"],"",16),
                "replay_dorsal":columns(twin,"dorsal_",16),
            }
        },
        "continuous_typing":{
            "hz":[k/2 for k in range(1,21)],
            "acceleration_g2_per_hz":{k:columns(wrist[k],"accel_g_",20) for k in ("physical","twin")},
            "gyro_dps2_per_hz":{k:columns(wrist[k],"gyro_dps_",20) for k in ("physical","twin")},
        }
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task",choices=("sens3","wisdm","skinsource","palm","spectra"))
    p.add_argument("--physical",type=Path,default=Path("/physical"))
    p.add_argument("--v3",type=Path,default=Path("/v3"))
    args = p.parse_args()
    if args.task == "wisdm":
        metrics = wisdm(args.physical,args.v3,json.loads((args.v3/"MANIFEST.json").read_text())["files"])
    else:
        metrics = {"sens3":sens3,"skinsource":skinsource,"palm":palm,"spectra":spectra}[args.task](args.physical)
    print(json.dumps(metrics,indent=2,allow_nan=False))
