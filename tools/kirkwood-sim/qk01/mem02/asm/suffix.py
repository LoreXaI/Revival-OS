# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify identical control flow and copy addresses after byte alignment."""
from . import trace
from mem02 import prologue
from ram.study import check


def verify(qemu, work):
    cases = []
    for length in prologue.LENGTHS:
        for src, dst, prefix in prologue.PAIRS:
            left, a = trace.run(qemu, length+prefix, src, dst, work, registers=True)
            right, b = trace.run(qemu, length, src+prefix, dst+prefix, work, registers=True)
            # Entry after the source-alignment test on each branch.
            entry = 0x258b4 if (src+prefix)%4 else 0x257d0
            x, y = left.index(entry), right.index(entry)
            check(x-y == 10 and left[x:] == right[y:] and a[x:] == b[y:],
                  "unmatched ARM suffix")
            check(a[x][2] == length-4 and a[x][0]%64 == dst+prefix
                  and a[x][1]%64 == src+prefix, "unmatched arguments")
            cases.append(dict(src=src,dst=dst,prefix_B=prefix,suffix_B=length,
                              extra_visits=x-y,shared_visits=len(right)-y))
    return cases
