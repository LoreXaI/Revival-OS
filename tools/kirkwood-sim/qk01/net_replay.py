# SPDX-License-Identifier: GPL-3.0-or-later
"""Open-loop QK-01 replay of guest Ethernet records through the SIM-05 MAC.

A TX observation stands for one reclaimable descriptor, RX for one received
frame. Neither offloads nor the DMA engine/bus are reconstructed. The second
schedule is a sensitivity test, not a reconstruction of actual wire timing.
"""
from collections import Counter, deque
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.lab import percentile
from core.timed import PhaseClock, Timed
from devices.mac import REFILL, RX_SIZE
from k6.common import canonical, require


class _CaptureClock(PhaseClock):
    def run(self, horizon):
        # The default 200k event budget is for short synthetic scenarios.
        # Keep a finite watchdog per input and discard unused CPU slice logs.
        self.jobs = deque(maxlen=0)
        super().run(horizon, limit=max(200_000, 128 * len(self.events)))


class _Capture(Timed):
    clock_type = _CaptureClock

    def __init__(self):
        super().__init__("c2", profile="mid", rx_usec=250, tx_usec=0)
        self.batch_bytes = {"rx": [], "tx": []}
        self.admitted_bytes = Counter()
        self.dropped_bytes = Counter()

    def external(self, kind, value):
        # Carry original Ethernet lengths beside the existing FIFO. Its
        # admission decision applies first to the timer, then to the ring.
        previous = self.stats["overflow_" + kind]
        super().external(kind, 1)
        if previous != self.stats["overflow_" + kind]:
            self.dropped_bytes[kind] += value
        else:
            self.batch_bytes[kind].append(value)

    def _batch(self, key):
        batch = self.batch_bytes[key]
        require(len(batch) == len(self.timers[key]), "timer accounting")
        previous = len(self.arrivals[key])
        super()._batch(key)
        accepted = len(self.arrivals[key]) - previous
        self.admitted_bytes[key] += sum(batch[:accepted])
        self.dropped_bytes[key] += sum(batch[accepted:])
        batch.clear()


def _schedule(frames, serialize):
    # Independent directions. A PCAP timestamp is the earliest possible
    # start for this hypothesis. IFG delays the next frame, not this one.
    free = {"rx": 0, "tx": 0}
    for row in frames:
        ns = row["t_us"] * 1000
        key, size = row["direction"], row["length"]
        if serialize:
            ns = max(ns, free[key]) + (8 + max(60, size) + 4) * 8
            free[key] = ns + 12 * 8
        yield ns, key, size


def _run(frames, serialize, counts, sizes):
    events = list(_schedule(frames, serialize))
    # Machine.run posts events onto the same stable priority queue. Opposite
    # directions may finish in a different order than they were submitted.
    last = max(ns for ns, _, _ in events)
    m = _Capture().run(events, last + 100_000_000)
    return _mac_summary(m, last, counts, sizes)


def _mac_summary(m, last, counts, sizes):
    require(not m.clock.stopped, "incomplete network replay")
    s = m.stats
    result = dict(status=m.status, last_offer_ns=last, holes=m.mac.holes,
                  max_poll_ns=max((d["end_ns"] - d["time_ns"] for d in m.decisions
                                   if d["end_ns"] is not None), default=None))
    m.decisions.clear()
    for field in ("irq_eth", "irq_eth_handled", "polls", "rearms", "refill_attempts",
                  "refill_success", "cpu_irq_ns", "cpu_napi_ns", "irq_off_ns", "drops"):
        result[field] = s[field]
    for key, completed in (("rx", "rx_processed"), ("tx", "tx_descriptors")):
        dropped = s["dropped_" + key]
        pending = s["pending_" + key]
        require(counts[key] == s["offered_" + key] == s[completed] + pending + dropped,
                "MAC descriptor accounting")
        require(sizes[key] == m.admitted_bytes[key] + m.dropped_bytes[key],
                "MAC byte accounting")
        result[key] = dict(offered=counts[key], offered_B=sizes[key],
                           admitted=s["admitted_" + key], admitted_B=m.admitted_bytes[key],
                           completed=s[completed], pending=pending, dropped=dropped,
                           dropped_B=m.dropped_bytes[key], timer_overflow=s["overflow_" + key],
                           p95_ns=percentile(m.delays[key]))
    if m.status in ("success", "error"):
        require(s["refill_success"] == s["rx_processed"] and not m.mac.holes,
                "unreplenished RX descriptors")
    return result


def replay(frames):
    """Return a deterministic JSON-ready summary. Times are relative to frame 0."""
    require(isinstance(frames, list) and len(frames) > 0, "empty Ethernet capture")
    counts, sizes = Counter(), Counter()
    digest = sha256()
    previous = oversize = short = 0
    for i, row in enumerate(frames):
        require(isinstance(row, dict) and type(row.get("seq")) is int and row["seq"] == i,
                "non-contiguous frame sequence")
        t, key, size, service = (row.get(k) for k in ("t_us", "direction", "length", "service"))
        require(type(t) is int and t >= previous and (i or t == 0), "relative clock")
        require(key in ("tx", "rx") and service in ("smb", "nfs", "mount", "other"),
                "unknown direction or service")
        require(type(size) is int and 14 <= size <= 65535 + 14, "invalid Ethernet length")
        digest.update(canonical([i, t, key, size, service]) + b"\n")
        counts[key] += 1
        sizes[key] += size
        oversize += size > 1514
        short += size < 60
        previous = t
    model = _Capture()
    return dict(schema="qk-net-replay-v1", source_kind="simulated", fit_allowed=False,
                feedback=False, frames=len(frames), input_sha256=digest.hexdigest(),
                span_us=previous, short_unpadded=short, oversize=oversize,
                outside_mtu=bool(oversize),
                model=dict(stage=model.mac.stage, tx_credit=model.mac.tx_credit, rx_budget=64,
                           refill_credit=REFILL, rx_ring=RX_SIZE, tx_ring=model.mac.tx_size,
                           coalesce_us=model.us, costs="mid", cost_origin="synthetic_unfitted",
                           dma="one_descriptor_per_record_no_bus_or_offload", link_mbps=1000),
                captured=_run(frames, False, counts, sizes),
                wire=_run(frames, True, counts, sizes))
