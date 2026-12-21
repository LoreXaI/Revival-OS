# SPDX-License-Identifier: GPL-3.0-or-later
"""Single-core stress model. Fixed 4 KiB geometry, no training or MD prediction."""
from collections import Counter
from dataclasses import asdict, dataclass, replace
from statistics import median

from ..model import Core, Slice, split
from .native import READER, observations
from .parity import M, UNIT, require


@dataclass(frozen=True)
class Scenario:
    # All additional costs are hypotheses. No native-p measurement is an input.
    speed: int = 4           # do_3 candidate versus scalar loop
    span_cpu_pct: int = 10
    pressure_pct: int = 0
    stall_pct: int = 0       # reader core occupied but stalled during device service
    restore_ns: int = 8000
    scan_ns: int = 4000
    switch_ns: int = 0       # combined CPU service of a sleep/wake pair
    dispatch_ns: int = 0     # runnable delay, reader can advance
    tail_ns: int = 0         # CPU verification outside the parity loop
    timeslice_ns: int = 5*M

    def validate(self):
        require(all(type(v) is int and v >= 0 for v in asdict(self).values())
                and self.speed > 0 and self.span_cpu_pct < 100 and self.timeslice_ns > 0
                and self.pressure_pct <= 100 and self.stall_pct <= 100 and self.dispatch_ns <= 10*M
                and max(self.switch_ns, self.restore_ns, self.scan_ns) <= M
                and self.tail_ns <= 1000*M,
                "invalid scenario")


def stages(point, s):
    """Refine the original host envelope, preserving every ns at zero stress."""
    s.validate()
    p = point["dma"]["phases_ns"]
    cost = split(point["dma"], s.span_cpu_pct, pressure=s.pressure_pct)
    before = round(p["map_ns"] + p["prep_ns"])
    mapping = round(p["map_ns"])
    unmap = round(p["unmap_ns"])
    stages = dict(map=mapping + round(p["map_ns"]*s.pressure_pct/100),
                  prep=before-mapping, submit=cost.submit-before-round(p["map_ns"]*s.pressure_pct/100),
                  device=cost.engine, irq_callback=cost.callback,
                  unmap=unmap + round(p["unmap_ns"]*s.pressure_pct/100),
                  other=cost.reclaim-unmap-round(p["unmap_ns"]*s.pressure_pct/100))
    require(min(stages.values()) >= 0 and stages["device"] > 0
            and sum(stages.values()) == cost.host+cost.engine, "DMA partition")
    return stages


