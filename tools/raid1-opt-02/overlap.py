#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Retrospective checks on native windows. No interpolation or matched cap."""
import argparse
import json
from pathlib import Path
from itertools import product

from contrast import compare, summarize, check


def describe(arm):
    s = summarize([arm])
    s['weighted_depth'] = [m['weighted_ms'] / (s['seconds'] * 1000) for m in arm['members']]
    return s


def compare_native(a, b):
    check(a['cap_KiB_s'] is None and b['cap_KiB_s'] is None)
    comparison = compare(a, b)
    cells = []
    for (i, one), (j, two) in product(enumerate(a['intervals'], 1), enumerate(b['intervals'], 1)):
        x, y = describe(one), describe(two)
        lo = max(x['range_KiB'][0], y['range_KiB'][0])
        hi = min(x['range_KiB'][1], y['range_KiB'][1])
        slow, fast = sorted([x['MiB_s'], y['MiB_s']])
        if lo < hi and fast <= slow * 1.03:
            cells.append(dict(index=[i, j], overlap_MiB=(hi-lo)/1024, full_intervals=[x, y]))
    return dict(variants=[a['variant'], b['variant']], comparison=comparison,
                use='Retrospective overlap only, whole intervals, speed ratio <= 1.03',
                cells=cells)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('plateaux', type=Path, nargs=2)
    args = cli.parse_args()
    pair = [json.loads(p.read_bytes()) for p in args.plateaux]
    print(json.dumps(compare_native(*pair), indent=2, allow_nan=False))
