"""Reproduce the lane U research checks: modal run training/review-lane-u.py."""

import hashlib
import io
import itertools
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

import modal


J, K, E, I, FIX = "5151f93070bd", "4598cdb19b8b", "f843b2989b85", "99734c517c6d", "8f97c70dfc6b"
V3 = Path("/v3")
APP = modal.App("ik-lane-u-score")
IMAGE = modal.Image.debian_slim(python_version="3.12").pip_install("numpy==1.26.4", "pandas==2.2.3")
IMAGE = IMAGE.env({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
VOLUME = modal.Volume.from_name("ik-recorded-sessions-v3").read_only()


def sources():
    """Ship pinned code and archived summaries, never a checkout or local capture."""
    paths = {
        J: ["training/ladder/evaluate.py", "training/ladder/poses.py", "training/ladder/reach.py",
            "training/ladder/evidence/results.json"],
        K: ["training/hardware-sweep/results.json", "training/hardware-sweep/render.py",
            "training/hardware-sweep/prepare.py"],
        I: ["training/key-identity/" + x + ".py" for x in ("features", "experiment", "metric", "discriminative")]
           + ["training/key-identity/results.json"],
        E: ["training/joint/" + x + ".py" for x in ("evaluate", "runtime", "score", "data", "latency", "stream")]
           + ["training/" + x + ".py" for x in ("session-score", "captures", "inference", "recorded")]
           + ["training/joint/results.json"],
        FIX: ["twin/profiles/" + x + ".json" for x in ("lsm6ds3tr-c", "lsm6dsv16x", "lsm6dsv80x", "bmi270")]
             + ["twin/mocap/" + x + ".py" for x in ("cycles", "recordings", "build-sessions")],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for rev, files in paths.items():
            for name in files:
                z.writestr(name, subprocess.check_output(["jj", "file", "show", "-r", rev, name]))
    return buffer.getvalue()


def unpack(blob):
    root = Path(tempfile.mkdtemp())
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        z.extractall(root)
    return root


def json_at(path):
    return json.loads(path.read_bytes())


def module(path):
    return SimpleNamespace(**runpy.run_path(str(path)))


def resamples():
    import numpy as np
    return np.eye(6, dtype=np.int16)[list(itertools.product(range(6), repeat=6)), :].sum(axis=1)


def estimate(point, draws):
    import numpy as np
    return [float(point), *np.quantile(draws, [.025, .975]).tolist()]


def fraction(num, den, weights):
    import numpy as np
    num, den = np.asarray(num), np.asarray(den)
    return estimate(100 * num.sum() / den.sum(), 100 * (weights @ num) / (weights @ den))


def ladder_contrasts(report, people, weights):
    import numpy as np
    rows = [report["test"][k]["common_support_and_input"]["3"]["people"] for k in report["rungs"]]
    den = np.array([rows[0][p]["eligible"] for p in people])
    assert all([r[p]["eligible"] for p in people] == den.tolist() for r in rows)
    exact = np.array([[r[p]["exact"] for p in people] for r in rows])
    drops = exact[:-1] - exact[1:]
    return {
        "matched_pp": [fraction(v, den, weights) for v in exact],
        "R1_R2_minus_R2_R3_pp": fraction(drops[0] - drops[1], den, weights),
        "R1_R2_minus_other_drops_pp": [fraction(drops[0] - x, den, weights) for x in drops[1:]],
    }


def design_contrasts(report, people, weights):
    import numpy as np
    configs = report["configurations"]
    names = sorted(configs)
    base = names.index(report["protocol"]["base"])
    bmi = names.index("bmi270_middle_dorsum_200")
    bmi_fixed = names.index("bmi270_proximal_dorsum_200")
    mid = names.index("lsm6ds3tr-c_middle_dorsum_208")
    fields = report["protocol"]["countFields"]
    counts = np.array([[np.sum([s["test"]["participant"][p] for s in configs[k]["seeds"].values()], axis=0)
                        for k in names] for p in people])
    mapped = counts[:, :, fields.index("mapped")]
    assert np.all(mapped == mapped[:, :1])
    den = mapped[:, 0]
    exact = counts[:, :, fields.index("exact")]
    delta = exact - exact[:, base, None]
    points = 100 * delta.sum(0) / den.sum()
    boot = 100 * (weights @ delta) / (weights @ den)[:, None]
    # One shared subject draw across the whole family. Standardize using the
    # estimated SD for each contrast, not the variance of 3,162 independent taps.
    sd = boot.std(0)
    varied = sd > 1e-8
    critical = np.quantile(np.abs((boot[:, varied] - points[varied]) / sd[varied]).max(1), .95)
    lo, hi = points - critical * sd, points + critical * sd
    native = np.array([configs[k]["rate"] in (200, 208, 240) for k in names])
    pairs = report["pairedDesignEffectsBalanced"]["dorsumMinusWrist"]["pairs"]
    site = np.mean([exact[:, names.index(a)] - exact[:, names.index(b)] for a, b in pairs], axis=0)
    flips = np.array(list(itertools.product((-1, 1), repeat=6)))
    def sign_p(x):
        return float(np.mean(abs(flips @ x) >= abs(x.sum()) - 1e-9))
    return {
        "n_designs": len(names), "seed_cells": len(configs[names[0]]["seeds"]),
        "dorsum_minus_wrist_pp": fraction(site, den, weights),
        "dorsum_sign_flip_p": sign_p(site), "people_favoring_dorsum": int((site > 0).sum()),
        "bmi_minus_reference_pp": estimate(points[bmi], boot[:, bmi]),
        "bmi_minus_reference_90": np.quantile(boot[:, bmi], [.05, .95]).tolist(),
        "bmi_only_fixed_site_pp": estimate(points[bmi_fixed], boot[:, bmi_fixed]),
        "maximum_critical_95": float(critical),
        "bmi_simultaneous_95": [float(lo[bmi]), float(hi[bmi])],
        "revA_middle_simultaneous_95": [float(lo[mid]), float(hi[mid])],
        "revA_middle_unadjusted_pp": estimate(points[mid], boot[:, mid]),
        "all_71_above_below": [int((lo > 0).sum()), int((hi < 0).sum())],
        "native_23_above_below_using_full_band": [int((native & (lo > 0)).sum()), int((native & (hi < 0)).sum())],
        "bmi_sign_flip_p": sign_p(delta[:, bmi]), "permutation_minimum_two_sided_p": 2/64,
    }


def transcript_distance(reference, outputs, back):
    """Apply Backspace, then return edit distance; pool before normalizing."""
    typed = []
    for k in outputs:
        if k != back:
            typed.append(k)
        elif typed:
            typed.pop()
    previous = list(range(len(typed)+1))
    for i, a in enumerate(reference, 1):
        current = [i]
        for j, b in enumerate(typed, 1):
            current.append(min(current[-1]+1, previous[j]+1, previous[j-1]+int(a != b)))
        previous = current
    return previous[-1]


def clean_scores(root, people, weights):
    import numpy as np
    train = root / "training"
    sys.path[:0] = [str(train / "joint"), str(train / "key-identity"), str(train)]
    joint = module(train / "joint/evaluate.py")
    import experiment as oracle
    import metric

    layout = json_at(V3 / "joint/examples/layout.json")
    model = joint.Int8Joint(V3 / "model/joint.bin")
    cfg = (6., True, .85, .04)
    # Each row has N, elapsed wall time, C, M. Both hands share one clock.
    stream_rows, oracle_rows = [], []
    edits = {k: [] for k in ("E", "I")}
    missing_by_person, missing_non_bmi = [], []
    uncorrectable = strict_accepted = strict_hands = 0
    back = next(i for i, label in enumerate(layout) if label["key"] == "Backspace")
    for p in people:
        total, distance = np.zeros(4), 0
        missing_person = 0
        non_bmi = np.zeros(2, dtype=int)
        for mount in (0, 1):
            name = f"{p}-{mount}.npz"
            example = V3 / "joint/examples" / name
            with np.load(example) as f:
                ex = dict(f)
            end = float(ex["duration"])
            start = end/2 + .1
            heads = joint.personal(model, ex, layout, 3)
            enabled = joint.support_indices(ex, 3)
            uncorrectable += int(not any(key == back for _, key in enabled))
            targets = (ex["kind"] == 0) & (ex["time"] >= start) & (ex["label"] >= 0)
            missing = sum((int(h), int(k)) not in enabled for h, k in zip(ex["hand"][targets], ex["label"][targets]))
            missing_person += missing
            if str(ex["profile"]) != "BMI270":
                non_bmi += [missing, targets.sum()]
            with np.load(V3 / "examples" / name) as release:
                # session-segments writes JSON null on success, otherwise the fit error.
                fits = json.loads(str(release["calibration"]))
                strict_hands += len(fits)
                strict_accepted += sum(fit[1] is None for fit in fits)  # 1/3/5-shot order
            outputs = []
            for h, stream in enumerate(joint.load_streams(V3 / "joint/dense" / name, example)):
                encoded = joint.encoded_stream(model, stream, h, end/2)
                if encoded is not None:
                    outputs.extend(v for _, v in joint.emitted(encoded, h, heads, [cfg]))
            emissions = joint.pool_events(outputs)
            c, n, m, _ = joint.quick_counts(ex, emissions)
            times, _, keys, _ = emissions
            order = np.argsort(times, kind="stable")
            targets_by_time = ex["label"][targets][np.argsort(ex["time"][targets], kind="stable")]
            distance += transcript_distance(targets_by_time, keys[order[times[order] >= start]], back)
            total += [n, end - start, c, m]
        stream_rows.append(total)
        edits["E"].append(distance)
        missing_by_person.append(missing_person)
        missing_non_bmi.append(non_bmi)

    identity = metric.load(V3 / "model/identity.npz")
    test = oracle.subset(oracle.records(V3/"examples", V3/"history", "test", 200), "reach", False)
    preds = oracle.record_predictions(identity, metric, test, [identity.encode(r["x"]) for r in test], "shrink", 3)
    for p, (_, seconds, _, _) in zip(people, stream_rows):
        row = oracle.counts(preds, 0, preds["participant"] == p)
        oracle_rows.append([row["mapped"], seconds, row["exact"], row["exact"] + row["wrong"] + row["negativeEmits"]])
        distance = 0
        for r in (r for r in test if r["participant"] == p):
            # The frozen array groups hands. Reconstruct one two-hand transcript by time.
            rows = (preds["participant"] == p) & (preds["mount"] == r["mount"])
            ref, emitted = preds["target"][rows], np.where(preds["confidence"][rows] >= 0, preds["pred"][rows], -1)
            np.testing.assert_array_equal(ref, r["label"][r["later"]])
            order = np.argsort(r["time"][r["later"]], kind="stable")
            ref, emitted = ref[order], emitted[order]
            distance += transcript_distance(ref[ref >= 0], emitted[emitted >= 0], back)
        edits["I"].append(distance)

    def summary(rows):
        def speed(totals, cost):
            n, t, c, m = np.asarray(totals).T
            return (12*n/t) * c/(n + cost*(m-c))
        draws = weights @ rows
        point = np.sum(rows, 0)
        return {"N_T_C_M": point.tolist(), "wpm_by_delete_cost": {
            str(k): estimate(speed(point, k), speed(draws, k)) for k in (0, .5, 1, 2, 4)
        }, "offered_wpm": estimate(12*point[0]/point[1], 12*draws[:, 0]/draws[:, 1]),
            "required_offered_for20_at_cost1": 20*(point[0] + point[3] - point[2])/point[2]}
    results = {"E": summary(stream_rows), "I": summary(oracle_rows),
               "unsupported_targets": sum(missing_by_person), "mounts_without_backspace": uncorrectable,
               "strict_accepted_and_total": [strict_accepted, strict_hands],
               "unreachable_pct": fraction(missing_by_person, np.asarray(stream_rows)[:, 0], weights),
               "without_BMI_unreachable_and_total": np.sum(missing_non_bmi, axis=0).tolist(),
               "without_BMI_unreachable_pct": fraction(*np.asarray(missing_non_bmi).T, weights)}
    historic_e = json_at(train / "joint/results.json")["test"]["3"]
    historic_i = json_at(train / "key-identity/results.json")["splits"]["test"]["3"]["selective"]["participant"]
    old_e, old_i = [], []
    for p, (n, t, _, _) in zip(people, stream_rows):
        a, b = historic_e["participant/"+p], historic_i[p]
        assert n == a["keys"] == b["mapped"]
        old_e.append([n, t, a["exact"], n-a["abstain"]+a["extra"]+a["negativeKeys"]])
        old_i.append([n, t, b["exact"], b["exact"]+b["wrong"]+b["negativeEmits"]])
    results["historical_WPM"] = {k: summary(v)["wpm_by_delete_cost"]["1"] for k, v in (("E", old_e), ("I", old_i))}
    for name in edits:
        results[name]["open_loop_edit_distance"] = sum(edits[name])
        results[name]["open_loop_CER_pct"] = fraction(edits[name], np.asarray(stream_rows)[:, 0], weights)
    for k, gold_path, selector in (("E", "joint-results", "3/selected"), ("I", "identity", "3")):
        gold = json_at(V3 / f"results/{gold_path}.json")[selector]
        n, _, c, m = results[k]["N_T_C_M"]
        emissions = gold["emissions"] if k == "E" else gold["exact"] + gold["wrong"] + gold["negativeEmits"]
        assert (n, c, m) == (gold["mapped"], gold["exact"], emissions)
    return results


@APP.function(image=IMAGE, volumes={V3: VOLUME}, cpu=2, memory=4096, timeout=1200)
def core(blob: bytes):
    root = unpack(blob)
    people = json_at(V3 / "examples/splits.json")["test"]
    w = resamples()
    return {
        "v3_manifest_sha256": hashlib.sha256((V3 / "MANIFEST.json").read_bytes()).hexdigest(),
        "J": ladder_contrasts(json_at(root / "training/ladder/evidence/results.json"), people, w),
        "K": design_contrasts(json_at(root / "training/hardware-sweep/results.json"), people, w),
        "L": clean_scores(root, people, w),
    }


def inertial_control(renderer):
    """Keep arbitrary ongoing rotation in both worlds; separately perturb the actual reach."""
    import numpy as np
    t = np.arange(49) / 240
    u = (1 - np.cos(np.pi*t/.2))/2
    p = np.column_stack((4*u, 2*np.sin(t*6), 13+u))
    a = .2 + .4*np.sin(t*8)
    def axes(theta):
        x = np.stack((np.cos(theta), 0*theta, -np.sin(theta)), axis=1)
        y = np.broadcast_to([0, 1, 0], x.shape)
        return x, y, np.cross(x, y)
    def imu(path, theta):
        return renderer._board_motion(t, path, *axes(theta), np.zeros(3))[1:-1]
    original = imu(p, a)
    output = {}
    for mode, dx, theta in (("constant_offset", np.full_like(t, 19.05), a),
                            ("moving_reach", 19.05*u, a),
                            ("moving_reach_and_pitch", 19.05*u, a + np.deg2rad(10)*u)):
        shifted = p.copy()
        shifted[:, 0] += dx
        change = imu(shifted, theta) - original
        output[mode] = [float(np.linalg.norm(change[:, :3], axis=1).max()),
                        float(np.linalg.norm(change[:, 3:], axis=1).max())]
    return output


def wrist_control(renderer):
    """Move a rigid hand and articulate the wrist independently on K's 26-marker fixture."""
    import numpy as np
    t = np.arange(49) / 240
    u = (1 - np.cos(np.pi*t/.2))/2
    def pitch(vectors, angle):
        rot = np.zeros((len(t), 3, 3))
        c, s = np.cos(angle), np.sin(angle)
        rot[:, 0, 0], rot[:, 1, 1], rot[:, 2, 2], rot[:, 1, 2], rot[:, 2, 1] = 1, c, c, -s, s
        return (rot @ vectors.T).transpose(0, 2, 1)
    fingers = np.array([[x, 50+10*j, -2*j] for x in (36, 20, 0, -10, -20) for j in range(4)])
    result = {}
    for name, palm, arm in (("translation_only", 0, 0), ("hand_pitches", 10, 0), ("forearm_pitches", 0, 10)):
        pts = np.zeros((len(t), 26, 3))
        pts[:, :2] = [[15, 0, 0], [-15, 0, 0]]
        pts[:, 2:22] = pitch(fingers, np.deg2rad(palm)*u)
        pts[:, 22:24] = pitch(np.array([[16, -65, 0], [-16, -65, 0]]), np.deg2rad(arm)*u)
        pts[:, :, 0] += (19.05*u)[:, None]
        sites = [renderer.board_signals(t, pts, "proximal", site, np.zeros((6, 3)))[1:-1]
                 for site in ("dorsum", "wrist")]
        assert np.array_equal(sites[0][:, :5], sites[1][:, :5])
        result[name] = [float(np.linalg.norm(x[:, 5, 3:], axis=1).max()) for x in sites]
        result[name].append(float(np.linalg.norm((sites[0]-sites[1])[:, 5, :3], axis=1).max()))
    return result


@APP.function(image=IMAGE, volumes={V3: VOLUME}, cpu=2, memory=4096, timeout=1200)
def inertial(blob: bytes):
    import numpy as np
    root = unpack(blob)
    sys.path.insert(0, str(root / "training/key-identity"))
    import experiment
    j = module(root / "training/ladder/evaluate.py")
    def records(raw):
        result = []
        for r in raw:
            valid = r["valid"]
            result.append(j.Recording(r["participant"], r["mount"], r["hand"], r["finger"], r["label"],
                                      r["time"], r["early"], r["later"], {"R6": r["x"]},
                                      {"R6": valid}, valid, True))
        return result
    observed = list(experiment.records(V3/"examples", V3/"history", "test", 200))
    train = records(experiment.records(V3/"examples", V3/"history", "train", 200))
    test = records(observed)
    encoder = next(x for name, x in j.encoders(train, "R6") if name == "fisher")
    pop = j.population(train, [encoder.apply(r, "R6") for r in train], "R6")
    embeddings = [encoder.apply(r, "R6") for r in test]
    runs = j.score_runs(test, embeddings, "R6", pop, "translated", 3)
    people = json_at(V3 / "examples/splits.json")["test"]
    by_person = j.by_person(test, runs)
    rows = [by_person[p] for p in people]
    c, n, eligible = np.array([[v[k] for k in ("exact", "mapped", "eligible")] for v in rows]).T
    import metric
    episodic = metric.load(V3 / "model/identity.npz")
    scores = experiment.record_predictions(episodic, metric, observed, [episodic.encode(r["x"]) for r in observed], "shrink", 3)
    ref = np.array([experiment.counts(scores, 0, scores["participant"] == p)["exact"] for p in people])
    renderer = module(root / "training/hardware-sweep/render.py")
    w = resamples()
    return {"Fisher_v3_exact": int(c.sum()), "all_pp": fraction(c, n, w),
            "eligible_pp": fraction(c, eligible, w),
            "minus_fixed_episodic_all_pp": fraction(c-ref, n, w),
            "mechanics_max_g_and_dps": inertial_control(renderer),
            "wrist_fixture_dorsal_wrist_peak_dps_and_difference_g": wrist_control(renderer)}


def motion_archive():
    import shutil
    import urllib.request
    archive = Path(tempfile.mkdtemp()) / "motion.zip"
    url = "https://zenodo.org/records/4047775/files/Motion%20Capture.zip?download=1"
    with urllib.request.urlopen(url, timeout=90) as stream, archive.open("wb") as file:
        shutil.copyfileobj(stream, file, 1 << 20)
    with archive.open("rb") as file:
        assert hashlib.file_digest(file, "sha256").hexdigest() == "fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881"
    return archive


@APP.function(image=IMAGE, volumes={V3: VOLUME}, cpu=2, memory=4096, timeout=1500)
def optical(blob: bytes):
    """Counterfactual camera registration and separation of translation from rotation."""
    import numpy as np
    root = unpack(blob)
    sys.path.insert(0, str(root / "twin/mocap"))
    build = module(root / "twin/mocap/build-sessions.py")
    pose = module(root / "training/ladder/poses.py")
    j = module(root / "training/ladder/evaluate.py")
    raw = Path(tempfile.mkdtemp())
    build.build(motion_archive(), raw)
    lib = raw / "sessions-v1"
    lib_sha = hashlib.sha256((lib/"sha256.json").read_bytes()).hexdigest()
    assert lib_sha == json_at(V3 / "MANIFEST.json")["librarySha256"]
    split = json_at(V3 / "examples/splits.json")
    modes = ("world", "worldMinusOrigin", "boardRelative")
    def records(group):
        out = []
        for p in split[group]:
            time = np.fromfile(lib/p/"time.bin", "<f8")
            points = [np.memmap(lib/p/f"{s}.bin", "<f4", mode="r").reshape(-1, 16, 3) for s in "LR"]
            for mount in range(2):
                name = f"{p}-{mount}.npz"
                with np.load(V3/"examples"/name) as f, np.load(V3/"history"/name) as h:
                    press = f["kind"] == 0
                    hand, finger, y, clock = (f[k][press] for k in ("hand", "finger", "label", "time"))
                    valid_imu = h["length"][press] >= 40
                    duration = float(f["duration"])
                rows = np.searchsorted(time, clock)
                np.testing.assert_array_equal(time[rows], clock)
                offsets = pose.dorsal_offsets(2*int(p) + mount)
                x = {k: np.full((len(y), 3), np.nan, "f") for k in modes}
                for side in range(2):
                    ids = np.flatnonzero(hand == side)
                    frame = points[side][rows[ids]].astype(float)
                    origin, axis = pose.dorsal_frame(frame, offsets[side])
                    tip = frame[np.arange(len(ids)), 3+3*finger[ids]]
                    x["world"][ids] = tip
                    x["worldMinusOrigin"][ids] = tip-origin
                    x["boardRelative"][ids] = np.einsum("nij,nj->ni", axis, tip-origin)
                valid = {k: np.isfinite(a).all(1) for k, a in x.items()}
                common = valid_imu & np.logical_and.reduce(list(valid.values()))
                for k, a in x.items():
                    a[~valid[k]] = 0
                out.append(j.Recording(p, mount, hand, finger, y, clock, clock+.012 < .4*duration,
                                       clock >= .5*duration+.1, x, valid, common, True))
        return out
    train, test = records("train"), records("test")
    w, out, saved = resamples(), {}, {}
    def evaluate(k, encoder, head, offset=0, move_support=False):
        anchors = j.population(train, [encoder.apply(r, k) for r in train], k)
        z = []
        for r in test:
            values = r.x[k].copy()
            values[r.valid[k] & (r.later | (r.early & move_support)), 0] += offset
            shifted = j.Recording(**{**vars(r), "x": {k: values}})
            z.append(encoder.apply(shifted, k))
        rr = j.by_person(test, j.score_runs(test, z, k, anchors, head, 3, common=True))
        c, n = np.array([[rr[p][f] for f in ("exact", "eligible")] for p in split["test"]]).T
        return c, n
    for k in modes:
        # A common architecture isolates removal of the origin from rotating axes.
        enc = next(e for n, e in j.encoders(train, k) if n == "shrinkage_lda")
        c, n = evaluate(k, enc, "translated")
        out[k] = {"exact": int(c.sum()), "eligible": int(n.sum()), "pp": fraction(c, n, w)}
        saved[k] = c
    out["origin_drop_pp"] = fraction(saved["world"]-saved["worldMinusOrigin"], n, w)
    out["rotation_drop_pp"] = fraction(saved["worldMinusOrigin"]-saved["boardRelative"], n, w)
    enc = next(e for name, e in j.encoders(train, "world") if name == "nonlinear_fisher")
    original, n = evaluate("world", enc, "nearest")
    out["J_R1_locked"] = [int(original.sum()), int(n.sum()), fraction(original, n, w)]
    for dx in (-19.05, 19.05):
        for both in (False, True):
            c, n = evaluate("world", enc, "nearest", dx, both)
            out[f"{dx:g}mm_{'both' if both else 'query'}"] = [int(c.sum()), fraction(c, n, w),
                                                              fraction(c-original, n, w)]
    return out


@APP.function(image=IMAGE, volumes={V3: VOLUME}, cpu=2, memory=4096, timeout=1800)
def wrist(blob: bytes):
    """Cross die center and reference frame on K's recorded landmarks, before electronics."""
    import numpy as np
    root = unpack(blob)
    sys.path.insert(0, str(root/"twin/mocap"))
    k = module(root/"training/hardware-sweep/render.py")
    prepare = module(root/"training/hardware-sweep/prepare.py")
    reach = module(root/"training/ladder/reach.py")
    j = module(root/"training/ladder/evaluate.py")
    archive = motion_archive()
    with zipfile.ZipFile(archive) as z:
        members = {Path(n).name.split("_")[0]: n for n in z.namelist() if n.endswith("_matched.csv")}
    split = json_at(V3/"examples/splits.json")
    names = ("hand_hand", "hand_arm", "wrist_hand", "wrist_arm")  # center_axes
    records = {"train": [], "test": []}
    for group, out in records.items():
        for p in split[group]:
            with tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp)/"poses.npz"
                prepare.extract((archive, members[p], local))
                with np.load(local) as obs:
                    clock, points = obs["time"], obs["points"]
            span = np.r_[0, np.cumsum(np.diff(clock) >= .008)]
            for mount in range(2):
                with np.load(V3/"examples"/f"{p}-{mount}.npz") as f:
                    press = f["kind"] == 0
                    hand, finger, label, time = (f[n][press] for n in ("hand", "finger", "label", "time"))
                    end = float(f["duration"])
                rows = np.searchsorted(clock, time)
                np.testing.assert_array_equal(clock[rows], time)
                x = {name: np.zeros((len(rows), 179), "f") for name in names}
                valid = np.zeros(len(rows), dtype=bool)
                for side in range(2):
                    pts = points[:, side].astype(float)
                    offsets = k._mount_offsets(p, mount, side)
                    natural = [k.board_signals(clock, pts, "proximal", site, offsets)
                               for site in ("dorsum", "wrist")]
                    # Preserve K's physical die center, including carrier height and mount offset,
                    # while rotating only its coordinate axes in the two crossed conditions.
                    w = pts[:, :2].mean(1)
                    m = pts[:, 10]  # M1: Win/Wout, four thumb markers, four index markers
                    arm = pts[:, 22:24].mean(1)
                    def geometry(center, along, across):
                        along = k._unit(along)
                        up = k._unit(np.cross(along, across))
                        up = np.where(up[:, 2:3] < 0, -up, up)
                        lateral = np.cross(along, up)
                        die = center + 7*up + offsets[5, 0]*lateral + offsets[5, 1]*along + offsets[5, 2]*up
                        return die, (lateral, along, up)
                    hp, ha = geometry((w+m)/2, m-w, pts[:, 6]-pts[:, 18])
                    wp, wa = geometry(w, w-arm, pts[:, 0]-pts[:, 1])
                    channels = [k._board_motion(clock, origin, *axes, np.zeros(3))
                                for origin, axes in ((hp, ha), (hp, wa), (wp, ha), (wp, wa))]
                    for i, original in ((0, natural[0]), (3, natural[1])):
                        np.testing.assert_allclose(channels[i], original[:, 5], atol=2e-6, rtol=1e-6)
                    fingers = natural[0][:, :5]
                    ids = np.flatnonzero(hand == side)
                    # 48 native 240 Hz samples, shifted four rows as in J R4. Do not
                    # cross discontinuities in the sources of smoothing and differentiation.
                    ids = ids[(rows[ids] >= 54) & (span[rows[ids]] == span[np.maximum(0, rows[ids]-54)])]
                    idx = rows[ids, None] - 4 + np.arange(-47, 1)
                    good = np.isfinite(fingers[idx]).all(axis=(1, 2, 3))
                    for ref in channels:
                        good &= np.isfinite(ref[idx]).all(axis=(1, 2))
                    ids, idx = ids[good], idx[good]
                    valid[ids] = True
                    if len(ids):
                        for name, ref in zip(names, channels):
                            signals = np.concatenate((fingers[idx], ref[idx][:, :, None, :]), axis=2)
                            x[name][ids] = reach.describe(signals, finger[ids], 1/240)
                out.append(j.Recording(p, mount, hand, finger, label, time, time+.012 < .4*end, time >= .5*end+.1,
                                       x, {name: valid for name in names}, valid, True))
    train, test = records["train"], records["test"]
    a, n, out = {}, None, {}
    w = resamples()
    for name in names:
        encoder = next(x for method, x in j.encoders(train, name) if method == "nonlinear_fisher")
        pop = j.population(train, [encoder.apply(r, name) for r in train], name)
        runs = j.score_runs(test, [encoder.apply(r, name) for r in test], name, pop, "translated", 3, common=True)
        by = j.by_person(test, runs)
        c, mapped, eligible = np.array([[by[p][f] for f in ("exact", "mapped", "eligible")] for p in split["test"]]).T
        if n is not None:
            np.testing.assert_array_equal(n, mapped)
        a[name], n = c, mapped
        out[name] = dict(exact=int(c.sum()), mapped=int(n.sum()), eligible=int(eligible.sum()), all_pp=fraction(c, n, w))
    for left, right in (("hand_hand", "wrist_arm"), ("wrist_hand", "wrist_arm"),
                        ("hand_hand", "wrist_hand"), ("hand_hand", "hand_arm"), ("hand_arm", "wrist_arm")):
        out[left + "_minus_" + right] = fraction(a[left]-a[right], n, w)
    return out


@APP.local_entrypoint()
def main(study: str = "core"):
    print(json.dumps({"core": core, "inertial": inertial, "optical": optical, "wrist": wrist}[study].remote(sources()), indent=2))
