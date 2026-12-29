#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project sealed OPT-02 diskstats into the OPT-01 aggregation reducer."""
import argparse
import csv
import json
from pathlib import Path
import sys

import plateau
from interrupted import prefix

sys.path.insert(0, str(plateau.HERE.parent / 'raid1-opt-01'))
import aggregation
sys.path.pop(0)
need = plateau.need


def extract(root, pin, tag, excluded):
    check = prefix(root, pin) if excluded else plateau.summary(root, pin, tag)
    need(tag == check['variant'], 'variant')
    rows = list(map(json.loads, (root / 'check.jsonl').read_bytes().splitlines()))
    frames = [dict(t=f['uptime'], end=f['uptime_end'], done_KiB=f['done_kib'],
                   irq=f['irq']['storage'], stat=[m['stat'] for m in f['members']])
              for f in rows]
    data = dict(variant=tag, archive_sha256=pin, frames=frames, timing_eligible=not excluded)
    expected = check['prefix' if excluded else 'total']
    actual = replay(data)['total']
    need(actual['reads'] == expected['reads'] and actual['dose_MiB'] == expected['dose_MiB']
         and actual['irq'] == expected['irq']['storage'], 'independent totals')
    return data


def replay(data):
    f = data['frames']
    need(type(data['timing_eligible']) is bool and data['variant'] in plateau.TAGS, 'profile')
    need(all(len(a['stat']) == 2 and all(len(s) == 17 for s in a['stat']) for a in f),
         'parent geometry')
    if data['timing_eligible']:
        out = aggregation.replay(data)
    else:
        need(2 <= len(f) < 9, 'excluded prefix only')
        out = dict(total=aggregation.interval(f[0], f[-1]),
                   windows=[aggregation.interval(a, b) for a, b in zip(f, f[1:])])
    for i, member in enumerate(out['total']['members']):
        for k in ('reads', 'merges', 'sectors', 'residue_sectors'):
            need(sum(w['members'][i][k] for w in out['windows']) == member[k], 'interval balance')
    return out


def records(data):
    f = data['frames']
    out = replay(data)
    for n, w in enumerate(out['windows'] + [out['total']]):
        total = n == len(f) - 1
        a, b = (f[0], f[-1]) if total else (f[n], f[n+1])
        for i, m in enumerate(w['members']):
            yield dict(variant=data['variant'], timing_eligible=data['timing_eligible'],
                       interval='total' if total else n+1, member=i+1,
                       start_KiB=a['done_KiB'], end_KiB=b['done_KiB'],
                       seconds=w['duration_s'], dose_MiB=w['dose_MiB'], **m,
                       inputs_MiB=(m['reads'] + m['merges']) / w['dose_MiB'],
                       inflight_start=a['stat'][i][8], inflight_end=b['stat'][i][8],
                       both_inputs_MiB=w['ops_plus_merges_MiB'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--extract', nargs=3, metavar=('ARCHIVE', 'PIN', 'VARIANT'))
    mode.add_argument('--csv', nargs='+', type=Path)
    cli.add_argument('--excluded', action='store_true')
    args = cli.parse_args()
    if args.extract:
        root, pin, tag = args.extract
        print(json.dumps(extract(Path(root), pin, tag, args.excluded), indent=2))
    else:
        need(not args.excluded, 'eligibility from archive')
        writer = None
        for path in args.csv:
            for row in records(json.loads(path.read_bytes())):
                if writer is None:
                    writer = csv.DictWriter(sys.stdout, fieldnames=list(row), lineterminator='\n')
                    writer.writeheader()
                writer.writerow(row)
