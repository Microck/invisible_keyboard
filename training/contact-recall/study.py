"""Fit the detector operating point on training people and evaluate the frozen choice."""

import argparse
from collections import Counter
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from detector import Archive, BASE, THRESHOLDS, V3
from measure import recording


def pooled(rows):
    total = Counter()
    for row in rows:
        total.update(row)
    return total


def metrics(r):
    return {**{k: 100*r["all/"+k]/r["all/target"] for k in ("event", "hand", "owner", "any", "top3", "top1")},
            "exactPct": 100*r["exact"]/r["all/target"],
            "falsePerMin": 60*r["unmatched"]/r["seconds"],
            "extraKeysPerMin": 60*r["extra"]/r["seconds"],
            "effectiveWpm": 12*r["all/target"]/r["seconds"]*r["exact"] /
                            (r["all/target"] + r["emissions"] - r["exact"])}


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def cohort(archive, config, split, cache):
    people = {}
    for n, p in enumerate(archive.splits[split], 1):
        private = cache / f"{p}.json"
        if not private.exists():
            mounts = [recording(archive, f"{p}-{m}", config) for m in (0, 1)]
            write(private, {k: pooled(m[k] for m in mounts) for k in mounts[0]})
        people[p] = json.loads(private.read_text())
        print(f"{split} {n}/{len(archive.splits[split])}", flush=True)
    totals = {k: pooled(s[k] for s in people.values()) for k in next(iter(people.values()))}
    return people, totals


def curve(totals):
    return {s: {**{k: v for k, v in totals[f"{s}/15"].items() if "/" not in k or k.startswith("all/")},
                **metrics(totals[f"{s}/15"])} for s in map(str, THRESHOLDS)}


def intervals(people, settings):
    # Keep both mounts, thresholds and tolerance widths paired within a person.
    n = len(people)
    draws = np.array(list(product(range(n), repeat=n)))
    def samples(setting, ms):
        rows = [r[f"{setting}/{ms}"] for r in people.values()]
        names = [k for k in rows[0] if "/" not in k or k.startswith("all/") or k.startswith("gate/")]
        table = np.array([[r.get(k, 0) for k in names] for r in rows])
        total = dict(zip(names, table[draws].sum(1).T))
        value = metrics(total)
        if "gate/cosine" in total:
            value["shapeMissPct"] = 100*(total.get("gate/hasTemplates", 0) - total["gate/cosine"]) / total["all/target"]
        return value

    def ci(values):
        return {k: np.percentile(v, [2.5, 97.5]).round(5).tolist() for k, v in values.items()}

    bounds, paired = {}, {}
    for ms in (15, 30):
        base = samples(BASE, ms)
        for s in settings:
            observed = samples(s, ms) if s != BASE else base
            bounds[f"{s}/{ms}"] = ci(observed)
            if s != BASE:
                paired[f"{s}/{ms}"] = ci({k: v-base[k] for k, v in observed.items() if k in base})
    return bounds, paired


def by_typist(people, settings, path):
    stages = ("target", "event", "hand", "owner", "intent", "head", "any", "top3", "top1")
    with path.open("w") as out:
        writer = csv.writer(out)
        writer.writerow(["typist", "threshold", "tolerance_ms", "group", *stages,
                         "events_all", "unmatched_all", "exact_keys_all", "extra_keys_all"])
        for person, reports in people.items():
            for s in settings:
                for ms in (15, 30):
                    r = reports[f"{s}/{ms}"]
                    for group in sorted(k.split("/")[0] for k in r if k.endswith("/target")):
                        totals = [r[k] for k in ("events", "unmatched", "exact", "extra")] if group == "all" else [""]*4
                        writer.writerow([person, s, ms, group, *(r[group+"/"+k] for k in stages), *totals])


def main(root, private, output):
    archive = Archive(root)
    if private.resolve().is_relative_to(HERE.parents[1]):
        raise ValueError("private count files must stay outside the checkout")
    config = json.loads((HERE.parent / "evidence/recorded-session/ownership-selection.json").read_text())["selected"]
    signature = hashlib.sha256(b"".join((HERE / f).read_bytes() for f in ("detector.py", "measure.py"))).hexdigest()[:16]
    cache = private / signature
    cache.mkdir(parents=True, exist_ok=True)
    _, train = cohort(archive, config, "train", cache)
    train_curve = curve(train)
    chosen = max(train_curve, key=lambda s: (train_curve[s]["effectiveWpm"], -train_curve[s]["falsePerMin"]))
    write(cache / "selection.json", {"threshold": chosen, "selectionMetric": "training effective WPM", "curve": train_curve})
    print(f"Locked training threshold {chosen}", flush=True)
    people, test = cohort(archive, config, "test", cache)
    reference = test[f"{BASE}/15"]
    if [reference[k] for k in ("all/target", "events", "gate/receipt", "exact", "wrong", "extra", "negativeKeys")] != [
            3162, 1544, 340, 106, 49, 353, 128]:
        raise ValueError("integrated counts differ from the v3 reference")
    selected = list(dict.fromkeys([BASE, chosen]))
    ci, paired = intervals(people, selected)
    by_typist(people, selected, private / "by-typist.csv")
    write(output, {"manifest": V3, "train": {"people": len(archive.splits["train"]), "selected": chosen,
                                             "curve": train_curve},
                   "test": {"people": len(people), "curve": curve(test), "intervals": ci, "paired": paired,
                            "counts": {f"{s}/{ms}": test[f"{s}/{ms}"] for s in selected for ms in (15, 30)}}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v3", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("aggregate", type=Path)
    args = parser.parse_args()
    main(args.v3, args.private, args.aggregate)
