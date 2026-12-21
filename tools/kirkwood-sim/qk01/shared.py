# SPDX-License-Identifier: GPL-3.0-or-later
"""QK core v1. Open-loop projected NIC and post-MD arrivals on SIM-05."""
from collections import Counter, deque
from pathlib import Path
import argparse

if __package__:
    from . import bridge, core_inputs, core_load, core_memory, core_timeline, net_replay
else:
    import bridge, core_inputs, core_load, core_memory, core_timeline, net_replay

from core.clock import Slice
from core.lab import percentile
from k6.common import canonical, digest, require, write


class Shared(net_replay._Capture):
    clock_type = core_timeline.Timeline

    def __init__(self, bandwidth, quantum):
        super().__init__()
        self.clock.memory = core_memory.Memory(self.clock, bandwidth, quantum)
        self.dma = {k: deque() for k in self.timers}
        self.serial_wait = Counter()
        self.completed = Counter()
        self.admission = {k: [] for k in self.timers}
        self.accepted = {k: [] for k in self.timers}
        self.clock.pending_detail = self._pending

    def _pending(self):
        # Multiple views of the same operations, not additive. Include timer
        # and producer work with no CPU job or outstanding bus request yet.
        return dict(frames={k:len(self.dma[k])+len(self.timers[k])+len(self.arrivals[k])
                            for k in self.timers}, refill=self.mac.holes,
                    napi=self.polling or self.mac.scheduled, irq=self.orion.busy or bool(self.orion.raw),
                    engine=len(self.clock.load.engine_queue),
                    producer_units=self.clock.load.summary()["pending"])

    def external(self, kind, value):
        # One independent FIFO per direction. Never reorder frames when
        # arbitration rotates between transfers with different lengths.
        queue = self.dma[kind]
        queue.append((self.clock.now, value))
        if len(queue) == 1:
            self._next(kind)

    def _next(self, key):
        queue = self.dma[key]
        start, size = queue[0]
        self.serial_wait[key] += self.clock.now - start

        def ready():
            require(queue.popleft() == (start, size), "frame order")
            self.completed[key] += 1
            old = len(self.timers[key])
            super(Shared, self).external(key, size)
            if len(self.timers[key]) > old:
                self.admission[key].append(self.clock.now - start)
            if queue:
                self._next(key)
        self.clock.memory.transfer(key, size, ready)

    def _batch(self, key):
        old = len(self.arrivals[key])
        super()._batch(key)
        self.accepted[key].extend(self.admission[key][:len(self.arrivals[key]) - old])
        self.admission[key].clear()


def _samples(clock, jobs, period):
    # A zero-duration task measures time to first dispatch. No payload service.
    values = {}
    for job in jobs:
        for i, t in enumerate(range(job["begin_ns"], job["end_ns"], period)):
            key = (job["id"], i, t)
            values[key] = None

            def probe(key=key):
                def dispatch():
                    require(values[key] is None, "duplicate probe")
                    values[key] = clock.now - key[2]
                    return Slice(0, 0, lambda: None)
                clock.submit("sentinel", "task", dispatch)
            clock.at(t, "release", probe)
    return values


def stats(values):
    return dict(n=len(values), p95_ns=percentile(values), p99_ns=percentile(values, 99),
                max_ns=max(values, default=None), min_ns=min(values, default=None),
                sum_ns=sum(values), positive=sum(v > 0 for v in values),
                negative=sum(v < 0 for v in values))


def paired(a, b):
    """Signed b-a for each identical job, ordinal and release time."""
    require(a.keys() == b.keys(), "unaligned probe IDs")
    return stats([b[k] - a[k] for k in a])


class _Media:
    """Timeline view only. Port queues and EDMA request IDs stay controller-local."""
    def __init__(self, units):
        self.units = units
        self.queues = [q for u in units for q in u.queues]

    @property
    def media_active(self):
        return sum(u.media_active for u in self.units)


