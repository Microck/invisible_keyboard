"""Stage or verify private dense replays for the frozen 20/4/6 split."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from data import extract_sidecar, load_streams

ROOT = Path(__file__).resolve().parents[2]
PROFILES = ["lsm6ds3tr-c", "lsm6dsv16x", "lsm6dsv80x", "bmi270"]
SURFACES = ["wood", "laminate", "glass", "metal", "lap"]


def stage(root, layout, participant, mount, profile, surface):
    output = root / f"{participant}-{mount}"
    if output.is_dir():
        return
    with TemporaryDirectory(dir=root) as tmp:
        build = Path(tmp) / "session"
        subprocess.run(
            [
                "node",
                ROOT / "training/joint/replay.mjs",
                participant,
                str(int(participant) * 2 + mount),
                profile,
                surface,
                layout,
                build,
            ],
            check=True,
        )
        build.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "verify"])
    parser.add_argument("examples", type=Path, help="contains splits.json and layout.json")
    parser.add_argument("staged", type=Path, help="private directory for faithful wire replays")
    parser.add_argument("dense", type=Path, help="private directory for verified NPZ sidecars")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    for path in (args.staged, args.dense):
        if path.resolve().is_relative_to(ROOT):
            raise ValueError("dense replay must be stored outside checkout")
        path.mkdir(parents=True, exist_ok=True)
    splits = json.loads((args.examples / "splits.json").read_text())
    if [len(splits[k]) for k in ("train", "val", "test")] != [20, 4, 6]:
        raise ValueError("expected 20/4/6 participants")
    people = sum((splits[k] for k in ("train", "val", "test")), [])
    if len(set(people)) != 30:
        raise ValueError("participant overlap")
    cases = []
    for split in ("train", "val", "test"):
        for i, p in enumerate(splits[split]):
            cases.append((p, 0, PROFILES[0], SURFACES[0]))
            cases.append((p, 1, PROFILES[(i + 1) % 4], SURFACES[(i + 1) % 5]))

    def task(case):
        p, mount, profile, surface = case
        stem = f"{p}-{mount}"
        if args.action == "stage":
            stage(args.staged, args.examples / "layout.json", *case)
        else:
            path = args.examples / (stem + ".npz")
            out = args.dense / path.name
            if out.exists():
                load_streams(out, path)
            else:
                extract_sidecar(args.staged / stem, path, out)
        print(args.action, stem, flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(task, cases))


if __name__ == "__main__":
    main()
