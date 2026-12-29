#!/usr/bin/env python3
"""Pair observed intervals, retaining each arm's actual boundaries and rate."""
from pathlib import Path
import argparse
import json
from itertools import combinations
from math import isclose


def check(ok):
    if not ok:
        raise ValueError('inconsistent progress intervals')


def summarize(rows):
    if not rows:
        return None
    lo, hi = rows[0]['progress_KiB'][0], rows[-1]['progress_KiB'][1]
    check(all(a['progress_KiB'][1] == b['progress_KiB'][0] for a,b in zip(rows,rows[1:])))
    for row in rows:
        begin,end = row['progress_KiB']
        check((end-begin)/1024 == row['dose_MiB'] > 0 and row['span_s'] > 0)
    dose = (hi-lo)/1024
    dt = sum(r['span_s'] for r in rows)
    ms = sum(r['busy_ms'] for r in rows)
    reads = sum(r['reads'] for r in rows)
    sectors = sum(m['read_sectors'] for r in rows for m in r['members'])
    return dict(range_KiB=[lo,hi], intervals=len(rows), seconds=dt, MiB=dose,
                MiB_s=dose/dt, cpu_ms_MiB=ms/dose, user_ms_MiB=sum(r['ticks'][0] for r in rows)*10/dose,
                reads_MiB=reads/dose, KiB_read=sectors/(2*reads),
                irq_MiB=sum(r['irq']['storage'] for r in rows)/dose)


def compare(x,y):
    sets = []
    for arm in (x,y):
        rows = arm['intervals']
        total = summarize(rows)
        check(len(rows)==8 and total['range_KiB']==arm['total']['progress_KiB'])
        check(isclose(total['cpu_ms_MiB'],arm['total']['cpu_ms_MiB']) and
              isclose(total['MiB_s'],arm['total']['rate_MiB_s']))
        sets.append({p for r in rows for p in r['progress_KiB']})
    check(x['volume_KiB']==y['volume_KiB'] and x['parent_sha256'] != y['parent_sha256'])
    lo = max(map(min,sets))
    hi = min(map(max,sets))
    matches = sorted(sets[0] & sets[1])
    def within(a,b):
        return [summarize([r for r in arm['intervals'] if r['progress_KiB'][0]>=a
                           and r['progress_KiB'][1]<=b]) for arm in (x,y)]
    return dict(arms=[a['parent_sha256'] for a in (x,y)], common_MiB=max(0,hi-lo)/1024,
                interior=within(lo,hi), matching_KiB=matches,
                same_region=within(matches[0], matches[-1]) if len(matches)>1 else None)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('plateaux', nargs='+', type=Path)
    files = cli.parse_args().plateaux
    check(len(files)>=2 and len({p.stem for p in files})==len(files))
    data = {p.stem:json.loads(p.read_bytes()) for p in files}
    print(json.dumps([dict(labels=[a,b], **compare(data[a],data[b]))
                      for a,b in combinations(data,2)], indent=2, allow_nan=False))
