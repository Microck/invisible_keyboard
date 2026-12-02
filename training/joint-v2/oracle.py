"""Position oracle: change only the key at an already accepted IMU emission."""

import json
import numpy as np

from archive import MANIFEST_SHA256, OPTICAL_SHA256, admit, digest, footprint
from experiment import parts
from measure import cohort_weights, collect, crossfit, interval, lane_e, load_streams, metrics, point, support_indices
from policy import UNMATCHED, adapt, sigmoid
from temporal import LONG

GAINS = (0., .5, 1., 2., 4.)


def observe(clock, xy, time):
    row = np.searchsorted(clock, time, side="right") - 1
    valid = (row >= 0) & (time - clock[np.maximum(row, 0)] < .008)
    return np.where(valid[:, None], xy[np.maximum(row, 0)], np.nan)


def position_evidence(early, labels, current, keys):
    """Likelihood ratio of this key's palm position to the same wear's pooled position."""
    centers = np.zeros((len(keys), 2))
    available = np.zeros(len(keys), bool)
    residuals, support = [], []
    for j, k in enumerate(keys):
        x = early[labels == k]
        if len(x) != 3 or not np.isfinite(x).all():
            continue
        available[j] = True
        centers[j] = x.mean(axis=0)
        residuals.append(x - centers[j])
        support.append(x)
    evidence = np.zeros((len(current), len(keys)), dtype="f")
    if not residuals or not len(current):
        return evidence, int(available.sum())
    samples = np.concatenate(support)
    # Six mm is the fixed minimum within-key scale (about one third of a pitch).
    within = np.maximum(36., (np.concatenate(residuals) ** 2).mean(axis=0))
    overall = np.maximum(within, samples.var(axis=0))
    broad = (((current - samples.mean(axis=0)) ** 2) / overall).sum(1)
    spread = np.log(overall / within).sum()
    valid = np.isfinite(current).all(1)
    for j in np.flatnonzero(available):
        dist = ((current[valid] - centers[j]) ** 2 / within).sum(1)
        evidence[valid, j] = np.clip((spread + broad[valid] - dist) * .5, -6, 6)
    return evidence, int(available.sum())


