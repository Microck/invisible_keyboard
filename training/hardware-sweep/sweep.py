"""Score counterfactual sensor streams with Lane I's locked three-shot protocol.

Run inside a Crabbox. Private output retains restartable descriptors and fitted
weights. Only the aggregate results and the Markdown table may be published.
"""

import argparse
import hashlib
import itertools
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LANE_I = HERE.parent / "key-identity"
sys.path.insert(0, str(LANE_I))
import experiment
import features
import metric
import verify


@dataclass(frozen=True)
class Config:
    profile: str = "lsm6ds3tr-c"
    placement: str = "proximal"
    reference: str = "dorsum"
    rate: int = 208

    def slug(self):
        return f"{self.profile}_{self.placement}_{self.reference}_{self.rate}"


BASE = Config()
RATES = {
    "lsm6ds3tr-c": (104, 208, 416),
    "bmi270": (100, 200, 400),
    "lsm6dsv16x": (120, 240, 480),
    "lsm6dsv80x": (120, 240, 480),
}
PLACEMENTS = ("proximal", "middle", "distal")
REFERENCES = ("dorsum", "wrist")
OFAT = (
    BASE,
    *(Config(placement=p) for p in PLACEMENTS[1:]),
    Config(reference="wrist"),
    *(Config(profile=p, rate=r[1]) for p, r in RATES.items() if p != BASE.profile),
    Config(rate=104),
    Config(rate=416),
)
MODEL_SEED = 1703
RENDER_SEED = 3109
STEPS = 700
MOUNTS = (0, 1)


def parse_config(value):
    try:
        profile, placement, reference, rate = value.split(",")
        rate = int(rate)
        if rate in RATES[profile] and placement in PLACEMENTS and reference in REFERENCES:
            return Config(profile, placement, reference, rate)
    except (ValueError, KeyError):
        pass
    raise argparse.ArgumentTypeError("expected profile,placement,reference,native_odr_hz")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def identity(frozen, pose_hash, config, render_seed):
    # Bind cache reuse to this checkout, the compiled acquisition wrapper and
    # the exact private per-person optical arrays used by this process.
    inputs = [
        Path(__file__), HERE / "render.py", HERE / "prepare.py", LANE_I / "features.py",
        LANE_I / "metric.py", LANE_I / "experiment.py", frozen / "MANIFEST.json",
        REPO / "twin/profiles" / (config.profile + ".json"),
        Path(os.environ["IK_SWEEP_RENDERER"]),
    ]
    hashes = {str(p.name): experiment.digest(p) for p in inputs}
    hashes["privatePoseInventory"] = pose_hash
    data = {"config": asdict(config), "renderSeed": render_seed, "sourceHashes": hashes}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(), data


def describe_session(task):
    from render import render_session

    examples, poses, cache, participant, mount, config, render_seed, training = task
    path = cache / f"{participant}-{mount}.npz"
    if path.is_file():
        return
    with np.load(examples / path.name, allow_pickle=False) as frozen:
        press = frozen["kind"] == 0
        meta = {k: frozen[k][press] for k in ("time", "hand", "finger", "label", "kind")}
        duration = float(frozen["duration"])
    history = render_session(
        poses, {k: meta[k] for k in ("time", "hand")}, participant, mount, config.profile,
        config.placement, config.reference, config.rate, render_seed,
    )
    if history["precontact"].shape != (len(meta["time"]), 40, 6, 6):
        raise ValueError("every frozen press needs a 40-frame pre-contact window or placeholder")
    if history["precontact"].dtype != np.int16:
        raise ValueError("expected signed 16-bit sensor counts")
    inputs = {**meta, **history}
    x, covered = features.reach_features(inputs, 200)
    record = dict(
        **meta, x=x, valid=covered == 40, early=meta["time"] + 0.012 < 0.4 * duration,
        later=meta["time"] >= 0.5 * duration + 0.1,
    )
    if training:
        rng = np.random.default_rng(7907 + 2 * int(participant) + mount)
        record["rotated"], _ = features.reach_features(inputs, 200, features.mount_rotations(rng))
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    with tmp.open("wb") as stream:
        np.savez(stream, **record)
    tmp.replace(path)


