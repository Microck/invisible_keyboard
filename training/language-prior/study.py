"""Fit the posterior calibration on four people. Evaluate the locked choices on six."""

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np

from language import BACK, SPACE, NULL, Dictionary, Prior, beam, corpus, counts, pack
from measures import IDENTITY, event_counts, event_time, interval, match, observation, pooled_draws, report
from score import effective_wpm


BUDGETS = (10_000, 100_000, 1_000_000)
DELAYS = ("zero", "one", "word")


def load(folder, people):
    rows = []
    for p in people:
        for mount in (0, 1):
            with np.load(folder / f"{p}-{mount}.npz") as a:
                rows.append(dict(person=p, mount=mount, **{k: a[k] for k in a.files}))
    return rows


def stream(r, source, field):
    return r[source.lower() + "_" + field]


def calibration(data, source):
    inputs, labels = [], []
    for r in data:
        q = stream(r, source, "logits")
        assignment = match(r, source, np.ones(len(q), dtype=bool))
        y = np.full(len(q), NULL)
        y[assignment >= 0] = r["target"][assignment[assignment >= 0]]
        possible = np.isfinite(q[np.arange(len(y)), y]) & (np.isfinite(q).sum(1) > 1)
        inputs.append(q[possible])
        labels.extend(y[possible])
    x, y = np.concatenate(inputs), np.asarray(labels)
    best = None
    for temp in (1/16, 1/8, 1/4, 1/2, 1., 2., 4., 8.):
        for bias in (-3., -1.5, 0., 1.5, 3., 5., 8.):
            logp = adjusted(x, (temp, bias))
            nll = -np.mean(logp[np.arange(len(y)), y])
            candidate = (nll, temp, bias)
            if best is None or candidate < best:
                best = candidate
    return (best[1], best[2]), dict(temperature=best[1], blankLogBias=best[2],
                                    validationNll=float(best[0]), supportedRows=len(y))


def adjusted(q, params):
    out = q / params[0]
    out[:, NULL] += params[1]
    return out - np.logaddexp.reduce(out, axis=1)[:, None]


def scored(data, source, fn, groups=IDENTITY, edit=True, matrix=False):
    observations = []
    for r in data:
        out, release = fn(r)
        observations.append((r["person"], observation(r, source, out, groups, edit, release)))
    return report(observations, matrix)


def fuse(r, source, model, weight, delay):
    return beam(stream(r, source, "posterior"), event_time(r, source), float(r["end"]),
                model, weight, delay)


def select_fusion(val, source, model):
    params, info = calibration(val,source)
    # Maximum-probability blank can suppress every key. Its NLL is useful
    # for posterior calibration, not as the decision cost of a missed key.
    # Include the upstream gate (bias 0) and a no-language control in the same grid.
    def validation_wpm(weight):
        pooled = np.zeros(3, dtype=int)
        for r in val:
            out, _ = fuse(r, source, model, weight, "zero")
            pooled += event_counts(observation(r, source, out)[0])
        return round(effective_wpm(*pooled, seconds), 5)

    seconds = sum(float(r["end"] - r["start"]) for r in val)
    candidates = []
    for bias in (-3., -1.5, -.5, 0., .5, 1., 1.5, 3.):
        for r in val:
            r[source.lower()+"_posterior"] = adjusted(stream(r,source,"logits"),(params[0],bias))
        for w in (0., .125, .25, .5, 1., 2.):
            candidates.append((validation_wpm(w), -w, -abs(bias), bias))
    best_positive,neg_weight,_,bias = max(c for c in candidates if c[1] < 0)
    best_no_lm = max(c for c in candidates if c[1] == 0)
    info.update(lmWeight=-neg_weight, decisionBlankBias=bias, noLmBlankBias=best_no_lm[3],
                validationBestNoLmWpm=best_no_lm[0],
                validationBestPositiveWpm=best_positive,
                validationRawWpm=scored(val,source,lambda r: (stream(r,source,"raw"),None))["wpm"][0],
                validationNllGateWpm=next((c[0] for c in candidates if c[1]==0 and c[3]==params[1]), None))
    return (params[0],bias), -neg_weight, info


