"""Produce independent calibration and remount captures using the unmodified twin CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

DEVELOPMENT_USERS = 40
EVALUATION_USERS = 20
SURFACES = ["wood", "laminate", "glass", "metal", "lap"]


def run_session(root, folder, profile, config, mode):
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        temp = Path(scratch)
        (temp / "config").write_text(json.dumps(config))
        (temp / "profile").write_text(json.dumps(profile))
        cap = temp / "cap"
        commands = {"study": "study", "query": "generate", "query-2": "generate",
                    "calibration": "benchmark", "remount": "benchmark"}
        subprocess.run(["node", root / "cli.mjs", commands[mode],
                        "--config", temp / "config", "--profile", temp / "profile",
                        "--out", cap], check=True, stdout=subprocess.DEVNULL)
        if mode == "study":
            shutil.copyfile(cap / "report.json", folder / "production-study.json")
            return
        if mode == "calibration":
            native = json.loads((cap / "held-out/decoder.json").read_text())
            (folder / "native-five-shot.json").write_text(json.dumps(native["label_aligned"]))
        splits = ["fit", "threshold", "held-out"] if mode == "calibration" else [mode]
        for split in splits:
            block = cap if mode.startswith("query") else cap / ("held-out" if mode == "remount" else split)
            dest = folder / split
            dest.mkdir()
            for name in ["manifest.json", "events.ndjson", "session.json"]:
                shutil.copyfile(block / name, dest / name)
            with (block / "capture.iks").open("rb") as src, gzip.open(dest / "capture.gz", "wb", compresslevel=1) as dst:
                shutil.copyfileobj(src, dst)


def generate(root, out, user):
    folder = out / f"user-{user:02d}"
    folder.mkdir()
    rng = random.Random(40100 + user)
    profiles = sorted((root / "profiles").glob("*.json"))
    profile = json.loads(profiles[user % len(profiles)].read_text())
    config = dict(subject=5000 + user, size=rng.uniform(.82, 1.23),
                  surface=SURFACES[user % 5], mount=10000 + 3 * user, seed=20000 + 20 * user)
    run_session(root, folder, profile, config, "calibration")
    if user >= DEVELOPMENT_USERS:
        run_session(root, folder, profile, config, "study")
    for wear in range(1, 3 if user >= DEVELOPMENT_USERS else 2):
        text = list(("abcdefghijklmnopqrstuvwxyz ⌫" * 4) + ("~_" * 10))
        rng.shuffle(text)
        remount = dict(config, mount=config["mount"] + wear, seed=config["seed"] + 5 * wear,
                       text="".join(text))
        run_session(root, folder, profile, remount, "query" if wear == 1 else "query-2")
        if wear == 1 and user >= DEVELOPMENT_USERS:
            run_session(root, folder, profile, dict(remount, seed=remount["seed"] + 2), "remount")
    print(folder.name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--twin", type=Path, default=Path("twin"))
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    args.out.mkdir()
    versions = {p.relative_to(args.twin).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(args.twin.rglob("*")) if p.is_file()}
    (args.out / "twin-sha256.json").write_text(json.dumps(versions, indent=2) + "\n")
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda u: generate(args.twin.resolve(), args.out, u), range(DEVELOPMENT_USERS + EVALUATION_USERS)))
