"""Fit on training participants, lock on validation, score the two unseen mounts."""

import argparse
import csv
import itertools
import json
from pathlib import Path

import numpy as np
from openpyxl import load_workbook

from decoder import LAGS, PITCH, VIEWS, decode, fit, fit_motion, ladder, prepare_hand, slots
from keyboard_reference import read_centers

ROOT = Path(__file__).resolve().parents[2]
RUNGS = ("R1", "R2", "R3", "R6")


def load(examples, sidecars, people):
    records = ladder.read_records(examples, sidecars, people, RUNGS)
    for r in records:
        with np.load(sidecars / f"{r.person}-{r.mount}.npz") as side:
            r.origin, r.travel = side["origin"], side["travel"]
            r.cues = {s: side[s+"_cue"] for s in ("ideal", "firmware")}
            r.physical = side["physical_key"]
    return records


def hands_for(r, model, common):
    z = model.encoder.apply(r, model.rung)
    return [hand for h in (0, 1) if (hand := prepare_hand(r, h, model, z, common)) is not None]


def run(r, hands, **kwargs):
    pred = {n: np.full(len(r.y), ladder.INVALID, int) for n in kwargs.get("lags", LAGS)}
    for hand in hands:
        for n, values in decode(hand, **kwargs).items():
            pred[n][hand.ids] = values
    return pred


def eligible(r, rung, common):
    valid = r.common if common else r.valid[rung]
    keep = np.zeros(len(r.y), bool)
    for _, group in r.groups():
        support = slots(r, group, valid)
        if len(support) >= 2:
            keep |= group & valid & np.isin(r.y, list(support))
    return r.later & keep


def ij(r, pred, mask):
    mapped = mask & (r.y >= 0)
    neg = mask & (r.y < 0)
    return np.array([mapped.sum(), ((pred == r.y) & mapped).sum(),
                     neg.sum(), ((pred >= 0) & neg).sum()], int)


def cohort(records, predictions, masks, neg_masks=None):
    people = {}
    for i, (r, p, mask) in enumerate(zip(records, predictions, masks)):
        row = ij(r, p, mask)
        if neg_masks is not None:
            row[2:] = ij(r, p, neg_masks[i])[2:]
        people[r.person] = people.get(r.person, 0) + row
    return people


def ratio_ci(a, b):
    total = sum(b)
    return dict(p=float(sum(a)/total) if total else None, ci95=ladder.cluster_interval(a, b))


def summary(people):
    n, exact, neg, emits = np.asarray(list(people.values())).T
    return dict(mapped=int(n.sum()), exact=int(exact.sum()), accuracy=ratio_ci(exact, n),
                negatives=int(neg.sum()), emits=int(emits.sum()), emission=ratio_ci(emits, neg))


def paired(before, after):
    if set(before) != set(after):
        raise ValueError("unpaired people")
    one = np.array([before[k] for k in sorted(before)])
    two = np.array([after[k] for k in sorted(before)])
    if np.any(one[:, (0, 2)] != two[:, (0, 2)]):
        raise ValueError("unpaired denominators")
    gain = two[:, 1] - one[:, 1]
    return dict(extra=int(gain.sum()), **ratio_ci(gain, one[:, 0]))


def select(val, model):
    hands = [hands_for(r, model, True) for r in val]
    masks = [eligible(r, model.rung, True) for r in val]
    all_neg = [r.later for r in val]
    candidates = []
    for step, weight in [(12, 0.)] + [(s, w) for s in (6, 14, 28) for w in (.1, .4, .85)]:
        pred = [run(r, h, step=step, weight=weight, view="none", known=False, lags=(0,))[0]
                for r, h in zip(val, hands)]
        counts = sum(cohort(val, pred, masks, all_neg).values())
        candidates.append(dict(step=step, weight=weight, exact=int(counts[1]), emits=int(counts[3])))
    best = max(candidates, key=lambda c: (c["exact"], -c["emits"]))
    within = max((c for c in candidates if c["emits"] <= candidates[0]["emits"]),
                 key=lambda c: (c["exact"], -c["emits"]))
    return {k: best[k] for k in ("step", "weight")}, {k: within[k] for k in ("step", "weight")}, candidates


def direct(r, rung, encoder, pop, head, common):
    z = encoder.apply(r, rung)
    p = ladder.predict(r, z, rung, pop, {}, head, 3, common=common)[0]
    out = np.full(len(r.y), ladder.INVALID, int)
    out[r.later] = p
    return out


