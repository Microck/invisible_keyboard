"""Verify all frozen dataset files and the original participant split before use."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frozen import verify as verify_release

def verify(root):
    return verify_release(root)["files"]


if __name__ == "__main__":
    print(verify(Path(sys.argv[1])), "file digests verified")
