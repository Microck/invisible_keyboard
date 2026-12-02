"""Run one bounded CPU fit on Modal using private inputs from training participants."""

import argparse
import json
import shutil
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import modal

HERE = Path(__file__).resolve().parent
app = modal.App("ik-joint-end-to-end")
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("numpy==1.26.4")
    .pip_install("torch==2.5.1+cpu", index_url="https://download.pytorch.org/whl/cpu")
    .env({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "2"})
)
for name in ("data.py", "model.py", "runtime.py", "train.py"):
    image = image.add_local_file(HERE / name, "/root/joint/" + name)


def train_private(warmup):
    sys.path.insert(0, "/root/joint")
    from train import fit

    path = Path("/tmp/warm.pt" if warmup else "/tmp/joint.npz")
    meta = fit(Path("/private"), path, warmup)
    return path.read_bytes(), meta


def launch(examples, dense, output, warmup=False):
    if output.resolve().is_relative_to(HERE.parents[1]):
        raise ValueError("store private model weights outside the repository")
    output.mkdir(parents=True, exist_ok=True)
    split = json.loads((examples / "splits.json").read_text())
    # Stage only training participants. Keep validation and test streams on the VM.
    with TemporaryDirectory(dir=output) as temp:
        root = Path(temp)
        for folder in ("examples", "dense"):
            (root / folder).mkdir()
        for name in ("layout.json", "splits.json"):
            (root / "examples" / name).write_bytes((examples / name).read_bytes())
        if not warmup:
            shutil.copyfile(output / "warm.pt", root / "warm.pt")
        for p in split["train"]:
            for mount in (0, 1):
                name = f"{p}-{mount}.npz"
                for folder, source in (("dense", dense), ("examples", examples)):
                    if warmup and folder == "dense":
                        continue
                    shutil.copyfile(source / name, root / folder / name)
        worker = app.function(
            image=image.add_local_dir(root, "/private"),
            cpu=2,
            memory=4096,
            timeout=1200,
            max_containers=1,
            retries=0,
        )(train_private)
        with modal.enable_output(), app.run():
            raw, meta = worker.remote(warmup)
            meta["appId"] = app.app_id
        (output / ("warm.pt" if warmup else "joint.npz")).write_bytes(raw)
        (output / ("warmup.json" if warmup else "training.json")).write_text(
            json.dumps(meta, indent=2) + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("examples", "dense", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--warmup", action="store_true")
    launch(**vars(parser.parse_args()))
