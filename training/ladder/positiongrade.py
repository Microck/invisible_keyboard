"""Fit and score position panels without changing Lane J's matched denominator."""

from dataclasses import replace

import numpy as np

from evaluate import INVALID, cluster_interval, dump, predict, read_records, select
from poseoracle import FACTORS, POSES, PREDICTED, contributions, fit_reach, predict_reach
from position import PERIODIC_RESETS, TRACKS


SIGNALS = (*TRACKS, *POSES, "tof-forward", "tof-rails", "camera-tip", "camera-tip-30ms")
PANELS = ("R1", "R2", "R6", *("R6+" + key for key in SIGNALS), *POSES, *FACTORS, PREDICTED, "camera-tip")
AGE_EDGES = (0., *PERIODIC_RESETS.values(), 30., np.inf)


def load(examples, sidecars, people, digests, generator):
    records = read_records(examples, sidecars, people, ("R1", "R2", "R6", *SIGNALS, *FACTORS))
    for r in records:
        name = f"{r.person}-{r.mount}.npz"
        with np.load(sidecars / name, allow_pickle=False) as z:
            if str(z["frozen_sha256"]) != digests["examples/" + name] or str(z["generator_sha256"]) != generator:
                raise ValueError(f"{name} does not match the frozen v3 data and generator")
            r.common = z["j-common"].astype(bool)
            for name in TRACKS:
                r.x[name + "-error"] = z[name + "-error"]
            r.x["flow-counters"] = z["flow-counters"]
    return records


def install_panel(records, panel):
    if not panel.startswith("R6+"):
        return panel
    src = panel[3:]
    for r in records:
        r.x["fusion"] = np.column_stack((r.x["R6"], r.x[src]))
        r.valid["fusion"] = r.valid["R6"] & r.valid[src]
    return "fusion"


def fixed_panel(r):
    """Reserve J's exact first three references, including the negative bucket."""
    support = np.zeros(len(r.y), bool)
    eligible = np.zeros(len(r.y), bool)
    for _, group in r.groups():
        pool = np.flatnonzero(group & r.early & r.common)
        pool = pool[np.argsort(r.time[pool], kind="stable")]
        classes, counts = np.unique(r.y[pool], return_counts=True)
        classes = classes[counts >= 3]
        if len(classes) < 2:
            continue
        for label in classes:
            support[pool[r.y[pool] == label][:3]] = True
        eligible |= group & r.later & r.common & (r.y >= 0) & np.isin(r.y, classes)
    return support, eligible[r.later]


def winner(training, validation, key):
    # A sensor can go offline before almost all calibration data. In that case
    # there is no trainable Fisher head; do not manufacture a sensor reading.
    for r in training:
        for _, group in r.groups():
            labels = r.y[group & r.valid[key] & (r.y >= 0)]
            _, n = np.unique(labels, return_counts=True)
            if np.count_nonzero(n >= 2) >= 2:
                winners, _ = select(training, validation, key)
                return winners[False]
    return None


def decisions(r, key, model, fixed):
    if model is None:
        empty = np.full(r.later.sum(), INVALID, "i2")
        return empty, empty
    _, encoder, head, pop = model
    z = encoder.apply(r, key)
    ordinary = predict(r, z, key, *pop, head, 3)[0]
    # If one of the designated early measurements was lost, using the fourth
    # available example would no longer be the paired intervention.
    matched = replace(r, early=fixed, valid={key: r.valid[key] & r.common})
    paired = predict(matched, z, key, *pop, head, 3)[0]
    return ordinary, paired


def fraction(num, den):
    return float(np.sum(num) / np.sum(den)) if np.sum(den) else None


def summary(num, den):
    return {"correct": int(sum(num)), "total": int(sum(den)), "accuracy": fraction(num, den),
            "typists_with_queries": int(np.count_nonzero(den)), "ci95": cluster_interval(num, den)}