def matched(root, geometry, model_path, selection, oracle_lock=None):
    split = "test" if oracle_lock is not None else "val"
    people = admit(root, split)
    lock = selection["decisions"]["primary"]
    desc = lock["config"]
    if digest(model_path) != selection["weights"][desc["encoder"]]:
        raise ValueError("oracle must use the exact frozen IMU encoder")
    sizes = footprint(model_path, desc["encoder"] in LONG)
    base = sizes["heads"][desc["head"]]
    extra = 2 * sizes["maxKeyedSlotsPerHand"] + 6
    personal = base["personalScalars"] + int(lock["online"]) * base["onlineExtraBytes"] + extra
    if personal > 1024:
        raise ValueError("oracle exceeds the registered personal budget")
    geo = json.loads((geometry / "manifest.json").read_bytes())
    if geo["v3"] != MANIFEST_SHA256 or geo["source"] != OPTICAL_SHA256:
        raise ValueError("position oracle does not belong to v3")
    cfg = parts(desc)
    holders, exp, _ = collect(root, lane_e.Int8Joint(model_path), people, [cfg],
                              detailed=True, wide=desc["encoder"] in LONG)
    trials = holders[cfg]
    coefs = (crossfit(trials, len(people))[0] if split == "val" else
             [np.asarray(lock["coefficients"], dtype="f")] * len(people))
    if oracle_lock and (oracle_lock["selection"] != lock or oracle_lock["split"] != "val"):
        raise ValueError("oracle gain was not selected on the same IMU validation policy")
    if split == "val":
        gains = GAINS
    else:
        # A tie can select zero. Still measure the best strictly positive
        # validation setting so the held-out oracle actually receives position.
        active = max((float(g) for g in oracle_lock["comparison"] if float(g) > 0),
                     key=lambda g: (oracle_lock["comparison"][str(g)]["correct"], -g))
        gains = tuple(dict.fromkeys((0., oracle_lock["gain"], active)))
    raw = {g: np.zeros((len(people), 4), dtype=int) for g in gains}
    observed = emitted = supported = 0
    for i, person in enumerate(people):
        file = geometry / (person + ".npz")
        if digest(file) != geo["files"][person]:
            raise ValueError("private palm XY digest mismatch")
        with np.load(file) as s:
            clock, xy = s["time"], s["xy"]
        for mount in (0, 1):
            name = f"{person}-{mount}.npz"
            example = root / "joint/examples" / name
            with np.load(example) as f:
                ex = {k: f[k] for k in ("kind", "valid", "label", "hand", "time", "duration")}
            groups = support_indices(ex, 3)
            pair = load_streams(root / "joint/dense" / name, example)
            for r in (r for r in trials if r.person == i and r.wear == mount):
                if not len(r.obs.time):
                    continue
                head, obs, coef = r.head, r.obs, coefs[i]
                if lock["online"]:
                    scores = np.empty_like(obs.base)
                    key, p, _ = adapt(obs, head, coef, lock["updateAt"], save_scores=scores)
                else:
                    scores = obs.base.copy()
                    if head.directions is not None:
                        for k, d in enumerate(head.digits):
                            scores[:, k] += (obs.query[:, d].astype("f") @ head.directions[k].astype("f")) * np.float32(6 / 127**2)
                    key, p = obs.key, sigmoid(obs.features @ coef)
                np.testing.assert_array_equal(head.keys[scores.argmax(1)], key)
                keep = np.rint(100 * p) >= lock["threshold"]
                truth, scores = r.truth[keep], scores[keep]
                now = observe(clock, xy[r.side], obs.time[keep])
                rr = np.array([j for (h, _), ids in groups.items() if h == r.side for j in ids], dtype=int)
                # Check the annotation clock only after extracting XY from raw
                # marker columns. The position stream is independent of every press.
                np.testing.assert_array_equal(clock[np.searchsorted(clock, ex["time"][rr])], ex["time"][rr])
                stream = pair[r.side]
                ends = np.searchsorted(stream.time, ex["time"][rr] + .012, side="right") - 1
                early = observe(clock, xy[r.side], stream.time[ends])
                bf, count = position_evidence(early, ex["label"][rr], now, head.keys)
                observed += int(np.isfinite(now).all(1).sum())
                emitted += len(truth)
                supported += count
                for g in gains:
                    predicted = head.keys[(scores + g * bf).argmax(1)]
                    exact = np.sum(predicted == truth)
                    raw[g][i] += [exact, np.sum(truth >= 0) - exact,
                                  np.sum(truth == -1), np.sum(truth == UNMATCHED)]
    exposure = exp.sum(1)
    weights = cohort_weights(len(people))
    comparison = {str(g): dict(**point(metrics(x.sum(0), exposure.sum(0))),
                               ci=interval(x, exposure, weights)) for g, x in raw.items()}
    gain = (max(gains, key=lambda g: (comparison[str(g)]["correct"], -g))
            if split == "val" else oracle_lock["gain"])
    bootexp = weights @ exposure
    b = metrics(weights @ raw[0.], bootexp)
    def paired(g):
        diff = metrics(weights @ raw[g], bootexp) - b
        count_change = diff[:, 0] / bootexp[:, 0] * exposure[:, 0].sum()
        return (np.round(np.percentile(diff[:, -1], [2.5, 97.5]), 5).tolist(),
                np.round(np.percentile(count_change, [2.5, 97.5]), 2).tolist())
    wpm_ci, count_ci = paired(gain)
    report = dict(split=split, selection=lock, gain=gain, source=geo["source"],
                  targets=int(exposure[:, 0].sum()), emitted=emitted, observedXY=observed, supportedGroups=supported,
                  oraclePersonalScalars=personal, oracleExtraBytes=extra * 4, comparison=comparison,
                  pairedWpm95=wpm_ci, pairedCorrect95=count_ci)
    if split == "test":
        wpm_ci, count_ci = paired(active)
        report.update(activeDiagnosticGain=active, activeMinusNoPositionWpm95=wpm_ci, activeMinusNoPositionCorrect95=count_ci)
    return report
