"""Publish aggregate hardware rankings without exporting optical arrays or model bytes."""

import argparse
import json
from pathlib import Path

import numpy as np

from sweep import BASE, MODEL_SEED, PLACEMENTS, RATES, RENDER_SEED, Config, bracket, interval, participant_rates, summaries

COUNT_FIELDS = ("mapped", "valid", "eligible", "exact", "wrong", "abstain", "negatives", "negativeEmits")


def compact_groups(groups):
    def counts(row):
        return [row[k] for k in COUNT_FIELDS]

    return {
        "all": counts(groups["all"]),
        "participant": {p: counts(v) for p, v in groups["participant"].items()},
        "finger": {k: counts(v) for k, v in groups["finger"].items()},
        "mount": {m: counts(v) for m, v in groups["mount"].items()},
        "sameFingerSubstitutions": groups["sameFingerSubstitutions"],
    }


def choose_on_validation(rows):
    return min(rows, key=lambda r: (-r["valExact"], r["valNegativeEmits"], r["config"]))["config"]


def feasible(row):
    return 6 * 207 * row["rate"] <= 400_000


def selector_output(rows):
    return {"allRates": choose_on_validation(rows),
            "withinBusBudget": choose_on_validation([r for r in rows if feasible(r)])}


def trial_key(render_seed, model_seed):
    return f"{render_seed}/{model_seed}"


def design_contrasts(by_config, keys):
    """Matched contrasts on the supplied seeds at each chip's middle native ODR.

    Each participant draw carries every configuration in that contrast. Each
    included configuration has precisely the same mapped press denominator.
    """
    cells = {}
    for config, d in by_config.items():
        if all(key in d["seeds"] for key in keys):
            groups = [d["seeds"][k]["test"]["participant"] for k in keys]
            cells[config] = {p: dict(zip(COUNT_FIELDS, map(int, np.sum([g[p] for g in groups], axis=0))))
                             for p in groups[0]}
    def config(chip, position, reference):
        return Config(chip, position, reference, RATES[chip][1]).slug()

    tests = {"dorsumMinusWrist": [(config(chip, pos, "dorsum"), config(chip, pos, "wrist"))
                                   for chip in RATES for pos in PLACEMENTS]}
    for pos in PLACEMENTS[1:]:
        tests[f"{pos}MinusProximalOnDorsum"] = [(config(chip, pos, "dorsum"), config(chip, "proximal", "dorsum"))
                                               for chip in RATES]
    for chip in RATES:
        if chip != BASE.profile:
            tests[f"{chip}MinusRevAOnDorsum"] = [(config(chip, pos, "dorsum"), config(BASE.profile, pos, "dorsum"))
                                                 for pos in PLACEMENTS]
    contrasts = {}
    for name, pairs in tests.items():
        if any(cfg not in cells for pair in pairs for cfg in pair):
            continue
        people = sorted(cells[pairs[0][0]])
        draws = np.indices((len(people),) * len(people), dtype=np.int16).reshape(len(people), -1).T
        out = {"matchedConfigPairs": len(pairs), "pairs": pairs}
        for field in ("exact", "wrong"):
            diff = {p: {"mapped": sum(cells[a][p]["mapped"] for a, _ in pairs),
                         field: sum(cells[a][p][field] - cells[b][p][field] for a, b in pairs)} for p in people}
            out[field + "DeltaPp"] = 100 * sum(r[field] for r in diff.values()) / sum(r["mapped"] for r in diff.values())
            out[field + "Delta95Pp"] = interval(participant_rates(diff, field, people, draws))
        contrasts[name] = out
    return contrasts


