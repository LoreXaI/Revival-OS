# SPDX-License-Identifier: GPL-3.0-or-later
"""Each full triad shares one offset actually seen in the corresponding GET."""
from itertools import permutations
import argparse
import json

ARMS = ("stock","align32","direct")


def plan(offsets):
    if len(offsets)!=7 or any(type(n) is not int or not 0 <= n < 64 for n in offsets):
        raise ValueError("seven payload residues required")
    steps = []
    for shape in ("edge","padded","residue"):
        for arm in ARMS:
            off = offsets[-1] if shape=="residue" else offsets[0]
            steps.append(dict(id=f"{shape}-{arm}",argv=[arm,shape,str(off)]))
    for block,order in enumerate(permutations(ARMS),1):
        for pos,arm in enumerate(order,1):
            steps.append(dict(id=f"full-{block}-{pos}",argv=[arm,"full",str(offsets[block-1])]))
    return dict(schema="mem-02-net-v1", steps=steps)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("offsets",type=int,nargs=7)
    args=cli.parse_args()
    print(json.dumps(plan(args.offsets), indent=2))
