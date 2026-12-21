# SPDX-License-Identifier: GPL-3.0-or-later
"""0011 isolate the observed check, without costing a missing DMA operation."""
import argparse
import json
from pathlib import Path

PAGES = 1024
PAGE = 4096


def require(cond, label):
    if not cond:
        raise ValueError(label)


def uint(value):
    return type(value) is int and 0 <= value < 2**64


def classify(row):
    """Use only the six synchronized snapshots of a healthy 3 x 4 MiB RAM check."""
    on, enabled = row["cpu_selected"], row["diagnostic"]
    require(type(on) is bool and type(enabled) is bool, "selector vs diagnostics")
    for field in ("clean", "digest_ok", "teardown", "quiet", "isolated"):
        require(row[field] is True, field)
    require(row["geometry"] == "X1D-raid5-loop3-4096KiB-page4096", "scope")
    require(type(row["mismatch"]) is int and row["mismatch"] == 0, "mismatch")
    sectors = row["read_sectors"]
    require(len(sectors)==3 and all(uint(n) and n>0 for n in sectors), "member progress")
    require(row["written_sectors"] == [0]*3 and all(uint(n) for n in row["written_sectors"]),
            "check writes")
    bypass = row["bypass"]
    require(len(bypass)==6 and all(uint(n) and n<2**32 for n in bypass), "counter")
    require(len(set(bypass[:-1])) == 1, "bypass outside check")
    count = bypass[-1]-bypass[0]
    require(0<=count<=PAGES and (on or count==0), "selector mismatch")
    counters = row["multi"]
    delta = None
    if not enabled:
        require(counters is None, "instrumentation disabled")
        state = "unknown"
    else:
        require(len(counters)==6, "snapshots")
        for sent, done, size in counters:
            require(all(uint(n) for n in (sent,done,size)) and sent==done and size==done*PAGE,
                    "incomplete DMA")
        values = [c[0] for c in counters]
        require(values[:-1]==[1024,1072,1072,1073,1073], "changed non-check activity")
        delta = values[-1]-values[-2]
        require(0<=delta<=PAGES-count, "overcount")
        if count == PAGES:
            state = "avoided_by_0011"
        elif delta == PAGES:
            state = "executed"
        else:
            state = "partial_or_unresolved"
    return dict(cpu_selected=on, diagnostic=enabled, bypasses=count, multi_completed=delta,
                dma_check=state, unresolved_pages=PAGES-count-(delta or 0),
                polling_ns=None, application_progress=None, fit_allowed=False)


def pair(rows):
    require(len(rows)==4, "need OFF N/Y then ON N/Y")
    results = [classify(row) for row in rows]
    require([(r["cpu_selected"],r["diagnostic"]) for r in results]==
            [(False,False),(False,True),(True,False),(True,True)], "order")
    for i in (0,2):
        require(rows[i]["bypass"][0]==0 and rows[i]["bypass"][-1]==rows[i+1]["bypass"][0],
                "selector reset or drift")
    require(all(row["read_sectors"]==rows[0]["read_sectors"] for row in rows), "different reads")
    return dict(stages=results, full_contrast=results[1]["dma_check"]=="executed" and
                results[3]["dma_check"]=="avoided_by_0011" and results[2]["bypasses"]==PAGES,
                performance_eligible=False, fit_allowed=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("observations", type=Path)
    print(json.dumps(pair(json.loads(cli.parse_args().observations.read_bytes())), indent=2))
