# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a RAM2 stdout. Guest mode deliberately discards all time rankings."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

LAYOUT = ((1,16), (1,17), (16,16), (16,17), (16,256), (16,257), (256,256), (256,257))
METHODS = ("C4", "LDMIA", "U32", "U32_PLD")
ORDERS = ((0,1,3,2), (2,3,1,0), (1,2,0,3), (3,0,2,1))


def need(ok, what):
    if not ok:
        raise ValueError(what)


def report(raw, physical=False):
    lines = raw.decode("ascii").splitlines()
    need(len(lines) == 130 and lines[0] == "RAM2 4613 128 1024" and lines[-1] == "RAM2 DONE",
         "header / rows / footer")
    samples, flags = {}, [0]*4
    anomalies = []
    for p, order in enumerate(ORDERS):
        for j in range(8):
            i = 7-j if p % 2 else j
            for t, base in enumerate(order):
                row = 1+32*p+4*j+t
                k = (base + i) % 4
                pp, ii, pages, gap, method, wall, cpu, *others = map(int, lines[row].split())
                need((pp,ii,pages,gap,method) == (p,i,*LAYOUT[i],k), f"order at row {row}")
                need(len(others) == 4 and min(others) >= 0 and min(cpu,wall) > 0, f"row {row}")
                if cpu*100 > wall*105 and cpu-wall > 100000:
                    anomalies.append(row)
                flags = [x+y for x,y in zip(flags, others, strict=True)]
                samples[p,i,k] = (cpu,wall)
    need(len(samples)==128, "incomplete run")
    out = dict(source="Feroceon" if physical else "dry", stdout_sha256=sha256(raw).hexdigest(),
               rows=len(samples), MiB_per_row=4, minor_major_voluntary_involuntary=flags,
               suspect_cpu_rows=anomalies)
    if not physical:
        return out
    out["timing_eligible"] = not (flags[1] or anomalies)
    for clock, label in enumerate(("cpu", "wall")):
        cells = []
        for i, (pages,gap) in enumerate(LAYOUT):
            for k, method in enumerate(METHODS):
                x = [samples[p,i,k][clock] for p in range(4)]
                def gain(base):
                    ratios = [100*(1-v/samples[p,i,base][clock]) for p,v in enumerate(x)]
                    return dict(median_pct=median(ratios),
                                paired_pct=[median(ratios[t:t+2]) for t in (0,2)])
                cells.append(dict(pages=pages, gap=gap, method=method,
                                  median_ms_per_MiB=median(x)/4e6, vs_LDMIA=gain(1), vs_U32=gain(2)))
        out[label] = cells
    def passes(method, baseline):
        primary = [r[baseline] for r in out["cpu"] if r["pages"]==16 and r["method"]==method]
        return out["timing_eligible"] and all(min(r["paired_pct"])>=5 for r in primary)
    out["primary_screen"] = dict(U32=passes("U32","vs_LDMIA"),
                                 U32_PLD=passes("U32_PLD","vs_LDMIA") and passes("U32_PLD","vs_U32"))
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stdout", type=Path)
    cli.add_argument("--physical", action="store_true", help="only an admitted Feroceon measurement")
    args = cli.parse_args()
    print(json.dumps(report(args.stdout.read_bytes(), args.physical), indent=2, sort_keys=True))
