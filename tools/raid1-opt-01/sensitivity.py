#!/usr/bin/env python3
"""Replay conditional envelopes from the frozen RAM1 sample. No coefficient fit."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess as sp


def load(filename, digest):
    data = sp.check_output(["git", "show", "295f13f24b0ab5d30ae929c0906ff4b455eb888c:"
                            "wiki/docs/testing/evidence/mem04c/ram1/" + filename], cwd=Path(__file__).parent)
    if sha256(data).hexdigest() != digest:
        raise ValueError(filename)
    return data


def sensitivity():
    raw = load("ram.txt", "85f7c8090caca646fe702b6f9477c1a164c08f5ebb0d0434cf16c513af3770cd")
    budget = json.loads(load("budget.json", "e5b8813484523b568d9cf9866579a09857ba6fc94ee8fb78e301a4cf086e92ac"))
    rows = [list(map(int, row.split())) for row in raw.splitlines()[1:-1]]
    if len(rows) != 160 or len(budget) != 30:
        raise ValueError("incomplete")
    cost = budget[0]["cost_ms_MiB"]
    for s in budget:
        g = s["net_fraction"]
        if max(abs(cost*(1-g)-s["cost_ms_MiB"]),
               abs(1000/(cost*(1-g))-s["cpu_ceiling_MiB_s"]),
               abs(cost*g*s["held_MiB_s"]/10-s["released_core_pp"])) > 1e-8:
            raise ValueError("budget")
    result = dict(conditions="ratios of pooled CPU medians at equal logical dose, 4 MiB per sample",
                  scenarios_checked=len(budget), physical_variants_observed=False, layouts=[])
    for pages in (1, 16, 256):
        cpu = {tag: median(row[6] for row in rows if row[2] == pages and row[4] == number) / 4e6
               for number, tag in enumerate(["REF", "C1", "C4", "BITMAP", "LDMIA"])}
        gain = {tag: 1 - cpu[tag]/cpu["REF"] for tag in ("BITMAP", "C4", "LDMIA")}
        result["layouts"].append(dict(
            pages_per_side=pages, ms_MiB=cpu, local_fraction_saved=gain,
            portable_share=gain["C4"]/gain["LDMIA"],
            share_needed_for_two_extra_pp=.02/(gain["LDMIA"]-gain["C4"]),
            share_needed_for_five_pp={k: .05/v for k,v in gain.items()},
            conditional=[dict(compare_share=f, method=k, fraction_saved=f*v,
                              cost_ms_MiB=cost*(1-f*v), cpu_only_MiB_s=1000/(cost*(1-f*v)),
                              freed_pp_at_32=32*cost*f*v/10)
                         for f in (.05, .1, .2, .3, .4, .5) for k,v in gain.items()]))
    return result


if __name__ == "__main__":
    print(json.dumps(sensitivity(), indent=2, sort_keys=True))
