# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive bus accounting on the frozen QK core-v1 schedules."""
import argparse
from collections import Counter
from pathlib import Path

if __package__:
    from . import contention
else:
    import contention
from k6.common import canonical, decode, digest, require, write

MS = 1_000_000
FINITE = ("bus", "software", "cesa", "software_rr", "cesa_rr")


def resource(owner, mode):
    if owner in ("rx", "tx"):
        return "ethernet"
    if owner in ("sata", "sata_soc"):
        return owner
    require(owner in ("smb", "rtorrent") and mode in ("cesa", "software"), "unknown bus user")
    return mode


class Window:
    """A half-open interval. No extrapolation across inactive spans."""
    def __init__(self, begin, end):
        self.begin, self.end = begin, end
        self.busy, self.idle, self.volume = Counter(), Counter(), Counter()
        self.waits, self.bins = Counter(), Counter()
        self.last = None
        self.gaps = []
        self.queued = self.both_idle = self.compute = self.engine_wait = 0
        self.idle_source = Counter()

    def activity(self, clock, t):
        dt = min(self.end, t)-max(self.begin, clock.now)
        if dt <= 0:
            return
        if clock.now < clock.load.engine_free:
            self.compute += dt
        self.engine_wait += max(0, len(clock.load.engine_queue)-1)*dt
        if clock.current is None:
            r = clock.memory.active
            if r is None:
                self.both_idle += dt
            elif clock.load.mode == "cesa" and r.owner in ("smb", "rtorrent"):
                self.idle_source[r.owner] += dt

    def add(self, start, end, serving, waiting, cpu_idle, position):
        a, b = max(start, self.begin), min(end, self.end)
        if b <= a:
            return
        self.busy[serving] += b-a
        self.volume[serving] += position(b)-position(a)
        if waiting:
            self.queued += b-a
        for client in waiting:
            self.waits[client, serving] += b-a
        if cpu_idle and serving != "software":
            self.idle[serving] += b-a
            # Merge across unrelated event boundaries and adjacent grants.
            if a != self.last:
                self.gaps.append(0)
            self.gaps[-1] += b-a
            self.last = b
        while a < b:
            k = (a-self.begin)//MS
            stop = min(b, self.begin + (k+1)*MS)
            self.bins[k] += stop-a
            a = stop

    def result(self):
        span = self.end-self.begin
        busy, size = sum(self.busy.values()), sum(self.volume.values())
        whole = span//MS
        require(busy <= span and sum(self.bins.values()) == busy and
                sum(self.gaps) == sum(self.idle.values()), "time accounting")
        waits = {client:{server:ns for (c,server),ns in self.waits.items() if c == client}
                 for client in sorted(self.busy.keys() | {k for k,_ in self.waits})}
        return dict(span_ns=span, busy_ns=busy, bytes=size, busy_by_user_ns=dict(self.busy),
                    effective_MiB_s=round(size * 1_000_000_000 / (span * (1 << 20)), 6),
                    busy_percent=round(100 * busy / span, 6),
                    bytes_by_user=dict(self.volume), idle_during_dma_ns=dict(self.idle),
                    idle_dma_total_ns=sum(self.gaps), longest_ns=max(self.gaps, default=0),
                    idle_dma_runs=len(self.gaps), cpu_and_bus_idle_ns=self.both_idle,
                    cesa_compute_ns=self.compute, cesa_queue_wait_ns=self.engine_wait,
                    idle_cesa_by_source_ns=dict(self.idle_source),
                    contiguous_slots={str(q):sum(t//(q*1000) for t in self.gaps) for q in (10,50,100)},
                    wait_by_client_server_ns=waits, queued_wall_ns=self.queued,
                    other_user_wait_ns=sum(t for (c,s),t in self.waits.items() if c != s),
                    other_device_wait_ns=sum(t for (c,s),t in self.waits.items()
                                             if c != s and "software" not in (c,s)),
                    full_ms=whole, high_ms=sum(i < whole and n >= 900000 for i,n in self.bins.items()))


class Observer:
    def __init__(self, jobs):
        self.gets = {j["id"]:Window(j["get_start_ns"], j["get_end_ns"])
                     for j in jobs if j["smb_B"]}
        self.total = Window(0, 1 << 63)
        self.grant = None

    def __call__(self, clock, t):
        bus = clock.memory
        windows = (self.total, *self.gets.values())
        for window in windows:
            window.activity(clock, t)
        r = bus.active
        if r is None:
            return
        # The model rounds service cumulatively per request. Attribute a
        # partial grant by bytes served, never by its submission timestamp.
        if self.grant is not r or self.offset != r.sent:
            self.grant, self.offset, self.begin = r, r.sent, clock.now
        rate = bus.bandwidth * (1 << 20)
        def position(at):
            return min(r.size, (at-self.begin+r.charged)*rate//1_000_000_000)
        mode = clock.load.mode
        serving = resource(r.owner, mode)
        waiting = [resource(q.owner, mode) for q in bus.queue]
        for window in windows:
            window.add(clock.now, t, serving, waiting, clock.current is None, position)

    def check(self, row):
        wall, bus = row["total"], row["memory"]
        self.total.end = wall["elapsed_ns"]
        mode = row["producers"]["mode"]
        require(self.total.compute == wall["engine_ns"] and
                self.total.engine_wait == row["producers"]["queue_wait_ns"], "CESA integral")
        if mode != "software":
            require(self.total.both_idle + sum(self.total.gaps) == wall["cpu_idle_ns"],
                    "CPU idle balance")
        busy, volume, idle, wait = Counter(), Counter(), Counter(), Counter()
        for owner, account in bus["by_owner"].items():
            user = resource(owner, mode)
            busy[user] += account["busy_ns"]
            volume[user] += account["bytes"]
            wait[user] += account["wait_ns"]
            if user != "software":
                idle[user] += account["busy_ns"] - wall["cpu_dma_by_owner_ns"].get(owner, 0)
        require(idle["cesa"] == sum(self.total.idle_source.values()), "CESA source split")
        require(busy == self.total.busy and volume == self.total.volume and idle == self.total.idle,
                "occupancy or byte balance")
        actual = Counter()
        for (client, _), value in self.total.waits.items():
            actual[client] += value
        require(actual == wait and sum(actual.values()) == bus["wait_ns"], "wait balance")

    def result(self):
        return dict(drained=self.total.result(), get={k:v.result() for k,v in self.gets.items()})


def audit(folder):
    reports = {}
    def observers(projection):
        row = reports[projection["alignment"]] = {k:Observer(projection["jobs"]) for k in FINITE}
        return row
    contention.verify(folder, observer_factory=observers)
    return dict(schema="qk-dma-v1", source_kind="simulated", fit_allowed=False,
                bandwidth_MiB_s=256, xor=dict(submitted_in_model=0, physical_busy_ns=None),
                alignments={a:{k:v.result() for k,v in rows.items()} for a,rows in reports.items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, help="published core-v1 folder alongside net-v1")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, help="new detailed results file")
    output.add_argument("--check", type=Path, help="previously saved results")
    args = cli.parse_args()
    result = audit(args.folder)
    if args.out:
        write(args.out, result)
    if args.check:
        require(canonical(result) == canonical(decode(args.check.read_bytes())), "DMA mismatch")
    print("DMA", digest(canonical(result)))
