"""Write private matched optical cycles to stdout inside the analysis Crabbox."""
import argparse
import json

from recordings import recorded_cycles

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archive")
args = parser.parse_args()
for cycle in recorded_cycles(args.archive):
    for key in ("markers", "thumbBase"):
        if cycle[key] is not None:
            cycle[key] = cycle[key].round(5).tolist()
    print(json.dumps(cycle, allow_nan=False, separators=(",", ":")))