def projections(layout, validation):
    fingers = ["thumb", "index", "middle", "ring", "pinky"]
    hand, digit, row = [np.full(NULL + 1, NULL) for _ in range(3)]
    row_classes = {}
    for slot in layout:
        key = slot["key"]
        if not key:
            continue
        k = {"Backspace": BACK, "Space": SPACE}.get(key)
        if k is None:
            k = ord(key.lower()) - 97
        hand[k] = int(slot["hand"] == "right")
        digit[k] = 5 * hand[k] + fingers.index(slot["finger"])
        row[k] = row_classes.setdefault((digit[k], slot["centerMm"][1]), len(row_classes))
    # Learn which same-hand letters to merge from *validation* errors.
    # Keep both thumbs separate and stop if no measured confusion supports a merge.
    confusion = sum(observation(r, src, stream(r, src, "raw"))[0] for r in validation for src in ("E", "I"))
    groups = [{i} for i in range(26)]
    while len(groups) + 2 > 16:
        pairs = []
        for i, a in enumerate(groups):
            for j, b in enumerate(groups[:i]):
                if hand[min(a)] != hand[min(b)]:
                    continue
                ab = list(a | b)
                crossings = confusion[np.ix_(list(a), list(b))].sum() + confusion[np.ix_(list(b), list(a))].sum()
                if crossings:
                    pairs.append((crossings / (20 + confusion[ab].sum()), i, j))
        if not pairs:
            break
        _, i, j = max(pairs)
        groups[j].update(groups.pop(i))
    learned = IDENTITY.copy()
    for g in groups:
        learned[list(g)] = min(g)
    return dict(hand=hand, finger=digit, fingerRow=row, confusion=learned)


def dict_oracle(dictionary, prompts, people):
    by_person = []
    for p in people:
        counts_ = np.zeros(5, int)
        for prompt in prompts[str(int(p))]:
            for word in prompt.split():
                options = dictionary.entries.get(dictionary.signature(word), [])
                counts_ += [1, word in options[:1], word in options[:3], word in options, len(options) == 1]
        by_person.append(counts_)
    pooled, weight = pooled_draws(by_person)
    return {"words": int(pooled[0, 0]), **{name: interval(p[0], p[1:], weight) for name, p in
            zip(["top1", "top3", "covered", "uniqueSignature"], (100*pooled[:,1:]/pooled[:,:1]).T)}}


def dict_boundaries(dictionary, data, frozen):
    observations = []
    for r in data:
        # Physical Space brackets and the complete annotation clock are
        # diagnostics only. Neither is used by the streaming dictionary.
        with np.load(frozen / "examples" / f"{r['person']}-{r['mount']}.npz") as a:
            all_time = a["all_press"]
        counts_ = np.zeros(7, int)
        spaces = np.flatnonzero(r["physical"] == SPACE)
        for left, right in zip(spaces, spaces[1:]):
            keys = r["physical"][left+1:right]
            if not len(keys) or np.any(keys >= SPACE):
                continue
            times = r["time"][left:right+1]
            window = all_time[np.searchsorted(all_time,times[0]):np.searchsorted(all_time,times[-1],side="right")]
            if not np.array_equal(window, times):
                continue
            word = "".join(chr(int(k) + 97) for k in keys)
            digit = r["digit"][left+1:right]
            ideal = dictionary.entries.get(dictionary.signature(word), [])
            sensed = dictionary.entries.get(bytes(digit.tolist()), [])
            counts_ += [1, word in ideal[:1], word in sensed[:1], word in sensed[:3],
                        word in ideal, np.all(r["target"][left+1:right] == keys), np.all(digit != NULL)]
        observations.append((r["person"],counts_))
    by_person = [sum(v for pp,v in observations if pp==p) for p in sorted({p for p,_ in observations})]
    people = [v for v in by_person if v[0]]
    tallies,w = pooled_draws(people)
    names = ("idealTop1", "sensedTop1", "sensedTop3", "inDictionary", "allCanonical", "allDigitsEmitted")
    return dict(words=int(tallies[0,0]), contributingPeople=len(people),
                **{k: interval(v[0],v[1:],w) for k,v in zip(names,(100*tallies[:,1:]/tallies[:,:1]).T)})


