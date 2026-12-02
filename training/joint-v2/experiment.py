"""Choose on validation, seal the decision, then measure it once on the test split."""

from itertools import product
import json

import numpy as np

from archive import MANIFEST_SHA256, admit, digest, footprint
from measure import (E_POLICIES, cohort_weights, collect, counts, crossfit, interval,
                     lane_e, load_streams, metrics, point, quartiles, reliability, score_stream, thresholds)
from policy import GATES, HEADS, MODES, adapt, sigmoid
from temporal import LONG, PERSONAL_EVENTS

CONFIGS = list(product(HEADS, GATES, MODES))


def describe(name, cfg):
    return dict(encoder=name, head=cfg[0], gate=cfg[1], proposal=cfg[2])


def parts(desc):
    return desc["head"], desc["gate"], desc["proposal"]


def summary(grid, exposure, tau):
    return point(metrics(grid[:, :, tau].sum((0, 1)), exposure.sum((0, 1))))


def audit_summary(audit):
    return dict(updates=audit["updates"], changedKeys=audit["changedKeys"],
                maxDirectionShift=round(audit["maxDirectionShift"], 5),
                raw=reliability(audit["raw"], audit["exact"]),
                calibrated=reliability(audit["calibrated"], audit["exact"]))


def validate(root, weights):
    people = admit(root, "val")
    ablations = []
    baseline = None
    for model, path in weights.items():
        enc = lane_e.Int8Joint(path)
        # The first validation sweep kept the released E encoder. Test two
        # personal event fits there, preserving every shared encoder comparison.
        configs = CONFIGS + (list(product(PERSONAL_EVENTS, GATES, MODES)) if model == "lane-e" else [])
        grid, exposure, official = collect(root, enc, people, configs, wide=model in LONG, baseline=model == "lane-e")
        if model == "lane-e":
            baseline = [point(metrics(row.sum(0), exposure.sum((0, 1)))) for row in official]
        for cfg in configs:
            trial = grid[cfg]
            coefs, _ = crossfit(trial, len(people))
            curves, _ = counts(trial, coefs, len(people))
            tau, cautious, points = thresholds(curves, exposure)
            ablations.append(dict(config=describe(model, cfg), threshold=tau, **point(points[tau]),
                                  cautious=dict(threshold=cautious, **point(points[cautious]))))
        print("validation scored", model, flush=True)

    def rank(row):
        return row["effectiveWpm"], row["correct"], -row["inserted"]

    static = max(ablations, key=rank)
    personal = max((x for x in ablations if x["config"]["head"] != "global"), key=rank)
    locks, diagnostics = {}, {}
    for title, pick in (("primary", static), ("personal", personal)):
        if title == "personal" and pick == static:
            locks[title], diagnostics[title] = locks["primary"].copy(), diagnostics["primary"].copy()
            continue
        desc = pick["config"]
        cfg = parts(desc)
        trials, exposure, _ = collect(root, lane_e.Int8Joint(weights[desc["encoder"]]), people,
                                     [cfg], wide=desc["encoder"] in LONG, detailed=True)
        tr = trials[cfg]
        coef, all_coef = crossfit(tr, len(people))
        fixed, a = counts(tr, coef, len(people))
        tau, cautious, curve = thresholds(fixed, exposure)
        locks[title] = dict(config=desc, coefficients=all_coef.tolist(),
                            threshold=tau, conservative=cautious, online=False, updateAt=.60)
        info = dict(primary=point(curve[tau]), conservative=point(curve[cautious]),
                    quartiles=quartiles(fixed, exposure, tau), confidence=audit_summary(a))
        if desc["head"] != "global":
            fixed_late = metrics(fixed[:, 2:, tau].sum((0, 1)), exposure[:, 2:].sum((0, 1)))[-1]
            checks = []
            for update_at in (.35, .60):
                online, b = counts(tr, coef, len(people), online=True, update_at=update_at)
                online_tau, online_cautious, online_curve = thresholds(online, exposure)
                online_late = metrics(online[:, 2:, tau].sum((0, 1)), exposure[:, 2:].sum((0, 1)))[-1]
                # A different display threshold alone cannot qualify adaptation.
                qualified = bool(online_curve[tau, -1] > curve[tau, -1]
                                 and online_late >= fixed_late and b["changedKeys"] > 0)
                checks.append(dict(updateAt=update_at, qualified=qualified, audit=audit_summary(b),
                                   atFixedThreshold=point(online_curve[tau]), quarters=quartiles(online, exposure, tau),
                                   best=point(online_curve[online_tau]), threshold=online_tau, conservative=online_cautious))
            chosen = max((x for x in checks if x["qualified"]), key=lambda x: x["best"]["effectiveWpm"],
                         default=checks[0])  # when neither qualifies, stress-test the more active policy
            info.update(online=chosen, onlineGates=checks)
            locks[title]["updateAt"] = chosen["updateAt"]
        diagnostics[title] = info
    online = diagnostics["personal"]["online"]
    if online["qualified"] and online["best"]["effectiveWpm"] > static["effectiveWpm"]:
        locks["primary"] = dict(locks["personal"], online=True, threshold=online["threshold"],
                                conservative=online["conservative"])
    # A separate high-precision preset may adjust timing, but must keep the same
    # IMU encoder. The primary slider's conservative threshold is also retained.
    precision = max((r for r in ablations if r["config"]["encoder"] == locks["primary"]["config"]["encoder"]),
                    key=lambda r: (r["cautious"]["correct"], -r["cautious"]["unmatched"], -r["cautious"]["inserted"]))
    desc = precision["config"]
    cfg = parts(desc)
    tr, _, _ = collect(root, lane_e.Int8Joint(weights[desc["encoder"]]), people, [cfg], wide=desc["encoder"] in LONG)
    _, coef = crossfit(tr[cfg], len(people))
    locks["precision"] = dict(config=desc, coefficients=coef.tolist(), threshold=precision["cautious"]["threshold"],
                              online=False, updateAt=.60)
    return dict(manifest=MANIFEST_SHA256, split="val", people=len(people),
                targets=int(exposure[:, :, 0].sum()), seconds=float(exposure[:, :, 1].sum()),
                weights={k: digest(v) for k, v in weights.items()}, baseline=baseline,
                decisions=locks, diagnostics=diagnostics, candidates=ablations)


