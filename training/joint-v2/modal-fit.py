"""Fit both treatments on Modal. Return only two private weight files and their receipt."""

import json
from pathlib import Path
import sys

import modal

HERE = Path(__file__).resolve().parent
app = modal.App("ik-lane-s-pretrain")
image = (modal.Image.debian_slim(python_version="3.11")
         .pip_install("numpy==1.26.4")
         .pip_install("torch==2.5.1+cpu", index_url="https://download.pytorch.org/whl/cpu")
         .env({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "2"}))
for folder, names in ((HERE, ("pretrain.py", "archive.py", "timing.py", "temporal.py")),
                      (HERE.parent / "joint", ("train.py", "model.py", "runtime.py", "data.py"))):
    for name in names:
        image = image.add_local_file(folder / name, f"/root/training/{folder.name}/{name}")
volume = modal.Volume.from_name("ik-recorded-sessions-v3")


@app.function(image=image, cpu=2, memory=4096, timeout=1200, max_containers=2,
              retries=0, volumes={"/private/v3": volume.read_only()})
def train(treatment: str):
    sys.path.insert(0, "/root/training/joint-v2")
    from pretrain import fit
    from timing import fit_timing

    output = Path("/tmp/encoder.npz")
    trainer = fit if treatment in ("continued", "augmented") else fit_timing
    receipt = trainer(Path("/private/v3"), output, treatment)
    return receipt, output.read_bytes()


@app.local_entrypoint()
def main(output: str, timing: bool = False):
    folder = Path(output).resolve()
    if folder.is_relative_to(HERE.parents[1]):
        raise ValueError("private weights belong outside the checkout")
    folder.mkdir(exist_ok=True, parents=True)
    receipts = []
    treatments = ["short-timing", "long-timing", "long-augmented"] if timing else ["continued", "augmented"]
    for receipt, raw in train.map(treatments):
        (folder / (receipt["treatment"] + ".npz")).write_bytes(raw)
        receipts.append(receipt)
    record = dict(app=app.app_id, models=receipts)
    (folder / ("timing-fit.json" if timing else "fit.json")).write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record))