def simulate(point, arm, scenario=Scenario(), count=2048):
    """One reader, one producer, at most one DMA request. Relative ns from body start."""
    s = scenario
    require(arm in ("scalar", "do_3", "sleep", "poll") and
            type(count) is int and 0 < count <= 2048, "design")
    dma = arm in ("sleep", "poll")
    sleep = arm == "sleep"
    d = stages(point, s)
    cpu = round(point["scalar_ns"] / (s.speed if arm == "do_3" else 1))
    require(cpu > 0, "software cost")
    c = Core()
    reader = []
    service = Counter()
    stall = round(d["device"]*s.stall_pct/100) if sleep else 0
    stall_total = 0
    end = {}
    finished = callbacks = budget = 0
    horizon = 1000*M

    def read():
        def done():
            reader.append(c.now)
            if c.now < horizon or "returned" not in end:
                read()
        c.submit("app", "task", lambda: Slice(READER, 0, done))

    def host(name, duration, then):
        # A ready producer preempts the reader. Both are runnable in poll.
        # Alternate equal turns at page boundaries for sustained CPU work.
        nonlocal budget
        service[name] += duration
        budget += duration
        c.submit(name, "deferred", lambda: Slice(duration, 0, then))

    def retire():
        nonlocal finished, budget
        finished += 1
        if finished == count:
            end.update(body=c.now, reader_at_body=len(reader))
            host("verify", s.tail_ns, lambda: end.update(returned=c.now))
        elif budget >= s.timeslice_ns:
            c.at(c.now+budget, "reader-turn", issue)
            budget = 0
        else:
            issue()

    def issue():
        service_xor = d["map"]+d["prep"]+d["submit"] if dma else cpu
        host("restore", s.restore_ns, lambda:
             host("prepare" if dma else arm, service_xor, launch if dma else scan))

    def scan():
        host("scan", s.scan_ns, retire)

    def reclaim():
        require(callbacks == finished+1 and not c.running_device, "premature reclaim")
        host("release", d["unmap"]+d["other"], scan)

    def callback():
        nonlocal callbacks
        callbacks += 1
        if sleep:
            c.at(c.now+s.dispatch_ns, "resume", lambda: host("switch", s.switch_ns, reclaim))
        else:
            reclaim()

    def interrupt():
        require(c.running_device, "missing DMA")
        c.running_device = False
        service["irq_callback"] += d["irq_callback"]
        c.submit("completion", "irq", lambda: Slice(d["irq_callback"], d["irq_callback"], callback))

    def launch():
        nonlocal budget, stall_total
        require(not c.running_device and callbacks == finished, "QD1")
        c.running_device = True
        if sleep:
            budget = 0
            # A fixed prefix of each otherwise usable interval is spent on
            # memory stalls. Same engine time, no double charge to the producer.
            if stall:
                stall_total += stall
                c.submit("stall", "deferred", lambda: Slice(stall, 0, lambda: None))
            c.at(c.now+d["device"], "dma", interrupt)
        else:
            # One uninterrupted poll. Engine time passes on the same clock.
            host("poll", d["device"], interrupt)

    issue()
    read()
    windows = {}
    for ms in (50, 500, 1000):
        c.run(ms*M)
        require(not c.stopped and c.busy+c.totals["idle"] == c.now, "window")
        gaps = [b-a for a,b in zip([0]+reader, reader)]
        stalled = c.device-c.overlap if sleep else 0
        windows[str(ms)] = dict(units=len(reader), app_ns=c.app, device_ns=c.device,
                                overlap_ns=c.overlap, retired=finished,
                                host_ns=c.busy-c.app-stalled, reader_stall_ns=stalled, idle_ns=c.totals["idle"],
                                p95_ns=sorted(gaps)[(95*len(gaps)-1)//100] if gaps else None)
    while c.events:
        c.run(c.events[0][0])
        require(not c.stopped, "event limit")
    n = count if dma else 0
    require(not c.running_device and not c.ready and not c.current and finished == count
            and callbacks == n and "returned" in end and c.device == n*d["device"]
            and c.overlap == (c.device-stall_total if sleep else 0)
            and c.app == len(reader)*READER and sum(service.values())+c.app+stall_total == c.busy
            and c.busy+c.totals["idle"] == c.now, "drain")
    if dma:
        for name in ("prepare", "release"):
            del service[name]
        for name in ("map", "prep", "submit", "unmap", "other"):
            service[name] = n*d[name]
        require(sum(service.values()) == c.busy-c.app-stall_total, "phase balance")
    return dict(arm=arm, windows=windows, body_ns=end["body"], returned_ns=end["returned"],
                reader_at_body=end["reader_at_body"], cpu_ns=dict(service), host_ns=c.busy-c.app-stall_total,
                reader_stall_ns=stall_total, reader_service_ns=c.app,
                engine_ns=c.device, overlap_ns=c.overlap, callbacks=callbacks, irqs=n,
                maps=4*n, unmaps=4*n, wake_pairs=n if sleep else 0,
                dispatch_delay_ns=n*s.dispatch_ns if sleep else 0,
                drain_end_ns=c.now, idle_ns=c.totals["idle"])


def report():
    # Coordinates inherited from the old envelope plus independent stress points.
    # Cache identical arms within a scenario sweep. No reading of validation data.
    points = observations()
    axes = {
        "ideal_handoff": Scenario(),
        "faster_cpu": Scenario(speed=8),
        "slower_cpu": Scenario(speed=2),
        "runnable_delay": Scenario(dispatch_ns=50_000),
        "context_service": Scenario(switch_ns=10_000),
        "reader_stalls": Scenario(stall_pct=50),
        "pressure": Scenario(pressure_pct=50),
        "completion": Scenario(span_cpu_pct=40),
        "combined": Scenario(pressure_pct=50, stall_pct=50, dispatch_ns=50_000, switch_ns=10_000),
    }
    cache = {}
    details = {}
    rows = []
    for case, s in axes.items():
        runs = []
        for i, point in enumerate(points):
            arms = {}
            for arm in ("scalar", "do_3", "sleep", "poll"):
                effective = s if arm == "sleep" else replace(s, switch_ns=0, dispatch_ns=0, stall_pct=0)
                if arm in ("scalar", "do_3"):
                    effective = replace(effective, span_cpu_pct=0, pressure_pct=0)
                if arm != "do_3":
                    effective = replace(effective, speed=1)
                key = (i, arm, effective)
                if key not in cache:
                    cache[key] = simulate(point, arm, effective)
                arms[arm] = cache[key]
            runs.append(arms)
        if case == "combined":
            details[case] = runs
        def delta(arm, ref):
            def units(r):
                return r["windows"]["500"]["units"]
            return median(100*(units(t[arm])-units(t[ref]))/units(t[ref]) for t in runs)
        rows.append(dict(case=case, assumptions=asdict(s),
                         sleep_vs_scalar_pct=delta("sleep", "scalar"),
                         sleep_vs_do3_pct=delta("sleep", "do_3"),
                         poll_vs_do3_pct=delta("poll", "do_3"),
                         sleep_body_ns=median(t["sleep"]["body_ns"] for t in runs),
                         sleep_host_ns=median(t["sleep"]["host_ns"] for t in runs),
                         break_even_xor_ns=median(
                             (t["sleep"]["host_ns"]+t["sleep"]["reader_stall_ns"]-s.tail_ns)/2048-s.restore_ns-s.scan_ns
                             for t in runs),
                         sleep_units=median(t["sleep"]["windows"]["500"]["units"] for t in runs)))
    return dict(schema="mem03-handoff-v1", source_kind="counterfactual", fit_allowed=False,
                promotion=False, page_B=4096, operations=2048, reader_unit_B=UNIT, reader_ns=READER,
                points=len(points), rows=rows, combined_by_input=details["combined"])
