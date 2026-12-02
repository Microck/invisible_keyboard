"""Bounded, ephemeral CPU training job. Pass only the development users."""
from pathlib import Path
import modal

from generate import DEVELOPMENT_USERS

app = modal.App("invisible-keyboard-prototype-training")
here = Path(__file__).resolve().parent
image = (modal.Image.debian_slim(python_version="3.11")
         .pip_install("numpy==1.26.4")
         .pip_install("torch==2.5.1+cpu", index_url="https://download.pytorch.org/whl/cpu")
         .add_local_file(here / "generate.py", "/root/generate.py")
         .add_local_file(here / "inference.py", "/root/inference.py")
         .add_local_file(here / "train.py", "/root/train.py"))


@app.function(image=image, cpu=1, memory=1024, timeout=600, max_containers=1)
def train(files: dict[str, bytes]):
    import tempfile
    import sys
    sys.path.insert(0, "/root")
    from train import run
    with tempfile.TemporaryDirectory() as temp:
        for name, contents in files.items():
            (Path(temp) / name).write_bytes(contents)
        return run(Path(temp))


@app.local_entrypoint()
def main(examples: str, output: str):
    names = ["layout.json", *(f"user-{i:02d}.npz" for i in range(DEVELOPMENT_USERS))]
    Path(output).write_bytes(train.remote({n: (Path(examples) / n).read_bytes() for n in names}))