def balanced_seed_averages(by_config, ranks, primary):
    """Average over a complete, balanced grid of completed render and fit seeds."""
    full_configs = {r["config"] for r in primary}
    by_render = {}
    for (render_seed, fit_seed), rows in ranks.items():
        if {r["config"] for r in rows} == full_configs:
            by_render.setdefault(render_seed, set()).add(fit_seed)
    fit_seeds = sorted(set.intersection(*by_render.values()))
    keys = [trial_key(render, fit) for render in sorted(by_render) for fit in fit_seeds]
    means = {}
    for config in sorted(full_configs):
        seeds = by_config[config]["seeds"]
        persons = sorted(seeds[keys[0]]["test"]["participant"])
        means[config] = {p: dict(zip(COUNT_FIELDS, map(int, np.sum(
            [seeds[k]["test"]["participant"][p] for k in keys], axis=0)))) for p in persons}
    people = sorted(means[BASE.slug()])
    draws = np.indices((len(people),) * len(people), dtype=np.int16).reshape(len(people), -1).T
    ref = participant_rates(means[BASE.slug()], "exact", people, draws)
    out = []
    for config in sorted(full_configs):
        seeds = by_config[config]["seeds"]
        total_n = sum(c["mapped"] for c in means[config].values())
        exact = participant_rates(means[config], "exact", people, draws)
        wrong = participant_rates(means[config], "wrong", people, draws)
        val = {f: sum(seeds[k]["val"]["all"][COUNT_FIELDS.index(f)] for k in keys)
               for f in ("mapped", "exact", "negativeEmits")}
        out.append({"config": config, "rate": by_config[config]["rate"], "valExact": val["exact"],
                    "valNegativeEmits": val["negativeEmits"], "meanValExactPercent": 100 * val["exact"] / val["mapped"],
                    "meanTestExactPercent": 100 * sum(c["exact"] for c in means[config].values()) / total_n,
                    "meanTestExact95Percent": interval(exact),
                    "meanTestExactDeltaPp": 100 * sum(means[config][p]["exact"] - means[BASE.slug()][p]["exact"] for p in people) / total_n,
                    "meanTestExactDelta95Pp": interval(exact - ref),
                    "meanTestSameFingerPercent": 100 * sum(c["wrong"] for c in means[config].values()) / total_n,
                    "meanTestSameFinger95Percent": interval(wrong),
                    "rangeTestExactPercent": [min(seeds[k]["exactPercent"] for k in keys), max(seeds[k]["exactPercent"] for k in keys)]})
    return {"seedCells": keys, "validationSelected": selector_output(out), "configurations": out}


