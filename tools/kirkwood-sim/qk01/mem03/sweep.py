# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed CPU + work pair. One matched control per schedule, no learning."""
import argparse
import csv
from itertools import product
from pathlib import Path

from mem02.dma import contract as c
from mem02.dma.replay import KernelTable
from mem03.model import simulate, split

SCENARIOS = (("fair",0,50), ("fair",25,0), ("fair",25,50),
             ("fair",100,0), ("fair",100,50), ("priority",100,50))
SHARES = (0,10,40,100)
POLICIES = [(1,"wave",0)] + list(product((2,4,8), ("wave","rolling"), (0,25)))
COUNT = 32


def sweep(root, profile, sizes=c.SIZES):
    table = KernelTable(root/"xor-v1"/"physical.json", profile)
    for op,size in product(c.OPS,sizes):
        samples = {m:table.cost(op,size,m) for m in c.MODES}
        vectors = 2 if op == "copy" else 4
        for rotation in range(3):
            cpu = round(samples["cpu"][rotation]["wall_ns"])
            for dispatch,load,phase in SCENARIOS:
                config = dict(count=COUNT, dispatch=dispatch,load=load,phase=phase,
                              vectors=vectors,size=size)
                def record(mode, share, pressure, depth, policy, output):
                    return dict(profile=profile, op=op, size=size, rotation=rotation+1,
                                dispatch=dispatch, load=load, phase=phase, period_ns=cpu,
                                mode=mode, share=share, pressure=pressure, depth=depth,
                                policy=policy, **output)
                yield record("cpu",0,0,1,"serial",simulate(cpu, **config))
                for mode,share in product(("dma0","dma1"), SHARES):
                    point = samples[mode][rotation]
                    for depth,policy,pressure in POLICIES:
                        cost = split(point, share, pressure)
                        outcome = simulate(cpu, cost, depth=depth,policy=policy,**config)
                        yield record(mode,share,pressure,depth,policy,outcome)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("out",type=Path)
    args = cli.parse_args()
    with args.out.open("x", encoding="ascii", newline="") as stream:
        writer = None
        for profile in ("X0D","X1D"):
            for row in sweep(args.root, profile):
                if writer is None:
                    writer = csv.DictWriter(stream, row.keys(), lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
