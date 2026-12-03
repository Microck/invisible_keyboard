"""Fetch and verify the frozen recorded-session Modal volume in private storage."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
VOLUME = "ik-recorded-sessions-v3"
MANIFEST_SHA256 = "25a3651e3445bff63be7be282f07558abb7ac2c3a9594f9ea9b3d1262b14db07"


def frozen_manifest(raw):
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError(f"manifest differs from {VOLUME}")
    return json.loads(raw)


def digest_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch_manifest(volume, wait_seconds):
    deadline = time.monotonic() + wait_seconds
    while True:
        if any(e.path == "MANIFEST.json" for e in volume.listdir("/")):
            return b"".join(volume.read_file("MANIFEST.json"))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"{VOLUME}/MANIFEST.json missing after {wait_seconds} seconds")
        time.sleep(min(30, remaining))


def verify(folder, volume=None, wait_seconds=1800):
    folder = Path(folder).resolve()
    if folder.is_relative_to(ROOT):
        raise ValueError("download recorded sessions outside the checkout")
    manifest = folder / "MANIFEST.json"
    raw = manifest.read_bytes() if volume is None else fetch_manifest(volume, wait_seconds)
    release = frozen_manifest(raw)
    files = release["files"]

    def check_one(item):
        name, expected = item
        path = folder / name
        if path.is_file() and digest_file(path) == expected:
            return
        if volume is None:
            raise ValueError(f"missing or corrupt frozen file {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            temporary = Path(tmp.name)
            try:
                for chunk in volume.read_file(name):
                    tmp.write(chunk)
                tmp.flush()
                if digest_file(temporary) != expected:
                    raise ValueError(f"SHA-256 mismatch for {name}")
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check_one, sorted(files.items())))
    if json.loads((folder / "examples/splits.json").read_text()) != release["splits"]:
        raise ValueError("participant split differs from the recorded-session experiment")
    if volume is not None:
        temporary = manifest.with_suffix(".pending")
        temporary.write_bytes(raw)
        temporary.replace(manifest)
    return {"files": len(files), "manifestSha256": hashlib.sha256(raw).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--fetch", action="store_true", help="download from the frozen Modal volume"
    )
    parser.add_argument("--wait", type=int, default=1800, help="seconds to await MANIFEST.json")
    args = parser.parse_args()
    volume = None
    if args.fetch:
        import modal

        volume = modal.Volume.from_name(VOLUME)
    print(json.dumps(verify(args.folder, volume, args.wait), sort_keys=True))
