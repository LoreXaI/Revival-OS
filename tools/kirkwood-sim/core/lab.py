"""Integrated TS-419P+ lab. All inputs are synthetic external demand."""
from collections import Counter, deque
from pathlib import Path
import json

from core.clock import Clock, Slice
from core.orion import Orion
from devices.mac import Mac, RX_SIZE
from devices.edma import Controller
from devices.services import software_ns

PROFILES = json.loads((Path(__file__).resolve().parents[1]/"profiles/costs.json").read_text())


def costs(profile):
    i = {"zero": 0, "low": 0, "mid": 1, "high": 2}[profile]
    table = {k: (0 if profile == "zero" else v[i]) for k,v in PROFILES["values"].items()}
    table.update({k: PROFILES["propagation"][k][0 if profile == "zero" else 1] for k in ("bridge", "orion")})
    table["software"] = 0 if profile == "zero" else PROFILES["software"]["cpu_ns_per_8MiB"][1]
    return table


def percentile(values, p=95):
    return sorted(values)[(len(values)*p-1)//100] if values else None


class Machine:
    clock_type = Clock

    def __init__(self, stage, credit=64, *, profile="mid", trace=False,
                 cpu_first=False, tx_usec=0, rx_usec=250, holes=0):
        self.clock = self.clock_type(trace=trace, cpu_first=cpu_first)
        self.cost = costs(profile)
        self.mac = Mac(stage, credit, holes=holes)
        self.sata = Controller("pcie", 0, 0)
        self.us = {"rx": rx_usec, "tx": tx_usec}
        self.timers = {"tx": [], "rx": []}
        self.arrivals = {"tx": deque(), "rx": deque()}
        self.delays = {k: [] for k in ("tx","rx","sata","app")}
        self.stats = Counter()
        self.orion = Orion(self.clock, self.stats, self.cost, {11: self.mac_irq, 9: self.sata_irq})
        self.clock.snapshot = lambda: dict(main=self.sata.main, visible=self.orion.visible,
                                           raw=self.orion.raw, scheduled=self.mac.scheduled,
                                           mac_masked=self.mac.masked, raw_rx=self.mac.raw_rx,
                                           raw_tx=self.mac.raw_tx, ext=self.mac.ext,
                                           sata_mask=self.sata.hw_mask, hc=self.sata.hc,
                                           **self.mac.pending())
        self.polling = False
        self.decisions = []
        self.sata_pending = {}
        self.first_fault = None
        self.retry_version = 0

    def _batch(self, key):
        seq = self.timers[key]
        old = self.mac.tx_drops if key == "tx" else self.mac.rx_drops
        self.mac.arrive(**{key: len(seq)})
        new = self.mac.tx_drops if key == "tx" else self.mac.rx_drops
        self.arrivals[key].extend(seq[:len(seq)-(new-old)])
        seq.clear()
        self.orion.drive(11, self.mac.line)

    def external(self, kind, value):
        t = self.clock.now
        if kind in self.timers:
            self.stats["offered_"+kind] += value
            batch = self.timers[kind]
            if not batch:
                self.clock.at(t+1000*self.us[kind], kind+".timer", lambda: self._batch(kind),
                              priority=20, resource="mac")
            capacity = RX_SIZE if kind == "rx" else self.mac.tx_size
            count = min(value, capacity-len(batch))
            batch.extend([t]*count)
            self.stats["overflow_"+kind] += value-count
        elif kind == "sata":
            # Firmware-independent replay of fixed completion times. Queue was primed.
            if value not in (0, 1):
                raise ValueError("two-port workload")
            p = value
            port = self.sata.ports[p]
            self.stats["offered_sata"] += 1
            if len(port.tags) == 31:
                self.stats["rejected_sata"] += 1
                return
            tag = next(i for i in range(31) if i not in port.tags)
            self.sata.now = t//1000
            ident = self.sata.issue(p, tag)
            self.sata.post(p, tag, ident=ident)
            self.sata_pending[ident] = t
            self.orion.drive(9, bool(self.sata.main & self.sata.hw_mask))
        elif kind == "app":
            self.stats["offered_app"] += 1
            duration = software_ns(value, self.cost["software"])

            def finish():
                self.delays["app"].append(self.clock.now-t)
                self.stats["app_done"] += 1
                self.stats["app_bytes"] += value

            self.clock.submit("producer", "task", lambda: Slice(duration, 0, finish))
        elif kind == "ext":
            self.mac.arrive(ext=True, persistent=bool(value))
            self.orion.drive(11, self.mac.line)
        elif kind == "guard":
            self.clock.stopped = "guard_stop"
        else:
            raise ValueError(kind)

    def sata_irq(self):
        c = self.sata
        self.stats["irq_sata"] += 1
        c.now = self.clock.now//1000
        reads, writes = c.reads, c.writes
        handled = c.irq()
        self.stats["irq_none"] += int(not handled)
        self.orion.drive(9, bool(c.main & c.hw_mask))
        items = [self.sata_pending.pop(i) for i in tuple(self.sata_pending) if i in c.retired]
        self.clock.detail.update(responses=len(items), ack=c.last_ack)
        cost = self.cost
        ns = (cost["sata_isr"] + (c.reads-reads)*cost["read_mmio"] +
              (c.writes-writes)*cost["write_mmio"] + len(items)*cost["retire"])

        def finish():
            if items:
                def done():
                    self.delays["sata"].extend(self.clock.now-t for t in items)
                    self.stats["sata_done"] += len(items)
                self.clock.submit("block.end", "deferred",
                                  lambda: Slice(cost["deferred"]*len(items), 0, done))
        return ns, finish

    def mac_irq(self):
        self.stats["irq_eth"] += 1
        handled = self.mac.irq()
        self.stats["irq_none"] += int(not handled)
        self.orion.drive(11, self.mac.line)
        return self.cost["mac_irq"], self.enable_poll

    def enable_poll(self):
        if not self.polling and self.mac.scheduled:
            self.polling = True
            self.clock.submit("poll", "napi", self.poll)

    def retry(self):
        if self.mac.retry():
            self.enable_poll()

    def poll(self):
        m, c = self.mac, self.cost
        start = self.clock.now
        state = m.state()
        args = self.first_fault or {}
        self.first_fault = None
        self.retry_version += 1
        version = self.retry_version
        delta = m.poll(**args)
        # Snapshot/publish at entry. Client service is credited only at CPU completion.
        self.orion.drive(11, m.line)
        self.clock.detail.update(tx=delta["tx"], rx=delta["rx"], refill=delta["refill"])
        locked = c["tx_lock"]*delta["tx_calls"]
        ns = (c["poll_base"] + locked + c["tx_desc"]*delta["tx"] +
              c["rx_frame"]*delta["rx"] + c["refill_attempt"]*delta["attempts"] +
              c["refill_publish"]*delta["refill"] + c["collect"]*delta["collections"] +
              c["rearm"]*delta["rearm"])
        self.stats["polls"] += 1
        slot = dict(time_ns=start, state=state, delta=delta, cpu_ns=None, end_ns=None)
        self.decisions.append(slot)
        if delta["stalled"]:
            self.clock.stopped = "no_progress"

        def finish():
            slot.update(cpu_ns=ns, end_ns=self.clock.now)
            for k, field in (("tx", "tx_descriptors"), ("rx", "rx_processed"),
                             ("attempts", "refill_attempts"), ("refill", "refill_success"),
                             ("complete", "complete_requests"), ("completed", "completions"),
                             ("rearm", "rearms"), ("map_errors", "map_errors"),
                             ("alloc_errors", "alloc_errors")):
                self.stats[field] += delta[k]
            for key in ("tx", "rx"):
                self.delays[key].extend(self.clock.now-self.arrivals[key].popleft()
                                        for _ in range(delta[key]))
            self.polling = False
            if m.timer:
                self.clock.at(self.clock.now+100_000_000, "retry", self.retry, resource="mac",
                              valid=lambda: self.retry_version == version)
            self.enable_poll()
        # __netif_tx_lock_bh excludes bottom halves, not hard IRQ delivery.
        return Slice(ns, 0, finish)

    def run(self, events, horizon):
        for t, kind, amount in events:
            if type(amount) is not int or amount < 0 or t > horizon or (kind in self.timers and not amount):
                raise ValueError("invalid input")
            self.clock.at(t, kind, lambda k=kind,a=amount: self.external(k,a), resource=kind)
        self.clock.run(horizon)
        self.sata.verify()
        stats = self.stats
        for ctx in ("irq", "napi", "task", "deferred", "idle"):
            stats["cpu_"+ctx+"_ns"] = self.clock.totals[ctx]
        stats["irq_off_ns"] = self.clock.blocked
        stats["drops"] = 0
        stats["irq_eth_handled"] = self.mac.irq_handled
        stats["empty_ext"] = self.mac.empty_ext
        stats["mmio_reads"] = self.sata.reads
        stats["mmio_writes"] = self.sata.writes
        for key, field, dropped in (("tx", "tx_descriptors", self.mac.tx_drops),
                                    ("rx", "rx_processed", self.mac.rx_drops),
                                    ("sata", "sata_done", stats["rejected_sata"]),
                                    ("app", "app_done", 0)):
            dropped += stats["overflow_"+key]
            stats["dropped_"+key] = dropped
            stats["drops"] += dropped
            stats["admitted_"+key] = stats["offered_"+key] - dropped
            pending = stats["admitted_"+key] - stats[field]
            if pending < 0 or len(self.delays[key]) != stats[field]:
                raise RuntimeError("conservation failed")
            stats["pending_"+key] = pending
            if key in self.timers and pending != len(self.arrivals[key])+len(self.timers[key]):
                raise RuntimeError("missing descriptor")
        self.status = self.clock.stopped or "success"
        if self.status == "event_limit":
            self.status = "no_progress"
        if self.status == "success":
            if (self.orion.raw or self.orion.visible or self.clock.current or self.clock.ready or
                    self.mac.scheduled or self.mac.timer or
                    any(stats["pending_"+k] for k in self.delays)):
                self.status = "timeout"
            elif stats["drops"] or stats["map_errors"]:
                self.status = "error"
        return self
