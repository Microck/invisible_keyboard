"""Fit packed character priors and a finger-signature dictionary from public text."""

from collections import Counter, defaultdict
import csv
import hashlib
import io
import re
import struct
import unicodedata
import urllib.request
import zipfile

import numpy as np


SPACE, BACK, NULL = 26, 27, 28
DEPTH, SCALE, WIDTH = 5, 16, 8
MASK = (1 << (5 * DEPTH)) - 1
HEADER = struct.Struct("<4sIBB")
GUTENBERG = ("https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/gutenberg.zip",
             "2d3c3ab548c653944310f37f536443ec85d0a0ad855fcae217a0c9efdce2d611")
TYPELOG = ("https://zenodo.org/records/4047775/files/Typing%20data%20v2.0.zip?download=1",
           "c35a17c2c6ffaf0c8a044d60e99b25a7e3cedfe16bd24eecbb70304c3b47c85d")
BOOKS = ("austen-emma", "austen-persuasion", "austen-sense", "carroll-alice",
         "chesterton-ball", "chesterton-brown", "chesterton-thursday", "melville-moby_dick")
FINNISH = (
    ("Seitsem-n-veljest-Kertomus_11940", "7e905f2a4022891ed61c01b3e29724f7d9b411e4", "11940",
     "87d1d4ec929ae05e26a98690fc664697faad1ac9c0d9cd829f08d74d108352de"),
    ("Hanna_13140", "07a83a18c2f0e18940007901c187a61dda6ff93f", "13140",
     "3b64ad1a01e45c329694a6bd5dbd949d0ca46a7e6f7daf397736942ada373958"),
    ("Agnes_10492", "c3644afe7219f8145685536f575695991d93eec9", "10492",
     "91d8c5b99f765cefc07270e78aba2e344cc9fb940fa1078fe5087da445dce9e5"),
)


def fetch(source):
    url, sha = source
    with urllib.request.urlopen(url, timeout=60) as response:
        blob = response.read()
    if hashlib.sha256(blob).hexdigest() != sha:
        raise ValueError(f"source digest mismatch: {url}")
    return blob


def normalize(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall("[a-z]+", "".join(c for c in folded if not unicodedata.combining(c))))


def corpus(splits):
    # These strings are used only for exclusion and dictionary diagnostics.
    # Never learn a frequency, transition or dictionary entry from these logs.
    people = {str(int(p)): split for split, names in splits.items() for p in names}
    blocked = {split: set() for split in splits}
    prompts = defaultdict(list)
    prompt_markers = defaultdict(set)
    with zipfile.ZipFile(io.BytesIO(fetch(TYPELOG))) as logs:
        for name in sorted(n for n in logs.namelist() if n.endswith("_matched.txt")):
            p = name.split("/")[-1].split("_")[0]
            with logs.open(name) as f:
                reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"), delimiter="\t",
                                        quoting=csv.QUOTE_NONE)
                previous = None
                for row in reader:
                    prompt = normalize(row["stimulus"])
                    if prompt != previous and prompt:
                        prompts[p].append(prompt)
                        if re.search("[äö]", row["stimulus"].lower()):
                            prompt_markers[p].add("fi")
                        if "you" in prompt.split():
                            prompt_markers[p].add("en")
                    previous = prompt
                    blocked[people[p]].update([prompt, normalize(row["transcribed"])])
    if set(prompts) != set(people):
        raise ValueError("typing log coverage differs from the frozen participants")
    for phrases in blocked.values():
        phrases.discard("")

    def matcher(phrases):
        return re.compile(r"\b(?:" + "|".join(sorted(phrases, key=lambda x: (-len(x), x))) + r")\b")

    overlaps = matcher(set.union(*blocked.values()))
    test_overlap = matcher(blocked["test"])
    def kept(text):
        nonlocal removed, test_units
        for sentence in re.split(r"[.!?]+|\n\s*\n", text):
            s = normalize(sentence)
            if s and overlaps.search(s):
                removed += 1
                test_units += bool(test_overlap.search(s))
            elif s:
                yield s

    en, fi, removed, test_units = [], [], 0, 0
    with zipfile.ZipFile(io.BytesIO(fetch(GUTENBERG))) as books:
        for name in BOOKS:
            en.extend(kept(books.read("gutenberg/" + name + ".txt").decode("latin1")))
    for repo, rev, book, sha in FINNISH:
        url = f"https://raw.githubusercontent.com/GITenberg/{repo}/{rev}/{book}-8.txt"
        text = fetch((url, sha)).decode("latin1")
        body = re.search(r"(?ms)^\*\*\* START OF THIS PROJECT GUTENBERG EBOOK[^\n]*\n(.*?)^\*\*\* END OF THIS PROJECT GUTENBERG EBOOK", text)
        fi.extend(kept(body.group(1)))
    residual = sum(bool(overlaps.search(s)) for s in (*en, *fi))
    if residual:
        raise ValueError("sentence overlap remains after exclusion")
    chars = dict(en=sum(map(len,en)), fi=sum(map(len,fi)))
    fi_weight = max(1, round(chars["en"]/chars["fi"]))
    markers = {s: dict(Counter("+".join(sorted(prompt_markers[p])) or "unknown"
                                for p,split in people.items() if split == s)) for s in splits}
    audit = dict(englishBooks=BOOKS, finnishBooks=FINNISH, corpusSha256=GUTENBERG[1], typingLogsSha256=TYPELOG[1],
                 excludedUniquePhrases={k: len(v) for k, v in blocked.items()},
                 keptUnits=dict(en=len(en),fi=len(fi)), removedUnits=removed, removedMatchingTest=test_units,
                 remainingMatchingUnits=residual, characters=chars, finnishWeight=fi_weight,
                 participantLanguageMarkers=markers)
    return en + fi * fi_weight, prompts, audit


