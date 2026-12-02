"""Run the bounded CPU study; only its pooled report leaves private storage."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import modal


HERE = Path(__file__).resolve().parent
app = modal.App("ik-lane-o-language-prior")
image = (modal.Image.debian_slim(python_version="3.12")
         .pip_install("numpy==1.26.4", "rapidfuzz==3.10.1")
         .env({"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
         .add_local_dir(HERE, "/study", ignore=["__pycache__", "*.json"]))
source = modal.Volume.from_name("ik-recorded-sessions-v3").read_only()
scratch = modal.Volume.from_name("ik-lane-o-language-v3", create_if_missing=True)
IDENTITY = "99734c517c6de907aa8b0e7453acce34ebe82eb0"
JOINT = "f843b2989b85d91f76168c6f3e3cc28b62b8ed8c"
MEMO = "77007f17e530cfd56dc2887701677109b4a753bb"


def pinned_sources():
    root = HERE.parents[1]
    files = {}
    for rev, folder, names in [
        (IDENTITY, "key-identity", ["features", "metric"]),
        (JOINT, "joint", ["data", "decoder", "runtime", "stream"]),
        (MEMO, "usability", ["score"]),
    ]:
        for name in names:
            path = f"training/{folder}/{name}.py"
            files[path] = subprocess.check_output(["jj", "file", "show", "-r", rev, path], cwd=root)
    for path in [root / "training/ownership.py", *(root / "twin/profiles").glob("*.json")]:
        files[str(path.relative_to(root))] = path.read_bytes()
    return files


@app.function(image=image, cpu=(1, 1), memory=3072, timeout=2400, max_containers=1,
              volumes={"/v3": source, "/private": scratch})
def run(phase: str, files: dict[str, bytes]):
    with TemporaryDirectory() as work:
        for name, blob in files.items():
            path = Path(work) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
        sys.path[:0] = ["/study", *(str(Path(work) / name) for name in
                        ["training/key-identity", "training/joint", "training/usability", "training"])]
        if phase == "extract":
            from sensors import extract
            extract("/v3", "/private/events")
            scratch.commit()
        elif phase == "score":
            from study import study
            report = study(Path("/private/events"))
            Path("/private/aggregate.json").write_text(json.dumps(report, allow_nan=False))
            scratch.commit()
            return report
        else:
            raise ValueError("phase must be extract or score")


@app.local_entrypoint()
def main(phase: str, output: str = ""):
    if phase == "score" and not output:
        raise ValueError("give --output for the aggregate report")
    report = run.remote(phase, pinned_sources())
    if report is not None:
        Path(output).write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
