# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed arrivals, busy bounds and extra delivery costs for a deferred P check."""
import argparse
import csv
from collections import defaultdict
from dataclasses import replace
from itertools import product
from pathlib import Path
from statistics import median

from mem02.dma.replay import KernelTable
from mem03.model import simulate, split
from mem03.reduce import compare
from mem03.sweep import COUNT, SHARES

PERIOD = 40_000


def rows(root):
    table = KernelTable(root/"xor-v1"/"physical.json", "X1D")
    for mode in ("dma0", "dma1"):
        for cpu, dma in zip(table.cost("xor3",4096,"cpu"), table.cost("xor3",4096,mode), strict=True):
            for scan, load, phase in product((0,4000,12000), (25,100), (0,50)):
                kw = dict(count=COUNT, load=load, phase=phase)
                def serial(t):
                    return simulate(PERIOD, scalar_ns=round(t)+scan, **kw)
                refs = {"busy": serial(dma["wall_ns"]),
                        "scalar": serial(cpu["wall_ns"]),
                        "fast": serial(cpu["wall_ns"]/2)}
                for share, extra in product(SHARES, (0,2000,5000,10000,15000)):
                    cost = split(dma, share)
                    path = replace(cost, reclaim=cost.reclaim+scan+extra)
                    for d in (1,2):
                        trial = dict(simulate(PERIOD,path,depth=d,**kw), period_ns=PERIOD, depth=d)
                        if d == 1:
                            qd1 = trial
                        for kind, ref in refs.items():
                            yield (kind, load, d, share, extra), compare(
                                trial, dict(ref,period_ns=PERIOD), qd1)


def report(root):
    groups = defaultdict(list)
    for k, point in rows(root):
        groups[k].append(point)
    for k, group in groups.items():
        out = dict(zip(("baseline","load","depth","share","extra_ns"), k))
        out.update(N=len(group), passed=sum(x["pass_all"] for x in group))
        for field in ("speed_pct", "app_p95_delta_us", "maintenance_delay_pct",
                      "cpu_saved_pct", "service_gain_pct", "missed_delta"):
            vals = [p[field] for p in group]
            for label, fn in (("min",min), ("med",median), ("max",max)):
                out[field+"_"+label] = round(fn(vals),4)
        yield out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("out",type=Path)
    args = cli.parse_args()
    result = list(report(args.root))
    with args.out.open("x", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, result[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
