"""Attribute contacts after causal replay, separately from the frozen emission scorer."""

from collections import Counter

import numpy as np

from captures import FINGERS
from detector import BASE, THRESHOLDS, data, replay


def match(anchors, time, tol, used, assigned, presses, events):
    t = time[events]
    lo = np.searchsorted(t, anchors[presses] - tol - 1e-12)
    hi = np.searchsorted(t, anchors[presses] + tol + 1e-12)
    for p, a, b in zip(presses[hi > lo], lo[hi > lo], hi[hi > lo]):
        choices = events[a:b]
        choices = choices[~used[choices] & (abs(time[choices] - anchors[p]) <= tol)]
        if len(choices):
            j = choices[np.argmin(abs(time[choices] - anchors[p]))]
            assigned[p], used[j] = j, True


def attribute(press, unknown, ev, tol, emissions=False):
    a = np.full(len(press["time"]), -1)
    anchor = press["time"] + .012
    valid = ev["output"] >= 0 if emissions else np.ones(len(ev["time"]), bool)
    used = ~valid
    for cross in ([False] if emissions else [False, True]):
        for h in (0, 1):
            match(anchor, ev["time"], tol, used, a, np.flatnonzero((press["hand"] == h) & (a < 0)),
                  np.flatnonzero(valid & (ev["hand"] == (1-h if cross else h))))
    unassigned = np.full(len(unknown), -1)
    if not emissions:
        match(unknown + .012, ev["time"], tol, used, unassigned, np.arange(len(unknown)),
              np.flatnonzero(~used))
    return a, ~used, int(np.sum(unassigned >= 0))


def tally(press, unknown, ev, groups, seconds, tol):
    label, hand, finger = (press[k] for k in ("label", "hand", "finger"))
    a, unused, unknown_hits = attribute(press, unknown, ev, tol)
    hit = a >= 0
    a = np.where(hit, a, len(ev["time"]))
    same = hit & (np.r_[ev["hand"], -1][a] == hand)
    owner = same & (np.r_[ev["owner"], -1][a] == finger)
    rank = np.vstack((ev["ranked"], np.full((1, ev["ranked"].shape[1]), -2)))[a]
    member = rank == label[:, None]
    stages = {"target": label >= 0, "event": hit, "hand": same, "owner": owner,
              "intent": owner & np.r_[ev["level"], False][a], "head": owner & (rank != -2).any(1),
              "any": owner & member.any(1), "top3": owner & member[:, :3].any(1),
              "top1": owner & member[:, :1].any(1)}
    row = Counter({f"{group}/{k}": int((mask & stage).sum()) for group, mask in groups.items()
                   for k, stage in stages.items()})
    all_times = np.sort(np.r_[press["time"], unknown])
    no_nearby = data.nearest_distance(ev["time"], all_times + .012) > tol
    row.update(events=len(ev["time"]), unmatched=int(unused.sum()), unknownMatches=unknown_hits,
               noNearbyPress=int(no_nearby.sum()),
               crossHand=int((hit & ~same).sum()), annotatedNegative=int((same & (label < 0)).sum()),
               seconds=seconds)
    for d, name in enumerate(FINGERS):
        row["unmatched/"+name] = int((unused & (ev["owner"] == d)).sum())
    row["unmatched/abstain"] = int((unused & (ev["owner"] < 0)).sum())
    # Match accepted key outputs afresh. An abstention cannot consume the next press.
    key, extra, _ = attribute(press, unknown, ev, tol, emissions=True)
    got = np.r_[ev["output"], -1][np.where(key >= 0, key, len(ev["time"]))]
    mapped = label >= 0
    row.update(exact=int((mapped & (got == label)).sum()), negativeKeys=int((~mapped & (got >= 0)).sum()),
               wrong=int((mapped & (got >= 0) & (got != label)).sum()), missed=int((mapped & (got < 0)).sum()),
               extra=int(extra.sum()), emissions=int((ev["output"] >= 0).sum()))
    return row


def recording(archive, name, config):
    settings = list(map(str, THRESHOLDS))
    press, unknown, ev, chosen, diagnostics, seconds = replay(archive, name, config, settings)
    label = press["label"]
    groups = {"all": label >= 0}
    for d, finger in enumerate(FINGERS):
        groups[finger] = (label >= 0) & (press["finger"] == d)
        for h, side in enumerate(("left", "right")):
            groups[f"{side}-{finger}"] = groups[finger] & (press["hand"] == h)
    space = next(i for i, s in enumerate(archive.layout) if s["key"] == "Space")
    groups["space"] = label == space
    result = {}
    for s in settings:
        ix = chosen[s]
        ix = ix[np.argsort(ev["time"][ix], kind="stable")]
        events = {k: v[ix] for k, v in ev.items()}
        for ms in (15, 30):
            tol = ms/1000
            row = tally(press, unknown, events, groups, seconds, tol)
            row["physicalSpaces"] = int((press["physical"] == space).sum())
            if s == BASE:
                for h, diag in enumerate(diagnostics):
                    mask = (label >= 0) & (press["hand"] == h)
                    for prefix, rows in (("gate", mask), ("space-gate", mask & groups["space"])):
                        for k in ("valid", "cosine", "gain", "peak", "receipt"):
                            dist = data.nearest_distance(press["time"][rows] + .012, diag[k])
                            seen = int((dist <= tol).sum())
                            row[f"{prefix}/{k}"] += seen
                            if k == "valid" and diag["supported"]:
                                row[f"{prefix}/hasTemplates"] += seen
                        row[f"{prefix}/slotSupported"] += int(np.isin(label[rows], diag["supported"]).sum())
                    for offset in (-48, -18, 12, 42, 72):
                        dist = data.nearest_distance(press["time"][mask] + offset/1000, diag["receipt"])
                        row[f"offset/{offset}"] += int((dist <= tol).sum())
            result[f"{s}/{ms}"] = row
    return result
