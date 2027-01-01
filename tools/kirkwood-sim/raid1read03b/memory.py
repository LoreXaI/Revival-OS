# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep available memory edges and hypothetical cache footprints distinct."""
from pathlib import Path

from raid1read03.__main__ import source

PINS = {
    "local-v1/local": "0a964b85919774a18888645d1d0bd832bf2a9386c22af06a336bbc69f07633e1",
    "local-v1/stop16x64": "a90720e76ad592570bc1202f237fe55791bc5dc474d4b5e0d24261075e03e291",
    "nfs-v1/single": "370e92ac62c4f924d765a330bc2ff86254cb511e9049b2b6f9abdbfea2731280",
    "nfs-v1/tandem": "2f9422123da38dcb7a1fb672beb5949f5b066a5fb87610b12f5b95f7b3e5b17f",
}


def extract(root: Path):
    result = {}
    for key, pin in PINS.items():
        data = source(root/(key+".json"), pin)
        edges = []
        for i, row in enumerate(data["rows"]):
            if key.startswith("local"):
                frames = [row[k] for k in ("pre", "end", "drain", "stable")]
                arm = data["order"][i]
            else:
                frames = row["frames"]
                arm = row["md_KiB"]
            edges.append(dict(md_kib=arm, available_kib=[f["mem_available_kib"] for f in frames]))
        result[key] = edges
    return dict(pins=PINS, history=result)


def extrema(edges):
    result = {}
    for key, rows in edges["history"].items():
        vals = [v for row in rows for v in row["available_kib"]]
        result[key] = dict(doses=len(rows), edges=len(vals), min_kib=min(vals), max_kib=max(vals))
    return result


def footprint(dose_mib, client_mib, ram_mib, unavailable_mib):
    """Cold bytes only. No count for read-ahead, metadata or transport buffers."""
    if not (dose_mib >= 0 and client_mib >= 0 and ram_mib > unavailable_mib >= 0):
        raise ValueError("invalid footprint")
    room = ram_mib-unavailable_mib
    demand = dose_mib + min(client_mib, dose_mib)
    return dict(cold_mib=demand, budget_mib=room, turnover_min_mib=max(0, demand-room))


def geometry():
    return [
        dict(ram_mib=ram, unavailable_mib=other, client=label, dose_mib=dose,
             **footprint(dose, client, ram, other))
        for ram, reserved in ((160, (24,)), (256, (24,)), (512, (32, 64, 128, 192, 248, 256)))
        for other in reserved
        for dose in (117, 264, 512)
        for label, client in (("loopback", dose), ("release8", 8), ("separate", 0))
    ]


def vm_sensitivity(cache):
    """What-if only. reserve, dirty and writeback absent from the archives."""
    from .markers import low
    result = {}
    for key, row in cache["arms"].items():
        total = row["memtotal_kib"] // 4
        models = []
        for reserve in (4, 8, 16):
            for dirty in (0, 16, 32):
                reject = [kib//1024 for kib, _, _, free, inactive in row["cache"]
                          if low(total=total, inactive=inactive, free=free,
                                 reserve=reserve*256, dirty=dirty*256)]
                models.append(dict(assumed_reserve_mib=reserve,
                                   assumed_dirty_plus_writeback_mib=dirty,
                                   rejected_edges_mib=reject))
        result[key] = dict(total_pages=total, inactive_cushion_pages=total//32,
                           observed_pressure=None, sensitivity=models)
    return result