def counts(units):
    # Zero separates independent sentences. Other symbols are 1..27, so both a
    # context and its length fit in a uint32; the root context is zero.
    table = np.zeros(256, dtype=np.uint32)
    table[97:123] = np.arange(1, 27)
    table[32] = 27
    chars = table[np.frombuffer((" " + " \0 ".join(units) + " ").encode(), dtype=np.uint8)]
    previous = np.zeros(len(chars), np.uint32)
    valid = np.ones(len(chars), dtype=bool)
    rows = {}
    for depth in range(DEPTH + 1):
        future = chars[depth:]
        take = valid & (future != 0)
        codes, freq = np.unique((previous[take] << 5) | future[take], return_counts=True)
        keys, inv = np.unique(codes >> 5, return_inverse=True)
        dense = np.zeros((len(keys), 27), np.int32)
        dense[inv, (codes & 31) - 1] = freq
        rows.update(zip(map(int, keys), dense))
        previous = (previous[:-1] << 5) | future[:-1]
        valid = valid[:-1] & (future[:-1] != 0)
    return rows


def suffix(ctx):
    length = (ctx.bit_length() + 4) // 5
    return ctx & ((1 << (5 * (length - 1))) - 1) if length else 0


def pack(rows, ranked, budget):
    # One uint32 context plus 27 uint8 neg-log probabilities per record.
    n = (budget - HEADER.size) // 31
    keys = ranked[:n]
    root = (rows[0] + .25) / (rows[0].sum() + 27 * .25)
    probs = {0: root}
    payload = bytearray(HEADER.pack(b"IKN1", len(keys), DEPTH, SCALE))
    for k in sorted(keys):
        if k:
            # A suffix occurs at least as often as its extension, and wins ties.
            prior = probs[suffix(k)]
            probs[k] = (rows[k] + 10 * prior) / (rows[k].sum() + 10)
        cost = np.rint(-np.log(probs[k]) * SCALE).clip(0, 255).astype(np.uint8)
        payload += struct.pack("<I", k) + cost.tobytes()
    return bytes(payload)


