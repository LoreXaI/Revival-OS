# SPDX-License-Identifier: GPL-3.0-or-later
"""GE0 service controls and full-duplex comparison. Replay the public extract.

Only combine monotonic timestamps from endpoints on the same host. TCP
segment counts use that socket's perspective, never a packet trace. Global
and NIC counters can include other work and overlap between sockets.
"""
from itertools import pairwise
import json
from pathlib import Path
import re
import sys

MIB = 1 << 20
BLOCK = 65536


def require(test, label):
    if not test:
        raise ValueError(label)


def natural(x):
    return type(x) is int and x >= 0


def role(data, size, tx):
    start, first, block, end, drained = data["ns"]
    progress = data["mib_ns"]
    require(data["verified"] is True and len(progress) == size and progress[-1] == end,
            "incomplete FULL")
    require(all(map(natural, [start, first, block, drained, *progress])) and
            start <= first <= block < progress[0] and end <= drained and
            all(a < b for a, b in pairwise(progress)), "local clock")
    require(natural(data["gap_ns"]) and data["gap_ns"] <= end-start, "block gap")
    hz, ticks, cpu = data["hz"], data["ticks"], data["process_ns"]
    require(natural(hz) and hz > 0 and len(ticks) == 8 and all(map(natural, ticks))
            and natural(cpu) and cpu <= end-start + 2*((10**9+hz-1)//hz), "CPU accounting")
    tcp = data["tcp"]
    require(all(natural(x) or x is None for x in tcp.values()), "TCP delta")
    require(tcp["bytes_acked"] == (size*MIB if tx else 0) and
            tcp["bytes_received"] == (0 if tx else size*MIB), "TCP payload")
    # tick counters are user, nice, system, idle, iowait, irq, softirq, steal.
    busy = sum(ticks[k] for k in (0, 1, 2, 5, 6))
    return dict(body_mib_s=round((size*MIB-BLOCK)*1e9/((end-block)*MIB), 4),
                process_ms_mib=round(cpu/(size*1e6), 4),
                drain_ms=round((drained-end)/1e6, 4), max_gap64k_ms=round(data["gap_ns"]/1e6, 4),
                busy_ticks=busy, softirq_ticks=ticks[6], hz=hz,
                span_ms=round(data["span_ns"]/1e6, 4))


def overlap(rows, size):
    a, b = rows["tx"], rows["rx"]
    left = max(a["ns"][2], b["ns"][2])
    right = min(a["ns"][3], b["ns"][3])
    require(right > left, "no concurrent body")
    fractions = {}
    common = {}
    for key in ("tx", "rx"):
        row = rows[key]
        fractions[key] = (right-left)/(row["ns"][3]-row["ns"][2])
        common[key] = sum(left <= x < y <= right for x, y in pairwise(row["mib_ns"]))
    require(min(common.values()) >= 1, "no complete common MiB")
    span = max(a["ns"][3], b["ns"][3])-min(a["ns"][1], b["ns"][1])
    return dict(common_ns=right-left, complete_mib=common, span_ns=span,
                lower_mib_s=round(sum(common.values())*1e9/(right-left), 4),
                min_overlap_pct=round(100*min(fractions.values()), 4),
                all_body_80pct=min(fractions.values()) >= .8,
                aggregate_mib_s=round(2*size*1e9/span, 4))


def replay(row):
    name, size, rate = row["name"], row["dose"], row["rate"]
    match = re.fullmatch(r"hr-softirq-01-ge0-(two-flow|free)-diag-(single-tx|bi)-[0-9]{2}", name)
    require(match and natural(size) and natural(rate) and
            (size, rate) == ((16, 2) if match[1] == "two-flow" else (256, 0)), "geometry")
    both = match[2] == "bi"
    data = row["endpoints"]
    require(set(data) == {"ge0", "ryzen"}, "hosts")
    result = {"name": name, "directions": {}}
    for host in ("ge0", "ryzen"):
        require(set(data[host]) == ({"rx", "tx"} if both else
                {"tx" if host == "ge0" else "rx"}), "roles")
        if both:
            result[host] = overlap(data[host], size)
            if rate:
                require(result[host]["min_overlap_pct"] >= 95, "paced overlap")
    for source, target in [("ge0", "ryzen"), ("ryzen", "ge0")][:1+both]:
        sender, receiver = data[source]["tx"], data[target]["rx"]
        tx, rx = sender["tcp"], receiver["tcp"]
        payload_in, segs_in = tx["data_segs_in"], tx["segs_in"]
        require(natural(segs_in) and natural(payload_in) and segs_in >= payload_in, "segments")
        result["directions"][source] = dict(sender=role(sender, size, True),
            receiver=role(receiver, size, False), data_out=tx["data_segs_out"],
            data_in=rx["data_segs_in"], return_no_payload=segs_in-payload_in,
            retrans=tx["total_retrans"], retrans_bytes=tx["bytes_retrans"],
            dsack=tx["dsack_dups"], rto=tx["total_rto"], ooo=rx["rcv_ooopack"])
    return result


def reduce_samples(samples):
    require(samples and len({row["name"] for row in samples}) == len(samples), "duplicate run")
    return [replay(row) for row in samples]


if __name__ == "__main__":
    print(json.dumps(reduce_samples(json.loads(Path(sys.argv[1]).read_bytes())), indent=2, sort_keys=True))
