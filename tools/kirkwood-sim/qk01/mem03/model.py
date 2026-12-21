# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded outstanding work on ONE engine and the existing SIM-05 core."""
from dataclasses import dataclass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.clock import Clock, Slice
from ram.study import check


@dataclass(frozen=True)
class PathCost:
    submit: int
    engine: int
    callback: int
    reclaim: int

    @property
    def host(self):
        return self.submit + self.callback + self.reclaim


def split(point, share, pressure=0):
    """Integer ns. Partition, never add writer CPU to the elapsed envelope."""
    check(0 <= share <= 100 and pressure >= 0, "scenario")
    p = point["phases_ns"]
    wall = round(point["wall_ns"])
    before = round(p["map_ns"] + p["prep_ns"])
    span = round(p["submit_to_cb_ns"])
    after = wall - before - span
    check(min(before, span, after) >= 0, "phase balance")
    sync = round(span * share / 100)
    irq = sync // 2
    # Extra descriptor/cache pressure is a stress case, not a measured bus rate.
    return PathCost(before + sync - irq + round(p["map_ns"] * pressure / 100),
                    span - sync + round((span-sync) * pressure / 100),
                    irq, after + round(p["unmap_ns"] * pressure / 100))


class Core(Clock):
    def __init__(self):
        super().__init__()
        self.running_device = False
        self.overlap = self.app = self.device = self.busy = 0

    def _charge(self, t):
        dt = t - self.now
        app = self.current is not None and self.current.name == "app"
        self.device += dt * self.running_device
        self.app += dt * app
        self.overlap += dt * (app and self.running_device)
        self.busy += dt * bool(self.current)
        super()._charge(t)


def simulate(cpu, path=None, *, depth=1, policy="wave", dispatch="fair",
             load=100, count=32, phase=50, cpu_scale=100, size=4096, vectors=4,
             scalar_ns=None):
    """Same application release IDs in each counterfactual. No DMA feedback into input."""
    check(depth in (1, 2, 4, 8) and policy in ("wave", "rolling")
          and dispatch in ("fair", "priority") and type(cpu) is int and cpu > 0
          and 0 <= phase < 100 and 0 <= load <= 100 and count > 0, "design")
    check(path is not None or depth == 1, "CPU serial")
    c = Core()
    horizon = cpu * count
    check(type(cpu_scale) is int and cpu_scale in (50,100), "control multiplier")
    check(scalar_ns is None or (type(scalar_ns) is int and scalar_ns > 0
          and path is None and cpu_scale == 100), "fixed serial control")
    scalar = scalar_ns if scalar_ns is not None else round(cpu*cpu_scale/100)
    context = "task" if dispatch == "fair" else "deferred"
    app_cost = round(cpu*load/100)
    first, app_done, completed, response = [], [], [], []
    issued = outstanding = peak = engine_end = wait = 0
    hw_done = 0
    returned = []

    def application():
        ready = c.now

        def start():
            first.append(c.now-ready)
            def end():
                app_done.append(c.now)
                response.append(c.now-ready)
            return Slice(app_cost, 0, end)
        c.submit("app", "task", start)

    if app_cost:
        for i in range(count):
            c.at(i*cpu+cpu*phase//100, "release", application)

    def retire(i):
        nonlocal outstanding
        check(i == len(completed), "missing, reordered or duplicate completion")
        completed.append(c.now)
        outstanding -= 1
        if policy == "rolling" or outstanding == 0:
            refill()

    def submitted(i):
        nonlocal engine_end, hw_done, wait
        start = max(c.now, engine_end)
        wait += start - c.now
        engine_end = start + path.engine

        def finish():
            nonlocal hw_done
            check(c.running_device and i == hw_done, "engine out of order")
            hw_done += 1
            c.running_device = False

            def callback():
                # Probe v3 waits for every callback in the wave before reclaiming
                # any mapping. Rolling is a different hypothetical host policy.
                returned.append(i)
                if policy == "wave" and len(returned) < outstanding:
                    return
                for index in returned:
                    c.submit("unmap", context, lambda j=index: Slice(path.reclaim, 0, lambda: retire(j)))
                returned.clear()
            c.submit("callback", "irq", lambda: Slice(path.callback, path.callback, callback))

        def begin():
            check(not c.running_device, "multiple simultaneous transfers")
            c.running_device = True
        c.at(start, "engine", begin)
        c.at(engine_end, "complete", finish)

    def refill():
        nonlocal issued, outstanding, peak
        while issued < count and outstanding < depth:
            i = issued
            issued += 1
            outstanding += 1
            peak = max(peak, outstanding)
            if path is None:
                c.submit("scalar", context, lambda i=i: Slice(scalar, 0, lambda: retire(i)))
            else:
                c.submit("map", context, lambda i=i: Slice(path.submit, 0, lambda: submitted(i)))

    refill()
    c.run(horizon)
    window = dict(app_ns=c.app, overlap_ns=c.overlap, retired=len(completed),
                  app_done=len(app_done), idle_ns=c.totals["idle"])
    # Drain after the observation boundary, including the outstanding callbacks.
    while c.events:
        check(not c.stopped, "event limit")
        c.run(c.events[0][0])
    check(not c.current and not c.ready and not c.running_device and not outstanding and not returned and
          issued == len(completed) == count and hw_done == (count if path else 0)
          and c.app == app_cost*count and len(app_done) == (count if app_cost else 0),
          "drain or loss")
    host = path.host if path else scalar
    check(c.busy == (host+app_cost)*count and c.busy+c.totals["idle"] == c.now
          and c.device == (path.engine*count if path else 0)
          and 0 <= c.overlap <= min(c.app,c.device), "time imbalance")
    def p95(values):
        return sorted(values)[(95*len(values)-1)//100] if values else 0
    return dict(app_p95=p95(response), dispatch_p95=p95(first),
                missed=sum(v > cpu for v in response), app_max=max(response, default=0), **window, work_end_ns=completed[-1],
                both_end_ns=max(completed[-1], app_done[-1] if app_done else 0),
                app_wait_max_ns=max(first, default=0), app_total_overlap_ns=c.overlap,
                cpu_work_ns=host*count, engine_ns=c.device, engine_wait_ns=wait,
                reserved=peak, payload_B=peak*size*vectors)