class Prior:
    def __init__(self, blob):
        magic, count, depth, scale = HEADER.unpack_from(blob)
        if (magic, depth, scale, len(blob)) != (b"IKN1", DEPTH, SCALE, HEADER.size + count * 31):
            raise ValueError("invalid packed language model")
        self.size = len(blob)
        self.sha = hashlib.sha256(blob).hexdigest()
        self.ratios = {}
        for pos in range(HEADER.size, len(blob), 31):
            ctx, = struct.unpack_from("<I", blob, pos)
            logp = -np.frombuffer(blob, np.uint8, 27, pos + 4).astype(float) / scale
            logp -= np.logaddexp.reduce(logp)
            if ctx == 0:
                self.unigram = logp
            # A likelihood ratio avoids counting the corpus letter prior twice.
            self.ratios[ctx] = tuple(logp - self.unigram)

    def ratio(self, context):
        while context not in self.ratios:
            context = suffix(context)
        return self.ratios[context]

    def surprise_bits(self, symbols):
        context, bits = SPACE + 1, 0.
        for k in map(int, symbols):
            bits -= (self.ratio(context)[k] + self.unigram[k]) / np.log(2)
            context = ((context << 5) | k+1) & MASK
        return bits


def beam(logits, time, end, lm, weight, delay):
    """Return one immutable action and its release time per observed event.

    The word policy only sees decoded Space and explicit end-of-input. Empty
    observations remain in the stream. Neither the matcher nor the reference
    strings can supply a boundary or change when a key is released.
    """
    initial = (SPACE + 1, None)
    live = [(0., initial, b"")]
    output, release = bytearray(), []
    for t, row in zip(time, logits, strict=True):
        choices = [(int(k), row[k]) for k in np.flatnonzero(np.isfinite(row))]
        candidates = []
        for i, (score, history, _) in enumerate(live):
            ratio = lm.ratio(history[0])
            for k, evidence in choices:
                language = weight * ratio[k] if k <= SPACE else 0.
                candidates.append((score + evidence + language, i, k))
        candidates.sort(key=lambda c: -c[0])
        next_live = []
        for score, i, k in candidates[:1 if delay == "zero" else WIDTH]:
            _, h, pending = live[i]
            if k <= SPACE:
                h = (((h[0] << 5) | (k + 1)) & MASK, h)
            elif k == BACK and h[1] is not None:
                h = h[1]
            next_live.append((score, h, pending + bytes([k])))
        live = next_live
        best = live[0][2]
        if delay == "one":
            flush = max(0, len(best) - 1)
        else:
            flush = len(best) if delay == "zero" or best[-1] == SPACE else 0
        if flush:
            prefix = best[:flush]
            release.extend([t] * flush)
            output += prefix
            live = [(score, h, p[flush:]) for score, h, p in live if p.startswith(prefix)]
    last = live[0][2]
    output += last
    release.extend([end] * len(last))
    return np.frombuffer(output, np.uint8), np.array(release)


class Dictionary:
    """Most frequent word for an exact sequence of sensed finger classes."""

    def __init__(self, units, groups, budget=100_000):
        frequency = Counter(w for s in units for w in s.split())
        payload = bytearray(b"IKD1")
        for w, _ in sorted(frequency.items(), key=lambda p: (-p[1], p[0])):
            if len(payload) + len(w) + 1 > budget:
                break
            payload += w.encode() + b"\0"
        self.size, self.sha = len(payload), hashlib.sha256(payload).hexdigest()
        self.groups = groups
        self.entries = defaultdict(list)
        for w in payload[4:-1].decode().split("\0"):
            self.entries[self.signature(w)].append(w)
        self.words = sum(map(len, self.entries.values()))

    def signature(self, word):
        return bytes(self.groups[ord(c) - 97] for c in word)

    def decode(self, digits):
        out = np.full(len(digits), NULL, dtype=int)
        indices = []
        for i in range(len(digits) + 1):
            k = digits[i] if i < len(digits) else None
            if k in (None, self.groups[SPACE], self.groups[BACK]):
                matches = self.entries.get(bytes(digits[indices].tolist()))
                if matches:
                    out[indices] = [ord(c) - 97 for c in matches[0]]
                indices = []
                if k is not None:
                    out[i] = SPACE if k == self.groups[SPACE] else BACK
            elif k != NULL:
                indices.append(i)
        return out
