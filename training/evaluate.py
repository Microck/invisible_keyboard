"""Frozen, participant-disjoint evaluation. Truth is joined after continuous decisions."""
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import sys

import numpy as np
from captures import FINGERS, HANDS, events, recording
from generate import DEVELOPMENT_USERS, EVALUATION_USERS
from inference import Encoder, baseline


@dataclass
class Head:
    means: np.ndarray
    variance: np.ndarray
    ids: np.ndarray
    fingers: np.ndarray
    threshold: float
    faults: list


def personal_head(ex, features, slots, hand, count):
    rows = (ex["block"] == 0) & (ex["hand"] == hand)
    ids = [i for i, s in enumerate(slots) if s["hand"] == HANDS[hand]]
    indices = [np.flatnonzero(rows & (ex["label"] == i))[:count] for i in ids]
    take = np.stack(indices)
    groups = features[take]
    means = groups.mean(1)
    variance = np.maximum(((groups - means[:, None]) ** 2).mean((0, 1)), .0025)
    fingers = np.array([FINGERS.index(slots[i]["finger"]) for i in ids])
    t = (ex["block"] == 1) & (ex["hand"] == hand)
    taps = t & (ex["label"] >= 0)
    idle = t & ~taps
    maximum_idle = ex["levels"][idle, 1].max()
    minimum_tap = ex["levels"][taps, 1].min()
    threshold = (maximum_idle + minimum_tap) / 2
    faults = []
    if count < 3:
        faults.append("insufficient-shots")
    if not ex["valid"][take].all() or not ex["valid"][t | (rows & (ex["label"] < 0))].all():
        faults.append("invalid-window")
    expected = [FINGERS.index(slots[i]["finger"]) for i in ex["label"][taps]]
    if (ex["finger"][take] != fingers[:, None]).any() or (ex["finger"][taps] != expected).any():
        faults.append("acting-finger")
    if maximum_idle >= minimum_tap:
        faults.append("threshold-overlap")
    return Head(means, variance, np.array(ids), fingers, threshold, faults)


def rank(embedding, owner, head):
    dist = ((embedding[:, None] - head.means) ** 2 / head.variance).sum(2)
    dist[owner[:, None] != head.fingers] = np.inf
    order = np.argsort(dist, axis=1, kind="stable")
    pair = np.take_along_axis(dist, order[:, :2], axis=1)
    winner = head.ids[order[:, 0]]
    confident = pair[:, 1] >= 1.25 * np.maximum(pair[:, 0], np.finfo(float).eps)
    return winner, confident


def segment(stream, threshold):
    # Keep the latest non-idle window through trigger + three frames.
    pending = None
    suppressed = False
    idle = 0
    for i, (valid, level) in enumerate(zip(stream["valid"], stream["levels"][:, 1])):
        if not valid:
            pending, suppressed, idle = None, True, 0
            yield i, None
        elif suppressed:
            idle = idle + 1 if level < threshold else 0
            if idle >= 4:
                suppressed = False
        elif pending is not None:
            if level >= threshold:
                candidate = i
            if i == pending:
                yield i, candidate
                pending, suppressed, idle = None, True, 0
        elif level >= threshold:
            pending, candidate = i + 3, i


def observe(counter, truth, predicted, slots):
    key = slots[truth]["key"]
    if key is None:
        counter["reserved"] += 1
        counter["reserved-outputs"] += int(predicted >= 0)
        return
    counter["keys"] += 1
    counter["correct"] += int(predicted == truth)
    counter["abstain"] += int(predicted < 0)
    counter["same-finger-wrong"] += int(predicted >= 0 and predicted != truth
                                         and slots[predicted]["finger"] == slots[truth]["finger"])


def predict(s, head, encode, slots):
    # Diagnostic heads waive ownership/threshold fit vetoes only.
    # Never fit a head to corrupt support windows.
    decisions = [] if "invalid-window" in head.faults else list(segment(s, head.threshold))
    predictions = np.full(len(decisions), -1)
    active = [(j, i) for j, (_, i) in enumerate(decisions) if i is not None
              and s["levels"][i, 1] >= 1.5 * s["levels"][i, 0]]
    if active:
        positions, idx = map(np.asarray, zip(*active))
        winner, confident = rank(encode(s["x"][idx]), s["finger"][idx], head)
        predictions[positions] = [i if ok and slots[i]["key"] else -1
                                  for i, ok in zip(winner, confident)]
    return decisions, predictions


