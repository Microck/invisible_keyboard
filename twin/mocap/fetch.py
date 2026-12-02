"""Fetch the CC BY-NC 4.0 archive from Feit, Weir & Oulasvirta (CHI 2016)."""
from pathlib import Path
import shutil
import sys
import urllib.request

dest = Path(sys.argv[1]).resolve()
if dest.is_relative_to(Path(__file__).resolve().parents[2]):
    raise ValueError("Choose a scratch path outside the repository")
url = "https://zenodo.org/records/4047775/files/Motion%20Capture.zip?download=1"
with dest.open("xb") as target, urllib.request.urlopen(url) as source:
    shutil.copyfileobj(source, target)
# fit.py verifies Zenodo's published digest before any processing.
