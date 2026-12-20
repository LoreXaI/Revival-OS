# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02 storage. Run python3 -B -m mem02.storage.extract from qk01."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from ram import evidence, matrix
from ram.study import MIB, check, unique

ROOT = Path(__file__).resolve().parents[5] / "wiki/docs/testing/evidence/qk01"
PINS = {
    "bus-v1/manifest.json": "4604916fd194578959791f62d1b37eb6eb32f2c835446680284e4b6c8f6a34fc",
    "bus-v1/cache.json": "dfbf8acfaf3a346ddb50495b7caeb3efa85be363334534e5c7d2834cca365e76",
    "bus-v1/matrix.json": "42c95977fcfb6b906c994e704199fa02ad7a9f330af1b249bdc632162b22c606",
    "core-v1/members.json.gz": "3eda9786a4b5d54cb33987d22290ba2ceb6a5927e7793d938d3a5c94fabd684f",
    "net-v1/results.json": "b4188bd49d5090670f90b6cd5db459df6df57d9dea33b41d8317f18a7bfebb23",
}


def read(name):
    data = (ROOT / name).read_bytes()
    check(hashlib.sha256(data).hexdigest() == PINS[name], "fixture changed: " + name)
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data,
                      object_pairs_hook=unique)


def sata(table):
    matrix.check_plan(table)
    matrix.summarize(table)
    rows = []
    for trial in table["samples"]:
        for t in trial["tasks"]:
            if t["work"] != "sata":
                continue
            n = t["useful_B"]
            check(t["cpu_scope"] == "process" and n % MIB == 0, "direct reader")
            sectors = trial["sectors"]
            check(n == 512 * sectors["md"] == 512 * (sectors["member0"] + sectors["member1"]),
                  "unattributed sectors")
            irq = trial["global_irq_delta"]
            check(all(type(irq[k]) is int and irq[k] >= 0 for k in ("25", "26", "35")), "irq")
            rows.append(dict(id=trial["id"], reader_MiB=n//MIB, sectors=sectors,
                             reader_cpu_ms_MiB=t["cpu_ns"] * MIB / (n * 1e6),
                             global_irq35_MiB=irq["35"] * MIB / n,
                             global_irq25_26=[irq["25"], irq["26"]]))
    return rows


def eprds(length, residue):
    """mv_fill_sg for one contiguous mapped region. No disk-offset input."""
    check(0 <= residue < 65536 and length > 0, "DMA segment geometry")
    return (residue + length + 65535) // 65536


def geometry(events, sizes):
    data = [(r[3]*512, r[4]*512) for r in events if r[2] != "flush"]
    counts = Counter(n for _, n in data)
    return dict(requests=len(events), flushes=len(events)-len(data),
                fua=sum(r[5] for r in events),
                read_B=sum(r[4]*512 for r in events if r[2]=="read"),
                write_B=sum(r[4]*512 for r in events if r[2]=="write"),
                lengths_B={str(k): counts[k] for k in sorted(counts)},
                start_off_4KiB=sum(bool(a%4096) for a,n in data),
                length_off_4KiB=sum(bool(n%4096) for a,n in data),
                # Only a volume comparison. One NBD command need not cause a copy.
                length_in_copy_grid_B=sum(n for a,n in data if n in sizes),
                # Independent per-request expansion. Never add this to recorded bytes.
                hypothetical_round_out_4KiB_extra_B=sum(a%4096 + (-(a+n))%4096 for a,n in data),
                hypothetical_single_sg_eprds_by_residue={
                    str(r): sum(eprds(n,r) for a,n in data) for r in (0,4096,61440)})


def replay(base, reference, sizes):
    check(base["schema"]=="qk-core-input-v1" and base["fit_allowed"] is False
          and base["provenance"]["source_kind"]=="emulated", "core source")
    events, jobs = base["events"], base["jobs"]
    check(base["members"]==["sdb","sdc"] and [j["id"] for j in jobs]==["pre","post"]
          and jobs[0]["end_ns"] <= jobs[1]["begin_ns"], "membership or overlapping jobs")
    seq = Counter()
    for ident,dev,op,lba,n,fua,submit,end in events:
        seq[dev] += 1
        check(dev in base["members"] and ident == f"{dev}-{seq[dev]:05d}", "sequence")
        check(op in ("read","write","flush") and lba>=0 and n>=0 and (op=="flush")==(n==0)
              and type(fua) is bool and 0<=submit<=end, "event")
    output = {"boot":geometry(events,sizes), "jobs":{}}
    for job in jobs:
        label = job["id"]
        a,b = job["begin_ns"],job["end_ns"]
        x,y = job["get_start_ns"],job["get_end_ns"]
        check(a<=x<y<=b, "GET enclosure")
        cohort = [r for r in events if a<=r[6]<b]
        members = {}
        for dev in base["members"]:
            rows = [r for r in cohort if r[1]==dev]
            g = geometry(rows,sizes)
            ref = reference[label]["members"][dev]
            check((g["requests"], g["flushes"], g["read_B"], g["write_B"]) ==
                  (ref["submitted"], ref["flushes"], ref["read_sectors"]*512,
                   ref["write_sectors"]*512), "net-v1 disagreement")
            members[dev] = g
        output["jobs"][label] = dict(members=members,
            get_submit_subset=geometry([r for r in cohort if x<=r[6]<y],sizes),
            prior_pending_at_get=sum(r[6]<x<r[7] for r in events))
    return output


def extract():
    bus = read("bus-v1/manifest.json")
    cache = evidence.reduce(read("bus-v1/cache.json"))
    copy = {str(r["size_B"]): {} for r in cache["copy"]}
    for r in cache["copy"]:
        copy[str(r["size_B"])][f"{r['src_offset']}/{r['dst_offset']}"] = r["cpu_ns_per_B"]["by_replica"]
    chase = {str(r["size_KiB"]):r["cpu_ns_per_access"]["by_replica"] for r in cache["chase"]}
    return dict(schema="mem02-storage-v1", fit_allowed=False, sources=PINS,
                physical=dict(conditions=bus["conditions"], sata=sata(read("bus-v1/matrix.json")),
                              copy_cpu_ns_B=copy, chase_cpu_ns_access=chase),
                emulated=replay(read("core-v1/members.json.gz"),
                                read("net-v1/results.json")["recheck"]["probes"]["jobs"],
                                set(map(int,copy))))


if __name__ == "__main__":
    print(json.dumps(extract(), indent=2, allow_nan=False))
