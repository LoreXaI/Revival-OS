# SPDX-License-Identifier: GPL-3.0-or-later
"""Lossless logical key for observed costs. Never interpolate an unknown workload."""

from ram import cache_report as cache, study
from mem02 import alignment, lines, prologue, observed

MIB = 1024**2
SCHEMA = "mem02-lines-v1"


PREFIX = "mem02-prologue-v1"
PLANS = {SCHEMA: lines.plan, PREFIX: prologue.plan, "mem02-observed-v1": observed.plan}


def check_grid(rows, schema):
    steps = PLANS[schema]()["steps"]
    study.check(len(rows) == len(steps), "incomplete lines")
    last = -1
    for step, r in zip(steps, rows, strict=True):
        op, *params = step["argv"]
        size, src, dst, rep = map(int, params)
        stride = (size + 63)//64 * 64
        span = stride if op == "reuse" else 4*MIB
        count = (8*MIB + size - 1)//size
        expected = dict(schema="qk-cache-v1", operation=op, size_B=size, src_offset=src,
                        dst_offset=dst, replica=rep, seed=rep, verified=True,
                        stride_B=stride, span_B=span, accesses=count,
                        logical_B=count*size, traffic_B=2*count*size)
        study.check(r.keys()==cache.FIELDS and r["verified"] is True and
                    all(r[k]==v for k,v in expected.items()), "geometry")
        study.check(all(type(r[k]) is int and 0 <= r[k] < 2**64 for k in cache.INTEGERS),
                    "counters")
        study.check(r["start_ns"] >= last and r["end_ns"]-r["start_ns"]==r["wall_ns"]>0
                    and r["cpu_end_ns"]-r["cpu_start_ns"]==r["cpu_ns"]>0
                    and r["ns_per_access"] == round(r["wall_ns"]/count, 6)
                    and r["majflt"]==0, "time/order/major fault")
        last = r["end_ns"]


def compact(rows, schema=SCHEMA):
    check_grid(rows, schema)
    origin = rows[0]["start_ns"]
    return dict(schema=schema, fields=list(alignment.FIELDS), source_kind="physical",
                fit_allowed=False, samples=[[r["start_ns"]-origin, *(r[k] for k in alignment.FIELDS[1:])]
                                            for r in rows])


def unpack(data):
    alignment.check_samples(data, PLANS)
    schema = data["schema"]
    rows = []
    for step,sample in zip(PLANS[schema]()["steps"], data["samples"], strict=True):
        op, *params = step["argv"]
        size, src, dst, rep = map(int, params)
        stride = (size+63)//64 * 64
        count = (8*MIB+size-1)//size
        r = dict(zip(alignment.FIELDS,sample,strict=True))
        r.update(operation=op, schema="qk-cache-v1", verified=True, seed=rep, replica=rep,
                 size_B=size, src_offset=src, dst_offset=dst, stride_B=stride,
                 span_B=stride if op=="reuse" else 4*MIB, accesses=count,
                 logical_B=count*size, traffic_B=2*count*size,
                 end_ns=r["start_ns"]+r["wall_ns"], cpu_start_ns=0,
                 cpu_end_ns=r["cpu_ns"], ns_per_access=round(r["wall_ns"]/count, 6))
        rows.append(r)
    check_grid(rows, schema)
    return rows


class CopyTable:
    """H3 libc only. Caller selects one lot, never pool cache states or kernels."""
    def __init__(self, data):
        self.schema = data["schema"]
        rows = unpack(data) if self.schema in PLANS else alignment.unpack(data)
        self.index = {}
        for r in rows:
            key = (r["operation"],r["size_B"],r["src_offset"],r["dst_offset"])
            self.index.setdefault(key,[]).append(r)

    def cost(self, mode, size, src, dst, clock="cpu_ns"):
        """Per-call times in seed order. KeyError signals an unmeasured geometry."""
        study.check(clock in ("cpu_ns","wall_ns"), "unsupported clock")
        return [r[clock]/r["accesses"] for r in self.index[(mode,size,src,dst)]]

    def contrast(self, mode, size, src, dst):
        base = self.cost(mode,size,0,0)
        changed = self.cost(mode,size,src,dst)
        return [y-x for x,y in zip(base,changed,strict=True)]

    def incremental(self, mode, small, large, src, dst):
        """Two-point descriptive difference of penalties, not a fitted coefficient."""
        study.check(large > small, "size range")
        a = self.contrast(mode,small,src,dst)
        b = self.contrast(mode,large,src,dst)
        return [(y-x)/(large-small) for x,y in zip(a,b,strict=True)]


def prefix_report(table):
    results = {}
    for mode in ("copy","reuse"):
        for n in prologue.LENGTHS:
            for src,dst,k in prologue.PAIRS:
                before = table.cost(mode,n+k,src,dst)
                suffix = table.cost(mode,n,src+k,dst+k)
                results[f"{mode}-{n}-{src}/{dst}"] = dict(prefix_B=k, suffix_B=n,
                    full_ns=before, suffix_ns=suffix,
                    difference_ns=[x-y for x,y in zip(before,suffix,strict=True)])
    return results


def report(table):
    if table.schema == PREFIX:
        return prefix_report(table)
    results = {}
    for mode in ("copy","reuse"):
        cells = {}
        for src,dst in ((0,1),(1,0),(1,1)):
            cells[f"{src}{dst}"] = dict(
                delta_ns={str(n):table.contrast(mode,n,src,dst) for n in lines.SIZES},
                delta_ns_extra_B={f"{lo}-{hi}": table.incremental(mode,lo,hi,src,dst)
                                  for lo,hi in ((128,4096),(4096,65536),(131072,262144))})
        phases = {str(n): {str(d):table.cost(mode,n,0,d)
                           for d in (0,1,4,8,16,24,28,31,32,33)} for n in (64,4096)}
        results[mode]=dict(contrasts=cells, dst_phase_ns=phases)
    return results


if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    args=cli.parse_args()
    table=CopyTable(json.loads(args.input.read_text(),object_pairs_hook=study.unique))
    print(json.dumps(report(table),indent=2,allow_nan=False))