def score_hand(r, s, hand, head, truth, slots, encode, groups):
    totals = r.setdefault("total", Counter())
    totals["hands"] += 1
    totals["strict-fit"] += int(not head.faults)
    for fault in head.faults:
        totals[fault] += 1
    decisions, predictions = predict(s, head, encode, slots)
    ends = np.array([end for end, _ in decisions], dtype=int)
    used = np.zeros(len(ends), dtype=bool)
    timeline = np.zeros(len(s["time"]), dtype=np.int8)
    matrix = r.setdefault("confusion", Counter())
    for side, idx, target, event in truth:
        if side != hand:
            continue
        during = (s["time"] >= event["start"]) & (s["time"] <= event["end"])
        if target < 0:
            if event["kind"] == "ordinary-motion":
                timeline[during] = 1
            continue
        timeline[during] = 2
        matches = [] if idx is None else np.flatnonzero(~used & (abs(ends - idx) <= 3))
        pred = -1
        if len(matches):
            j = matches[np.argmin(abs(ends[matches] - idx))]
            used[j] = True
            pred = int(predictions[j])
        output = slots[pred]["key"] if pred >= 0 else "null"
        matrix[slots[target]["label"] + "/" + output] += 1
        for group in ["total", slots[target]["finger"], *groups]:
            observe(r.setdefault(group, Counter()), target, pred, slots)
    unmatched = ~used & (predictions >= 0)
    extras, extra_ids = ends[unmatched], predictions[unmatched]
    for pred in extra_ids:
        matrix["null/" + slots[pred]["key"]] += 1
    for group in ["total", *groups]:
        r[group]["extra"] += len(extras)
        r[group]["hand-windows"] += len(s["valid"])
        r[group]["valid-windows"] += int(s["valid"].sum())
    for k, context in enumerate(["idle", "motion"]):
        emissions = extra_ids[timeline[extras] == k]
        for group in ["total", *groups]:
            r[group][context + "-frames"] += int((timeline == k).sum())
            r[group][context + "-extra"] += len(emissions)
        for pred in emissions:
            r[slots[pred]["finger"]][context + "-extra"] += 1
    # Compare representations on the identical contact-aligned subset
    # where strongest finger agrees with truth, before confidence gating.
    aligned = [(i, target) for side, i, target, _ in truth if side == hand
               and target >= 0 and slots[target]["key"] and i is not None and s["valid"][i]
               and s["finger"][i] == FINGERS.index(slots[target]["finger"])]
    if aligned and "invalid-window" not in head.faults:
        idx, labels = map(np.asarray, zip(*aligned))
        winner, _ = rank(encode(s["x"][idx]), s["finger"][idx], head)
        totals["aligned"] += len(idx)
        totals["aligned-correct"] += int((winner == labels).sum())


def evaluate(cohort, examples, weights, out):
    slots = json.loads((examples / "layout.json").read_text())
    methods = {"cnn": Encoder(weights), "baseline": baseline}
    report = {}
    calibration = {}
    for user in range(DEVELOPMENT_USERS, DEVELOPMENT_USERS + EVALUATION_USERS):
        folder = cohort / f"user-{user:02d}"
        calibration[folder.name] = {
            "study": json.loads((folder / "production-study.json").read_text()),
            "five_shot": json.loads((folder / "native-five-shot.json").read_text()),
        }
        with np.load(examples / (folder.name + ".npz")) as archive:
            fitting = archive["block"] <= 1
            ex = {k: archive[k][fitting] for k in archive.files}
        support = {name: encode(ex["x"]) for name, encode in methods.items()}
        heads = {(name, shots, hand): personal_head(ex, features, slots, hand, shots)
                 for name, features in support.items() for shots in (1, 3, 5) for hand in (0, 1)}
        calibration[folder.name]["diagnostic_five_shot_faults"] = {
            side: heads["baseline", 5, hand].faults for hand, side in enumerate(HANDS)
        }
        for phase in ["held-out", "remount", "query", "query-2"]:
            cap = folder / phase
            streams = recording(cap)
            truth = list(events(cap, streams, slots))
            meta = json.loads((cap / "session.json").read_text())
            for name, encode in methods.items():
                for shots in (1, 3, 5):
                    r = report.setdefault(f"{phase}/{name}/{shots}", {})
                    for hand, s in enumerate(streams):
                        head = heads[name, shots, hand]
                        groups = [meta["options"]["surface"], meta["profile"]["name"], folder.name]
                        score_hand(r, s, hand, head, truth, slots, encode, groups)
    (out.parent / "calibration.json").write_text(json.dumps(calibration, indent=2) + "\n")
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    evaluate(*map(Path, sys.argv[1:]))