def records(cache, people, training):
    result = []
    for participant in people:
        for mount in MOUNTS:
            with np.load(cache / f"{participant}-{mount}.npz", allow_pickle=False) as f:
                r = {k: f[k] for k in f.files if k != "rotated"}
                r.update(participant=participant, mount=mount, augmented=False)
                result.append(r)
                if training:
                    result.append({**r, "x": f["rotated"], "augmented": True})
    return result


def score(model, recs, layout):
    if model is not None:
        z = [model.encode(r["x"]) for r in recs]
        run = experiment.record_predictions(model, metric, recs, z, "shrink", 3, check_personal=True)
    else:
        # A stream can fail the acquisition gates for every fitting contact.
        # With no trained classifier every query abstains, including valid ones.
        run = {name: np.concatenate([r[name][r["later"]] for r in recs])
               for name in ("label", "valid", "finger", "hand")}
        run["target"] = run.pop("label")
        for name in ("participant", "mount"):
            run[name] = np.concatenate([np.full(r["later"].sum(), r[name]) for r in recs])
        run["pred"] = np.full(len(run["target"]), -1)
        run["confidence"] = np.zeros(len(run["target"]))
        run["eligible"] = np.zeros(len(run["target"]), dtype=bool)
    grouped = experiment.groups(run, 0, layout)
    c = grouped["all"]
    if c["mapped"] != c["exact"] + c["wrong"] + c["abstain"]:
        raise ValueError("mapped denominator mismatch")
    if c["wrong"] != sum(grouped["sameFingerSubstitutions"].values()):
        raise ValueError("same-finger confusion matrix mismatch")
    for a, b in zip(recs[::2], recs[1::2]):
        for field in ("time", "hand", "finger", "label", "early", "later"):
            if not np.array_equal(a[field], b[field]):
                raise ValueError(f"replicate mounts do not replay identical {field}")
    # The two mounts replay exactly the same press rows from each participant.
    grouped["distinctMappedPresses"] = sum(
        int(((r["label"] >= 0) & r["later"]).sum()) for r in recs[::2]
    )
    if 2 * grouped["distinctMappedPresses"] != c["mapped"]:
        raise ValueError("replicate denominator mismatch")
    return grouped


def fit_and_score(args, config, layout, split, cache, source, model_seed):
    model_path = cache / f"model-{model_seed}.npz"
    train = records(cache, split["train"], True)
    clean_train = sum(int(r["valid"].sum()) for r in train if not r["augmented"])
    fit_failure = None
    if clean_train == 0:
        fit_failure = "no valid training contacts"
    elif not model_path.exists():
        try:
            model = metric.fit(train, method="episodic", seed=model_seed, steps=STEPS)
        except ValueError as exc:
            if str(exc) != "no early-support/later-query training episodes":
                raise
            fit_failure = str(exc)
        else:
            tmp = model_path.with_suffix(".tmp")
            model.save(tmp)
            tmp.replace(model_path)
    del train
    model = None if fit_failure else metric.load(model_path)
    result = {
        **source, "modelSeed": model_seed, "cleanTrainingContacts": clean_train, "fitFailure": fit_failure,
        "modelSha256": experiment.digest(model_path) if model else None,
        "steps": STEPS, "rotationSeed": "7907 + 2 * participant + mount",
        "shots": 3, "margin": 0, "mounts": list(MOUNTS), "splits": {},
    }
    for name, expected in (("val", 2606), ("test", 3162)):
        recs = records(cache, split[name], False)
        grouped = score(model, recs, layout)
        if grouped["all"]["mapped"] != expected:
            raise ValueError(f"unexpected {name} denominator {grouped['all']['mapped']}")
        result["splits"][name] = grouped
    out = result_path(args.work, config, args.render_seed, model_seed)
    write_json(out, result)
    print(out.name, result["splits"]["test"]["all"], flush=True)