def ceiling(data, source):
    stats = []
    for r in data:
        y = r["target"]
        q = stream(r, source, "logits")
        if source == "I":
            reachable = np.isfinite(q[np.arange(len(y)), y]) & (y != NULL)
        else:
            reachable = np.zeros(len(y), bool)
            for i in np.flatnonzero(y != NULL):
                hits = (r["hand"][i] == r["e_hand"]) & (abs(r["e_time"]-r["time"][i]-.012) <= .015)
                reachable[i] = np.any(np.isfinite(q[hits, y[i]]))
        stats.append((r["person"], [int(reachable.sum()), float(r["end"]-r["start"])]))
    by_person = [sum(np.array(v) for pp, v in stats if pp == p) for p in sorted({p for p, _ in stats})]
    pooled,w = pooled_draws(by_person)
    hit, t = pooled.T
    speed = 12 * hit / t
    return dict(reachable=int(hit[0]), optimisticWpm=interval(speed[0], speed[1:], w))


def stress(data, lm, weight):
    # Synthetic text only. Each character keeps a real recorded target and that
    # press's full I posterior, including compulsory abstentions.
    words = {
        "commonWords": "about after before better good happy home little many over people right that time today where",
        "names": "anouk aoife eirlys kenji lorcan nadia quincy rhys saad xochitl yuki zora",
        "identifiers": "argv async calloc enum malloc memcpy mutex nodejs nullptr regex sizeof stdin typeof uint",
    }
    results = defaultdict(list)
    for r in data:
        for category in (*words, "passwordLike", "random"):
            # The same recruited motions must be picked in both replay conditions.
            rng = np.random.default_rng(7831 + int(r["person"]))
            yr = r["target"]
            rows = {k: list(rng.permutation(np.flatnonzero(yr == k))) for k in range(26)}
            if category == "random":
                # Random permutation preserves this wearer's exact letter mix.
                pool = rng.permutation(np.flatnonzero(yr < SPACE))
                sequences = [pool[i:i+10] for i in range(0, len(pool)-9, 10)]
            elif category == "passwordLike":
                # Synthetic lowercase passcodes. Give rare available keys
                # equal probability; real passwords were never recorded.
                sequences = []
                while sum(map(len,rows.values())) >= 10:
                    indices = []
                    for _ in range(10):
                        k = rng.choice([k for k in rows if rows[k]])
                        indices.append(rows[k].pop())
                    sequences.append(indices)
                    if len(sequences) == 8:
                        break
            else:
                sequences = []
                for word in words[category].split():
                    letters = [ord(c)-97 for c in word]
                    if all(len(rows[k]) >= need for k, need in Counter(letters).items()):
                        sequences.append(np.array([rows[k].pop() for k in letters]))
            tally = np.zeros(8)
            for indices in sequences:
                y, q = yr[indices], r["i_posterior"][indices]
                times = np.arange(len(y), dtype=float)
                before = np.argmax(q, axis=1)
                after, _ = beam(q, times, len(y), lm, weight, "word")
                b, a = before == y, after == y
                tally += [len(y), b.sum(), a.sum(), (b & ~a).sum(), (~b & a).sum(),
                          1, np.all(a), lm.surprise_bits(y)]
            results[category].append((r["person"], tally))
    out = {}
    for category, rows in results.items():
        by_person = [sum(v for pp,v in rows if pp == p) for p in sorted({p for p,_ in rows})]
        contributors = [v for v in by_person if v[0]]
        pooled,w = pooled_draws(contributors)
        n,b,a,h,g,words_n,exact,bits = pooled.T
        d = 100*(a-b)/n
        out[category] = dict(characters=int(n[0]), words=int(words_n[0]), wrongAfterRight=int(h[0]),
                             rightAfterWrong=int(g[0]), whollyCorrect=int(exact[0]),
                             sensorAccuracy=round(100*b[0]/n[0], 3),
                             assistedAccuracy=round(100*a[0]/n[0], 3),
                             peopleWithCoverage=len(contributors), priorBitsPerChar=round(bits[0]/n[0], 3),
                             deltaPoints=interval(d[0], d[1:], w))
    return out


def paired_effect(data, source, model, weight, delay):
    by_person = defaultdict(lambda: np.zeros(6))
    for r in data:
        raw = stream(r, source, "raw")
        assisted,_ = fuse(r,source,model,weight,delay)
        c,n,m = event_counts(observation(r,source,raw)[0])
        ac,_,am = event_counts(observation(r,source,assisted)[0])
        by_person[r["person"]] += (c,n,m,ac,am,r["end"]-r["start"])
    pooled, weights = pooled_draws(list(by_person.values()))
    diff = np.array([effective_wpm(ac,n,am,t)-effective_wpm(c,n,m,t) for c,n,m,ac,am,t in pooled])
    return interval(diff[0],diff[1:],weights)


