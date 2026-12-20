# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional gross cost of copies. No inference of the production pointer distribution."""
from . import alignment
from .words import PAIRS, plan
from ram import cache_report as cache

BATCH = 120*1024
MIB = 1024**2
RESPONSES = (8*MIB,)*6 + (MIB,)


def full_slots(payload):
    """First batch still gathered, terminal partial excluded."""
    prefix = 64
    headers = 80
    return max(0, (payload + prefix + headers)//BATCH - 1)


def simulate(rows):
    alignment.validate(rows, plan(), PAIRS, (1,2))
    copies = sum(full_slots(n) for n in RESPONSES)
    nbytes = copies*BATCH
    values = []
    for src,dst in PAIRS:
        group = [r for r in rows if (r["src_offset"],r["dst_offset"]) == (src,dst)]
        cost = cache.ratio(group,"cpu_ns","logical_B")
        values.append(dict(src=src,dst=dst,observed_ns_B=cost["by_replica"],
                           median_ns_B=cost["median"],
                           gross_ms_49MiB=cost["median"]*nbytes/1e6,
                           break_even_us_per_slot=cost["median"]*BATCH/1e3))
    def limits(key):
        v = [x[key] for x in values]
        return dict(minimum=min(v),maximum=max(v))
    return dict(schema="mem-02-sensitivity-v1", source_kind="scenario",fit_allowed=False,
                copies=copies, modeled_B=nbytes, residuals_modeled=False,
                observed_distribution=None, gain_on_service=None,
                per_cell=values, range_gross_ms_49MiB=limits("gross_ms_49MiB"),
                range_break_even_us=limits("break_even_us_per_slot"))


def workspace(rows):
    """Apply the seven-message replay mix to matched H3 costs in each order."""
    from .words import LAYOUT, layout_plan
    alignment.validate(rows, layout_plan(), LAYOUT, (1, 2))
    cost = {(r["seed"], r["src_offset"], r["dst_offset"]): r["cpu_ns"]/r["logical_B"]
            for r in rows}
    # First allocation was at residue 16, all subsequent ones at residue 24.
    # This trace belongs to workspace.c, not the Samba service.
    count = {16: full_slots(RESPONSES[0]), 24: sum(map(full_slots, RESPONSES[1:]))}
    cases = []
    for src in (25, 24):
        standard = []
        aligned = []
        for seed in (1, 2):
            standard.append(sum(cost[seed,src,d]*n for d,n in count.items()) * BATCH/1e6)
            aligned.append(cost[seed,src,0]*sum(count.values()) * BATCH/1e6)
        savings = [x-y for x,y in zip(standard, aligned, strict=True)]
        cases.append(dict(src=src, kind="ARM-replay" if src==25 else "alternative",
                          ns_B_by_dst={str(d): [cost[seed,src,d] for seed in (1,2)]
                                       for d in (0,16,24)},
                          standard_ms=standard, aligned_ms=aligned,
                          gross_saved_ms=cache.spread(savings),
                          gross_saved_pct=cache.spread(100*t/x for t,x in zip(savings,standard,strict=True))))
    return dict(schema="mem02-layout-cost-v1", source_kind="scenario", fit_allowed=False,
                standard_slots_by_dst={str(k):v for k,v in count.items()}, aligned_dst=0,
                replies=len(RESPONSES), allocation_cost=None, residuals_modeled=False,
                gain_on_service=None, cases=cases)
