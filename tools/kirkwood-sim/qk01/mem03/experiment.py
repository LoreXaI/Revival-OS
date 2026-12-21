# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate and freeze paired completion experiments. Run from qk01."""
import argparse
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product
from pathlib import Path
from random import Random

from mem02.dma.replay import KernelTable
from mem03.check_p import PERIOD
from mem03.notify import Check, Costs, Policy, Stream, TICK
from ram.study import check

# One factor at a time around reference plus a combined stress test.
COSTS = dict(base=Costs(), free=Costs(share=0, scan=0, queue=0, timer=0),
             scan=Costs(scan=12000), irq=Costs(share=40),
             heavy=Costs(share=40, scan=12000, queue=1500, timer=2000,
                         pressure=25, cache=2500),
             sync=Costs(share=100), floor=Costs(omit_residual=True),
             mask=Costs(share=40))
STREAMS = ("steady", "burst", "sparse", "ramp")
REFS = ("busy", "scalar", "fast")


def design(reserve):
    for index, row in enumerate(product(("dma0","dma1"), range(3), STREAMS,
                                        (0,25,100), (False,True), COSTS, (0,50,100))):
        mode, rot, flow, load, cesa, cost, shared = row
        yield dict(id=("r" if reserve else "d")+str(index), channel=mode, rotation=rot+1,
                   flow=flow, load=load, cesa=cesa, cost=cost, shared=shared)


def stream(x):
    reserve = x["id"][0] == "r"
    n = (29 if reserve else 32) - (x["flow"] != "steady")
    phase = (x["rotation"] + int(x["channel"][-1])) % 2 * PERIOD//2
    rng = Random(6471+STREAMS.index(x["flow"])*13+x["rotation"]+int(x["channel"][-1])*5)
    if reserve:
        phase = rng.randint(2000, PERIOD-6000)
    width = 3 if reserve else 6
    def at(i):
        if x["flow"] == "burst":
            return i//width*width*PERIOD
        if x["flow"] == "sparse":
            return i*PERIOD
        return 0
    stripes = tuple(sorted(at(i)+(rng.randrange(13000) if reserve else 0) for i in range(n)))
    apps = tuple(i*PERIOD+phase+(rng.randrange(-1500,4500) if reserve else 0)
                 for i in range(n)) if x["load"] else ()
    # Exogenous burden, same releases across controls. No inference from IRQ37.
    cesa = tuple((i*PERIOD+phase, 8000, {"heavy":20000, "mask":40000}.get(x["cost"],3500))
                 for i in range(0,n-1,4)) if x["cesa"] else ()
    return Stream(stripes, apps, x["load"]*PERIOD//100, cesa, x["flow"]=="ramp")


def name(p):
    return f"{'latch' if p.collect else 'desc'}-q{p.q}-{'early' if p.early else 'held'}-b{p.batch}-{p.wait}"


def policies():
    for q, early, batch in product((1,2), (False,True), (1,2,4,8)):
        for wait in ((0,) if batch == 1 else (0,PERIOD,TICK)):
            yield Policy(q,batch,wait,early)
            if wait != TICK:
                yield Policy(q,batch,wait,early,True)


POLICIES = {name(p):p for p in policies()}


def controls(p):
    return (name(replace(p, batch=1, wait=0)), name(replace(p, wait=0, collect=False)),
            name(replace(p, collect=False)))


def run(x, points, selected):
    i = x["rotation"]-1
    cpu, dma = points["cpu"][i], points[x["channel"]][i]
    s = stream(x)
    costs = replace(COSTS[x["cost"]], shared=x["shared"])
    out = {k:Check(s, costs, Policy(), cpu, dma, k).run() for k in REFS}
    for key in selected:
        out[key] = Check(s, costs, POLICIES[key], cpu, dma).run()
    return dict(case=x, results=out)


def replay(path):
    table = KernelTable(path/"xor-v1"/"physical.json", "X1D")
    return {m:table.cost("xor3",4096,m) for m in ("cpu","dma0","dma1")}


def historical(root):
    from mem03 import sweep, depth
    totals = [0]*4
    old = sweep.POLICIES
    try:
        sweep.POLICIES = [(1,"wave",0),(2,"wave",0)]
        for kernel in ("X0D","X1D"):
            for row in sweep.sweep(root, kernel, (4096,)):
                if row["op"] != "xor3" or not row["load"] or row["mode"] == "cpu":
                    continue
                if row["depth"] == 1:
                    first = row
                else:
                    d = depth.deltas(row,first)
                    totals = [a+b for a,b in zip(totals,[1,d["faster"],d["faster_higher_p95"],
                                                        d["faster_less_app"]],strict=True)]
    finally:
        sweep.POLICIES = old
    check(totals == [240,180,144,117], "historical regression")
    return totals


def encode(args):
    return json.dumps(run(*args), separators=(",",":")).encode()+b"\n"


def main(args):
    print("historical", historical(args.root), flush=True)
    points = replay(args.root)
    reserve = args.freeze is not None
    selected = list(POLICIES)
    if reserve:
        chosen = json.loads(args.freeze.read_text())["finalists"]
        selected = sorted({k for key in chosen for k in (key, *controls(POLICIES[key]))})
    params = ((x,points,selected) for x in design(reserve))
    count = 0
    with args.out.open("xb") as file, gzip.GzipFile(filename="", fileobj=file, mode="wb",
                                                    compresslevel=2, mtime=0) as packed:
        with ProcessPoolExecutor(args.jobs) as pool:
            for data in pool.map(encode, params, chunksize=4):
                packed.write(data)
                count += 1
    print(count, "paired scenarios,", count*(len(REFS)+len(selected)), "runs")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--jobs", type=int, default=1)
    cli.add_argument("--freeze", type=Path)
    main(cli.parse_args())
