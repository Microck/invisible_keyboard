"""Admit only the requested partition of the corrected private replay."""

import hashlib
import json
from pathlib import Path

MANIFEST_SHA256 = "25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07"
OPTICAL_SHA256 = "fd512974de6852ccedb2c18b25601936283fe307e5d4c7041a9fee9430633881"
VOLUME = "ik-recorded-sessions-v3"
PARAMETERS = 22_451


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def partition_files(root, split):
    manifest_path = root / "MANIFEST.json"
    if digest(manifest_path) != MANIFEST_SHA256:
        raise ValueError("not the pinned annotation-blind v3 archive")
    manifest = json.loads(manifest_path.read_bytes())
    people = manifest["splits"][split]
    names = ["joint/examples/splits.json", "joint/examples/layout.json", "model/joint.bin"]
    for person in people:
        for mount in (0, 1):
            names.extend(f"joint/{kind}/{person}-{mount}.npz" for kind in ("examples", "dense"))
    return manifest, names


def admit(root, split):
    manifest, names = partition_files(root, split)
    for name in names:
        if digest(root / name) != manifest["files"][name]:
            raise ValueError(f"v3 digest mismatch: {name}")
    return manifest["splits"][split]


def footprint(path, long_history):
    """Packed C data budget per hand; excludes executable, firmware and stack."""
    import numpy as np

    with np.load(path) as a:
        layers = ("temporal", "board", "context", "embedding", "event", "slot")
        n_weight = sum(a[n + "_weight"].size for n in layers)
        n_bias = sum(a[n + "_bias"].size for n in layers)
        if n_weight + n_bias != PARAMETERS:
            raise ValueError("model exceeds registered dimensions")
        slots = len(a["digit"])
        k = int(a["enabled"].sum(1).max())
    # One int8 weight, int32 bias, float multiplier per output; 12 input and
    # six output scales, one byte digit per slot, two compact availability masks.
    flash = n_weight + 8 * n_bias + 4 * (12 + 6) + slots + 2 * ((slots + 7) // 8)
    window = 48 if long_history else 16
    scratch = {
        "rawInt16Ring": window * 6 * 6 * 2,
        "allInt8LayerInputsAndHidden": 6 * (186 + 64 + 40) + 5 * (120 + 48 + 24),
        "largestInt32LayerAccumulator": 6 * 64 * 4,
        "floatSlotAndEventReadouts": (5 * slots + slots + 5) * 4,
        "floatEmbeddingAndPersonalQueries": 5 * 24 * (4 + 1),
        "historyPreviousQueryAndDecision": 8 * (2 * 4) + 5 * 24 + 4 * k + 64,
    }
    heads = {}
    for mode in ("lane-e", "global", "prototype", "open", "scaled", "bias", "event-shape", "event-slope"):
        personal = (5 + k) * 24 + 5 if mode != "global" else 0
        state = (5 + k) * 24 + 5 * 4 + (slots + 7) // 8 if personal else 0
        if mode not in ("global", "lane-e"):
            personal += 1
            state += 4  # median support tap logit
        extra = {"scaled": 24, "bias": k, "event-shape": 125, "event-slope": 125}.get(mode, 0)
        personal += extra
        state += 4 * extra
        online = k * 24 if mode not in ("global", "lane-e") else 0
        if personal + online > 1024:
            raise ValueError("personal head exceeds registered parameter budget")
        heads[mode] = dict(personalScalars=personal, personalBytes=state, onlineExtraBytes=online,
                           sharedConfidenceScalars=0 if mode == "lane-e" else 8,
                           estimatedPackedFlash=flash if mode == "lane-e" else flash + 8 * 4,
                           estimatedWorkingRam=sum(scratch.values()) + state + (3 * 5 * 4 if mode == "event-slope" else 0))
    return dict(parameters=PARAMETERS, networkFlashBytes=flash, archiveBytes=path.stat().st_size,
                maxKeyedSlotsPerHand=k, historyFrames=window, scratchBytes=scratch, heads=heads,
                extraCalibrationScratchUpperBound=3 * k * (24 + k + 1) * 4)
