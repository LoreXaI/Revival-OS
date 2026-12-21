# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02 -> SYS-01. Alternative sensitivity without fitting the GET."""
from copy import deepcopy
from itertools import product
import json
from statistics import median

from . import combined as m
from .verify_combined import require, band

NET24 = "5a2b51b17c97126fca61d94b45668dd029b1f62994b984c64523bef6ff756607"
DEN = 49*m.MS


def measure(rows, width):
    out = []
    for i in range(0, len(rows), width):
        pair = {r["variant"]:r for r in rows[i:i+width]}
        a, b = pair["stock"], pair["direct"]
        cpu = a["cpu_ns"]-b["cpu_ns"]
        wall = a["wall_ns"]-b["wall_ns"]
        out.append(dict(stock_cpu_ns=a["cpu_ns"], stock_wall_ns=a["wall_ns"],
                        direct_cpu_ns=b["cpu_ns"], direct_wall_ns=b["wall_ns"],
                        cpu_saved_ns=cpu, wall_saved_ns=wall,
                        cpu_saved_pct=100*cpu/a["cpu_ns"], residual_saved_ns=wall-cpu,
                        stock_switches=[a["nvcsw"],a["nivcsw"]],
                        direct_switches=[b["nvcsw"],b["nivcsw"]]))
    return out


def evidence():
    data = m.sweep.checked("qk01/mem-v1/net.json", m.sweep.NET)
    second = m.sweep.checked("qk01/mem-v1/net24.json", NET24)
    for x in (data,second):
        m.sweep.netreport.report(x)
    return {"8MiB_dst48":measure(data["rows"][9:],3),
            "8MiB_dst24":measure(second["rows"],2),
            "1MiB_dst48":measure(data["rows"][6:9],3)}


def variants(base, pairs):
    # Before and after use separate dictionaries. Changing tx wall alone
    # changes the serial residual, since the base CPU is subtracted by trial.
    yield "frozen", base, base, None
    for overlap in ("queue", "stack", "both"):
        yield "overlap_"+overlap, base, base, overlap
    for label, share in (("transfer_75",75),("transfer_50",50)):
        alt = deepcopy(base)
        for size in (8,1):
            cpu, wall = base[f"tx{size}"]
            alt[f"tx{size}"] = [cpu, cpu+(wall-cpu)*share//100]
        yield label, alt, alt, None
    # If CPU saved turns entirely into waiting, bare TX wall is unchanged.
    alt = deepcopy(base)
    for size in (8,1):
        alt[f"tx{size}"][1] += int(median(base["direct_pairs_ns"][str(size)]))
    yield "fixed_tx_wall", base, alt, None
    for dst in (48,24):
        label = f"dst{dst}"
        full = pairs[f"8MiB_{label}"]
        tail = pairs["1MiB_dst48"][0]
        if dst == 24:
            alt = deepcopy(base)
            alt["direct_pairs_ns"]["8"] = [x["cpu_saved_ns"] for x in full]
            yield "cpu_only_dst24", alt, alt, None
        # Each pair is its own stress point. Repeat that 8 MiB topology
        # six times; no weighting by outcomes and no mixing of alignments.
        for j, pair in enumerate(full,1):
            left, right = deepcopy(base), deepcopy(base)
            for size, data in ((8,pair),(1,tail)):
                cpu,wall = data["stock_cpu_ns"],data["stock_wall_ns"]
                left[f"tx{size}"] = [cpu,wall]
                right[f"tx{size}"] = [cpu,wall-data["residual_saved_ns"]]
                right["direct_pairs_ns"][str(size)] = [data["cpu_saved_ns"]]
            yield f"pair_{label}_{j}", left, right, None


def run(base, arm, phase, overlap, ctx=m.PRIMARY):
    trace = {}
    row = m.trial(base, ctx, "central", phase, arm, trace=trace, overlap=overlap)
    cpu = row["cpu_ns"]
    fifo = trace["queue_by_owner"]
    delay = sum(base[f"tx{s}"][1]-base[f"tx{s}"][0] for s in m.SIZES)
    delay += ctx[3]*m.PROFILES["central"]["stall_ms"]*DEN//8
    serial = cpu["worker"]+cpu["stack"]+delay+49*m.MIB*8
    total = serial-trace["absorbed_ns"]+sum(fifo.values())+trace["link_wait_ns"]
    require(total == row["elapsed_ns"], "SMB critical path")
    return dict(elapsed=total, worker=cpu["worker"], delay=delay,
                queue=sum(fifo.values()), link_wait=trace["link_wait_ns"],
                absorbed=trace["absorbed_ns"], by_owner=fifo, rate=row["rate_MiB_s"])


def compare(left, right, overlap, ctx=m.PRIMARY):
    pairs = []
    for phase in m.PHASES:
        a = run(left, "0011", phase, overlap, ctx)
        b = run(right, "1011", phase, overlap, ctx)
        delta = {k:a[k]-b[k] for k in ("elapsed","worker","delay","queue","link_wait","absorbed")}
        require(delta["elapsed"] == delta["worker"]+delta["delay"]+delta["queue"]
                +delta["link_wait"]-delta["absorbed"], "delta")
        pairs.append(dict(phase=phase, before=a, after=b, saved_ns=delta,
                          pct=100*(a["elapsed"]/b["elapsed"]-1)))
    return dict(speed_pct=band([r["pct"] for r in pairs]),
                faster=sum(r["pct"]>0 for r in pairs),
                mean_saved_ms_per_MiB={k:sum(r["saved_ns"][k] for r in pairs)/(8*DEN)
                                      for k in pairs[0]["saved_ns"]},
                phases=pairs)


def report():
    base, pairs = m.anchors(), evidence()
    primary, across = {}, {}
    for name,left,right,overlap in variants(base,pairs):
        primary[name] = compare(left,right,overlap)
        if name.startswith("pair_"):
            continue
        rows = [r for ctx in product(*m.CONTEXT.values())
                for r in compare(left,right,overlap,ctx)["phases"]]
        values = sorted(r["pct"] for r in rows)
        across[name] = dict(n=len(values), faster=sum(x>0 for x in values),
                            p50_pct=values[(len(values)-1)//2])
    return dict(net_sha256=m.sweep.NET, net24_sha256=NET24, fit_allowed=False,
                profile="central", contrast="0011 -> 1011", primary_context=m.PRIMARY,
                input_pairs=pairs, primary=primary, across_contexts=across)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
