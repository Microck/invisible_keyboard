"""Secondary calibration of the optical KDE's probability that its top key is correct.

The KDE's winner and class probabilities are preserved in the primary result.
This optional sensitivity calibrates top-label confidence on 20 training people.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from evaluate import (calibration_summary, density_geometry, density_logits, density_queries,
                      dump, posterior, read_records)


def log_odds(probability):
    p = np.clip(probability, 1e-9, 1 - 1e-9)
    return np.log(p) - np.log1p(-p)


def fit_top_label(rows):
    _, p, hit, _, _ = rows
    x, y = log_odds(p), hit.astype(float)

    def objective(params):
        intercept, slope = params
        score = intercept + slope*x
        residual = expit(score) - y
        # Weak unit-normal penalties on an offset of zero and a slope of one.
        loss = np.sum(np.logaddexp(0, score) - y*score)
        loss += .5*(intercept**2 + (slope-1)**2)
        grad = [residual.sum() + intercept, residual @ x + slope - 1]
        return loss, grad

    fit = minimize(objective, [0., 1.], method="L-BFGS-B", jac=True,
                   bounds=[(-12, 12), (0, 8)])
    if not fit.success:
        raise ValueError(f"top-label calibration fit failed: {fit.message}")
    return fit.x


def metrics(rows, params):
    people, confidence, hit, _, _ = rows
    calibrated = expit(params[0] + params[1]*log_odds(confidence))
    loss = np.where(hit, -np.log(np.maximum(calibrated, 1e-15)),
                    -np.log(np.maximum(1.-calibrated, 1e-15)))
    brier = (calibrated-hit)**2
    summary = calibration_summary((people, calibrated, hit, loss, brier))
    summary["mean_predicted_correct"] = summary.pop("estimated_bayes_top1")
    summary["mean_predicted_correct_cluster_ci95"] = summary.pop("estimated_top1_cluster_ci95")
    summary["binary_nll"] = summary.pop("nll")
    summary["binary_brier"] = summary.pop("brier")
    return summary


def predict(records, rung, geometry, config):
    groups = density_queries(records, rung, geometry)
    return posterior(density_logits(groups, config["bandwidth"]), config["temperature"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("examples", "sidecars", "primary", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    rungs = ["R1", "R2"]
    split = json.loads((args.examples / "splits.json").read_text())
    primary = json.loads(args.primary.read_text())["optical_posterior"]
    train = read_records(args.examples, args.sidecars, split["train"], rungs)
    val = read_records(args.examples, args.sidecars, split["val"], rungs)
    fits, result = {}, {}
    for rung in rungs:
        # Only the primary's two validation-selected settings are read.
        config = {k: primary[rung][k] for k in ("bandwidth", "temperature")}
        crossfit = []
        for person in split["train"]:
            donors = [r for r in train if r.person != str(person)]
            omitted = [r for r in train if r.person == str(person)]
            crossfit.append(predict(omitted, rung, density_geometry(donors, rung), config))
        rows = tuple(np.concatenate(a) for a in zip(*crossfit))
        params = fit_top_label(rows)
        geom = density_geometry(train, rung)
        fits[rung] = params, geom, config
        v = predict(val, rung, geom, config)
        result[rung] = dict(primary_config=config, intercept=float(params[0]), slope=float(params[1]),
                            crossfit_training_n=len(rows[0]),
                            validation_raw=metrics(v, (0., 1.)), validation_calibrated=metrics(v, params))
    # No test features or labels have been loaded above.
    test = read_records(args.examples, args.sidecars, split["test"], rungs)
    for rung, (params, geom, config) in fits.items():
        rows = predict(test, rung, geom, config)
        result[rung]["test_raw"] = metrics(rows, (0., 1.))
        result[rung]["test_calibrated"] = metrics(rows, params)
        print(rung, "calibrated confidence, actual, ECE10", *[
            result[rung]["test_calibrated"][k] for k in ("mean_predicted_correct", "empirical_top1", "ece10")
        ], flush=True)
    dump(args.output, result)


if __name__ == "__main__":
    main()
