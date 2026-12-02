"""Mutate a held-out recording's press annotations and compare its complete IMU frames."""

import argparse
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from prepare import extract
from render import PLACEMENTS, RATES, REFERENCES, render_continuous


def variants(archive, person, scratch, rows):
    with ZipFile(archive) as raw:
        members = [m for m in raw.namelist() if Path(m).name.startswith(person + '_')
                   and m.endswith('_matched.csv')]
        if len(members) != 1:
            raise ValueError('expected one matched recording')
        member = members[0]
        with raw.open(member) as handle:
            leading = [handle.readline() for _ in range(2)]
            source = io.TextIOWrapper(handle, encoding='utf-8-sig', newline='')
            reader = csv.reader(source, delimiter='\t', quoting=csv.QUOTE_NONE)
            header = next(reader)
            fields = list(itertools.islice(reader, rows))
    key = header.index('key_symbol')
    finger = header.index('finger')
    annotated = [i for i, r in enumerate(fields)
                 if any(v.strip().lower() not in ('', 'nan') for v in (r[key], r[finger]))]
    if not annotated or len(annotated) == len(fields):
        raise ValueError('expected both labelled and unlabelled optical rows')
    variants = []
    for condition in ('original', 'changed'):
        if condition == 'changed':
            for row in fields:
                row[key], row[finger] = '', ''
            # Shift the event clock, change finger ownership and change the key.
            for i in annotated:
                row = fields[(i + 17) % len(fields)]
                row[key], row[finger] = 'q', 'Hands_R_L4'
        data = io.StringIO(newline='')
        writer = csv.writer(data, delimiter='\t', quoting=csv.QUOTE_NONE, quotechar=None,
                            lineterminator='\n')
        writer.writerow(header)
        writer.writerows(fields)
        path = scratch / (condition + '.zip')
        with ZipFile(path, 'w') as z:
            z.writestr(member, b''.join(leading) + data.getvalue().encode())
        output = scratch / (condition + '.npz')
        extract((path, member, output))
        variants.append(output)
    return variants, len(annotated), len(fields)


def audit(archive, person, scratch, rows, all_configs):
    paths, events, row_count = variants(archive, person, scratch, rows)
    with np.load(paths[0]) as a, np.load(paths[1]) as b:
        for field in ('time', 'points'):
            np.testing.assert_array_equal(a[field], b[field])
        arms = [(v['time'], v['points']) for v in (a, b)]
        configurations = [('lsm6ds3tr-c', 'proximal', 'dorsum', 208)]
        if all_configs:
            configurations = [(profile, site, reference, rate) for profile, rates in RATES.items()
                              for site, reference, rate in itertools.product(PLACEMENTS, REFERENCES, rates)]
        streams = []
        for profile, site, reference, rate in configurations:
            for hand in (0, 1):
                common = (person, 0, profile, site, reference, rate, 3109, hand)
                original, changed = (render_continuous(*inputs, *common) for inputs in arms)
                if len(original) < 40 or not np.any(original['wire'][:, 7] == 63):
                    raise ValueError('cannot certify an empty or unusable comparison')
                np.testing.assert_array_equal(original, changed)
                streams.append({'profile': profile, 'site': site, 'reference': reference, 'rate': rate,
                                'hand': hand, 'frames': len(original), 'bytes': original.nbytes,
                                'sha256': hashlib.sha256(original.tobytes()).hexdigest()})
    return {'participant': person, 'opticalRows': row_count, 'changedAnnotations': events,
            'shiftOpticalRows': 17, 'renderSeed': 3109, 'mount': 0, 'equalStreams': streams}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--participant', required=True)
    parser.add_argument('--rows', type=int, default=4800)
    parser.add_argument('--all-configs', action='store_true', help='check the full 72-row grid')
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        print(json.dumps(audit(args.archive, args.participant, Path(tmp), args.rows, args.all_configs), indent=2))


if __name__ == '__main__':
    main()
