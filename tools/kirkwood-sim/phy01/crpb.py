# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode only software observations on a separately attested two-port 7042.
Feed the checked output of kernel/phy01/reduce.py:decode, never raw IRQ guesses.
"""
from collections import Counter
from itertools import pairwise
from .monitor96 import require, uint


def intervals(values):
    return dict(n=len(values), le_us={str(u): sum(t <= u*1000 for t in values)
                                      for u in (50,100,250)},
                max_ns=max(values,default=None))


def drains(header, rows, ports):
    """Clean NCQ READ only. Caller attests port→member uniqueness across ALL hosts.
    Cross-port gaps are measured between first software observations in adjacent
    drains. Left/right-censored commands are counted, partial batches rejected.
    """
    require(header["abi"] == 1 and header["mask"] & 16 and header["reason"] == 1
            and header["lost"] == 0 and len(rows) == header["records"] < header["capacity"],
            "scope or incomplete capture")
    require(len(ports) == 2 and len(set(ports)) == 2 and
            all(uint(p) and p < 4 for p in ports), "external port binding")
    pending, previous, seen = {}, {}, set()
    batch, closed, callback, latencies = [], [], None, []
    left = 0
    for ns, _, name, x in rows:
        if not name.startswith("edma_"):
            continue
        p = x["port"]
        require(p in ports, "unexpected port")
        if name == "edma_issue":
            key = p, x["tag"]
            require(x["tag"] < 32 and x["command"] == 0x60 and x["bytes"] > 0
                    and key not in pending, "issue or tag reuse")
            pending[key] = ns
        elif name == "edma_reply":
            key = p, x["tag"]
            require(callback is None and (not batch or p == batch[0][0]) and
                    x["ncq"] == 1 and x["tag"] < 32 and
                    all(t != key for t in batch), "reply")
            if key in pending:
                latencies.append(ns-pending.pop(key))
            else:
                require(key not in seen, "missing issue")
                left += 1
            seen.add(key)
            if not batch:
                first = ns
            batch.append(key)
        elif name == "edma_complete_enter":
            require(callback is None and batch and batch[0][0] == p and len(batch) < 32 and
                    x["done_mask"] == sum(1 << t for _,t in batch), "mask or partial drain")
            idx = x["resp_idx"]
            require(idx < 32 and (p not in previous or (idx-previous[p])%32 == len(batch)),
                    "response index")
            previous[p] = idx
            callback = ns, x
        elif name == "edma_complete_exit":
            require(callback and callback[1] == x, "unpaired callback")
            closed.append((p, first, len(batch), ns-callback[0]))
            batch, callback = [], None
        else:
            raise ValueError("stop or unsupported EDMA event")
    require(closed and not batch and {p for p, *_ in closed} == set(ports), "coverage")
    by_port = {}
    for p in ports:
        seq = [b for b in closed if b[0] == p]
        by_port[str(p)] = dict(replies_per_drain=dict(Counter(b[2] for b in seq)),
                               callback_ns=sum(b[3] for b in seq),
                               gap=intervals([b[1]-a[1] for a,b in pairwise(seq)]))
    # Normal mv_host_intr visits each local port once in ascending order.
    # A strictly ascending run MAY be a single call, even a short gap is not proof.
    cross = {}
    for p,q in (ports,ports[::-1]):
        cross[f"{p}->{q}"] = intervals([b[1]-a[1] for a,b in pairwise(closed)
                                         if a[0]==p and b[0]==q])
    return dict(ports=by_port, adjacent_cross=cross, drains=len(closed),
                issued_to_seen=intervals(latencies), left_open=left, right_open=len(pending),
                normal_nonempty_handler_bounds=[
                    1+sum(b[0]<=a[0] for a,b in pairwise(closed)), len(closed)],
                physical_pair_gap_ns=None, replies_per_irq=None, fixed_cost_ns=None)