def evaluate_panel(records, fixed, key, name, model):
    persons = list(dict.fromkeys(r.person for r in records))
    # Exact/all, mapped, negative emissions, negatives, exact/matched, matched,
    # and finite auxiliary input on the matched panel.
    counts = np.zeros((len(persons), 7), int)
    bins = np.zeros((len(persons), len(AGE_EDGES), 2), int)
    errors = [[] for _ in AGE_EDGES]
    signal = name.removeprefix("R6+")
    for r, (support, eligible) in zip(records, fixed):
        j = persons.index(r.person)
        y = r.y[r.later]
        ordinary, paired = decisions(r, key, model, support)
        mapped = y >= 0
        correct = eligible & (paired == y)
        counts[j] += [np.count_nonzero(mapped & (ordinary == y)), mapped.sum(),
                      np.count_nonzero(~mapped & (ordinary >= 0)), (~mapped).sum(),
                      correct.sum(), eligible.sum(), np.count_nonzero(eligible & r.valid[key][r.later])]
        if signal not in TRACKS:
            continue
        stats = r.x[signal + "-error"][r.later]
        age = stats[:, 0]
        index = np.searchsorted(AGE_EDGES[1:], age, side="right")
        # Last bin includes every baseline-eligible query before any successful
        # reset, so bins sum to the fixed denominator, even after tracking loss.
        index[~np.isfinite(age)] = len(AGE_EDGES) - 1
        for b in range(len(AGE_EDGES)):
            keep = eligible & (index == b)
            bins[j, b] += [np.count_nonzero(correct & keep), keep.sum()]
            errors[b].append(stats[keep, 1:])
    a, n, fp, neg, h, k, measured = counts.T
    report = {"all_mapped": summary(a, n), "matched": summary(h, k),
              "observed_on_matched": int(measured.sum()), "negative_emits": int(fp.sum()),
              "negatives": int(neg.sum()), "model": [model[0], model[2]] if model else None}
    if signal in TRACKS:
        by_age = []
        for b, chunks in enumerate(errors):
            sigma = np.concatenate(chunks)
            available = np.isfinite(sigma).all(1)
            xy, yaw = sigma[available].T
            row = summary(*bins[:, b].T)
            row.update(position_observations=int(available.sum()),
                       position_median_mm=float(np.median(xy)) if len(xy) else None,
                       position_p95_mm=float(np.quantile(xy, .95)) if len(xy) else None,
                       yaw_rmse_deg=float(np.sqrt(np.mean(yaw**2))) if len(yaw) else None)
            if b == len(AGE_EDGES)-1:
                row["age_seconds"] = "no reset observed"
            else:
                lo, hi = AGE_EDGES[b:b+2]
                row["age_seconds"] = [lo, hi if np.isfinite(hi) else None]
            by_age.append(row)
        report["by_age"] = by_age
        report["error_reference"] = "initial displacement" if signal == "flow-relative" else "keyboard XY"
    return report, h.copy(), k.copy()


def sustains_95(report, period):
    for row in report["by_age"]:
        span = row["age_seconds"]
        expected = isinstance(span, list) and span[0] < period
        if expected or row["total"]:
            if row["typists_with_queries"] < 2 or row["ci95"][0] < .95:
                return False
    return report["matched"]["ci95"] is not None and report["matched"]["ci95"][0] >= .95