def result_path(work, config, render_seed, model_seed):
    return work / "results" / f"{config.slug()}_r{render_seed}_m{model_seed}.json"


def run_config(args, config, split, layout):
    key, source = identity(args.frozen, args.pose_hash, config, args.render_seed)
    cache = args.work / "private" / config.slug() / key
    cache.mkdir(parents=True, exist_ok=True)
    pending = []
    for seed in args.model_seeds:
        path = result_path(args.work, config, args.render_seed, seed)
        if path.exists():
            stored = json.loads(path.read_text())
            if any(stored[k] != v for k, v in source.items()):
                raise ValueError(f"existing {path.name} has a different source; use a fresh workdir")
        else:
            pending.append(seed)
    if not pending:
        return
    tasks = [
        (args.frozen / "examples", args.poses, cache, p, m, config, args.render_seed, s == "train")
        for s in ("train", "val", "test") for p in split[s] for m in MOUNTS
        if not (cache / f"{p}-{m}.npz").is_file()
    ]
    print(config.slug(), "sessions to describe", len(tasks), flush=True)
    if args.jobs == 1:
        for t in tasks:
            describe_session(t)
    elif tasks:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            for i, _ in enumerate(pool.map(describe_session, tasks), 1):
                if i % 10 == 0:
                    print(config.slug(), "sessions described", i, "/", len(tasks), flush=True)
    for seed in pending:
        fit_and_score(args, config, layout, split, cache, source, seed)


def participant_rates(grouped, field, people, draws):
    """Pooled contact rate under each equally likely participant bootstrap draw."""
    numer = np.array([grouped[p][field] for p in people], dtype=float)
    denom = np.array([grouped[p]["mapped"] for p in people], dtype=float)
    return numer[draws].sum(1) / denom[draws].sum(1)


def interval(values):
    return [float(v) for v in np.percentile(100 * values, [2.5, 97.5])]


def summaries(results):
    groups = {}
    for r in results:
        groups.setdefault((r["renderSeed"], r["modelSeed"]), {})[Config(**r["config"])] = r
    rows = []
    for seeds, configs in sorted(groups.items()):
        reference = configs.get(BASE)
        batch = []
        for config, result in configs.items():
            test = result["splits"]["test"]
            by_person = test["participant"]
            people = sorted(by_person)
            draws = np.indices((len(people),) * len(people), dtype=np.int16).reshape(len(people), -1).T
            exact = participant_rates(by_person, "exact", people, draws)
            wrong = participant_rates(by_person, "wrong", people, draws)
            overall = test["all"]
            val = result["splits"]["val"]["all"]
            row = {
                **asdict(config), "renderSeed": seeds[0], "modelSeed": seeds[1],
                "valExact": val["exact"], "valMapped": val["mapped"],
                "valNegativeEmits": val["negativeEmits"], **overall,
                "exactPercent": 100 * overall["exact"] / overall["mapped"],
                "sameFingerPercent": 100 * overall["wrong"] / overall["mapped"],
                "exact95Percent": interval(exact), "sameFinger95Percent": interval(wrong),
                "distinctMappedPresses": test["distinctMappedPresses"],
            }
            if reference:
                ref = reference["splits"]["test"]["participant"]
                if set(people) != set(ref) or any(by_person[p]["mapped"] != ref[p]["mapped"] for p in people):
                    raise ValueError("paired comparison requires identical held-out participant denominators")
                ref_counts = reference["splits"]["test"]["all"]
                row["exactDeltaPp"] = 100 * (overall["exact"] - ref_counts["exact"]) / overall["mapped"]
                row["exactDelta95Pp"] = interval(exact - participant_rates(ref, "exact", people, draws))
            batch.append(row)
        # Validation ranks are reported independently from the descriptive test sort.
        val_order = sorted(batch, key=lambda r: (-r["valExact"], r["valNegativeEmits"], r["profile"], r["rate"]))
        for i, row in enumerate(val_order, 1):
            row["valRank"] = i
        rows.extend(sorted(batch, key=lambda r: (-r["exact"], r["wrong"], r["valRank"])))
    return rows


