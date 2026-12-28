# SPDX-License-Identifier: GPL-3.0-or-later
"""Service boundaries in MEM-04C. Historical observations and conditional counts."""

import json
from hashlib import sha256
from pathlib import Path

from . import geometry

ROOT = Path(__file__).resolve().parents[3]
SERVICES = Path(__file__).resolve().parent
MIB = 1 << 20
PINS = {
    "docs/evidence/v1.91-rc1/smb-server-data/physical-idle-controls.json": "bb1bfa4c32b5d9fb6ba97fafe7cfa9fa13cf3351e11cf40e8be05b8ab92b9bd4",
    "wiki/docs/testing/evidence/mem04/v1/memory.json": "aa4b801bb3a7fc3fdb71f444ee71059546be6298555a516e9985319f67931380",
    "services_host.txt": "07cc27bc61f590b3436fedaa421f991dc3dbdd7833eee025785921b0adc1d9f8",
    "services_arm.txt": "64e1b03cc5bec953bae1f3b20c4c3bcc1d32e1e54bb5b45c28e3530fe083d684",
}


def _source(name):
    (key,) = [k for k in PINS if Path(k).name == name]
    data = ((ROOT if "/" in key else SERVICES) / key).read_bytes()
    if sha256(data).hexdigest() != PINS[key]:
        raise ValueError(f"changed source: {name}")
    return data


def nfsd_limit(low_kib):
    """fs/nfsd/nfssvc.c on this 4 KiB-page platform. No override."""
    if low_kib < 4 or low_kib % 4:
        raise ValueError("expected positive whole low-memory pages")
    size = MIB
    while size > low_kib // 4 and size > 8192:
        size >>= 1
    return size


def pipe_rounds(length, offset=0, slots=16):
    """Lower bound for one successful direct splice, one page per slot."""
    if min(length, slots) <= 0 or offset < 0:
        raise ValueError("invalid range or pipe")
    span = slots * geometry.PAGE
    return (offset % geometry.PAGE + length + span - 1) // span


def historical():
    rows = {}
    raw = json.loads(_source("physical-idle-controls.json"))
    for run in raw["runs"]:
        for a in run["arms"]:
            key = a["name"]
            for side in ("before", "after"):
                state = a[side]["nfs"]
                client = a[f"nfs_client_{side}_options"]
                if state != dict(
                    max_block_size=65536, threads=2, rpc_threads=2, v3=True
                ) or client != dict(vers=3, proto="tcp", rsize=65536, wsize=65536):
                    raise ValueError("NFS endpoint change")
            d = a["nfs_client_read_delta"]
            n = d["ops"]
            if (
                n != d["transmissions"]
                or d["errors"]
                or d["major_timeouts"]
                or bool(n) != bool(a["nfs_bytes"])
                or a["status"] != "observed"
            ):
                raise ValueError("ambiguous NFS accounting")
            if not n:
                continue
            if (
                key in rows
                or not a["nfs"]["verified"]
                or a["nfs"]["rc"]
                or a["nfs_bytes"] != a["nfs"]["delivered_bytes"]
                or a["nfs"]["verified_reads"] * MIB != a["nfs_bytes"]
            ):
                raise ValueError("ambiguous integrity or dose")
            rows[key] = dict(
                ops=n,
                verified_MiB=a["nfs"]["verified_reads"],
                rx_per_op_B=d["received"] / n,
                nominal_less_verified_B=n * client["rsize"] - a["nfs_bytes"],
                all_md_read_sectors=a["md_read_sectors"],
            )
    return rows


def reduce_probe(data):
    header, *lines = data.splitlines()
    if header != "send_pages variant madv_random before first_MiB_pages total_pages":
        raise ValueError("probe columns")
    order = [
        (s, v, r)
        for v in (0, 1, 2, 2, 1, 0)
        for s, r in ((0, 1), (0, 0), (1, 0), (256, 0))
    ]
    if len(lines) != len(order):
        raise ValueError("incomplete probe")
    counts = {}
    for expected, line in zip(order, lines):
        send, v, random, before, inside, total = map(int, line.split())
        if (
            (send, v, random) != expected
            or before
            or not 0 <= inside <= 256
            or not inside <= total <= 2048
        ):
            raise ValueError("probe state")
        name = f"send_{send}_pages" if send else ("map_random" if random else "map")
        pair = counts.setdefault(name, {}).setdefault(str(v), [])
        pair.append([inside, total])
    return counts


def report():
    ram = json.loads(_source("memory.json"))["passive_H3_KiB"]["MemTotal"]
    q = geometry.phy96()
    shapes = {}
    for k in (64, 120, 128, 180, 256, 512, 540, 1024, 8192):
        shapes[str(k)] = {}
        for mode in ("N", "S"):
            batches, accounting = geometry.windows(q, k, mode, file_kib=8192)
            shapes[str(k)][mode] = dict(
                reads=accounting["calls"]["read"],
                first_KiB=batches[0][1] * 4,
                contiguous=geometry.shape(q, batches)["commands"],
                disjoint=geometry.shape(q, batches, run=1)["commands"],
            )
    return dict(
        sha256=PINS,
        r3_NFS=historical(),
        conditional_nfsd=dict(
            H3_MemTotal_KiB=ram,
            default_B=nfsd_limit(ram),
            at_512_low_MiB_B=nfsd_limit(512 * 1024),
        ),
        conditional_1MiB_splice=[
            dict(rpc_KiB=k, rpc=1024 // k, fills_min=1024 // k * pipe_rounds(k * 1024))
            for k in (64, 128, 256, 512, 1024)
        ],
        conditional_cold_8MiB_by_read_KiB=shapes,
        observed_pages_inside_then_total={
            env: reduce_probe(_source(f"services_{env}.txt").decode())
            for env in ("host", "arm")
        },
    )