def grade(examples, sidecars, splits, output, digests, manifest, generator):
    train = load(examples, sidecars, splits["train"], digests, generator)
    val = load(examples, sidecars, splits["val"], digests, generator)
    reach_readout = fit_reach(train)
    predict_reach(train, reach_readout)
    predict_reach(val, reach_readout)
    fixed_val = [fixed_panel(r) for r in val]
    selected, validation, validated_periods = {}, {}, {}
    for panel in PANELS:
        key = install_panel(train, panel)
        install_panel(val, panel)
        model = winner(train, val, key)
        selected[panel] = model
        measure = evaluate_panel(val, fixed_val, key, panel, model)[0]
        validation[panel] = measure["matched"]
        name = panel.removeprefix("R6+")
        if name in PERIODIC_RESETS:
            validated_periods[name] = sustains_95(measure, PERIODIC_RESETS[name])
        print("selected", panel, flush=True)
    # Choose the slowest clock whose validation lower limit, and every tested
    # faster clock's lower limit, exceed 95%. Test cannot choose a cadence.
    cadence_name = None
    for name in PERIODIC_RESETS:
        if not validated_periods[name]:
            break
        cadence_name = name
    del train, val
    test = load(examples, sidecars, splits["test"], digests, generator)
    predict_reach(test, reach_readout)
    fixed = [fixed_panel(r) for r in test]
    reports, hits = {}, {}
    for panel in PANELS:
        key = install_panel(test, panel)
        reports[panel], hits[panel], den = evaluate_panel(test, fixed, key, panel, selected[panel])
    # Failure to reproduce the anchor panel invalidates a claim of gap closure.
    ref = {k: (v["all_mapped"]["total"], v["matched"]["total"], v["matched"]["correct"])
           for k, v in reports.items() if k in ("R1", "R2", "R6")}
    expected = {"R1": (3162, 2647, 2627), "R2": (3162, 2647, 2166), "R6": (3162, 2647, 1991)}
    same = ref == expected and all(r["negatives"] == 3600 for r in reports.values())
    if same:
        gap = hits["R1"] - hits["R2"]
        for panel, report in reports.items():
            num = hits[panel] - hits["R2"]
            report["gap_closed"] = fraction(num, gap)
            report["gap_closed_ci95"] = cluster_interval(num, gap)
            report["paired_margin_vs_95pct_ceiling_ci95"] = cluster_interval(
                hits[panel] - .95*hits["R1"], den)
    flow_n, flow_updates = np.sum([r.x["flow-counters"] for r in test], axis=0)
    cadence = PERIODIC_RESETS.get(cadence_name)
    confirmed = sustains_95(reports["R6+" + cadence_name], cadence) if same and cadence_name else None
    tip_errors, endpoint_max = [], 0.
    changed_predictions = 0
    for r, (support, eligible) in zip(test, fixed):
        keep = eligible & r.valid[PREDICTED][r.later]
        delta = (r.x[PREDICTED] - r.x["R1"])[r.later][keep]
        tip_errors.extend(np.linalg.norm(delta[:, :2], axis=1))
        if eligible.any():
            end_delta = (r.x[FACTORS[-1]] - r.x["R1"])[r.later][eligible]
            endpoint_max = max(endpoint_max, float(np.max(np.abs(end_delta))))
            raw = decisions(r, "R1", selected["R1"], support)[1]
            reconstructed = decisions(r, FACTORS[-1], selected["R1"], support)[1]
            changed_predictions += np.count_nonzero(eligible & (raw != reconstructed))
    dump(output, {"v3_manifest": manifest, "generator_sha256": generator,
                  "reference_matches_j": same, "validation": validation,
                  "oracle_contrasts": contributions(hits, den) if same else None,
                  "same_r1_head_endpoint": {"matched": int(den.sum()), "max_axis_difference_mm": endpoint_max,
                                            "different_predictions": int(changed_predictions)},
                  "imu_reach_with_exact_pose_xy_error_mm": {
                      "contacts": len(tip_errors),
                      "median": float(np.median(tip_errors)) if tip_errors else None,
                      "p95": float(np.quantile(tip_errors, .95)) if tip_errors else None},
                  "validation_selected_reset_period_s": cadence, "selected_period_confirmed": confirmed,
                  "held_out_typists": len(splits["test"]), "test": reports,
                  "tracking_eligible_dorsal_frames": int(flow_n),
                  "frames_with_flow_increments": int(flow_updates)})
    if not same:
        raise ValueError("J controls did not reproduce on v3; gap comparisons withheld")