def simulate(source, mode="none", bandwidth=None, quantum=None, period=1_000_000, *,
             observe=None, soc_members=None):
    """An explicit subset of source.members selects the direct SoC ports, in list order."""
    frames, events, jobs = source["frames"], source["events"], source["jobs"]
    require(type(period) is int and period > 0, "probe interval")
    m = Shared(bandwidth, quantum)
    clock = m.clock
    clock.observe = observe
    members = source["members"]
    retired = {}
    units, ports = [], {}
    require(soc_members is None or isinstance(soc_members, (list, tuple)), "ordered SoC ports")
    soc = () if soc_members is None else tuple(soc_members)
    require(len(set(members)) == len(members) and set(soc) <= set(members), "unknown or duplicate member")
    for kind, names in (("pcie", [n for n in members if n not in soc]), ("soc", soc)):
        if kind == "soc" and not names:
            continue
        u = bridge.Storage(names, bridge.parameters(), retired, machine=m,
                           transfer=clock.memory.transfer, kind=kind)
        units.append(u)
        ports.update({name: (u, p) for p, name in enumerate(names)})
    clock.storage = _Media(units) if soc else units[0]
    for row in events:
        require(row["member"] in ports, "unmapped member")
        if soc_members is not None:
            require(row["op"] in ("read", "write", "flush") and type(row["fua"]) is bool
                    and (not row["fua"] or row["op"] == "write") and type(row["sectors"]) is int
                    and row["sectors"] >= 0 and (row["op"] == "flush") == (row["sectors"] == 0),
                    "invalid SATA request")
        u, p = ports[row["member"]]
        clock.at(row["submit"], "nbd.offer", lambda u=u, p=p, r=row: u.offer(p, r))
    clock.load = core_load.install(clock, jobs, mode, clock.memory.transfer)
    probes = _samples(clock, jobs, period)
    mac = [(row["t_ns"], row["direction"], row["length"]) for row in frames]
    last = max((t for t, _, _ in mac), default=0)
    horizon = max(last, max(j["end_ns"] for j in jobs),
                  max((e["complete"] for e in events), default=0))
    m.run(mac, horizon)
    require(m.status in ("success", "error") and not any(m.dma.values()), "incomplete replay")
    require(retired.keys() == {r["id"] for r in events}, "storage IDs")
    storage = {}
    for unit in units:
        rows = [e for e in events if e["member"] in unit.names] if soc else events
        ledger = unit.summary(rows)
        ledger.pop("cpu_ns")
        ledger.pop("irq_off_ns")
        storage["storage" if unit.bit == 9 else "storage_soc"] = ledger
    counts, sizes = Counter(), Counter()
    for _, key, size in mac:
        counts[key] += 1
        sizes[key] += size
    nic = net_replay._mac_summary(m, last, counts, sizes)
    nic.pop("cpu_irq_ns")
    nic.pop("irq_off_ns")
    for k in m.timers:
        require(m.completed[k] == counts[k] and len(m.accepted[k]) == nic[k]["completed"]
                and not nic[k]["pending"], "incomplete frame DMA")
        nic[k].update(serial_wait_ns=m.serial_wait[k],
                      offer_to_completion_p95_ns=percentile(
                          [x+y for x, y in zip(m.accepted[k], m.delays[k])]))
    app = clock.load.summary()
    bus = clock.memory.summary()
    wall = clock.snapshot_times()
    require(app["complete"] and app["engine_ns"] == wall["engine_ns"] and
            wall["media_port_sum_ns"] == sum(x["hdd_ns"] for u in units for x in u.members) and
            wall["dma_ns"] + wall["software_memory_ns"] == bus["busy_ns"] and
            bus["bytes"] == sum(sizes.values()) + sum(s["bytes"] for s in storage.values()) + app["memory_B"],
            "resource conservation")
    if soc_members is not None:
        # A single bank snapshot can deliver multiple callbacks. Verify each
        # device's bytes and the sum of all hard-IRQ charges on the one CPU.
        irq = {"11": nic["irq_eth"]}
        service = {"11": irq["11"] * m.cost["mac_irq"]}
        for u in units:
            irq[str(u.bit)], service[str(u.bit)] = u.hc.callbacks, u.irq_ns
            dma = bus["by_owner"].get(u.owner, {})
            require(sum(u.hc.batch) == u.hc.issued == dma.get("completed", 0)
                    and sum(x["bytes"] for x in u.members) == dma.get("transferred_B", 0),
                    "controller retirement or DMA imbalance")
        entries = m.stats["irq_entries"]
        require(not m.orion.busy and not m.stats["empty_bridge"] and
                entries * m.cost["irq_entry"] + sum(service.values()) + app["irq_ns"]
                == clock.totals["irq"], "Orion service imbalance")
        storage["orion"] = dict(entries=entries, callbacks=irq, handler_ns=service)
    require(all(v is not None for v in probes.values()), "probe drain")
    require(clock.cpu_wait_integral == clock.waits["first_dispatch_ns"] +
            clock.waits["preempted_ns"] + sum(probes.values()), "CPU queue integral")
    selected = {k: v for j in jobs if j["smb_B"] for k, v in probes.items()
                if k[0] == j["id"] and j["get_start_ns"] <= k[2] < j["get_end_ns"]}
    return dict(observed=clock.observed, pending_at_end=clock.pending_at_end,
                drain_ns=clock.now-horizon, total=wall, cpu_queue=dict(clock.waits),
                probes=stats(probes.values()), get_probes=stats(selected.values()),
                probe_sha256=digest(canonical(sorted(probes.items()))),
                producers=app, memory=bus, **storage, nic=nic), probes, selected


def matrix(projection, *, observers=None):
    variants = [("base", "none", None, None), ("bus", "none", 256, None)]
    for mode in ("software", "cesa"):
        variants += [(mode+"_ideal", mode, None, None), (mode, mode, 256, None),
                     (mode+"_rr", mode, 256, 4096)]
    scenarios, waits, get = {}, {}, {}
    for key, mode, bw, q in variants:
        scenarios[key], waits[key], get[key] = simulate(
            projection, mode, bw, q, observe=observers.get(key) if observers else None)
    comparisons = {}
    for first, second in [("base", "bus"), ("software_ideal", "software"),
                          ("cesa_ideal", "cesa"), ("software", "cesa"),
                          ("software_rr", "cesa_rr"), ("cesa", "cesa_rr")]:
        comparisons[second+"-"+first] = dict(all=paired(waits[first], waits[second]),
                                              get=paired(get[first], get[second]))
    return dict(schema="qk-core-v1", source_kind="simulated", fit_allowed=False,
                feedback=False, cost_origin="synthetic_unfitted",
                projection_sha256=digest(canonical(projection)), period_ns=1_000_000,
                scenarios=scenarios, differences=comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    from qk import read
    packet = read(args.packet)
    args.out.mkdir()
    for alignment in ("early", "center", "late"):
        projection = core_inputs.project(packet, alignment)
        write(args.out/(alignment+".json"), matrix(projection))


if __name__ == "__main__":
    main()