def compare_to_reference(root, people, trials, coef, chosen, tau, raw_by_person):
    layout = json.loads((root / "joint/examples/layout.json").read_bytes())
    matched = 0
    for i, person in enumerate(people):
        actual = np.zeros(4, int)
        for wear in range(2):
            name = f"{person}-{wear}.npz"
            example = root / "joint/examples" / name
            with np.load(example) as f:
                ex = {k: f[k] for k in f.files if k != "x"}
            ex["condition"] = "reference" if wear == 0 else "alternate"
            pair = load_streams(root / "joint/dense" / name, example)
            arrivals = []
            for r in trials:
                if r.person != i or r.wear != wear:
                    continue
                p = sigmoid(r.obs.features @ coef)
                key = r.obs.key
                if chosen["online"]:
                    key, p, _ = adapt(r.obs, r.head, coef, chosen["updateAt"])
                keep = np.rint(100 * p) >= tau
                ts = r.obs.time[keep]
                quiet = pair[r.side].quiet[np.searchsorted(pair[r.side].time, ts)]
                arrivals.append((ts, np.full(len(ts), r.side), key[keep], quiet))
            row = score_stream(ex, layout, person, *lane_e.pool_events(arrivals))["all"]
            actual += [row["exact"], row["keys"] - row["exact"] - row["abstain"],
                       row["negativeKeys"], row["extra"]]
            matched += 1
        np.testing.assert_array_equal(actual, raw_by_person[i])
    return matched