def fmt_ranked(rows):
    lines = [
        "# Hardware configurations ranked by held-out exact keys",
        "",
        f"The table uses render seed {RENDER_SEED} and Lane I fit seed {MODEL_SEED}, three personal taps per supported slot and zero margin. Each of six held-out people contributes the same presses under two simulated mount settings, for 1,581 distinct mapped presses and 3,162 mapped observations. Same-finger substitutions, abstentions and exact predictions partition that denominator. The negative column counts emissions on 3,600 out-of-layout or noncanonical contacts. Equal held-out exact counts share a test rank.",
        "",
        "| Test rank | Val rank | IMU | Finger board | Reference | ODR, Hz | Exact / 3,162 (% [95% CI]) | Same-finger errors (% [95% CI]) | Abstain | Negative emits | Paired exact change, pp [95% CI] |",
        "|---:|---:|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        rank = 1 + sum(other["exact"] > r["exact"] for other in rows)
        high = "*" if not feasible(r) else ""
        lines.append(
            f"| {rank} | {r['valRank']} | {r['profile'].upper()} | {r['placement']} | {r['reference']} | "
            f"{r['rate']}{high} | {r['exact']} ({r['exactPercent']:.1f} {bracket(r['exact95Percent'])}) | "
            f"{r['wrong']} ({r['sameFingerPercent']:.1f} {bracket(r['sameFinger95Percent'])}) | "
            f"{r['abstain']} | {r['negativeEmits']} | {r['exactDeltaPp']:+.2f} {bracket(r['exactDelta95Pp'])} |"
        )
    lines.extend(["", "A star marks ideal bus service. Six serialized 207-clock reads per conversion exceed the 400 kHz Rev-A budget at these native sensor rates. All rows use the same 200 Hz controller aggregate and 40-frame window.", "",
                  "Intervals enumerate all 46,656 ordered resamples of six participants with replacement. Exact and substitution percentages use all mapped targets, including invalid windows. The paired comparison reuses the participant draw for the Rev-A proximal/dorsum 208 Hz reference. Intervals condition on these six people and the indicated seeds. They are unadjusted for multiple configurations.", "",
                  "The JSON reports counts by participant, finger and mount, key-to-key substitution counts, model hashes and results for each seed. Validation selection maximizes exact mapped keys and breaks ties by fewer negative emissions, then configuration name. [Aggregate evidence](results.json)", ""])
    return "\n".join(lines)


def fmt_seed_averages(primary, balanced):
    required = {trial_key(r, m) for r in (3109, 3110) for m in (1703, 1704, 1705)}
    if len(primary) != 72 or set(balanced["seedCells"]) != required:
        return ""
    configurations = {r["config"]: r for r in primary}
    rows = sorted(balanced["configurations"], key=lambda v: (-v["meanTestExactPercent"],
                                                            v["meanTestSameFingerPercent"], v["config"]))
    lines = ["", "<details>", "<summary>All 72 configurations averaged over both render seeds and three fit seeds</summary>", "",
             "The six cells cross render seeds 3109 and 3110 with fit seeds 1703, 1704 and 1705. The range is the smallest and largest exact percentage across the six cells. Pooled percentages give each cell equal weight. Each participant bootstrap draw carries all six cells and both simulated mount settings together. The population still has six held-out participants and 1,581 distinct mapped presses.", "",
             "| Rank | IMU | Finger board | Reference | ODR, Hz | Mean exact % [95% CI] | Exact range, % | Pooled same-finger errors % [95% CI] |",
             "|---:|---|---|---|---:|---:|---:|---:|"]
    for a in rows:
        c = configurations[a["config"]]
        rank = 1 + sum(other["meanTestExactPercent"] > a["meanTestExactPercent"] for other in rows)
        high = "*" if not feasible(c) else ""
        lines.append(f"| {rank} | {c['profile'].upper()} | {c['placement']} | {c['reference']} | {c['rate']}{high} | "
                     f"{a['meanTestExactPercent']:.1f} {bracket(a['meanTestExact95Percent'])} | "
                     f"{bracket(a['rangeTestExactPercent'])} | {a['meanTestSameFingerPercent']:.1f} "
                     f"{bracket(a['meanTestSameFinger95Percent'])} |")
    return "\n".join([*lines, "", "</details>", ""])


def publish(work, output):
    results = [json.loads(path.read_text()) for path in sorted((work / "results").glob("*.json"))]
    ranked = summaries(results)
    if not ranked:
        raise ValueError("no completed configurations to publish")
    ranks = {}
    for row in ranked:
        row["config"] = Config(**{k: row[k] for k in ("profile", "placement", "reference", "rate")}).slug()
        key = (row["renderSeed"], row["modelSeed"])
        ranks.setdefault(key, []).append(row)
    for rows in ranks.values():
        for rank, row in enumerate(sorted(rows, key=lambda r: (-r["valExact"], r["valNegativeEmits"], r["config"])), 1):
            row["valRank"] = rank
    primary = ranks[(RENDER_SEED, MODEL_SEED)]
    config_hashes, shared_hashes, by_config = {}, None, {}
    lookup = {(r["config"], *key): r for key, rows in ranks.items() for r in rows}
    for r in results:
        cfg = Config(**r["config"])
        hashes = r["sourceHashes"].copy()
        profile_hash = hashes.pop(cfg.profile + ".json")
        if cfg.profile in config_hashes and config_hashes[cfg.profile] != profile_hash:
            raise ValueError("two profile hashes in one report")
        config_hashes[cfg.profile] = profile_hash
        if shared_hashes is None:
            shared_hashes = hashes
        if shared_hashes != hashes:
            raise ValueError("mixed source, binary or optical hashes in report")
        d = by_config.setdefault(cfg.slug(), {**r["config"], "readClocksPerSecond": cfg.rate * 6 * 207,
                                              "idealBusService": cfg.rate * 6 * 207 > 400_000, "seeds": {}})
        seeds = (r["renderSeed"], r["modelSeed"])
        row = lookup[(cfg.slug(), *seeds)]
        metrics = {k: row[k] for k in ("exactPercent", "exact95Percent", "sameFingerPercent",
                                       "sameFinger95Percent", "exactDeltaPp", "exactDelta95Pp")}
        d["seeds"][trial_key(*seeds)] = {
            "modelSha256": r["modelSha256"], "fitFailure": r["fitFailure"],
            "cleanTrainingContacts": r["cleanTrainingContacts"], **metrics,
            "val": compact_groups(r["splits"]["val"]), "test": compact_groups(r["splits"]["test"]),
        }
    # On a given render seed, average over model seeds for each row. Include only
    # complete, balanced configurations in this selection so partially rerun fits
    # never compete against fuller estimates. Validation labels alone set ranks.
    across_fits = {}
    for render_seed in sorted({k[0] for k in ranks}):
        seed_keys = [k for k in ranks if k[0] == render_seed]
        covers = [set(r["config"] for r in ranks[k]) for k in seed_keys]
        covered = sorted(set.intersection(*covers))
        averages = []
        for config in covered:
            rr = [lookup[(config, *k)] for k in seed_keys]
            c = by_config[config]
            averages.append({"config": config, "rate": c["rate"], "valExact": sum(r["valExact"] for r in rr),
                             "valNegativeEmits": sum(r["valNegativeEmits"] for r in rr),
                             "meanTestExactPercent": float(np.mean([r["exactPercent"] for r in rr])),
                             "rangeTestExactPercent": [min(r["exactPercent"] for r in rr), max(r["exactPercent"] for r in rr)],
                             "meanSameFingerPercent": float(np.mean([r["sameFingerPercent"] for r in rr]))})
        across_fits[str(render_seed)] = {"fitSeeds": [k[1] for k in seed_keys], "sharedConfigCount": len(covered),
                                         "validationSelected": selector_output(averages), "configurations": averages}
    balanced = balanced_seed_averages(by_config, ranks, primary)
    effect_seeds = balanced["seedCells"]
    effects = design_contrasts(by_config, effect_seeds)
    one_seed = [design_contrasts(by_config, [key]) for key in effect_seeds]
    for name, e in effects.items():
        for field in ("exact", "wrong"):
            values = [r[name][field + "DeltaPp"] for r in one_seed]
            e[field + "DeltaSeedRangePp"] = [min(values), max(values)]
    document = {
        "protocol": {"primaryRenderSeed": RENDER_SEED, "primaryFitSeed": MODEL_SEED,
                     "bootstrap": "all 6^6 ordered draws of six participants, percentile 2.5/97.5; pooled mapped contacts per draw; paired delta vs Rev-A base",
                     "base": BASE.slug(), "countFields": list(COUNT_FIELDS), "shots": 3, "margin": 0,
                     "fitSteps": 700, "windowMilliseconds": 200, "distinctTestMappedPresses": 1581,
                     "trainParticipants": 20, "valParticipants": 4, "testParticipants": 6,
                     "mounts": [0, 1], "rotationSeed": "7907 + 2 * participant + mount",
                     "keyPairs": "Counts of wrong mapped emissions from oracle finger to another slot on the same finger.",
                     "seedAverages": "Average only complete render by model seed cells. Bootstrap all of a participant's config and seed repeats together. valExact and valNegativeEmits sum across the indicated seed cells.",
                     "rateExceedsBusWhen": "6 * 207 * native ODR > 400000"},
        "sourceHashes": shared_hashes, "profileHashes": config_hashes,
        "primaryRanking": [r["config"] for r in primary],
        "selectionBySeed": {trial_key(*k): {"count": len(v), **selector_output(v)} for k, v in ranks.items()},
        "acrossFitSeeds": across_fits, "balancedSeedAverages": balanced,
        "pairedDesignEffectsPrimary": design_contrasts(by_config, [trial_key(RENDER_SEED, MODEL_SEED)]),
        "pairedDesignEffectsBalanced": effects,
        "configurations": by_config,
    }
    output.mkdir(exist_ok=True, parents=True)
    # One compact JSON line per configuration keeps the full audit data small.
    path = output / "results.json"
    sections = [f"  {json.dumps(k)}: {json.dumps(v, separators=(',', ':'), allow_nan=False)}"
                for k, v in document.items() if k != "configurations"]
    configs = [f"    {json.dumps(k)}: {json.dumps(v, separators=(',', ':'), allow_nan=False)}"
               for k, v in sorted(by_config.items())]
    sections.append('  "configurations": {\n' + ',\n'.join(configs) + '\n  }')
    tmp = path.with_suffix(".tmp")
    tmp.write_text('{\n' + ',\n'.join(sections) + '\n}\n')
    tmp.replace(path)
    ranking = output / "ranking.md"
    tmp = ranking.with_suffix(".tmp")
    tmp.write_text(fmt_ranked(primary) + fmt_seed_averages(primary, balanced))
    tmp.replace(ranking)
    print(len(results), "seed/configuration rows,", len(primary), "primary rows", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    publish(args.work, args.output)
