# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02 line boundary and footprint control. Same strides in both modes."""
import json

SIZES = (31,32,33,63,64,65,128,256,512,1024,2048,4096,16384,65536,131072,262144)
CELLS = [(n,s,d) for n in SIZES for s,d in ((0,0),(0,1),(1,0),(1,1))]
PHASES = [(n,s,d) for n in (64,4096) for off in (4,8,16,24,28,31,32,33)
          for s,d in ((off,0),(0,off))]


def plan():
    rows = []
    for replica in (1,2):
        order = CELLS + PHASES
        pairs = [(op,cell) for i,cell in enumerate(order)
                 for op in (("reuse","copy") if i%2 else ("copy","reuse"))]
        if replica == 2:
            pairs.reverse()
        for i,(op,cell) in enumerate(pairs):
            rows.append(dict(id=f"l{replica}-{i+1:03d}", argv=[op, *map(str,cell), str(replica)]))
    return dict(schema="mem-02-lines-v1", steps=rows)


if __name__ == "__main__":
    print(json.dumps(plan(), indent=2))
