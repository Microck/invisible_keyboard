"""Reproduce E and I on v3. Keep references separate from causal decoder inputs."""

import hashlib
import json
from pathlib import Path

import numpy as np

import features
import metric
import ownership
from data import load_streams
from decoder import HandDecoder
from runtime import Int8Joint, personal_scores
from stream import commits, confidence, peak_rows


BACK, SPACE, NULL = 27, 26, 28
POLICY = dict(weight=6.0, onlySupported=True, threshold=0.85, refractorySeconds=0.04)


def key_id(key):
    if key is None:
        return NULL
    if key == "Space":
        return SPACE
    if key == "Backspace":
        return BACK
    return ord(key.lower()) - ord("a")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def slot_map(layout):
    # NumPy label -1 indexes the final element.
    return np.array([key_id(s["key"]) for s in layout] + [NULL])


def oracle(ex, history, model, ids, query):
    press = ex["kind"] == 0
    r = {k: ex[k][press] for k in ("kind", "time", "hand", "finger", "label")}
    source = dict(**r, profile=ex["profile"], precontact=history["precontact"][press],
                  length=history["length"][press])
    x, covered = features.reach_features(source, 200)
    r.update(valid=covered == 40, early=r["time"] + 0.012 < 0.4 * ex["duration"])
    z = model.encode(x)
    head = metric.calibrate(model, z, r, 3, mode="shrink")
    raw, _ = metric.classify(head, z, r["hand"], r["finger"], r["valid"])
    # Normalize distance by the two nearest distances. This retains Lane I's
    # ordering and margin; a temperature estimated on validation sets the scale.
    odds = np.full((len(z), NULL + 1), -np.inf)
    for (hand, digit), group in head.groups.items():
        rows = np.flatnonzero(r["valid"] & (r["hand"] == hand) & (r["finger"] == digit))
        delta = z[rows, None].astype(np.int32) - group.centers
        dist = (delta * delta).sum(axis=-1)
        first, second = np.sort(dist, axis=1)[:, :2].T
        odds[np.ix_(rows, ids[group.labels])] = -(dist - first[:, None]) / np.maximum(
            first + second, 1)[:, None]
    odds[~np.isfinite(odds).any(1), NULL] = 0
    return ids[raw][query], odds[query]


def continuous(ex, streams, encoder, ids, layout, start):
    events = []
    for hand, stream in enumerate(streams):
        support = ((ex["kind"] == 0) & (ex["hand"] == hand) & ex["valid"]
                   & (ex["time"] + 0.012 < 0.4 * ex["duration"]))
        decoder = HandDecoder.calibrate(encoder, layout, hand, ex["x"][support],
                                        ex["label"][support], 3, POLICY)
        rows = np.flatnonzero(stream.valid & (stream.time >= ex["duration"] / 2))
        if not len(rows):
            continue
        tap_chunks, adjusted = [], []
        for offset in range(0, len(rows), 256):
            ends = rows[offset:offset + 256]
            hands = np.full(len(ends), hand)
            tap, logits, z = encoder(stream.windows(ends), hands)
            adjusted.append(personal_scores(logits, z, hands, decoder.head, 6, True))
            tap_chunks.append(tap)
        tap, scores = np.concatenate(tap_chunks), np.concatenate(adjusted)
        prob, keys = confidence(tap, scores)
        time = stream.time[rows]
        peaks, _ = peak_rows(time, prob, keys)
        hits = peaks[commits(time, peaks, prob[peaks - 1], 0.85, 0.04)]
        hits = hits[time[hits] >= start]
        # A peak at i-1 becomes observable at receipt i. Do not sample the
        # confirming frame's logits, or move timestamps back to the peak.
        prev = hits - 1
        conditional = scores[prev].astype(float)
        conditional -= np.logaddexp.reduce(conditional, axis=1)[:, None]
        odds = np.full((len(hits), NULL + 1), -np.inf)
        enabled = np.flatnonzero(ids[:-1] < NULL)
        odds[:, ids[enabled]] = conditional[:, enabled] - np.logaddexp(0, -tap[prev, None])
        odds[:, NULL] = -np.logaddexp(0, tap[prev])
        events.extend(zip(time[hits], np.full(len(hits), hand), ids[keys[prev]], odds))
    events.sort(key=lambda e: (e[0], e[1]))
    return dict(e_time=np.array([e[0] for e in events]),
                e_hand=np.array([e[1] for e in events], dtype=int),
                e_raw=np.array([e[2] for e in events], dtype=int),
                e_logits=np.array([e[3] for e in events]).reshape(-1, NULL + 1))


