# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06. Autonomous RAM/TCP offers on the shared QK-01 CPU and DMA bus.

Run from qk01 with python3 -B -m eth06.ports [--config]. Times are integer
ns. No captures, measured frame counts, transport feedback or fitted prices.
The historical conditioned frame replay in net_replay.py is unchanged.
"""
import argparse
from collections import Counter, deque
from dataclasses import asdict, dataclass
from functools import partial
from random import Random
from types import SimpleNamespace

if __package__ == "qk01.eth06":
    from ..core_memory import Memory
    from ..core_timeline import Timeline
else:
    from core_memory import Memory
    from core_timeline import Timeline

from core.clock import Slice
from core.lab import costs, percentile
from core.orion import Orion
from core.timed import Timed
from devices.mac import RX_SIZE
from k6.common import canonical, digest, require
from profiles.workloads import SEEDS

MIB = 1 << 20
SECOND = 1_000_000_000
HEADER = 66  # Ethernet, IPv4, TCP with timestamps. No VLAN or FCS.


@dataclass(frozen=True)
class Profile:
    name: str = "reference"
    driver: str = "mid"
    bus_MiB_s: int = 256
    burst_B: int = 16384
    mss_B: int = 1448
    skb_segments: int = 8
    ack_every: int = 2
    jitter_ns: int = 80000
    phase_ppm: int = 0
    peer_ns: int = 20000
    app_ns_B: int = 2
    socket_ns_skb: int = 1200
    submit_ns_desc: int = 180
    tx_ring: int = 512
    rx_us: int = 250
    tx_us: int = 0


class _Bank(Orion):
    """Reuse Orion snapshot and priority order. No SATA in this experiment.

    Slot 21 is just a second non-PCIe level in the existing bank, higher
    priority than slot 11. It is not a claim about a Linux IRQ number.
    NAPI callbacks can be interrupted by hard IRQs but not by each other.
    """
    def __init__(self, clock, profile):
        super().__init__(clock, Counter(), costs(profile.driver), {})
        self.active = None
        self.pending = deque()

    def schedule(self, port):
        if self.active is port:
            self.active = None
            port.retire_poll()
        if port.mac.scheduled:
            port.polling = True
            self.pending.append(port)
        if self.active is None and self.pending:
            self.active = self.pending.popleft()
            self.clock.submit("poll", "napi", self.active.poll)


class _Line:
    """Timed emits local bit 11. Translate at the port boundary, zero MMIO tail."""
    def __init__(self, bank, bit, port):
        self.bank, self.bit, self.port = bank, bit, port
        bank.handlers[bit] = port.mac_irq

    def drive(self, bit, asserted):
        require(bit == 11, "unexpected port source")
        self.bank.drive(self.bit, asserted)

    def publish(self):
        # poll_steps has already unmasked this port at write_mask.
        self.drive(11, self.port.mac.line)


class _Port(Timed):
    def __init__(self, bank, name, direction, rate, profile):
        self.clock_type = lambda **kw: bank.clock
        super().__init__("c2", profile=profile.driver, rx_usec=profile.rx_us,
                         tx_usec=profile.tx_us)
        self.mac.tx_size = profile.tx_ring
        self.orion = _Line(bank, 11 if name == "GE0" else 21, self)
        self.name, self.direction, self.rate = name, direction, rate
        self.p = profile
        self.free = Counter()
        self.dma = {"tx": deque(), "rx": deque()}
        self.tx_queue, self.rx_batch, self.rx_pending = deque(), deque(), deque()
        self.tx_used = 0
        self.blocked = False
        self.delivery_ns, self.latencies = [], []
        self.rx_payload_lost = 0

    def task(self, name, ns, done):
        self.clock.submit(self.name + "." + name, "task", lambda: Slice(ns, 0, done))

    def offer(self, size):
        """One autonomous application release. RX peer production is exogenous."""
        start = self.clock.now
        self.stats["payload_B"] += size
        frames = []
        while size:
            n = min(size, self.p.mss_B)
            size -= n
            # Payload, release time, ACK trigger. Flush odd tail per burst.
            frames.append((n, start, not size or (len(frames)+1) % self.p.ack_every == 0))
        self.stats["segments"] += len(frames)
        if self.direction == "rx":
            for frame in frames:
                self.wire("rx", frame)
        else:
            self.task("produce", self.p.app_ns_B * sum(f[0] for f in frames),
                      partial(self.socket, frames))

    def socket(self, frames):
        for i in range(0, len(frames), self.p.skb_segments):
            chunk = frames[i:i+self.p.skb_segments]
            # One linear descriptor, or header+one fragment per TSO segment.
            count = 1 if len(chunk) == 1 else 2 * len(chunk)
            require(count <= self.mac.tx_size, "SKB exceeds TX ring")
            self.stats["tx_skb"] += 1
            self.stats["tso_segments"] += len(chunk) if count > 1 else 0
            cost = self.p.socket_ns_skb + count * self.p.submit_ns_desc
            self.task("socket", cost, partial(self.enqueue, chunk, count))

    def enqueue(self, chunk, count):
        self.tx_queue.append((chunk, count))
        self.pump()
        self.stats["backlog_peak_skb"] = max(self.stats["backlog_peak_skb"], len(self.tx_queue))

    def pump(self):
        while self.tx_queue:
            chunk, count = self.tx_queue[0]
            if self.tx_used + count > self.mac.tx_size:
                if not self.blocked:
                    self.stats["stops"] += 1
                    self.blocked = True
                return
            if self.blocked:
                self.stats["wakes"] += 1
                self.blocked = False
            self.tx_queue.popleft()
            self.tx_used += count
            self.stats["tx_peak_desc"] = max(self.stats["tx_peak_desc"], self.tx_used)
            for i, frame in enumerate(chunk):
                # Full-frame FIFO DMA. Only the last frame signals reclamation.
                retire = count if i == len(chunk)-1 else 0
                self.transfer("tx", frame, partial(self.wire, "tx", frame, retire))

    def transfer(self, key, frame, done):
        # As in shared.Shared, at most one bus request per port and direction.
        queue = self.dma[key]
        queue.append((HEADER + frame[0], done))
        if len(queue) == 1:
            self.grant(queue)

    def grant(self, queue):
        def finish():
            _, done = queue.popleft()
            done()
            if queue:
                self.grant(queue)
        self.clock.memory.transfer(self.name, queue[0][0], finish)

    def wire(self, key, frame, retire=0):
        """Full duplex Gigabit, same framing convention as net_replay._schedule."""
        length = HEADER + frame[0]
        end = max(self.free[key], self.clock.now) + 8 * (8 + length + 4)
        self.free[key] = end + 12 * 8
        self.clock.at(end, key+".wire", partial(self.arrival, key, frame, retire))

    def arrival(self, key, frame, retire):
        self.stats[key+"_frames"] += 1
        self.stats[key+"_mac_B"] += HEADER + frame[0] + 4
        if key == "rx":
            self.transfer("rx", frame, partial(self.receive, frame))
        else:
            if retire:
                self.external("tx", retire)
            self.deliver(frame)

    def receive(self, frame):
        previous = len(self.timers["rx"])
        self.external("rx", 1)
        if len(self.timers["rx"]) > previous:
            self.rx_batch.append(frame)
        else:
            self.rx_payload_lost += frame[0]

    def _batch(self, key):
        previous = len(self.arrivals[key])
        super()._batch(key)
        accepted = len(self.arrivals[key]) - previous
        if self.mac.masked:
            self.stats["masked_"+key+"_desc"] += accepted
        if key == "rx":
            self.stats["rx_peak_desc"] = max(self.stats["rx_peak_desc"], self.mac.rx)
            for _ in range(accepted):
                self.rx_pending.append(self.rx_batch.popleft())
            while self.rx_batch:
                self.rx_payload_lost += self.rx_batch.popleft()[0]

    def enable_poll(self):
        if not self.polling:
            self.orion.bank.schedule(self)

    def retire_poll(self):
        delta = self.decisions[-1]["delta"]
        self.tx_used -= delta["tx"]
        require(self.tx_used >= 0, "TX retirement")
        self.pump()
        for _ in range(delta["rx"]):
            frame = self.rx_pending.popleft()
            if frame[0]:
                cost = self.p.socket_ns_skb + self.p.app_ns_B * frame[0]
                self.task("consume", cost, partial(self.deliver, frame))
            else:
                self.stats["ack_delivered"] += 1

    def deliver(self, frame):
        size, start, trigger = frame
        if not size:
            self.stats["ack_delivered"] += 1
            return
        self.delivery_ns.append(self.clock.now)
        self.latencies.append(self.clock.now - start)
        self.stats["delivered_B"] += size
        if trigger:
            self.stats["acks"] += 1
            ack = (0, self.clock.now, False)
            if self.direction == "tx":
                self.clock.at(self.clock.now+self.p.peer_ns, "peer.ack",
                              partial(self.wire, "rx", ack))
            else:
                self.socket([ack])

    def snapshot_port(self):
        s, mac = self.stats, self.mac
        return dict(delivered_B=s["delivered_B"], backlog_B=s["payload_B"] -
                    s["delivered_B"] - self.rx_payload_lost, lost_B=self.rx_payload_lost,
                    tx_used_desc=self.tx_used, queued_skb=len(self.tx_queue),
                    rx_pending=len(self.rx_pending)+len(self.rx_batch),
                    tx_frames=s["tx_frames"], rx_frames=s["rx_frames"],
                    irq=s["irq_eth"], polls=s["polls"], rearms=s["rearms"],
                    tx_desc=s["tx_descriptors"], rx_desc=s["rx_processed"],
                    rx_drops=mac.rx_drops+s["overflow_rx"])

    def result(self, observed):
        s, mac = self.stats, self.mac
        end = self.snapshot_port()
        require(not any((self.tx_used, self.rx_batch, self.rx_pending, self.tx_queue,
                         any(self.dma.values()), self.polling, mac.scheduled, mac.holes, end["backlog_B"],
                         s["overflow_tx"], mac.tx_drops, any(self.timers.values()),
                         any(self.arrivals.values()))), "port drain failed")
        require(end["tx_desc"] == s["offered_tx"] and
                end["rx_desc"] + end["rx_drops"] == end["rx_frames"] and
                s["segments"] + s["acks"] == s["tx_frames"] + s["rx_frames"] and
                len(self.latencies) + s["ack_delivered"] + end["rx_drops"] ==
                s["segments"] + s["acks"] and s["stops"] == s["wakes"] and
                end["rx_desc"] == s["refill_success"], "MAC accounting")
        fields = ("segments", "acks", "ack_delivered", "tx_skb", "tso_segments",
                  "tx_peak_desc", "rx_peak_desc", "backlog_peak_skb", "stops", "wakes",
                  "masked_tx_desc", "masked_rx_desc", "tx_mac_B", "rx_mac_B")
        end.update({k:s[k] for k in fields})
        end.update(irq_handled=mac.irq_handled, rx_skb=s["rx_processed"],
                   poll_p95_ns=percentile([v["end_ns"]-v["time_ns"] for v in self.decisions]),
                   delivered_segments=len(self.latencies),
                   data_p95_ns=percentile(self.latencies),
                   max_data_gap_ns=max((b-a for a,b in zip(self.delivery_ns, self.delivery_ns[1:])),
                                       default=None))
        return dict(direction=self.direction, rate_MiB_s=self.rate,
                    offered_B=s["payload_B"], observed=observed, drained=end)


def simulate(flows, seed, profile=Profile(), horizon_ns=SECOND//64):
    """Flows are (NAS direction, integer MiB/s) for GE0, GE1 in that order."""
    p = profile
    require(len(flows) == 2 and type(seed) is int and type(horizon_ns) is int
            and horizon_ns > 0, "two port scenario")
    for field, value in asdict(p).items():
        if field not in ("name", "driver"):
            require(type(value) is int and value >= 0, "invalid " + field)
    require(min(p.burst_B, p.mss_B, p.skb_segments, p.ack_every, p.tx_ring,
                p.bus_MiB_s) and p.mss_B <= 1448 and p.phase_ppm < 1_000_000, "invalid geometry")
    clock = Timeline()
    clock.memory = Memory(clock, p.bus_MiB_s)
    clock.storage = SimpleNamespace(queues=(), media_active=0)
    bank = _Bank(clock, p)
    ports = {}
    for i, (direction, rate) in enumerate(flows):
        require(type(rate) is int and rate >= 0 and
                (direction in ("tx", "rx") if rate else direction == "idle"), "flow")
        name = f"GE{i}"
        port = ports[name] = _Port(bank, name, direction, rate, p)
        if not rate:
            continue
        volume, remainder = divmod(horizon_ns * rate * MIB, SECOND)
        require(not remainder and not volume % p.burst_B, "whole bursts required")
        bursts = volume // p.burst_B
        phase = p.phase_ppm * horizon_ns // (bursts * 1_000_000)
        require(phase + p.jitter_ns < horizon_ns // bursts, "release jitter exceeds period")
        rng = Random(2*seed+i)
        for j in range(bursts):
            time = phase + j*horizon_ns//bursts + rng.randrange(p.jitter_ns + 1)
            clock.at(time, "release", partial(port.offer, p.burst_B))
    clock.snapshot = lambda: {k:v.snapshot_port() for k,v in ports.items()}
    clock.pending_detail = lambda: dict(ports={k:v.snapshot_port() for k,v in ports.items()})
    clock.run(horizon_ns)
    require(not (bank.active or bank.pending or bank.busy or bank.raw or bank.visible),
            "interrupt drain failed")
    observed = clock.pending_at_end.pop("ports")
    results = {k:v.result(observed[k]) for k,v in ports.items()}
    bus = clock.memory.summary()
    total = clock.snapshot_times()
    require(bus["busy_ns"] == total["dma_ns"] and
            bus["bytes"] == sum(port.stats[k+"_mac_B"] - 4*port.stats[k+"_frames"]
                                for port in ports.values() for k in ("rx", "tx")),
            "bus accounting")
    delivered = sum(row["delivered_B"] for row in observed.values())
    per_mib = clock.observed["cpu_busy_ns"] * MIB / delivered if delivered else None
    return dict(seed=seed, profile=p.name, ports=results, horizon_ns=horizon_ns,
                observed=clock.observed, pending=clock.pending_at_end,
                drain_ns=clock.now-horizon_ns, drained=total, irq_entries=bank.counters["irq_entries"],
                cpu_queue=dict(clock.waits), cpu_ns_per_delivered_MiB=per_mib,
                delivered_MiB_s=delivered * SECOND / (MIB * horizon_ns), dma_B=bus["bytes"], bus_wait_ns=bus["wait_ns"])


def profiles():
    return (Profile(), Profile(name="linear", skb_segments=1),
            Profile(name="ack1", ack_every=1), Profile(name="small", burst_B=4096),
            Profile(name="late", phase_ppm=900000),
            Profile(name="mss1024", mss_B=1024),
            Profile(name="low", driver="low"), Profile(name="high", driver="high"))


def scenarios():
    for d in ("tx", "rx"):
        yield ((d, 8), ("idle", 0))
        yield (("idle", 0), (d, 8))
        for other in ("tx", "rx"):
            for rate in (4, 8):
                yield ((d, rate), (other, rate))


def configuration():
    return dict(schema="eth06-ports-v1", mode="autonomous", source_kind="simulated",
                fit_allowed=False, seeds=SEEDS, flows=list(scenarios()), horizon_ns=SECOND//64,
                assumptions=dict(driver="C2, credits 64/64/64", rx_ring=RX_SIZE, mtu_B=1500,
                                 ethernet_header_through_tcp_B=HEADER, link_Mbit_s=1000,
                                 priority="GE1 above GE0 on simultaneous Orion snapshot",
                                 tx_offload="hypotheses only, actual use unknown",
                                 bus="shared FIFO, one outstanding frame per port and direction",
                                 jitter="uniform per burst from 0 to jitter_ns after phase",
                                 timing="observed through horizon, drained includes tail",
                                 p95="payload release to wire TX or application RX, includes drain",
                                 tso="header+payload per segment, reclaim per TX skb",
                                 ack="trigger per Nth segment and burst end, RX after consume",
                                 traffic="TCP payload, RAM, no MD or CESA, no GRO",
                                 limits="no TCP feedback, loss recovery, router or management load",
                                 sensitivity="single changes on TX/TX and RX/RX at 8+8 only"),
                profiles=[asdict(p) for p in profiles()],
                synthetic_driver_ns={
                    k:{key:costs(k)[key] for key in ("irq_entry", "mac_irq", "poll_base",
                        "tx_desc", "tx_lock", "rx_frame", "refill_attempt",
                        "refill_publish", "collect", "rearm", "orion")}
                    for k in ("low", "mid", "high")})


def forecast():
    config = configuration()
    rows = []
    for p in profiles():
        for flows in scenarios():
            if p.name != "reference" and not (flows[0] == flows[1] and flows[0][1] == 8):
                continue
            for seed in SEEDS:
                rows.append(simulate(flows, seed, p, config["horizon_ns"]))
    return dict(config, config_sha256=digest(canonical(config)+b"\n"), cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", action="store_true")
    print(canonical(configuration() if parser.parse_args().config else forecast()).decode())
