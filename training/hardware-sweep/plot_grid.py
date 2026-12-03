"""Draw the primary held-out exact-key rates from the published aggregate table."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


def plot(source, output):
    data = json.loads(source.read_text())
    config = data['configurations'].values()
    trial = '{primaryRenderSeed}/{primaryFitSeed}'.format(**data['protocol'])
    chips = ['lsm6ds3tr-c', 'bmi270', 'lsm6dsv16x', 'lsm6dsv80x']
    rows = [(chip, rate) for chip in chips for rate in sorted({c['rate'] for c in config if c['profile'] == chip})]
    columns = [(r, s) for r in ('dorsum', 'wrist') for s in ('proximal', 'middle', 'distal')]
    if len(rows) != 12 or len(config) != len(rows) * len(columns):
        raise ValueError('plot requires the complete primary grid')
    fig, ax = plt.subplots(figsize=(8.0, 6.4))
    fig.subplots_adjust(left=.28, bottom=.095, top=.84, right=.985)
    ax.set(xlim=(0, 6), ylim=(12, 0), xticks=[], yticks=[])
    ax.set_frame_on(False)
    cmap = plt.get_cmap('Blues')
    for c in config:
        x = columns.index((c['reference'], c['placement']))
        y = rows.index((c['profile'], c['rate']))
        trial_data = c['seeds'][trial]
        valid = trial_data['test']['all'][data['protocol']['countFields'].index('valid')]
        value = trial_data['exactPercent']
        color = cmap(max(0.15, min(.94, (value - 32) / 40))) if valid else '#e8e9e9'
        ax.add_patch(Rectangle((x, y), 1, 1, facecolor=color, edgecolor='white', linewidth=1.4))
        ax.text(x + .5, y + .5, f'{value:.1f}' if valid else '0.0', ha='center', va='center',
                fontsize=11, color='white' if valid and value >= 56 else '#11273a')
    for i, (chip, rate) in enumerate(rows):
        ax.text(-.11, i+.5, f'{rate}{"*" if rate >= 400 else ""}', ha='right', va='center', fontsize=10)
        if i % 3 == 1:
            ax.text(-.85, i+.5, chip.upper(), ha='right', va='center', fontsize=10, weight='bold')
        if i % 3 == 0 and i:
            ax.axhline(i, color='white', linewidth=3)
    for x, (_, site) in enumerate(columns):
        ax.text(x+.5, -.12, site.capitalize(), ha='center', va='bottom', fontsize=9)
    ax.axvline(3, color='white', linewidth=4)
    for x, name in [(1.5, 'Dorsal reference'), (4.5, 'Wrist reference')]:
        ax.text(x, -.82, name, ha='center', va='bottom', fontsize=12, weight='bold')
    ax.text(-.11, -.12, 'Hz', ha='right', va='bottom', fontsize=9)
    fig.text(.035, .968, 'Exact-key accuracy (%)', fontsize=15, weight='bold', va='top')
    fig.text(.035, .044, 'Gray cells had zero valid mapped windows.  * Ideal bus service above the Rev-A limit.',
             fontsize=9, va='center')
    fig.savefig(output, dpi=150, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('aggregates', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    plot(args.aggregates, args.output)
