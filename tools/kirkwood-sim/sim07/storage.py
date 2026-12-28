# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-07 storage demand per MiB. Only cpu_us and wait_us are additive."""
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from qk01.bridge import Storage, parameters
from qk01.core_memory import Memory
from qk01.mem03.closure.native import observations
from qk01.mem03.closure.service import PINS, verify
from qk01.mem03.model import simulate, split

EVIDENCE = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence"
PROFILES = ("ram", "raid1", "raid1-check", "ram-raid1-check", "raid5",
            "raid5-s1", "raid5-qd1", "raid5-qd2", "raid5-0011", "raid5-poll")
PAGES = 256  # 4 KiB per page
SCAN_NS = 4000 * PAGES  # assumed comparison/zero check, per MiB of progress


def _pinned(path, digest):
    data = (EVIDENCE / path).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"changed evidence: {path}")
    return json.loads(data)


@lru_cache(maxsize=1)
def _raid1_geometry():
    doc = _pinned("qk01/v1/comparison.json",
                  "72143a76a5465223e180f97824474c698fceaafb4bea8bdc2fb9e24fc3a40886")
    # Read-only projection. In the guest check the MD logical counter is zero.
    ratios = []
    for row, check in zip(doc["counter_deltas"], doc["checks"], strict=True):
        direct = row["direct"]
        members = ("sdb", "sdc")
        if (direct["md0"]["read_sectors"] != 2048 or
                row["check"]["md0"]["read_sectors"] or check["mismatch"]):
            raise ValueError("RAID1 control")
        ratios.append((sum(direct[m]["read_sectors"] for m in members) / 2048,
                       sum(row["check"][m]["read_sectors"] for m in members) / check["total"]))
    if ratios != [(1, 2), (1, 2)]:
        raise ValueError("unsupported RAID1 geometry")
    return tuple(map(int, ratios[0]))


@lru_cache(maxsize=3)
def _sata(members):
    """Simultaneous 1 MiB per active member. Use actual QK-01 retirement."""
    names = list("abc"[:members])
    disk = Storage(names, parameters())
    bus = Memory(disk.clock, 500)
    disk.transfer = bus.transfer
    events = [dict(id=i*members+j, member=name, sectors=256, op="read",
                   submit=0, fua=False)
              for i in range(8) for j, name in enumerate(names)]
    result = disk.simulate(events)
    # No extra IRQ, retire, queue-area, or host ticks charged by the caller.
    cpu = result["cpu_ns"]
    return cpu, result["finish_ns"]-cpu, bus.summary()["busy_ns"], result["irq_off_ns"]


@lru_cache(maxsize=4)
def _parity(depth, poll):
    """Historical isolated 4 KiB X0D point. No fit to the reader trials."""
    point = observations()[1]  # fixed second rotation, identical for every arm
    if not depth:
        # MEM-03 handoff sensitivity, do_3 at 4x scalar, no probe restore.
        return PAGES * round(point["scalar_ns"]/4), 0, 0, 0
    path = split(point["dma"], 10)
    r = simulate(point["scalar_ns"], path, load=0, count=PAGES, depth=depth)
    exposed = r["work_end_ns"] - r["cpu_work_ns"]
    # One engine. Full polling is a sensitivity endpoint only for QD1.
    spin = exposed if poll else 0
    return (r["cpu_work_ns"] + spin, exposed - spin,
            PAGES * (path.callback + path.reclaim), r["engine_ns"])


def _cost(members, *, check=False, depth=0, poll=False):
    cpu, wait, dma, irq = _sata(members) if members else (0, 0, 0, 0)
    block_cpu = cpu
    completion, engine, overlap = cpu, 0, 0
    if check:
        cpu += SCAN_NS
        if members == 3:
            host, exposed, cleanup, engine = _parity(depth, poll)
            cpu += host
            completion += cleanup
            wait += exposed
            dma += exposed
            overlap = engine - exposed
    if not (0 <= completion <= cpu and 0 <= dma <= wait and overlap >= 0):
        raise ValueError("unbalanced storage service")
    return dict(cpu_us=cpu/1000, wait_us=wait/1000, dma_us=dma/1000,
                completion_us=completion/1000, member_mib=members,
                block_cpu_us=block_cpu/1000, block_irq_us=irq/1000,
                xor_engine_us=engine/1000, xor_overlap_us=overlap/1000)


def storage_profile(name):
    """Fresh, serializable demand. Background is MD check progress per member."""
    if name not in PROFILES:
        raise ValueError(f"unknown storage profile: {name}")
    if name == "ram":
        read, check = 0, 0
    elif name.startswith("raid5"):
        read, check = 1, 3  # healthy data read, full P check
    else:
        read, check = _raid1_geometry()
        if name == "raid1":
            check = 0
        elif name == "ram-raid1-check":
            read = 0
    depth = {"raid5-qd1": 1, "raid5-qd2": 2, "raid5-poll": 1}.get(name, 0)
    return dict(name=name, read=_cost(read),
                background=_cost(check, check=bool(check), depth=depth,
                                 poll=name == "raid5-poll"),
                controller="pcie_7042" if read or check else None,
                xor_depth=depth, direct_s1=name == "raid5-s1", fit_allowed=False)


def storage_chain(cost, mib):
    """Project one scaled cost into Engine. Round cumulative CPU/wait separately."""
    if type(mib) not in (int, float) or not isfinite(mib) or mib < 0:
        raise ValueError("MiB")
    exposed = cost["xor_engine_us"] - cost["xor_overlap_us"]
    media = round((cost["wait_us"] - cost["dma_us"]) * mib)
    sata_end = round((cost["wait_us"] - exposed) * mib)
    irq = round(cost["block_irq_us"] * mib)
    block = round(cost["block_cpu_us"] * mib)
    completion = round(cost["completion_us"] * mib)
    yield "sata", media
    yield "dma", sata_end - media
    yield "irq", irq
    yield "deferred", block - irq
    work = round(cost["cpu_us"] * mib) - completion
    scan = min(work, round(SCAN_NS/1000 * mib)) if cost["member_mib"] > 1 else 0
    yield "task", work - scan
    yield "xor", round(cost["wait_us"] * mib) - sata_end
    yield "task", completion - block
    yield "task", scan


def historical_controls():
    """Distinct historical observations, never feedback into the cost model."""
    base = EVIDENCE / "mem03-close"
    for folder, digest in PINS.items():
        verify(base / folder, digest)
    host = json.loads((base/"v1/host.json").read_bytes())["arms"]
    native = json.loads((base/"native-v1/result.json").read_bytes())
    stock = json.loads((base/"v1/stock.json").read_bytes())
    groups = json.loads((base/"v1/measured.json").read_bytes())["groups"]
    gains = {str(g["size_B"]): g["median_pct"] for g in groups if g["reference"] == "qd1"}
    checks = _pinned("qk01/mem03-xor-turn-v1/check.json",
                     "7cd75e761ea7bfc82a1f5eec6d7d54b38b260e703abe7b4ac1830f774c385207")
    # IRQ counts and explicit bypass counts are separate observations.
    return dict(s1_host_saved_B=host["stock"]["host_gather"]-host["direct"]["host_gather"],
                s1_aa_over_limits=stock["noisy"],
                x0d_qd1_vs_native_reader_delta_pct=native["median_pct"],
                x0d_qd2_vs_qd1_reader_delta_pct=gains,
                x1d_irq26=[r["irq25_26"][1] for r in checks],
                x1d_bypass=[r["bypass"][-1] for r in checks if not r["diagnostic"]],
                fit_allowed=False)
