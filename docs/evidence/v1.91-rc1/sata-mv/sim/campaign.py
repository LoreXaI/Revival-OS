"""Finite discrete-event workload. No device, wall clock, network or trace inputs."""
import argparse
import csv
from collections import deque
from heapq import heappop, heappush
from pathlib import Path
import sys

from edma import Controller, check
from irq import Route

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
from study import PROFILES, percentiles, scenarios


def run(kind, profile, arrivals, depth, *, active=2, service=40, mixed=False,
        lag=0, mask_until=0, hold_irq=False, verify=False):
    """Submit in order per port, vary device service independently of the policy."""
    n = len(arrivals)
    c = Controller(kind, *PROFILES[profile])
    c.route = Route(kind, line_lag_us=lag, orion_lag_us=lag)
    check(n and 0 < active <= len(c.ports) and 1 <= depth <= 31, "geometry")
    check(arrivals[0] >= 0 and arrivals == sorted(arrivals) and service > 0, "workload")
    if mask_until:
        c.route.mask(0)
    waiting = [deque() for _ in range(active)]
    ordinal = [0] * active
    admitted = []
    scheduled = []
    by_port = [0] * active
    done_ids = [set() for _ in range(active)]
    event_count = submitted = 0
    delivery = []
    last_completion = [0] * active
    stalls = max_stalls = 0
    # Finite watchdog independent of simulated time, including masked periods.
    while True:
        candidates = [t for t in (arrivals[submitted] if submitted < n else None,
                                  scheduled[0][0] if scheduled else None, c.deadline,
                                  c.route.next_us(), mask_until or None) if t is not None]
        if not candidates:
            break
        t = min(candidates)
        check(t >= c.now, "non-monotone clock")
        c.now = t
        event_count += 1
        check(event_count <= n * (20 + lag) + 128, "horizon")
        if t == mask_until and mask_until:
            c.route.unmask(t)
            mask_until = 0
        c.expire()
        # At a tie, the timer fires first. Responses visible before CPU entry
        # can still be collected by the same handler.
        while scheduled and scheduled[0][0] == t:
            _, p, tag, ident = heappop(scheduled)
            if tag < 0:
                c.finish_admin(p)
            else:
                c.post(p, tag, ident=ident)
        if c.route.next_us() == t:
            before = len(c.retired)
            if c.route.consume(t):
                if not hold_irq:
                    c.irq()
                else:
                    c.irq_locks += 1
            if len(c.retired) > before:
                stalls = 0
                for p, port in enumerate(c.ports[:active]):
                    for ident in list(done_ids[p]):
                        if ident in c.retired:
                            done_ids[p].remove(ident)
                            delivery.append(t - admitted[ident-1])
                            last_completion[p] = t
            else:
                stalls += 1
                max_stalls = max(max_stalls, stalls)
                check(stalls <= 32, "persistent IRQ without progress")
        while submitted < n and arrivals[submitted] == t:
            p = submitted % active
            ordinal[p] += 1
            seq = ordinal[p]
            if mixed and seq % 32 == 0:
                waiting[p].append(("flush" if seq % 64 == 0 else "smart", t, seq))
            waiting[p].append(("data", t, seq))
            submitted += 1
        for p, queue in enumerate(waiting):
            port = c.ports[p]
            while queue and port.mode in ("ncq", "idle"):
                op, arrival, seq = queue[0]
                if op != "data":
                    if port.active:
                        break
                    c.admin(p, op)
                    heappush(scheduled, (t + 75, p, -1, 0))
                else:
                    if len(port.tags) >= depth:
                        break
                    tag = next(i for i in range(31) if i not in port.tags)
                    ident = c.issue(p, tag, write=mixed and seq % 3 == 0)
                    by_port[p] += 1
                    admitted.append(arrival)
                    done_ids[p].add(ident)
                    # In the mixed run, variable service permits NCQ reordering.
                    duration = service + (seq * 37 % 97 if mixed else 0)
                    heappush(scheduled, (t + duration, p, tag, ident))
                queue.popleft()
        if verify:
            c.verify()
    c.verify()
    check(c.quiet() and not scheduled and not any(waiting), "pending without wakeup")
    check(c.issued == n == len(c.retired) == len(delivery) and not c.failed, "missing I/O")
    check(by_port == [p.completions for p in c.ports[:active]], "missing port")
    check(not any(done_ids), "client did not receive all completions")
    check(len(c.wait) == n == sum(c.batch), "incomplete batches")
    return c, delivery, max_stalls, last_completion


def metrics(kind, profile, name, arrivals, depth, **opts):
    c, latency, max_stalls, last = run(kind, profile, arrivals, depth, **opts)
    n = c.issued
    # Sensitivity only. Service time does not feed back into the event clock.
    proxy = [1000 + 300*r + 200*w + 500*k for r, w, k in c.work]
    return dict(model="edma-v1", route=kind, workload=name, ios=n, bytes_io=131072,
                ports=len(last), ncq_limit=depth, profile=profile, count=c.count,
                usecs=PROFILES[profile][1], propagation_us=c.route.delay_us(),
                lag_us=opts.get("lag", 0), service_base_us=opts.get("service", 40),
                mixed=int(opts.get("mixed", False)), input_span_us=arrivals[-1]-arrivals[0],
                end_us=c.now, good=len(c.retired), failed=len(c.failed),
                per_port="/".join(str(p.completions) for p in c.ports[:len(last)]),
                last_us="/".join(map(str, last)), active_peak=max(c.depth),
                mean_issue_depth=round(sum(c.depth)/n, 5), irq_actions=c.irq_locks,
                cpu_entries=c.route.exceptions, handled=c.callbacks, max_empty=max_stalls,
                io_per_action=round(n/c.irq_locks, 6), irq_gib=round(8192*c.irq_locks/n, 5),
                mmio_r=c.reads, mmio_w=c.writes, mmio_io=round((c.reads+c.writes)/n, 6),
                admin_locks=c.admin_locks, lock_io=round((c.issue_locks+c.irq_locks+c.admin_locks)/n, 6),
                max_mmio_callback=max(r+w for r,w,k in c.work), peak_batch=max(c.batch),
                edma_stops=c.stops, edma_restarts=c.restarts, flush=c.flushes,
                irqoff_proxy_sum_ns=sum(proxy), irqoff_proxy_max_ns=max(proxy),
                **percentiles("arrival", latency, "us"), **percentiles("ncq", c.latency, "us"),
                **percentiles("notify", c.wait, "us"), anomaly="none")


def rows():
    for kind in ("pcie", "soc"):
        for name, arrivals in scenarios(7072, 31_250_000):
            for depth in (1, 4, 31):
                for profile in PROFILES:
                    yield metrics(kind, profile, name, arrivals, depth)
        for depth in (1, 4, 31):
            for lag in (0, 7):
                for profile in PROFILES:
                    yield metrics(kind, profile, "admin-burst", [i//16*40 for i in range(1024)],
                                  depth, mixed=True, active=4 if kind == "pcie" else 2, lag=lag)


def output(records):
    first = next(records)
    writer = csv.DictWriter(sys.stdout, fieldnames=first, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerow(first)
    writer.writerows(records)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    output(rows())
