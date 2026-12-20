# SPDX-License-Identifier: GPL-3.0-or-later
"""BUS-01. Read the six S12 fixed-work windows once from pinned local Git objects."""
import argparse
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapters.holdout import NOTES
from adapters.k5_snapshots import separate, snapshot
from k6 import provider
from k6.common import canonical, require, write

MATCHED = "cesa-matched-01"


def load(batch, proofs):
    check, meta, rows = provider.read(provider.REVISION, batch, provider.ROOT)
    require(check["manifest_sha256"] == provider.PINS[batch] and
            meta["extension"] == "cesa-trial-1" and meta["source_kind"] == "physical"
            and meta["fit_allowed"] is False and meta["profile"] == batch
            and meta["build_sha"] == NOTES and meta["config_id"] == "c2"
            and meta["diagnostic"] == "c0-base", "S12 source or firmware")
    return meta, rows, [provider.measure(w, proofs) for w in rows]


def window(i, plan, w, record):
    require(w["session_id"] == "s12" and plan["sequence"] == i and
            plan["replica"] == w["replica"] and plan["provider"] == record["arm"]
            and record["mode"] == "scheduled_gets" and w["md_state"] == "idle",
            "unexpected arm, load or session")
    snapshot(w)  # MAC/C0, IRQ, storage, CPU, monotonic bounds, verified bytes.
    endpoints = w["before"], w["after"]
    for edge, point in zip(("first", "last"), endpoints):
        require(point["degraded"] == point["ext4_errors"] == 0 and
                point["uptime_end_ns"] - point["uptime_ns"] == w[f"counter_{edge}_span_ns"],
                "endpoint status or counter span")
    require(all(d["controller_id"] == "pcie_7042" for d in w["storage"]), "controller")
    sectors = {d["scope"]: d["read_sectors"] for d in w["storage"]}
    require(sectors["md"] == sectors["member0"] + sectors["member1"] > 0, "read balance")
    eth = {k: w["after"]["ethernet"][k] - w["before"]["ethernet"][k]
           for k in ("tx_bytes", "rx_bytes")}
    require(min(eth.values()) > 0, "Ethernet byte counter regression")
    require(record["matched"]["coverage"] == "own_ticks_including_waits_between_gets",
            "worker scope")
    return dict(sequence=i, pair=w["replica"], provider=record["evidence"]["class"],
                nfs_B=w["nfs_bytes"], worker_cpu_ns=w["worker_cpu_ns"],
                worker_minor_faults=record["matched"]["minor_faults"],
                system=dict(span_ns=w["counter_end_ns"] - w["counter_start_ns"],
                            endpoint_widths_ns=[w["counter_first_span_ns"], w["counter_last_span_ns"]],
                            busy_ns=w["counter_busy_ns"], softirq_ns=w["softirq_ns"],
                            irq=w["irq"], read_sectors=sectors),
                ethernet=dict(span_ns=w["eth_last_uptime_ns"] - w["eth_first_uptime_ns"],
                              polls=w["polls"], tx_reclaimed=w["tx_descriptors"],
                              rx_processed=w["rx_processed"], **eth))


def extract():
    proofs = {}
    load(provider.PREFLIGHT, proofs)  # Identify selectors, never add these runs to S12.
    meta, rows, records = load(MATCHED, proofs)
    require(meta["preflight_manifest_sha256"] == provider.PINS[provider.PREFLIGHT]
            and len(rows) == 6 and len({provider.ref(w) for w in rows}) == 6,
            "preflight link or window count")
    separate(rows, [])
    pairs = list(provider.pairs(records))
    require(sorted(p["replica"] for p in pairs if p["eligible"]) == [1, 2, 3], "pairing")
    pcie, soc = meta["controllers"]
    require(pcie["controller_id"] == "pcie_7042" and pcie["bound"] and pcie["irq"] == 35
            and soc["controller_id"] == "soc_kirkwood" and not soc["bound"], "SATA topology")
    windows = [window(i, plan, w, r) for i, (plan, w, r) in enumerate(
        zip(meta["inventory"], rows, records, strict=True), 1)]
    return dict(schema="qk-ram-history-v1", source_kind="physical", fit_allowed=False,
                revision=provider.REVISION, batch=MATCHED,
                manifests_sha256={k: provider.PINS[k] for k in (provider.PREFLIGHT, MATCHED)},
                firmware="r4 C2+C0", kernel_notes_sha256=NOTES,
                workload=dict(application_ns=60_000_000_000, smb_B=48 * provider.MIB,
                              get_offsets_s=[2, 22, 42], read_B=122880,
                              nfs_offer_Bps=8 * provider.MIB, md="RAID1 idle"),
                scope=dict(provider="Whole connection. CESA data messages 408 x 122960 B + 3 x 65616 B per hardware arm. Software by verified selector.",
                           worker="Own ticks at 100 Hz including intervals between GETs.",
                           system="NAS uptime endpoint midpoints. Global ticks include worker and softirq. IRQ 30 Ethernet, 35 PCIe 7042, 37 CESA.",
                           storage="512 B sectors. MD and members describe the same reads. Physical ports unknown.",
                           ethernet="Separate NAS uptime endpoints enclosing application. Interface totals include other traffic.",
                           limit="Distinct intervals. Coactivity only. No simultaneous DMA proof, bus rate, service cost or transfer to H3/r5."),
                windows=windows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", nargs="?", type=Path, help="exclusive new JSON, default stdout")
    args = cli.parse_args()
    result = extract()
    if args.output is None:
        sys.stdout.buffer.write(canonical(result) + b"\n")
    else:
        print(write(args.output, result))
