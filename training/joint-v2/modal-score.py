"""Read v3 in place; return pooled validation decisions or the frozen held-out report."""

import json
from pathlib import Path
import sys

import modal

HERE = Path(__file__).resolve().parent
app = modal.App("ik-lane-s-score")
oracle_app = modal.App("ik-lane-s-position-score")
image = (modal.Image.debian_slim(python_version="3.11").pip_install("numpy==1.26.4")
         .env({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}))
modules = {
    HERE: ("archive.py", "measure.py", "policy.py", "experiment.py", "temporal.py", "oracle.py"),
    HERE.parent / "joint": ("data.py", "evaluate.py", "latency.py", "runtime.py", "score.py", "stream.py"),
    HERE.parent: ("session-score.py", "captures.py", "inference.py", "recorded.py"),
}
for folder, names in modules.items():
    for name in names:
        source = folder / name
        image = image.add_local_file(source, "/root/training/" + str(source.relative_to(HERE.parent)))


@app.function(image=image, cpu=2, memory=4096, timeout=1800, max_containers=1, retries=0,
              volumes={"/private/v3": modal.Volume.from_name("ik-recorded-sessions-v3").read_only()})
def replay(models: dict, frozen: dict | None):
    sys.path.insert(0, "/root/training/joint-v2")
    from experiment import test, validate

    root = Path("/private/v3")
    paths = {"lane-e": root / "model/joint.bin"}
    for name, raw in models.items():
        paths[name] = Path("/tmp") / (name + ".npz")
        paths[name].write_bytes(raw)
    return validate(root, paths) if frozen is None else test(root, paths, frozen)


@oracle_app.function(image=image, cpu=2, memory=4096, timeout=1000, max_containers=1, retries=0,
              volumes={"/private/v3": modal.Volume.from_name("ik-recorded-sessions-v3").read_only(),
                       "/xy": modal.Volume.from_name("ik-lane-s-palm-xy").read_only()})
def oracle_replay(weight: bytes | None, selection: dict, oracle_lock: dict | None):
    sys.path.insert(0, "/root/training/joint-v2")
    from oracle import matched

    path = Path("/private/v3/model/joint.bin")
    if weight is not None:
        path = Path("/tmp/encoder.npz")
        path.write_bytes(weight)
    return matched(Path("/private/v3"), Path("/xy"), path, selection, oracle_lock)


@app.local_entrypoint()
def main(weights: str, output: str, frozen: str = ""):
    directory = Path(weights)
    selection = json.loads(Path(frozen).read_bytes()) if frozen else None
    models = {n: (directory / (n + ".npz")).read_bytes()
              for n in ("continued", "augmented", "short-timing", "long-timing", "long-augmented")}
    receipt = replay.remote(models, selection)
    receipt["app"] = app.app_id
    Path(output).write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print("wrote", output, "split", receipt["split"], "targets", receipt["targets"])


@oracle_app.local_entrypoint()
def with_position(weights: str, frozen: str, output: str, oracle_lock: str = ""):
    selection = json.loads(Path(frozen).read_bytes())
    name = selection["decisions"]["primary"]["config"]["encoder"]
    raw = None if name == "lane-e" else (Path(weights) / (name + ".npz")).read_bytes()
    receipt = oracle_replay.remote(raw, selection, json.loads(Path(oracle_lock).read_bytes()) if oracle_lock else None)
    receipt["app"] = oracle_app.app_id
    Path(output).write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print("wrote", output, "split", receipt["split"], "targets", receipt["targets"])
