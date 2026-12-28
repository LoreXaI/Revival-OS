# SPDX-License-Identifier: GPL-3.0-or-later
"""Queue attributes and lockless zone free-list counts, offline only."""
import re
from .monitor96 import require

UNITS = dict(
    max_sectors_kb="KiB", max_hw_sectors_kb="KiB", max_segments="segments",
    max_segment_size="B", read_ahead_kb="KiB", optimal_io_size="B", minimum_io_size="B",
    logical_block_size="B", physical_block_size="B", dma_alignment="bit mask",
    nomerges="policy", nr_requests="requests", scheduler="selector", queue_depth="commands")
PAGE_KIB = 4  # H3/96, e6f1dd08, CONFIG_PAGE_SIZE_4KB=y


def buddy(rows):
    if rows is None:
        return None
    result=[]
    zones=set()
    for line in rows:
        m=re.fullmatch(r"Node\s+([0-9]+),\s+zone\s+(\w+)\s+([0-9]+(?:\s+[0-9]+)*)\s*",line)
        require(m is not None,"buddyinfo row")
        key=int(m[1]),m[2]
        counts=[int(c) for c in m[3].split()]
        require(key not in zones and len(counts)<=32,"zone or order")
        require(not result or len(counts)==len(result[0]["free_blocks"]),"order width")
        zones.add(key)
        sizes=[PAGE_KIB<<order for order in range(len(counts))]
        result.append(dict(node=key[0],zone=key[1],free_blocks=counts,block_KiB=sizes,
                           largest_listed_free_block_KiB=max((s for n,s in zip(counts,sizes) if n),default=None),
                           listed_free_KiB=sum(n*s for n,s in zip(counts,sizes))))
    require(result,"missing rows")
    return result


def queue(raw):
    require(set(raw)==UNITS.keys(),"queue fields")
    out={}
    for key,value in raw.items():
        if value is None:
            out[key]=None
        elif key=="scheduler":
            require(re.fullmatch(r"[a-z0-9_\[\] .-]+",value) is not None,"scheduler")
            out[key]=value
        else:
            require(re.fullmatch("[0-9]+",str(value)) is not None,key)
            out[key]=int(value)
    return out


def inventory(receipt):
    from hashlib import sha256
    import json
    rec = json.loads(receipt)
    require(rec["rc"] == 0 and not rec.get("framing_count") and
            not rec.get("protocol_error") and rec.get("primary_only") is True,
            "primary survey")
    require(rec["script_sha256"] == "d08cd0a90190339fa4ab1ca24f82410e1993d8ae2dfba5d2b703b22618a15c11",
            "inventory script")
    require(set(rec["queue"]) == {"md", "member0", "member1"}, "three devices")
    require(rec["end_ns"] > rec["begin_ns"], "clock")
    return dict(schema="phy01-queues96-v1", source_sha256=sha256(receipt).hexdigest(),
                script_sha256=rec["script_sha256"], units=UNITS, page_KiB=PAGE_KIB,
                survey_duration_ms=round((rec["end_ns"]-rec["begin_ns"])/1e6, 3),
                action=rec["fields"]["sync_action"],
                queue={role: queue(values) for role,values in rec["queue"].items()},
                buddy=buddy(rec.get("buddyinfo")),
                scope="Admission snapshot only. Missing fields are unknown. Zone free lists are not BIO allocations.")


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.receipt.read_bytes()), indent=2, sort_keys=True))