def study(folder):
    meta = json.loads((folder / "meta.json").read_text())
    if hashlib.sha256(Path(__file__).with_name("sensors.py").read_bytes()).hexdigest() != meta["extract"]:
        raise ValueError("private posteriors were produced by a different extractor")
    val = load(folder, meta["splits"]["val"])
    units, prompts, audit = corpus(meta["splits"])
    rows = counts(units)
    ranked = sorted(rows, key=lambda k: (-int(rows[k].sum()), k.bit_length(), k))
    models = {n: Prior(pack(rows, ranked, n)) for n in BUDGETS}
    del rows
    maps = projections(meta["layout"], val)
    dictionary = Dictionary(units, maps["finger"])
    report_ = dict(archiveManifest=meta["manifest"], sensorWeights=meta["weights"], corpus=audit,
                   models={n: dict(bytes=m.size, sha256=m.sha) for n,m in models.items()},
                   dictionary=dict(bytes=dictionary.size, words=dictionary.words, sha256=dictionary.sha),
                   grouping={k: v.tolist() for k,v in maps.items()}, selection={}, rows={}, ceilings={},
                   pairedWpmChange={})
    params, chosen = {}, {}
    for src in ("E", "I"):
        params[src], chosen[src], info = select_fusion(val,src,models[100_000])
        report_["selection"][src] = info
    # Freeze all decisions before opening any held-out posterior file.
    test = load(folder, meta["splits"]["test"])
    results = report_["rows"]
    for src in ("E", "I"):
        for r in test:
            r[src.lower()+"_posterior"] = adjusted(stream(r,src,"logits"), params[src])
        base = results[src+"/raw"] = scored(test, src, lambda r: (stream(r, src, "raw"), None), matrix=True)
        expected = (746, 107, 2309, 2267) if src == "E" else (1921, 459, 782, 1062)
        if tuple(base[k] for k in ("correct","wrong","missed","extras")) != expected:
            raise ValueError(f"{src} v3 baseline disagrees: {[(k,base[k]) for k in ('correct','wrong','missed','extras')]}")
        report_["ceilings"][src] = ceiling(test,src)
        report_["pairedWpmChange"][src] = {delay: paired_effect(
            test,src,models[100_000],chosen[src],delay) for delay in DELAYS}
        nobias = report_["selection"][src]["noLmBlankBias"]
        results[src+"/noLmGate"] = scored(test,src,lambda r:
            (adjusted(stream(r,src,"logits"),(params[src][0],nobias)).argmax(1),None))
        results[src+"/sameGate"] = scored(test,src,lambda r: (stream(r,src,"posterior").argmax(1),None))
        for budget, lm in models.items():
            for delay in DELAYS:
                results[f"{src}/{budget}/{delay}"] = scored(test,src,
                    lambda r: fuse(r,src,lm,chosen[src],delay))
        for name, groups in maps.items():
            results[src+"/"+name] = scored(test,src,
                lambda r: (groups[stream(r,src,"raw")],None), groups, edit=False, matrix=True)
        print(f"scored {src}", flush=True)
    digits = maps["finger"]
    results["owner/finger"] = scored(test, "owner", lambda r: (r["digit"],None),digits,edit=False,matrix=True)
    for src in ("E","owner"):
        results[src+"/dictionary"] = scored(test, src, lambda r:
            (dictionary.decode(digits[r["e_raw"]] if src == "E" else r["digit"]), None))
    report_["dictionary"]["perfectFingerAndBoundary"] = dict_oracle(dictionary,prompts,meta["splits"]["test"])
    report_["dictionary"]["observedWordWithBoundary"] = dict_boundaries(dictionary,test,Path("/v3"))
    report_["oov"] = stress(test, models[100_000], chosen["I"])
    report_["test"] = dict(people=len(meta["splits"]["test"]), recordings=len(test),
                          contacts=sum(len(r["target"]) for r in test),
                          spaces=sum(int((r["target"] == SPACE).sum()) for r in test),
                          physicalCore=sum(int((r["physical"] != NULL).sum()) for r in test),
                          physicalSpaces=sum(int((r["physical"] == SPACE).sum()) for r in test))
    return report_
