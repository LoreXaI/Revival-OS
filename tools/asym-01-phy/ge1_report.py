"""Reproduce the GE1 comparison from relative block times, excluding paced boundaries."""
import json
from pathlib import Path
import sys
from pauses import analyse
from replay import require
from ring import RINGS


def reduce_row(row):
    i = row['index']
    paced = i % 2 == 1
    require(0 <= i < 14 and row['cap'] == RINGS[i//2], 'ring')
    require(row['mode'] == ('burst' if paced else 'free'), 'profile')
    stats = row['stats']
    require(stats['full_match'] and stats['timing_eligible'], 'dose')
    starts = row['starts']
    require(len(starts) == (512 if paced else 0), 'starts')
    require(all(b-a >= 10000000 for a,b in zip(starts, starts[1:])), 'pacing')
    rec = dict(index=i, cap=row['cap'], mode=row['mode'], drained=row['drained'])
    for side in ('rx','tx'):
        trace = row[side]
        # Use the same mask on free traffic as a separate phase control.
        groups = analyse(**trace, burst=True)['groups']
        primary = 'inside' if paced else 'all'
        sample = groups[primary]
        selected = sorted(v for j,v in enumerate(trace['gaps'],2) if not paced or j%8 != 1)
        n = len(selected)
        require(n == sample['observations'] == (3584 if paced else 4095), 'size')
        rec[side] = dict(n=n, cuts=sample['thresholds'], poll=sample['pre_poll_count'],
                         phase=sample['phases']['10'], masked=groups['inside']['phases'],
                         boundary=groups['boundary']['thresholds'] if paced else None,
                         gaps_ms=[selected[(n*q-1)//100]/1e6 for q in (50,95,99,100)])
    gaps = row['rx']['gaps']
    require(abs(sum(gaps)+row['rx']['first']-1e6*stats['elapsed_ms']) < 1, 'elapsed')
    rec['steady'] = round((4095/16)*1e9/sum(gaps),3)
    rec['transport'] = row['sender']
    rec['irq'] = row['edge']['irq'].get('31')
    return rec


def report(sources):
    rows = [r for source in sources for r in source['rows']]
    require(len(rows)<=14 and [r['index'] for r in rows] == list(range(len(rows))), 'order')
    return [reduce_row(r) for r in rows]


if __name__ == '__main__':
    print(json.dumps(report([json.loads(Path(p).read_bytes()) for p in sys.argv[1:]]),
                     sort_keys=True,indent=2))
