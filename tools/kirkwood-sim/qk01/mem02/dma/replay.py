# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay measured costs at QD1. No fitted profile or extrapolation to Linux MD."""
import argparse
import json
from pathlib import Path
from statistics import median

from mem02 import review
from mem02.dma import contract as c
from mem02.dma.intake import FIELDS, K5, MEM, file_sha
from ram.study import check

PHYSICAL = "01f999df26460dcba5bde1b2ea76a0ae3126931e62759f67fed386792841c22d"


def overlap(*intervals):
    return max(0, min(b for a, b in intervals) - max(a for a, b in intervals))


def concurrency(rows):
    for row in rows:
        tx = (0, row["tx_ns"])
        verify = (tx[1], tx[1]+row["verify_ns"])
        jobs = {k: row[k] for k in ("cpu", "xor") if k in row}
        yield dict(id=row["id"], mode=row["mode"],
                   with_tx_ns={k: overlap(tx, v) for k, v in jobs.items()},
                   with_verify_ns={k: overlap(verify, v) for k, v in jobs.items()},
                   triple_ns=overlap(tx, *jobs.values()) if len(jobs)==2 else None)


class KernelTable:
    """One exact physical profile, immutable v1 geometry, paired by rotation."""
    def __init__(self, path, profile):
        check(profile in K5 and file_sha(path) == PHYSICAL, "physical pair pin")
        data = c.load(path)
        check(data["fields"] == FIELDS and data["fit_allowed"] is False
              and data["profile_update"] is False and data["contract"]["queue_depth"] == 1,
              "observation scope")
        self.profile = profile
        self.index = {}
        for sample in data["profiles"][profile]["samples"]:
            r = dict(zip(FIELDS, sample, strict=True))
            if r["mode"] != "cpu":
                check(sum(r[k] for k in c.PHASES)+r["dma_residual_ns"] == r["wall_ns"],
                      "phase balance")
            key = r["op"], r["size_B"], r["mode"]
            self.index.setdefault(key, []).append(r)
        check(len(self.index) == 54 and all([r["rotation"] for r in group] == [1,2,3]
              for group in self.index.values()), "incomplete rotations")

    def cost(self, op, size, mode, *, qd=1, src=64, dst=64, reuse=True, cache=None):
        """Virtual residues mod 128. Only the exact geometry of xor-lab-v1."""
        check(type(qd) is int and qd == 1 and type(size) is int and src == dst == 64
              and reuse is True and cache is None, "unsupported geometry or cache claim")
        result = []
        for r in self.index[op, size, mode]:
            n = r["reps"]
            result.append(dict(id=r["id"], rotation=r["rotation"], reps=n,
                               wall_ns=r["wall_ns"]/n, writer_ns=r["writer_ns"]/n,
                               writer_below_tick=r["writer_ns"] < 10_000_000,
                               phases_ns={k:r[k]/n for k in (*c.PHASES,"dma_residual_ns")}
                               if mode != "cpu" else None))
        return result

    def replay(self, requests, *, route=None):
        """Serial sensitivity only. Same workload and rotation for all three arms."""
        results = {m: [0.0]*3 for m in c.MODES}
        if route is not None:
            check(set(route) == set(c.OPS) and all(v in c.MODES for v in route.values()),
                  "explicit provider for each operation")
            results["routed"] = [0.0]*3
        inputs = outputs = 0
        for op, size, count in requests:
            check(type(count) is int and count > 0, "positive request count")
            for mode in c.MODES:
                for i, point in enumerate(self.cost(op, size, mode)):
                    duration = point["wall_ns"] * count
                    results[mode][i] += duration
                    if route is not None and route[op] == mode:
                        results["routed"][i] += duration
            inputs += size * count * (3 if op == "xor3" else 1)
            outputs += size * count
        check(outputs > 0, "empty workload")
        return dict(profile=self.profile, source_kind="synthetic", fit_allowed=False,
                    route=route, wall_ns_by_rotation=results, logical_input_B=inputs, logical_output_B=outputs,
                    autonomous_dma_ns=None, system_cpu_ns=None, ddr_B=None)

    def comparison(self):
        for op in c.OPS:
            for size in c.SIZES:
                cells = {mode:self.cost(op, size, mode) for mode in c.MODES}
                def summaries(points):
                    return dict(median_wall_ns=median(r["wall_ns"] for r in points),
                                median_writer_ns=median(r["writer_ns"] for r in points),
                                writer_below_tick=sum(r["writer_below_tick"] for r in points))
                yield dict(op=op, size_B=size,
                           medians={k:summaries(v) for k,v in cells.items()},
                           dma_minus_cpu_ns={k:[a["wall_ns"]-b["wall_ns"] for a,b in
                                                zip(cells[k], cells["cpu"], strict=True)]
                                             for k in ("dma0","dma1")})


def report(root):
    mem = root / "mem-v1"
    check(file_sha(mem / "manifest.json") == MEM, "H3 manifest")
    path = root / "xor-v1" / "physical.json"
    tables = {k:KernelTable(path,k) for k in K5}
    data = c.load(path)
    return dict(fit_allowed=False, profile_update=False, h3=review.review(mem),
                kernel={p:list(table.comparison()) for p,table in tables.items()},
                geometry=data["contract"], coexist=list(concurrency(data["coexist"])),
                raid={p:d["raid"] for p,d in data["profiles"].items()},
                coverage={p:d["coverage"] for p,d in data["profiles"].items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, help="QK-01 evidence directory")
    cli.add_argument("--profile", choices=K5)
    cli.add_argument("--workload", type=Path, help="JSON array of [operation, bytes, count]")
    cli.add_argument("--route", nargs=2, choices=c.MODES, metavar=("COPY", "XOR3"))
    args = cli.parse_args()
    if args.route and not args.workload:
        cli.error("--route requires --workload")
    if bool(args.profile) != bool(args.workload):
        cli.error("--profile and --workload must be used together")
    if args.profile:
        table = KernelTable(args.root/"xor-v1"/"physical.json", args.profile)
        result = table.replay(c.load(args.workload), route=dict(zip(c.OPS, args.route)) if args.route else None)
    else:
        result = report(args.root)
    print(json.dumps(result, indent=2, allow_nan=False))
