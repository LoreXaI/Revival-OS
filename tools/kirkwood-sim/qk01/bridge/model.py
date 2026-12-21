"""One request on one port. QK-01A retains its original PCIe-only mapping."""
from collections import Counter, deque
from hashlib import sha256

from core.clock import Clock, Slice
from core.lab import costs as historical_costs, percentile
from core.orion import Orion
from devices.edma import Controller
from k6.common import canonical, require


def parameters(override=None):
    """Integer ns. No fit. Defaults are exploratory, including setup and transfer."""
    shared = historical_costs("mid")
    keys = ("irq_entry", "read_mmio", "write_mmio", "sata_isr", "retire",
            "deferred", "bridge", "orion")
    result = {k: shared[k] for k in keys}
    result.update(seek_ns=250_000, sector_ns=5000, flush_ns=1_000_000)
    if override is not None:
        require(type(override) is dict and override.keys() <= result.keys(), "unknown cost")
        result.update(override)
    require(all(type(x) is int and 0 <= x <= 10**12 for x in result.values()), "invalid ns")
    return result


class Storage:
    """Open arrivals at relative backend acceptance ticks. No guest completion is scheduled."""
    def __init__(self, names, prices, retired=None, *, machine=None, transfer=None, kind="pcie"):
        self.retired = retired
        self.prices = prices
        self.transfer = transfer
        self.media_active = self.irq_ns = 0
        self.hc = machine.sata if machine is not None and kind == "pcie" else Controller(kind, 0, 0)
        self.bit = self.hc.route.hwirq
        self.owner = "sata" if kind == "pcie" else "sata_soc"
        self.label = "H0" if kind == "pcie" else "SoC"
        require(len(names) <= len(self.hc.ports) and len(set(names)) == len(names), "port map")
        if machine is None:
            self.clock = Clock()
            self.counters = Counter()
            self.orion = Orion(self.clock, self.counters, prices, {self.bit: self.irq})
        else:
            self.clock, self.counters = machine.clock, machine.stats
            self.orion = machine.orion
            require(self.bit == 9 or self.bit not in self.orion.handlers, "duplicate SoC")
            self.orion.handlers[self.bit] = self.irq
        self.names = names
        self.queues = [deque() for _ in names]
        self.members = [dict(requests=0, bytes=0, flushes=0, fua=0, queue_peak=0,
                             completion_ns=0, hdd_ns=0) for _ in names]
        self.pending = {}
        self.trace = sha256()
        self.waits, self.latencies = [], []
        self.end = 0

    def offer(self, port, row):
        q = self.queues[port]
        q.append((self.clock.now, row))
        m = self.members[port]
        m["queue_peak"] = max(m["queue_peak"], len(q))
        if len(q) == 1:
            self.issue(port)

    def issue(self, port):
        # Serialized backend. This is intentionally not an NCQ-depth inference.
        start, row = self.queues[port][0]
        self.waits.append(self.clock.now - start)
        self.hc.now = self.clock.now // 1000
        if row["op"] == "flush":
            self.hc.admin(port, "flush")
            ns = self.prices["flush_ns"]
            def post():
                self.hc.now = self.clock.now // 1000
                self.hc.finish_admin(port)
                self.done(port)
        else:
            ident = self.hc.issue(port, 0, write=row["op"] == "write")
            self.hc.fetch(port)
            self.pending[ident] = port
            ns = self.prices["seek_ns"] + row["sectors"] * self.prices["sector_ns"]
            def post():
                self.hc.now = self.clock.now // 1000
                self.hc.post(port, 0, ident=ident)
                self.orion.drive(self.bit, bool(self.hc.main & self.hc.hw_mask))
        self.members[port]["hdd_ns"] += ns
        # Only the data phase occupies the bus. A write fetches before
        # media service, a read delivers after it. No DMA for a flush.
        if self.transfer is None or row["op"] == "flush":
            self.media(ns, self.label+".post", post)
        elif row["op"] == "write":
            self.transfer(self.owner, row["sectors"] * 512, lambda: self.media(ns, self.label+".post", post))
        else:
            self.media(ns, self.label+".post", lambda: self.transfer(self.owner, row["sectors"] * 512, post))

    def media(self, ns, name, done):
        self.media_active += 1
        def finish():
            self.media_active -= 1
            done()
        self.clock.at(self.clock.now + ns, name, finish)

    def irq(self):
        # Orion is sole owner of propagation and CPU dispatch, as in core.lab.
        hc, cost = self.hc, self.prices
        hc.now = self.clock.now // 1000
        r, w = hc.reads, hc.writes
        require(hc.irq(), "empty SATA IRQ")
        self.orion.drive(self.bit, bool(hc.main & hc.hw_mask))
        batch = [self.pending.pop(i) for i in tuple(self.pending) if i in hc.retired]
        require(batch, "empty retirement")
        duration = (cost["sata_isr"] + (hc.reads-r)*cost["read_mmio"] +
                    (hc.writes-w)*cost["write_mmio"] + len(batch)*cost["retire"])
        self.irq_ns += duration

        def finish():
            def notify():
                for port in batch:
                    if self.queues[port][0][1]["fua"]:
                        self.barrier(port)
                    else:
                        self.done(port)
            self.clock.submit("block.end", "deferred",
                              lambda: Slice(cost["deferred"]*len(batch), 0, notify))
        return duration, finish

    def barrier(self, port):
        # Conservative write-FUA surrogate. This does not create another import.
        self.hc.now = self.clock.now // 1000
        self.hc.admin(port, "flush")
        ns = self.prices["flush_ns"]
        self.members[port]["hdd_ns"] += ns
        self.members[port]["fua"] += 1
        def finish():
            self.hc.now = self.clock.now // 1000
            self.hc.finish_admin(port)
            self.done(port)
        self.media(ns, self.label+".fua", finish)

    def done(self, port):
        q = self.queues[port]
        t, row = q.popleft()
        m = self.members[port]
        m["requests"] += 1
        m["bytes"] += row["sectors"] * 512
        m["flushes"] += int(row["op"] == "flush")
        m["completion_ns"] = self.end = self.clock.now
        self.latencies.append(self.clock.now - t)
        if self.retired is not None:
            require(row["id"] not in self.retired, "duplicate retirement")
            self.retired[row["id"]] = self.clock.now - t
        self.trace.update(canonical([row["id"], t, self.clock.now]) + b"\n")
        if q:
            self.issue(port)

    def simulate(self, events):
        t0 = events[0]["submit"]
        for row in events:
            p = self.names.index(row["member"])
            self.clock.at(row["submit"] - t0, "nbd.offer", lambda p=p, r=row: self.offer(p, r))
        while self.clock.events:
            self.clock.run(self.clock.events[0][0], limit=2_000_000)
            require(self.clock.stopped is None, "virtual clock guard")
        return self.summary(events)

    def summary(self, events):
        self.hc.verify()
        require(self.media_active == 0, "active media")
        n = len(events)
        require(not self.pending and not any(self.queues) and self.hc.quiet(), "pending storage")
        fua = sum(m["fua"] for m in self.members)
        require(len(self.latencies) == self.hc.issued + self.hc.flushes - fua == n, "retirement")
        require(self.hc.persisted + sum(len(p.dirty) for p in self.hc.ports)
                == sum(e["op"] == "write" for e in events), "write/flush balance")
        require(sum(m["bytes"] for m in self.members) == sum(r["sectors"]*512 for r in events),
                "member replay byte balance")
        return dict(clock="virtual", offered=n, completed=len(self.latencies), dropped=0,
                    residual=0, bytes=sum(m["bytes"] for m in self.members),
                    by_member=dict(zip(self.names, self.members)), queue_wait_ns=sum(self.waits),
                    p95_ns=percentile(self.latencies), p99_ns=percentile(self.latencies, 99),
                    max_ns=max(self.latencies, default=None), finish_ns=self.end,
                    cpu_ns=self.clock.now - self.clock.totals["idle"], irq=self.hc.callbacks,
                    irq_off_ns=self.clock.blocked, mmio_reads=self.hc.reads,
                    mmio_writes=self.hc.writes, flushes=self.hc.flushes-fua, fua=fua,
                    trace_sha256=self.trace.hexdigest())


def feedback():
    """QK-01B. External source, synthetic fixed latency, never feeds a real guest."""
    def run(latency, dependent):
        offered = []
        end = 0
        for request in range(4):
            t = request * 1000
            if dependent:
                t = max(t, end)
            offered.append(t)
            end = max(t, end) + latency
        return dict(offers_ns=offered, finish_ns=end)

    results = {label: [run(lat, flag) for lat in (200, 3000)]
               for label, flag in [("open", False), ("dependent", True)]}
    for label, values in results.items():
        require((values[0]["offers_ns"] == values[1]["offers_ns"]) == (label == "open"),
                "feedback separation")
    return dict(boundary="synthetic_external_generator", latency_ns=[200, 3000], **results)
