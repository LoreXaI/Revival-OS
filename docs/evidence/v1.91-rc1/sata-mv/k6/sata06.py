"""A3 SATA-06, fixed external work on a synthetic single core and a DMA resource."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from arbiter import Arbiter, COST, QUANTUM

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB / "k5"))
from storage import Controller, PCI, SOC, check, orion_snapshot, report, state

K5 = "c6033672f863268b6b09c48972534d5944078812"
DIGEST = "2a17ab985586b846e0edba99a45edffbb7c99fb37cb5c5377fc3f079e29fce6d"
GE0, GE1 = "GE0", "GE1"
IRQ = {GE0: 11, GE1: 15, PCI: 9, SOC: 21}
# All constants are scenarios. No new information about hardware bandwidth.
CPU = dict(sample_after_ns=1000, entry_ns=1200, mac_irq_ns=1700,
           sata_irq_ns=3440, deferred_per_io_ns=1600, mac_batch_ns=8000)
LOAD = dict(rounds=64, period_ns=400000, mac_bytes=16384, port_bytes=131072,
            mac_dma_ns=2000, sata_dma_ns=20000)
TOPOLOGIES = ("lan1_7042", "lan2_7042", "lan2_empty", "lan2_dual")


def verify_k5():
    frozen = (LAB / "k5/results.json").read_bytes()
    check(sha256(frozen).hexdigest() == DIGEST, "wrong K5 baseline")
    replay = report()
    check((json.dumps(replay, indent=2, sort_keys=True) + "\n").encode() == frozen,
          "K5 reproduction mismatch")
    return dict(commit=K5, sha256=DIGEST, historic=replay["historic"],
                shortest_responses=replay["search"]["shortest_responses"])


def devices(topology):
    check(topology in TOPOLOGIES, "unknown topology")
    enabled = [GE0] if topology == "lan1_7042" else [GE0, GE1]
    hosts = {PCI: Controller("pcie")}
    if topology in ("lan2_empty", "lan2_dual"):
        hosts[SOC] = Controller("soc")
    sources = [(key, None) for key in enabled]
    for key, c in hosts.items():
        for p, port in enumerate(c.ports):
            if p < 2 and (key == PCI or topology == "lan2_dual"):
                sources.append((key, p))
            else:
                port.mode = "idle"
    return hosts, sources


def source_name(key, port):
    return key if port is None else f"{key}.{port}"


def scenario(topology, profile, reverse=False, *, rounds=LOAD["rounds"]):
    check(1 <= rounds <= LOAD["rounds"], "invalid horizon")
    arb = Arbiter(profile)
    hosts, sources = devices(topology)
    if reverse:
        sources.reverse()
    # Reservation ordering is fixed and independent of IRQ timing. The input
    # contains no prior DMA, bus or CPU charge. Each operation has one owner.
    events = []
    per = {}
    evidence = []
    for i in range(rounds):
        for k, p in sources:
            name = source_name(k, p)
            size = LOAD["mac_bytes" if p is None else "port_bytes"]
            tail = LOAD["mac_dma_ns" if p is None else "sata_dma_ns"]
            r = arb.reserve(i * LOAD["period_ns"], name, size, tail)
            if i == 0:
                evidence.append(r._asdict())
            row = per.setdefault(name, Counter())
            row.update(issued=1, size_bytes=size, bus_ns=r.bus_ns, memory_ns=r.memory_ns,
                       dma_ns=r.dma_ns, queue_ns=r.queue_ns)
            row["max_queue_ns"] = max(row["max_queue_ns"], r.queue_ns)
            check(r.end_ns-r.ready_ns == r.queue_ns+r.bus_ns+r.memory_ns+r.dma_ns,
                  "double DMA accounting")
            # At equal instants all arrivals are registered before completed DMA.
            seq = len(events)
            events.extend(((r.ready_ns, 0, seq, k, p, r), (r.end_ns, 1, seq, k, p, r)))
    events.sort(reverse=True)
    total_grant = sum(x["bus_ns"] + x["memory_ns"] for x in per.values())
    if COST[profile][2]:
        check(arb.free_ns >= total_grant, "shared grants overlap")

    active = {}
    posted, due, actions = defaultdict(list), {}, Counter()
    vectors = {IRQ[k]: k for k in IRQ}
    bank = Counter()
    now = busy_until = deferred = irq_cpu = deferred_cpu = idle = 0

    while events or due or now < busy_until or deferred:
        while events and events[-1][0] == now:
            _, operation, seq, key, p, r = events.pop()
            c = hosts.get(key)
            if c is not None:
                c.now = now // 1000
            if operation == 0:
                if c is not None:
                    port = c.ports[p]
                    check(len(port.tags) < 31, "synthetic input exceeds NCQ depth")
                    tag = next(t for t in range(31) if t not in port.tags)
                    active[seq] = (tag, c.issue(p, tag))
                continue
            if c is not None:
                tag, ident = active.pop(seq)
                c.post(p, tag, ident=ident)
            posted[key].append(r)
            # Phase 3 models route delivery in integer us. This outer clock
            # conservatively allows the entire lag at ns precision.
            due.setdefault(key, now + (3000 if key == PCI else 2000))

        if now >= busy_until and due and min(due.values()) + CPU["sample_after_ns"] <= now:
            mask = sum(1 << IRQ[k] for k, t in due.items() if t <= now)
            order = orion_snapshot(mask, mask)
            bank[",".join(map(str, order))] += 1
            cost = CPU["entry_ns"]
            for bit in order:
                key = vectors[bit]
                group = posted.pop(key)
                del due[key]
                actions[key] += 1
                c = hosts.get(key)
                if c is not None:
                    c.now = now // 1000
                    others = {k: state(v) for k, v in hosts.items() if k != key}
                    n = len(c.retired)
                    check(c.route.consume(c.now) and c.irq() and not c.failed, "lost action")
                    check(len(c.retired)-n == len(group), "wrong host or completion count")
                    c.verify()
                    for k, before in others.items():
                        check(state(hosts[k]) == before, "cross-host ACK")
                    cost += CPU["sata_irq_ns"]
                    deferred += len(group) * CPU["deferred_per_io_ns"]
                else:
                    cost += CPU["mac_irq_ns"]
                    deferred += len(group) * CPU["mac_batch_ns"]
                for r in group:
                    row = per[r.owner]
                    row.update(completed=1, irq_wait_ns=now-r.end_ns)
                    row["max_to_handler_ns"] = max(row["max_to_handler_ns"], now-r.ready_ns)
            irq_cpu += cost
            busy_until = now + cost

        # Hard IRQ cannot be preempted. Deferred CPU work resumes across IRQs.
        boundaries = []
        if events:
            boundaries.append(events[-1][0])
        if now < busy_until:
            boundaries.append(busy_until)
        else:
            if due:
                boundaries.append(min(due.values()) + CPU["sample_after_ns"])
            if deferred:
                boundaries.append(now + deferred)
        check(boundaries and min(boundaries) > now, "no progress")
        end = min(boundaries)
        if now >= busy_until:
            if deferred:
                deferred -= end-now
                deferred_cpu += end-now
            else:
                idle += end-now
        now = end

    check(not active and not posted and not deferred and now == irq_cpu+deferred_cpu+idle,
          "CPU or device conservation")
    check(all(x["issued"] == x["completed"] == rounds for x in per.values()), "starvation")
    for key, c in hosts.items():
        c.verify()
        check(c.quiet() and c.route.actions == actions[key], "unserved host")
        if key == SOC and topology == "lan2_empty":
            check(not any((c.issued, c.reads, c.writes, actions[key])), "phantom work")
    devices_out = []
    for k in (GE0, GE1, PCI, SOC):
        c = hosts.get(k)
        attached = c is not None or any(key == k for key, _ in sources)
        out = dict(controller_id=k, orion_hwirq=IRQ[k], binding="bound" if attached else "absent",
                   irq_actions=actions[k] if attached else None, ports=[])
        if not attached:
            out["missing_reason"] = "unbound controller" if k == SOC else "LAN omitted"
        if c:
            out.update(mmio_reads=c.reads, mmio_writes=c.writes, sata_count=0, sata_usec=0)
        for key, port in sorted(sources):
            if k == key:
                metrics = dict(per[source_name(key, port)])
                if c:
                    metrics["peak_ncq"] = c.ports[port].peak
                    check(metrics["completed"] == c.ports[port].completions, "wrong port")
                out["ports"].append(dict(port=port if c else 0, **metrics))
        devices_out.append(out)
    return dict(topology=topology, profile=profile, order="reverse" if reverse else "forward",
                source_kind="simulated", status="success", cpu_irq_ns=irq_cpu,
                cpu_deferred_ns=deferred_cpu, idle_ns=idle, elapsed_ns=now,
                snapshots=dict(bank), devices=devices_out, first_round=evidence)


def make_report():
    scenario_rows = [scenario(*args) for args in product(TOPOLOGIES, COST, (False, True))]
    return dict(schema_version="sata-k6-v1", source_kind="simulated", baseline=verify_k5(),
                code_sha256={f:sha256((HERE / f).read_bytes()).hexdigest()
                             for f in ("arbiter.py", "sata06.py")},
                units=dict(time="ns", size="B", irq="actions", mmio="accesses"),
                quantum_bytes=QUANTUM, cost_bus_memory_shared=COST, cpu=CPU, load=LOAD,
                simulations=scenario_rows)


if __name__ == "__main__":
    print(json.dumps(make_report(), indent=2, sort_keys=True))