def extract(root, out):
    root, out = Path(root), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((root / "MANIFEST.json").read_text())

    def verified(name):
        path = root / name
        if digest(path) != manifest["files"][name]:
            raise ValueError(f"v3 hash mismatch: {name}")
        return path

    trained = {"model/identity.npz": "efbaf725b9f77a349586959c73b62968e81d48ce8e54e45ee835fb486615d147",
               "model/joint.bin": "9508204c32be13bf112cd5d4b13d6f468341b1865f66f614cb17a3183f1dd774"}
    if any(manifest["files"][n] != sha for n, sha in trained.items()):
        raise ValueError("not the corrected v3 trained encoders")
    identity, joint = metric.load(verified("model/identity.npz")), Int8Joint(verified("model/joint.bin"))
    layout = json.loads(verified("examples/layout.json").read_text())
    splits = json.loads(verified("examples/splits.json").read_text())
    if splits != manifest["splits"] or [len(splits[k]) for k in ("train", "val", "test")] != [20, 4, 6]:
        raise ValueError("unexpected participant split")
    ids = slot_map(layout)
    for phase in ("val", "test"):
        for person in splits[phase]:
            for mount in (0, 1):
                name = f"{person}-{mount}.npz"
                path = verified("examples/" + name)
                with np.load(path) as a:
                    ex = {k: a[k] for k in ("kind", "time", "hand", "finger", "label", "physical",
                                             "valid", "duration", "x", "profile")}
                start = 0.5 * float(ex["duration"]) + 0.1
                press = np.flatnonzero(ex["kind"] == 0)
                query = np.flatnonzero(ex["time"][press] >= start)
                query = query[np.argsort(ex["time"][press[query]], kind="stable")]
                rows = press[query]
                with np.load(verified("history/" + name)) as hist:
                    if str(hist["frozen_sha256"]) != manifest["files"]["examples/" + name]:
                        raise ValueError("history/example binding differs")
                    i_raw, i_logits = oracle(ex, hist, identity, ids, query)
                amp, shape = ownership.describe(ex["x"])
                owner, lead = ownership.predict(amp, shape, None, ex, 3, "ridge", (.5, .25, .25), .03)
                digit = np.where(ex["valid"] & (lead >= .1), 5 * ex["hand"] + owner, NULL)[rows]
                jpath = verified("joint/examples/" + name)
                with np.load(jpath) as a:
                    sparse = {k: a[k] for k in ("kind", "time", "hand", "label", "valid", "duration", "x")}
                contact = sparse["kind"] == 0
                for k in ("time", "hand", "label"):
                    if not np.array_equal(ex[k][press], sparse[k][contact]):
                        raise ValueError(f"I and E contact metadata disagree: {k}")
                dense = load_streams(verified("joint/dense/" + name), jpath)
                e = continuous(sparse, dense, joint, ids, layout, start)
                np.savez_compressed(out / name, i_raw=i_raw, i_logits=i_logits, digit=digit,
                                    time=ex["time"][rows], hand=ex["hand"][rows],
                                    target=ids[ex["label"][rows]], physical=ids[ex["physical"][rows]],
                                    start=start, end=float(ex["duration"]), **e)
            print(f"extracted {phase} participant", flush=True)
    (out / "meta.json").write_text(json.dumps(dict(splits=splits, layout=layout,
        manifest=digest(root / "MANIFEST.json"), extract=digest(Path(__file__)), weights=trained)))
