#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the ordered stdout from bench-fork.c. No transport."""
from collections import defaultdict
import json
from pathlib import Path
import re
from statistics import median
import sys

METHODS = ('fork', 'vfork', 'fork_exec', 'vfork_exec', 'spawn')


def summary(data):
    lines = data.decode('ascii').splitlines()
    if len(lines) != 105:
        raise ValueError('incomplete trial')
    kept = defaultdict(list)
    last = 0
    for i, line in enumerate(lines):
        r, j = divmod(i, 5)
        method = METHODS[j if r % 2 else -1-j]
        if not re.fullmatch(fr'SN_FORK {r} {method}( [0-9]+){{7}}', line):
            raise ValueError('invalid row or order')
        a, b, c, *usage = map(int, line.split()[3:])
        if not (0 < a <= b <= c and last <= a):
            raise ValueError('time regression')
        if not i:
            origin = a
        last = c
        if r:
            kept[method].append((b-a, c-b, c-a, *usage))
    if last-origin >= 7500000000:
        raise ValueError('deadline')
    keys = ('issue_ns', 'wait_ns', 'total_ns', 'user_us', 'system_us', 'voluntary', 'involuntary')
    return {m: {k: dict(median=median(v), p95=sorted(v)[18], maximum=max(v))
                for k, v in zip(keys, zip(*kept[m], strict=True), strict=True)} for m in METHODS}


if __name__ == '__main__':
    print(json.dumps(summary(Path(sys.argv[1]).read_bytes()), indent=2, sort_keys=True))

