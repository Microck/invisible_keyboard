"""Generate aggregate comparison tables on Modal without exporting any participant data."""

import json
from pathlib import Path

import modal

here = Path(__file__).parent
app = modal.App("ik-q-audit-score")
reference = modal.Volume.from_name("ik-recorded-sessions-v3").read_only()
physical = modal.Volume.from_name("ik-sim-real-q-sprint2")
image = (modal.Image.debian_slim(python_version="3.11")
         .pip_install("numpy==1.26.4", "scipy==1.14.1")
         .env({"OMP_NUM_THREADS":"1", "OPENBLAS_NUM_THREADS":"1"}))
for name in ("sim-real-audit.py", "sim-real-physical.py", "ownership.py", "inference.py",
             "recorded.py", "captures.py", "session-score.py",
             "evidence/recorded-session/ownership-selection.json"):
    image = image.add_local_file(here / name, "/root/training/" + name)


@app.function(image=image, cpu=1, memory=3072, timeout=600, max_containers=4,
              volumes={"/physical":physical, "/v3":reference})
def measure(task):
    import subprocess
    script = "sim-real-physical.py" if task in ("sens3","wisdm","skinsource","palm","spectra") else "sim-real-audit.py"
    out = subprocess.check_output(["python", "/root/training/" + script, task])
    summary = json.loads(out)
    dest = Path("/physical/aggregates") / (task + ".json")
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(out)
    physical.commit()
    return task, summary


@app.local_entrypoint()
def main(tasks: str = "twin,tapid,tapid-nominal,registration,ownership,sens3,skinsource,wisdm,palm"):
    for task, result in measure.map(tasks.split(",")):
        if "metrics" in result or task == "wisdm":
            print(task, "saved in /aggregates")
        else:
            print(task, json.dumps(result))
