# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched suffix after byte alignment, identical slot stride and addresses."""
import json

PAIRS = ((0,1,3), (1,1,3), (0,31,1))
LENGTHS = (61,509)


def plan():
    first = []
    for suffix in LENGTHS:
        for i,(src,dst,k) in enumerate(PAIRS):
            for mode in ("copy","reuse"):
                pair = [(mode,suffix+k,src,dst), (mode,suffix,src+k,dst+k)]
                first.extend(pair if (i%2==0)==(mode=="copy") else pair[::-1])
    return dict(schema="mem-02-prologue-v1", steps=[
        dict(id=f"p{r}-{i:02d}",argv=[*map(str,cell),str(r)])
        for r,seq in enumerate((first,first[::-1]),1)
        for i,cell in enumerate(seq,1)])


if __name__ == "__main__":
    print(json.dumps(plan(), indent=2))
