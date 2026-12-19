"""Bounded liveness checks, explicit race injection and negative controls."""
from itertools import product
import json

from campaign import PROFILES, run
from edma import Controller, PCI_ERR, Violation, check
from irq import Route


def settle(c, hook=None, *, allow_pending=False):
    """Stop only after 64 further microseconds of continuous inactivity."""
    for _ in range(64):
        times = [t for t in (c.route.next_us(), c.deadline) if t is not None]
        if not times:
            break
        c.now = min(times)
        c.expire()
        if c.route.next_us() == c.now and c.route.consume(c.now):
            c.irq(hook)
        c.verify()
    else:
        raise Violation("IRQ horizon")
    c.verify()
    if allow_pending and not c.quiet():
        return
    check(c.quiet(), "pending without wakeup")
    c.now += 64
    c.expire()
    check(c.quiet(), "delayed wakeup")


def race(kind, profile, phase, same, lag, blocked, preserve=True, *, allow_pending=False):
    c = Controller(kind, *PROFILES[profile], preserve_late=preserve)
    c.route = Route(kind, line_lag_us=lag, orion_lag_us=lag)
    second = 0 if same else len(c.ports) - 1
    if blocked:
        c.route.mask(0)
    c.issue(0, 0)
    c.issue(second, 1)
    c.post(0, 0)
    if blocked:
        # Keep the source pending even if the HC timer expires during masking.
        c.now = 300
        c.expire()
        check(c.route.next_us() is None, "masked action")
        c.route.unmask(c.now)
    injected = False

    def inject(point, ctrl, p):
        nonlocal injected
        if not injected and point == phase:
            injected = True
            ctrl.post(second, 1)

    settle(c, inject, allow_pending=allow_pending)
    if allow_pending and not c.quiet():
        check(injected and c.retired == {1} and not c.failed, "wrong stranded generation")
        return c
    check(injected and c.retired == {1, 2} and not c.failed, "missing generation")
    return c


def error_recovery(kind, profile, phase, bus):
    c = Controller(kind, *PROFILES[profile])
    for p in (0, 1):
        for tag in range(3):
            c.issue(p, tag, write=True)
    c.post(0, 0)
    c.post(1, 1)
    late_id = c.ports[0].tags[2].ident
    if bus:
        c.main |= PCI_ERR
        c._line()
    injected = False

    def inject(point, ctrl, p):
        nonlocal injected
        if not injected and point == phase and not bus:
            injected = True
            ctrl.post(0, 1, ok=False)

    for _ in range(10):
        deadlines = [x for x in (c.route.next_us(), c.deadline) if x is not None]
        check(deadlines, "error not signalled")
        c.now = min(deadlines)
        c.expire()
        if c.route.next_us() == c.now and c.route.consume(c.now):
            c.irq(inject)
        c.verify()
        if c.errors:
            break
    check(c.errors == (4 if bus else 1), "error scope")
    if bus:
        check(c.failed == set(range(1, 7)), "PCI fault not isolated")
    else:
        check(injected and c.failed == {2, 3}, "error reported as success")
        for tag in (0, 2):
            c.post(1, tag)
    c.now += 12
    c.expire()
    for p, port in enumerate(c.ports):
        if port.mode == "frozen":
            c.recover(p)
    c.issue(0, 2)
    try:
        c.post(0, 2, ident=late_id)
    except Violation as exc:
        check(str(exc) == "stale tag", "stale response")
    else:
        raise Violation("old generation reused")
    c.post(0, 2)
    settle(c)
    check(c.retired == set(range(1, 8)) and 7 not in c.failed, "recovery failed")
    return c


def controls():
    def expect(name, reason, action):
        try:
            action()
        except Violation as e:
            check(str(e) == reason, f"{name}: wrong detector {e}")
            return {"case": name, "detector": str(e)}
        raise Violation(f"{name}: mutant survived")

    c = Controller()
    c.issue(0, 0, write=True)
    c.post(0, 0)
    yield expect("early-tag", "unsafe tag", lambda: c.issue(0, 0))
    yield expect("double-post", "duplicate response", lambda: c.post(0, 0))
    yield expect("early-flush", "admin before drain", lambda: c.admin(0, "flush"))
    c.ports[0].responses[0] = None
    yield expect("lost-response", "CRPB distance", c.verify)
    yield expect("lost-coal-between-main-and-ack", "pending without wakeup",
                 lambda: race("pcie", "B", "main", False, 0, False, False))
    yield expect("sticky-line", "persistent IRQ without progress",
                 lambda: run("pcie", "A", [0], 1, hold_irq=True))
    c = Controller()
    c.issue(0, 0)
    c.fetch(0)
    c.ports[0].fetched.clear()
    yield expect("lost-after-fetch", "lost or duplicate", c.verify)


def report():
    aggregate = []
    for kind, profile in product(("pcie", "soc"), PROFILES):
        cases = [race(kind, profile, *args) for args in
                 product(("main", "ack", "index"), (False, True), (0, 1, 4, 9), (False, True))]
        errors = [error_recovery(kind, profile, phase, False)
                  for phase in ("main", "ack", "index")]
        if kind == "pcie":
            errors.append(error_recovery(kind, profile, None, True))
        aggregate.append(dict(route=kind, profile=profile, races=len(cases),
                              race_success=sum(len(c.retired) for c in cases),
                              peak_exceptions=max(c.route.exceptions for c in cases),
                              error_runs=len(errors), injections=sum(c.errors for c in errors),
                              failed_explicitly=sum(len(c.failed) for c in errors),
                              successful_after_recovery=len(errors)))
    long = []
    for kind in ("pcie", "soc"):
        n = 131072
        ports = 4 if kind == "pcie" else 2
        c, latency, stalls, last = run(kind, "E", [i//64*50 for i in range(n)], 31,
                                       active=ports, mixed=True, mask_until=1000)
        check(c.stops == c.restarts == n//32 and c.flushes == n//64, "barriers")
        check(c.persisted + sum(len(p.dirty) for p in c.ports) ==
              ports * ((n//ports)//3), "unaccounted writes")
        check(all(p.req_in == p.rsp_out == 0 for p in c.ports), "wrap")
        long.append(dict(route=kind, profile="E", ports=ports, ios=n,
                         wraps_per_ring=n//ports//32, flushes=c.flushes, stops=c.stops,
                         persisted=c.persisted, worst_us=max(latency), max_empty=stalls,
                         last_us=last, failed=len(c.failed), quiet=c.quiet()))
    return dict(boundary=aggregate, long=long, rejected=list(controls()))


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