def test(root, weights, validation):
    if validation["split"] != "val" or validation["manifest"] != MANIFEST_SHA256:
        raise ValueError("need a frozen v3 validation decision")
    for name, path in weights.items():
        if digest(path) != validation["weights"][name]:
            raise ValueError(f"{name} weights differ from validation")
    people = admit(root, "test")
    bootstrap = cohort_weights(len(people))
    locks = validation["decisions"]
    report = dict(split="test", people=len(people), referenceComparisons=0,
                  sizes={model: footprint(path, model in LONG) for model, path in weights.items()})
    grids = {}
    for model in dict.fromkeys(["lane-e", *(v["config"]["encoder"] for v in locks.values())]):
        wanted = list(dict.fromkeys(parts(v["config"]) for v in locks.values() if v["config"]["encoder"] == model))
        trials, exposure, original = collect(root, lane_e.Int8Joint(weights[model]), people, wanted,
                                             wide=model in LONG, detailed=True, baseline=model == "lane-e")
        exp = exposure.sum(1)
        if int(exp[:, 0].sum()) != 3162:
            raise ValueError("standard held-out target count changed")
        if model == "lane-e":
            official = original
            ref_path = root / "results/joint-reference.json"
            manifest = json.loads((root / "MANIFEST.json").read_bytes())
            if digest(ref_path) != manifest["files"]["results/joint-reference.json"]:
                raise ValueError("published v3 reference changed")
            published = json.loads(ref_path.read_bytes())
            for name, row in zip(("3/selected", "3/cautious"), official):
                p = published[name]
                np.testing.assert_array_equal(row.sum(0), [
                    p["exact"], p["keys"] - p["exact"] - p["abstain"], p["negativeKeys"], p["extra"]])
            report["baseline"] = [
                dict(policy=list(cfg), **point(metrics(row.sum(0), exp.sum(0))),
                     ci=interval(row, exp, bootstrap))
                for cfg, row in zip(E_POLICIES, official)
            ]
        for role, lock in locks.items():
            if lock["config"]["encoder"] != model:
                continue
            tr = trials[parts(lock["config"])]
            coef = np.array(lock["coefficients"], dtype="f")
            modes = (False, True) if role == "personal" else (lock["online"],)
            for online in modes:
                grid, audit = counts(tr, [coef] * len(people), len(people), online=online, update_at=lock["updateAt"])
                tau = lock["threshold"]
                label = role + ("Online" if online else "Static")
                report[label] = dict(primary=summary(grid, exposure, tau),
                                     ci=interval(grid[:, :, tau].sum(1), exp, bootstrap),
                                     quartiles=quartiles(grid, exposure, tau), audit=audit_summary(audit))
                grids[role, online] = grid
                if role != "primary":
                    continue
                curve = grid.sum(1)
                report["operatingCurve"] = [
                    dict(threshold=k, **point(metrics(curve[:, k].sum(0), exp.sum(0))),
                         ci=interval(curve[:, k], exp, bootstrap)) for k in range(102)
                ]
                for k in (0, tau, lock["conservative"]):
                    report["referenceComparisons"] += compare_to_reference(root, people, tr, coef, lock,
                                                                          k, curve[:, k])
    def paired_wpm_ci(a, b):
        e = bootstrap @ exp
        delta = metrics(bootstrap @ a, e)[:, -1] - metrics(bootstrap @ b, e)[:, -1]
        return np.round(np.percentile(delta, [2.5, 97.5]), 5).tolist()
    for j, k in enumerate(("threshold", "conservative")):
        main = grids["primary", locks["primary"]["online"]].sum(1)[:, locks["primary"][k]]
        report.setdefault("pairedWpmCiVsE", {})[k] = paired_wpm_ci(main, official[j])
    k = locks["personal"]["threshold"]
    report["pairedOnlineMinusStaticWpmCi"] = paired_wpm_ci(
        grids["personal", True].sum(1)[:, k], grids["personal", False].sum(1)[:, k])
    report["pairedWpmCiPrecisionVsE"] = paired_wpm_ci(grids["precision", False].sum(1)[:, locks["precision"]["threshold"]],
                                                      official[1])
    report.update(targets=int(exp[:, 0].sum()), seconds=float(exp[:, 1].sum()))
    return report
