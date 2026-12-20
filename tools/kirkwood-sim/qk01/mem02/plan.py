# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02 crossover. Four positions and all directed neighbours within a size."""
import json

SIZES = (64, 1500, 4096, 122880, 1048576)
OFFSETS = ((0,0), (0,1), (1,0), (1,1))
ORDER = ((0,1,3,2), (1,2,0,3), (2,3,1,0), (3,0,2,1))


def plan():
    rows = []
    for r, sequence in enumerate(ORDER):
        for i, size in enumerate(SIZES[r:] + SIZES[:r]):
            for k, cell in enumerate(sequence):
                argv = ("copy", size, *OFFSETS[cell], r+1)
                rows.append(dict(id=f"m{r+1}-{4*i+k+1:02d}", argv=list(map(str,argv))))
    return dict(schema="mem-02-plan-v1", steps=rows)


if __name__ == "__main__":
    print(json.dumps(plan(), indent=2))
