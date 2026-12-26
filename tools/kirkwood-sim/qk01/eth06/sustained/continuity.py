# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrospective checks. No fit, no attribution to the NIC."""
import csv
from collections import Counter
import hashlib
from statistics import median

from . import MIB, NS, measure, require


def gaps(rows, size, stride=8*MIB):
    """Check all offsets, including startup, separately from the crossings."""
    s = measure(rows, size)
    require(type(stride) is int and stride > 0, 'stride')
    previous = offset = 0
    pauses, other, halves = [], 0, [[], []]
    for _, end, count in rows:
        delta = end - previous
        if delta >= NS // 2:
            pauses.append([offset, delta])
        if offset % stride:
            other = max(other, delta)
        elif offset and offset + stride <= size:
            halves[int(offset >= size // 2)].append(delta)
        previous, offset = end, count
    return dict(measure=s, stride_B=stride, pauses_B_ns=pauses,
                regular_including_start=[x for x, _ in pauses] ==
                list(range(0, size - stride + 1, stride)),
                off_grid_max_ns=other or None,
                full_stride_medians_after_start_ns=[median(h) if h else None for h in halves])


def contrast(folder):
    """Match CPU rows by scenario, never by row number or winning engine."""
    raw = (folder/'contrast.tsv').read_bytes()
    sig = hashlib.sha256(raw).hexdigest()
    require(f'{sig}  full5/contrast.tsv' in
            (folder/'scientific.sha256').read_text().splitlines(), 'K5 digest')
    groups = {}
    counts = Counter()
    fields = ('workload', 'phase_ns', 'profile', 'mask_pct', 'mmio_ns',
              'tail_ns', 'probe_ns', 'cpu_first')
    for row in csv.DictReader(raw.decode().splitlines(), delimiter='\t'):
        if row['metric'] != 'cpu_ns':
            continue
        key = tuple(row[name] for name in fields)
        engine, winner = row['engine'], row['c1_c2']
        pair = groups.setdefault(key, {})
        require(engine in ('atomic', 'timed') and engine not in pair, 'engine')
        require(winner in ('c1', 'c2', 'tie', 'abstain'), 'rank')
        pair[engine] = (winner, row['c2_minus_c1_median'])
        counts[winner] += 1
    matrix, flips = Counter(), []
    for key, pair in groups.items():
        if len(pair) != 2:
            continue
        a, t = pair['atomic'], pair['timed']
        matrix[f'{a[0]}_to_{t[0]}'] += 1
        if {a[0], t[0]} == {'c1', 'c2'}:
            flips.append(dict(zip(fields, key), atomic_ns=int(a[1]), timed_ns=int(t[1])))
    return dict(source=sig, metric='CPU C2-C1, ns', rows=dict(counts),
                matched=dict(matrix), unmatched=len(groups)-sum(matrix.values()),
                reversals=flips)
