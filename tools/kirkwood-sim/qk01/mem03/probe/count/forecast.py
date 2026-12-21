# SPDX-License-Identifier: GPL-3.0-or-later
"""Before seeing v3-count: envelope from v1, no refit and no application load."""
import argparse
import json
from itertools import product
from pathlib import Path
from statistics import median

from mem02.dma.replay import KernelTable, PHYSICAL
from mem03.model import simulate, split
from mem03.probe.plan import reduced
from mem03.sweep import COUNT, SHARES


def predict(physical):
    table = KernelTable(physical, "X0D")
    cells = []
    for case in reduced()["cases"][:12]:
        mode, op, size, *_ = case["command"].split()
        if mode != "cpu":
            continue
        size = int(size)
        cpu = table.cost(op, size, "cpu")
        dma = table.cost(op, size, "dma0")
        rows = []
        for i, share, pressure in product(range(3), SHARES, (0, 25)):
            scalar = round(cpu[i]["wall_ns"])
            def elapsed(q):
                path = split(dma[i], share, pressure if q == 2 else 0)
                return simulate(scalar, path, depth=q, policy="wave", count=COUNT,
                                phase=50, load=0, size=size, vectors=2 if op=="copy" else 4
                                )["work_end_ns"]
            rows.append(dict(rotation=i+1, share=share, pressure=pressure,
                             cpu=scalar*COUNT, qd1=elapsed(1), qd2=elapsed(2)))
        signals = {}
        for ref in ("cpu", "qd1"):
            ratios = [r["qd2"]/r[ref] for r in rows]
            signals[ref] = dict(low=min(ratios), median=median(ratios), high=max(ratios),
                                qd2_faster=sum(x<1 for x in ratios))
        cells.append(dict(op=op, size_B=size, scenarios=len(rows), qd2_wall_ratio=signals))
    return dict(schema="mem03-v1-envelope", profile="X0D", channel="dma0",
                source_sha256=PHYSICAL, fit_allowed=False, synthetic=True, count=COUNT,
                load=0, shares=SHARES, pressures=[0,25], policy="wave", cells=cells)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("physical", type=Path)
    print(json.dumps(predict(cli.parse_args().physical), indent=2, sort_keys=True))