def stationary(records, predictions, masks, column):
    result = {}
    for limit in (PITCH/2, PITCH):
        selected = [m & (r.travel[:, column] <= limit) for r, m in zip(records, masks)]
        s = summary(cohort(records, predictions, selected))
        all_people = cohort(records, predictions, masks)
        plant_people = cohort(records, predictions, selected)
        ids = sorted(all_people)
        s["coverage"] = ratio_ci([plant_people[k][0] for k in ids], [all_people[k][0] for k in ids])
        result[str(limit)] = s
    return result


def planted(records, predictions, masks):
    return {basis: stationary(records, predictions, masks, column)
            for basis, column in (("local", 3), ("calibration_home", 4))}


def first_presses(hands, n, length):
    mask = np.zeros(length, bool)
    for hand in hands:
        mask[hand.ids[:n]] = True
    return mask


def evaluate_panel(records, model, config, strict_config, common):
    hands = [hands_for(r, model, common) for r in records]
    masks = [eligible(r, model.rung, True) if common else r.later for r in records]
    negative = [r.later for r in records]
    raw = [run(r, hh, step=12, weight=0, view="none", known=False, lags=(0,))[0]
           for r, hh in zip(records, hands)]
    ref = cohort(records, raw, masks, negative)
    results = {"static": summary(ref)}
    parked = {"static": planted(records, raw, masks)}
    rows_by_mode = {}
    both_pred = {}
    for known in (False, True):
        for view in VIEWS:
            pred = [run(r, hh, **config, view=view, known=known) for r, hh in zip(records, hands)]
            if view == "both":
                both_pred[known] = [row[0] for row in pred]
            for lag in LAGS:
                label = f"{'known' if known else 'unknown'}/{view}/{lag}"
                p = [a[lag] for a in pred]
                data = cohort(records, p, masks, negative)
                rows_by_mode[label] = data
                entry = dict(**summary(data), versus_static=paired(ref, data))
                if view != "none":
                    entry["versus_uncued"] = paired(rows_by_mode[label.replace("/"+view+"/", "/none/")], data)
                if not known and view == "both" and lag == 0:
                    parked[label] = planted(records, p, masks)
                results[label] = entry
    for view in VIEWS:
        for lag in LAGS:
            label = f"known/{view}/{lag}"
            results[label]["versus_unknown"] = paired(rows_by_mode[label.replace("known/", "unknown/")],
                                                       rows_by_mode[label])
    low_emit = [run(r, hh, **strict_config, view="none", known=False, lags=(0,))[0]
                for r, hh in zip(records, hands)]
    results["validation_emission_matched"] = summary(cohort(records, low_emit, masks, negative))
    # Resetting to a uniform hand at every press isolates single-press effects
    # of the finite grid and key geometry from the carried state.
    memoryless = []
    for r, pair in zip(records, hands):
        p = np.full(len(r.y), ladder.INVALID, int)
        for hand in pair:
            for event in hand.events:
                gain = 1-config["weight"] + config["weight"]*event.shape.mean(1)
                p[event.idx] = event.keys[np.argmax(gain*event.local)]
        memoryless.append(p)
    iid = cohort(records, memoryless, masks, negative)
    results["independent_uniform_grid"] = summary(iid)
    results["unknown/none/0"]["versus_independent_grid"] = paired(iid, rows_by_mode["unknown/none/0"])
    locked = [run(r, h, **config, view="both", known=False, fixed_gate=True)
              for r, h in zip(records, hands)]
    for lag in LAGS:
        pred = [p[lag] for p in locked]
        data = cohort(records, pred, masks, negative)
        if any(np.any((p[r.later]>=0) != (base[r.later]>=0)) for r, p, base in zip(records, pred, raw)):
            raise ValueError("the fixed emission gate changed an emit/reject decision")
        results[f"fixed_gate/{lag}"] = dict(**summary(data), versus_static=paired(ref, data))
    for n in (1, 5, 20):
        first = [m & first_presses(h, n, len(r.y)) for r, h, m in zip(records, hands, masks)]
        unknown, known = [cohort(records, both_pred[k], first) for k in (False, True)]
        results[f"first_{n}_per_hand"] = dict(unknown=summary(unknown), known=summary(known),
                                               difference=paired(unknown, known))
    error, home_error = [], []
    for r, hh, mask in zip(records, hands, masks):
        estimated = np.full((len(r.y), 2), np.nan)
        for hand in hh:
            decode(hand, **config, view="both", known=False, lags=(0,), location=estimated)
            use = hand.ids[mask[hand.ids] & (r.y[hand.ids] >= 0)]
            home_error.extend(np.linalg.norm(r.origin[use, :2]-hand.center, axis=1))
            error.extend(np.linalg.norm(r.origin[use, :2]-estimated[use], axis=1))
    results["hand_xy_error_mm_p50_p90"] = dict(calibration_home=quantiles(np.asarray(home_error)),
                                               tracked=quantiles(np.asarray(error)))
    return results, parked, ref, rows_by_mode


