# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic QK topology sensitivity. Never attach a second copy of a member."""
import json

if __package__:
    from . import shared
else:
    import shared

from k6.common import canonical, digest, require

PERIOD = 3_000_000
ROUNDS = 18
RATE = 256
QUANTUM = 4096


def workload(n=4, mac=True):
    names = [f"d{i}" for i in range(n)]
    events = []
    end = PERIOD * ROUNDS
    for i in range(ROUNDS):
        for j, op in enumerate(("read", "write", "flush")):
            t = i * PERIOD + j * 500_000
            for name in names:
                events.append(dict(id=f"{i}-{j}-{name}", submit=t, complete=t, member=name,
                                   op=op, sectors=0 if op == "flush" else 128,
                                   fua=op == "write" and i % 2 == 0))
    frames = []
    if mac:
        for t in range(0, end, 150_000):
            frames.extend((dict(t_ns=t, direction="rx", length=80),
                           dict(t_ns=t, direction="tx", length=1514)))
    job = dict(id="synthetic", begin_ns=0, end_ns=end, smb_B=0, read_sizes_B=[],
               get_start_ns=None, get_end_ns=None, recheck_B=0)
    return dict(members=names, jobs=[job], events=events, frames=frames)


def scenario(source, soc=()):
    row, _, _ = shared.simulate(source, bandwidth=RATE, quantum=QUANTUM, soc_members=soc)
    controllers = [row[k] for k in ("storage", "storage_soc") if k in row]
    nic = row["nic"]
    require(nic["status"] == "success" and not nic["drops"], "network progress")
    for hc in controllers:
        for port in hc["by_member"].values():
            require(port["requests"] == 3*ROUNDS and port["flushes"] == ROUNDS
                    and port["fua"] == ROUNDS//2, "port progress")
    memory = row["memory"]["by_owner"]
    return dict(workload_sha256=digest(canonical(source)), soc=list(soc),
                completed=[u["completed"] for u in controllers],
                finish_ns=[u["finish_ns"] for u in controllers],
                irq=row["orion"]["callbacks"], entries=row["orion"]["entries"],
                cpu_busy_ns=row["total"]["cpu_busy_ns"], dma_ns=row["total"]["dma_ns"],
                cross_wait_ns={k: v["cross_wait_ns"] for k, v in memory.items()},
                frames=[nic[k]["completed"] for k in ("rx", "tx")],
                mac_p95_ns=[nic[k]["offer_to_completion_p95_ns"] for k in ("rx", "tx")])


def report():
    four = workload()
    return dict(schema="qk-six-ports-v1", source_kind="simulated", fit_allowed=False,
                feedback=False, cost_origin="synthetic_unfitted",
                bandwidth_MiB_s=RATE, quantum_B=QUANTUM, ports_per_controller=[4, 2],
                cases=dict(pcie=scenario(workload(mac=False)), pcie_mac=scenario(four),
                           split_mac=scenario(four, ("d2", "d3")),
                           six_mac=scenario(workload(6), ("d4", "d5"))))


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, separators=(",", ":")))