def bracket(ci):
    return f"[{ci[0]:.1f}, {ci[1]:.1f}]"


def summarize(work):
    results = [json.loads(p.read_text()) for p in sorted((work / "results").glob("*.json"))]
    rows = summaries(results)
    if not rows:
        return
    write_json(work / "ranked.json", rows)
    lines = [
        "| IMU | Digit | Reference | ODR (Hz) | Render / fit seed | Val rank | Exact / mapped | Exact % [95% CI] | Same-finger errors (% [95% CI]) | Abstain | Negative emits / negatives | Paired exact change (pp [95% CI]) |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        delta = f"{r['exactDeltaPp']:+.1f} {bracket(r['exactDelta95Pp'])}" if "exactDeltaPp" in r else "pending comparator"
        lines.append(
            f"| {r['profile']} | {r['placement']} | {r['reference']} | {r['rate']} | "
            f"{r['renderSeed']} / {r['modelSeed']} | {r['valRank']} | {r['exact']}/{r['mapped']} | "
            f"{r['exactPercent']:.1f} {bracket(r['exact95Percent'])} | {r['wrong']} "
            f"({r['sameFingerPercent']:.1f} {bracket(r['sameFinger95Percent'])}) | {r['abstain']} | "
            f"{r['negativeEmits']}/{r['negatives']} | {delta} |"
        )
    lines += ["", "Percentile intervals enumerate all 6⁶ = 46,656 ordered draws of six held-out people with replacement. Each draw preserves both mounts and every press from that person. The denominator is all mapped contacts, including invalid windows. The paired change uses the same draws for the Rev-A 208 Hz proximal/dorsum reference. Intervals condition on the reported seeds."]
    tmp = work / "ranked.md.tmp"
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(work / "ranked.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path, help="verified Modal volume root containing MANIFEST.json")
    parser.add_argument("poses", type=Path, help="private prepare.py output directory")
    parser.add_argument("work", type=Path, help="private result, descriptor and fit directory")
    parser.add_argument("--config", type=parse_config, action="append", help="repeat to specify rows")
    parser.add_argument("--factorial", action="store_true", help="cross all 72 configurations")
    parser.add_argument("--render-seed", type=int, default=RENDER_SEED)
    parser.add_argument("--model-seeds", type=int, nargs="+", default=[MODEL_SEED])
    parser.add_argument("--jobs", type=int, default=1, help="parallel rendering workers per configuration")
    parser.add_argument("--summarize-only", action="store_true")
    args = parser.parse_args()
    if args.work.resolve().is_relative_to(REPO) or args.jobs < 1:
        parser.error("use a private work directory outside this checkout and a positive worker count")
    if args.summarize_only:
        summarize(args.work)
        return
    if args.config and args.factorial:
        parser.error("choose --config or --factorial")
    verify.verify(args.frozen)
    split = json.loads((args.frozen / "examples/splits.json").read_text())
    layout = json.loads((args.frozen / "examples/layout.json").read_text())
    pose_inventory = {
        p: experiment.digest(args.poses / f"{p}.npz") for people in split.values() for p in people
    }
    args.pose_hash = hashlib.sha256(json.dumps(pose_inventory, sort_keys=True).encode()).hexdigest()
    configs = args.config or OFAT
    if args.factorial:
        configs = list(dict.fromkeys((*OFAT, *(
            Config(profile, placement, ref, rate) for profile, rates in RATES.items()
            for placement, ref, rate in itertools.product(PLACEMENTS, REFERENCES, rates)
        ))))
    for config in configs:
        run_config(args, config, split, layout)
        summarize(args.work)


if __name__ == "__main__":
    main()
