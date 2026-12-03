"""Publish all selectable operating points as a CSV and a count-versus-count plot."""

import argparse
import csv
import json
import math
from pathlib import Path


def publish(validation, heldout, directory):
    rows = heldout["operatingCurve"]
    fields = ("correct", "substituted", "missed", "inserted", "unmatched", "effectiveWpm")
    with (directory / "operating-curve.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["thresholdPct", *fields, *(f + edge for f in fields for edge in ("Low95", "High95"))])
        for row in rows:
            writer.writerow([row["threshold"], *(row[f] for f in fields),
                             *(v for f in fields for v in row["ci"][f])])
    locks = validation["decisions"]
    marks = [("1", "S · primary", rows[locks["primary"]["threshold"]]),
             ("2", "S · precision preset", heldout["precisionStatic"]["primary"]),
             ("3", "E · primary", heldout["baseline"][0]),
             ("4", "E · conservative", heldout["baseline"][1])]
    all_points = [*rows, *(r for _, _, r in marks)]
    xmax = math.ceil(max(r["unmatched"] for r in all_points) / 500) * 500
    ymax = math.ceil(max(r["correct"] for r in all_points) / 200) * 200
    def pos(r):
        return (70 + 480 * r["unmatched"] / xmax, 315 - 245 * r["correct"] / ymax)
    def text(x, y, value, options=""):
        return f'<text x="{x}" y="{y}" {options}>{value}</text>'
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 395" role="img" aria-labelledby="t d">',
           '<title id="t">Correct keys versus unmatched outputs</title>',
           '<desc id="d">Measured confidence sweep on six typists. The CSV gives every coordinate and interval.</desc>',
           '<rect width="820" height="395" fill="white"/>',
           '<g fill="#20312f" font-family="system-ui,sans-serif" font-size="12">',
           text(34, 29, "What does stricter abstention buy?", 'font-size="20" font-weight="650"'),
           text(70, 56, "Correct keys"), text(310, 357, "Unmatched outputs", 'text-anchor="middle"')]
    for x in range(0, xmax + 1, 500):
        xx = 70 + 480 * x / xmax
        svg.extend([f'<path d="M {xx} 70 V 315" stroke="#e0e5e3"/>',
                    text(xx, 336, f"{x:,}", 'text-anchor="middle"')])
    for y in range(0, ymax + 1, 200):
        yy = 315 - 245 * y / ymax
        svg.extend([f'<path d="M 70 {yy} H 550" stroke="#e0e5e3"/>',
                    text(59, yy + 4, str(y), 'text-anchor="end"')])
    coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in (pos(row) for row in rows))
    svg.append(f'<polyline points="{coords}" fill="none" stroke="#007467" stroke-width="2.6"/>')
    svg.append(text(585, 70, "Frozen operating points", 'font-weight="650"'))
    for idx, (tag, label, r) in enumerate(marks):
        x, y = pos(r)
        color = "#006c60" if idx < 2 else "#4b5360"
        dx, dy = ((12, -14), (26, 13), (11, -13), (-17, -17))[idx]
        marker = (f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.3" fill="{color}"/>' if idx < 2 else
                  f'<rect x="{x-3:.2f}" y="{y-3:.2f}" width="6" height="6" fill="{color}"/>')
        svg.extend([f'<path d="M {x:.2f} {y:.2f} l {dx*.77:.1f} {dy*.77:.1f}" stroke="{color}" fill="none"/>',
                    marker, text(f"{x+dx:.2f}", f"{y+dy+3:.2f}", tag,
                                 f'text-anchor="middle" font-weight="650" font-size="11" fill="{color}"'),
                    text(585, 97 + idx * 51, tag + "   " + label, 'font-weight="600"'),
                    text(600, 115 + idx * 51, f'{r["correct"]:,} correct / {r["unmatched"]:,} unmatched')])
    svg.extend([text(34, 383, f'v3 recorded replay · {heldout["targets"]:,} targets · six typists, two mounts each · intervals in CSV'),
                '</g></svg>'])
    (directory / "operating-curve.svg").write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("validation", "heldout", "directory"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    publish(json.loads(args.validation.read_bytes()), json.loads(args.heldout.read_bytes()), args.directory)
