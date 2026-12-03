"""Fit the shared event/slot network on training people and export its integer weights."""

import hashlib
import json
import math
from time import monotonic

import numpy as np
import torch
import torch.nn.functional as F

from data import TrainingSampler, nearest
from model import JointNet, export

SEED = 63183
UPDATES = 3600
BATCH_SIZE = 192


class Episodes:
    """Train personal slot distances with early support and later queries on one wear."""

    def __init__(self, examples, digit, people):
        self.groups = []
        self.rng = np.random.default_rng(SEED + 1)
        for person in people:
            for mount in (0, 1):
                with np.load(examples / f"{person}-{mount}.npz") as ex:
                    use = (ex["kind"] == 0) & ex["valid"] & (ex["label"] >= 0)
                    x, y, t, hands = [ex[k][use] for k in ("x", "label", "time", "hand")]
                    early = t + 0.012 < 0.4 * ex["duration"]
                    later = t >= 0.5 * ex["duration"] + 0.1
                for h in range(2):
                    for d in range(5):
                        classes = []
                        for k in np.unique(y[(hands == h) & (digit[y] == d)]):
                            a, b = x[(y == k) & early], x[(y == k) & later]
                            if len(a) and len(b):
                                classes.append((int(k), a, b))
                        if len(classes) >= 2:
                            self.groups.append((h, d, classes))
        if not self.groups:
            raise ValueError("no time-disjoint personal training episodes")

    def loss(self, model):
        h, d, classes = self.groups[self.rng.integers(len(self.groups))]
        shots = int(self.rng.choice((1, 3, 5)))
        classes = [(k, a, b) for k, a, b in classes if len(a) >= shots]
        if len(classes) < 2:
            return 0.0
        support, query = [], []
        for _, a, b in classes:
            support.append(a[self.rng.choice(len(a), shots, replace=False)])
            query.append(b[self.rng.integers(len(b), size=3)])
        x = torch.from_numpy(np.concatenate(support + query))
        _, slots, z = model(x, torch.full((len(x),), h))
        size = len(classes) * shots
        centers = z[:size, d].reshape(len(classes), shots, -1).mean(1)
        origin = centers.mean(0)
        similarity = F.normalize(z[size:, d] - origin) @ F.normalize(centers - origin).T
        logits = slots[size:, [k for k, _, _ in classes]] + 3 * similarity
        return F.cross_entropy(logits, torch.arange(len(classes)).repeat_interleave(3))


class SparseSampler:
    """Warm-start from actual archived training windows before dense fine-tuning."""

    def __init__(self, examples, people):
        self.rng = np.random.default_rng(SEED)
        pools = [[], [], []]
        for person in people:
            for mount in (0, 1):
                with np.load(examples / f"{person}-{mount}.npz") as ex:
                    x, hand, kind, t, y, valid = [
                        ex[k] for k in ("x", "hand", "kind", "time", "label", "valid")
                    ]
                    # Commit windows may end up to three frames before commit receipt.
                    far = nearest(t, ex["all_press"]) > 0.075
                for pool, rows in zip(
                    pools,
                    ((kind == 0) & (y >= 0), (kind == 0) & (y < 0), (kind == 1) & far),
                    strict=True,
                ):
                    rows &= valid
                    pool.append((x[rows], hand[rows], y[rows]))
        self.pools = [tuple(np.concatenate(a) for a in zip(*pool, strict=True)) for pool in pools]

    def batch(self, n):
        parts = []
        for pool, count in zip(self.pools, (n // 2, n // 4, n - n // 2 - n // 4), strict=True):
            ix = self.rng.integers(len(pool[0]), size=count)
            parts.append([col[ix] for col in pool])
        return tuple(np.concatenate(cols) for cols in zip(*parts, strict=True))


def fit(root, path, warmup):
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.manual_seed(SEED)
    examples = root / "examples"
    layout = json.loads((examples / "layout.json").read_text())
    people = json.loads((examples / "splits.json").read_text())["train"]
    sampler = (
        SparseSampler(examples, people)
        if warmup
        else TrainingSampler(examples, root / "dense", seed=SEED)
    )
    updates = 1800 if warmup else UPDATES
    calibration, _, _ = sampler.batch(4096)
    model = JointNet(layout, calibration)
    if not warmup:
        model.load_state_dict(torch.load(root / "warm.pt", weights_only=True))
    episodes = Episodes(examples, model.digit.numpy(), people)
    opt = torch.optim.AdamW(model.parameters(), lr=0.0015, weight_decay=0.001)
    history = []
    start = monotonic()
    for step in range(updates):
        x, h, y = sampler.batch(BATCH_SIZE)
        y = torch.from_numpy(y).long()
        mapped = y >= 0
        tap, slot, _ = model(torch.from_numpy(x), torch.from_numpy(h))
        event_loss = F.binary_cross_entropy_with_logits(tap, mapped.float())
        slot_loss = F.cross_entropy(slot[mapped], y[mapped])
        loss = event_loss + slot_loss
        if step % 4 == 0:
            loss = loss + 0.4 * episodes.loss(model)
        opt.param_groups[0]["lr"] = 0.00015 + 0.00135 * (1 + math.cos(math.pi * step / updates)) / 2
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=4.0)
        opt.step()
        if step % 300 == 0 or step + 1 == updates:
            row = dict(
                step=step + 1, event=float(event_loss.detach()), slot=float(slot_loss.detach())
            )
            history.append(row)
            print(row, flush=True)
    if warmup:
        torch.save(model.state_dict(), path)
    else:
        export(model, calibration, path)
    return dict(
        seed=SEED,
        updates=updates,
        batch=BATCH_SIZE,
        participants=people,
        sharedParameters=sum(p.numel() for p in model.parameters()),
        history=history,
        seconds=monotonic() - start,
        exportBytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        torch=torch.__version__,
        numpy=np.__version__,
        episodes=len(episodes.groups),
    )