def quantiles(x):
    finite = x[np.isfinite(x)]
    return [float(v) for v in np.percentile(finite, [50, 90])] if len(finite) else [None, None]


def travel_row(r, mask):
    cols = ("planar_mm", "vertical_mm", "rotation_deg", "half_second_radius_mm", "home_radius_mm")
    row = {"presses": int(mask.sum()), "linked_steps": int((mask & np.isfinite(r.travel[:, 0])).sum())}
    for i, name in enumerate(cols):
        row[name+"_p50"], row[name+"_p90"] = quantiles(r.travel[mask, i])
    return row


def write_rows(path, rows):
    with path.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def movement(splits, records, opt, model, background, private):
    sheet = load_workbook(background, read_only=True, data_only=True).active
    headings, *rows = sheet.values
    col = next(i for i, name in enumerate(headings) if name.startswith("Do you use the touch typing system"))
    style = {str(int(row[0])).zfill(6): float(row[col]) > 0 for row in rows if row[0] is not None}
    key_rows, time_rows, persons = [], [], []
    people = {r.person: r for r in records if r.mount == 0}
    predictions = {}
    for rung, (enc, pop, head) in {"R1": opt, "R2": (model.encoder, model.population, "translated")}.items():
        guesses = [direct(r, rung, enc, pop, head, True) for r in records]
        predictions[rung] = cohort(records, guesses, [eligible(r, rung, True) for r in records])
    for person, r in people.items():
        split = next(k for k in splits if person in splits[k])
        base = dict(person=person, split=split, style="touch" if style[person] else "other")
        all_rows = np.ones(len(r.y), bool)
        score = predictions["R2"][person]
        opt_score = predictions["R1"][person]
        persons.append(dict(**base, **travel_row(r, all_rows), eligible=int(score[0]),
                            r2_exact=int(score[1]), r1_exact=int(opt_score[1]),
                            loss_keys=int(opt_score[1] - score[1])))
        for h in (0, 1):
            on = r.hand == h
            for k in np.unique(r.physical[on]):
                mask = on & (r.physical == k)
                key_rows.append(dict(**base, hand="LR"[h], physical_key=k,
                                     mapped=int((mask & (r.y >= 0)).sum()), **travel_row(r, mask)))
            for block in np.unique((r.time[on] // 10).astype(int)):
                mask = on & (r.time >= block*10) & (r.time < (block+1)*10)
                xy = r.origin[mask, :2]
                time_rows.append(dict(**base, hand="LR"[h], start_s=int(block*10),
                                      origin_x_median=float(np.nanmedian(xy[:, 0])),
                                      origin_y_median=float(np.nanmedian(xy[:, 1])),
                                      **travel_row(r, mask)))
    write_rows(private / "people.tsv", persons)
    write_rows(private / "people-keys.tsv", key_rows)
    write_rows(private / "people-time.tsv", time_rows)
    test_people = [p for p in persons if p["split"] == "test"]
    out = {"heldout_style_counts": {s: sum(p["style"] == s for p in test_people) for s in ("touch", "other")}}
    out["all_30_movement"] = {}
    for s in ("touch", "other"):
        subjects = [p for p in persons if p["style"] == s]
        agg = {"people": len(subjects)}
        for k in ("planar_mm_p50", "planar_mm_p90", "vertical_mm_p90", "rotation_deg_p90", "half_second_radius_mm_p90"):
            values = np.asarray([p[k] for p in subjects])
            draws = np.median(values[ladder.bootstrap_indices(len(subjects))], axis=1)
            agg[k] = dict(median=float(np.median(values)), ci95=np.quantile(draws, [.025, .975]).tolist())
        out["all_30_movement"][s] = agg
    travel = np.argsort(np.argsort([p["planar_mm_p90"] for p in test_people]))
    accuracy = np.argsort(np.argsort([p["r2_exact"]/p["eligible"] for p in test_people]))
    rho = np.corrcoef(accuracy, travel)[0, 1]
    null = [np.corrcoef(accuracy, v)[0, 1] for v in itertools.permutations(travel)]
    out["heldout_travel_accuracy"] = dict(spearman=float(rho),
                                         two_sided_permutation_p=float(np.mean(np.abs(null) >= abs(rho)-1e-12)))
    for s in ("touch", "other", "all"):
        subjects = [p for p in persons if p["split"] == "test" and (s == "all" or p["style"] == s)]
        n = len(subjects)
        # Keep individual derivatives and single-person subgroup results private.
        if s != "all" and min(n, len(test_people)-n) < 2:
            continue
        ids = [p["person"] for p in subjects]
        a = {k: predictions["R1"][k] for k in ids}
        b = {k: predictions["R2"][k] for k in ids}
        loss = np.sort([p["loss_keys"] for p in subjects])[::-1]
        out[s] = dict(people=n, r1=summary(a), r2=summary(b), loss=paired(b, a),
                      with_loss=int((loss > 0).sum()), two_largest_loss_keys=int(sum(loss[:2])),
                      median_person_planar_p90=float(np.median([p["planar_mm_p90"] for p in subjects])),
                      median_person_rotation_p90=float(np.median([p["rotation_deg_p90"] for p in subjects])))
    return out


def study(frozen, sidecars, source_table, background, output, private, cue_window):
    if private.resolve().is_relative_to(ROOT):
        raise ValueError("individual summaries require private storage")
    private.mkdir(parents=True, mode=0o700, exist_ok=True)
    examples = frozen / "examples"
    split = json.loads((examples / "splits.json").read_bytes())
    if len(set(sum(split.values(), []))) != 30 or [len(split[k]) for k in ("train", "val", "test")] != [20, 4, 6]:
        raise ValueError("unexpected participant split")
    layout = json.loads((examples / "layout.json").read_bytes())
    table = read_centers(source_table, layout)
    train, val = [load(examples, sidecars, split[s]) for s in ("train", "val")]
    models, configs, constrained = {}, {}, {}
    evidence = {"cue_window": cue_window, "selection": {}, "panels": {}, "planted": {}}
    for rung in ("R2", "R6"):
        source = "contact" if cue_window == "contact" else {"R2": "ideal", "R6": "firmware"}[rung]
        models[rung] = fit(train, rung, table, fit_motion(train, source), source)
        model = models[rung]
        configs[rung], constrained[rung], sweep = select(val, model)
        evidence["selection"][rung] = dict(config=configs[rung], emission_matched=constrained[rung], grid=sweep)
        print("Frozen", rung, configs[rung], constrained[rung], flush=True)
    opt = next(e for n, e in ladder.encoders(train, "R1") if n == "nonlinear_fisher")
    pop, _ = ladder.population(train, [opt.apply(r, "R1") for r in train], "R1")
    test = load(examples, sidecars, split["test"])
    for common, name in ((True, "common"), (False, "all")):
        baseline = [direct(r, "R1", opt, pop, "nearest", common) for r in test]
        mask = [eligible(r, "R1", True) if common else r.later for r in test]
        r1 = cohort(test, baseline, mask, [r.later for r in test])
        evidence["panels"][name] = {"R1": summary(r1)}
        evidence["planted"][name] = {"R1": planted(test, baseline, mask)}
        for rung, model in models.items():
            results, parked, ref, modes = evaluate_panel(test, model, configs[rung], constrained[rung], common)
            evidence["panels"][name][rung] = results
            evidence["planted"][name][rung] = parked
            if common:
                results["static"]["gap_to_R1"] = paired(ref, r1)
                for key in ("unknown/both/0", "unknown/both/3", "known/both/3"):
                    results[key]["gap_to_R1"] = paired(modes[key], r1)
            print(name, rung, results["static"]["exact"], results["unknown/both/0"]["exact"], flush=True)
    evidence["travel"] = movement(split, [*train, *val, *test], (opt, pop, "nearest"),
                                  models["R2"], background, private)
    delays = {}
    for lag in (1, 3):
        delay = []
        for r in test:
            if r.mount:
                continue
            ids = np.flatnonzero(r.later)
            ids = ids[np.argsort(r.time[ids], kind="stable")]
            wait = r.time[ids[np.minimum(np.arange(len(ids))+lag, len(ids)-1)]] - r.time[ids]
            delay.extend(wait[r.y[ids] >= 0])
        delays[str(lag)] = quantiles(1000*np.asarray(delay))
    evidence["lookahead_ms_p50_p90"] = delays
    ladder.dump(output, evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("frozen", "sidecars", "source_table", "background", "output", "private"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--cue-window", choices=("contact", "interpress"), default="interpress")
    study(**vars(parser.parse_args()))
