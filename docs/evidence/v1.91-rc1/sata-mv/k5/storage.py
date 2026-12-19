"""Offline K5 SATA experiments, on the pinned phase-3 controller implementation."""
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
from itertools import product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
sys.path.insert(0, str(LAB / "sim"))

from edma import Controller, check
from irq import Route, orion_snapshot
from progress import PROFILES, settle
from sensitivity import records

PCI, SOC = "pcie_7042", "soc_kirkwood"
PROFILES_SOC = ("r4_unbound", "sata01_empty", "sata01_active")
REFERENCE = "16f0401fae4cf247e626e9d286f1d2ab44a0ad4f"


def historic():
    """Require every published cell, including the failures, to match by byte."""
    rows = list(records())
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    check(stream.getvalue().encode() == (LAB / "sim/sensitivity.tsv").read_bytes(),
          "sensitivity table changed")
    counts = Counter((r["keep_new_count"], r["verdict"]) for r in rows)
    check(counts == {(1, "ok"): 480, (0, "ok"): 448, (0, "pending"): 32},
          "unexpected historical verdicts")
    return dict(preserve_ok=counts[1, "ok"], clear_ok=counts[0, "ok"],
                clear_pending=counts[0, "pending"])


def witness(profile, arrival, preserve, *, lag=0, second=1):
    """Warm 7042, one or two completions. No IRQ polling or artificial rescue."""
    check(arrival in ("none", "before", "between", "after"), "unknown phase")
    check(second in (0, 1, 2, 3), "bad local port")
    c = Controller("pcie", *PROFILES[profile], preserve_late=preserve)
    c.route = Route("pcie", line_lag_us=lag, orion_lag_us=lag)
    log = []

    def snap(where):
        log.append(dict(step=where, at_us=c.now, main=hex(c.main), hc=hex(c.hc),
                        count=c.pending, timer_us=c.deadline, wakeup_us=c.route.next_us(),
                        live=[p.active.bit_count() for p in c.ports],
                        retired=len(c.retired)))

    def late():
        c.post(second, 1, ident=ident)
        snap("response_1")

    def hook(phase, ctrl, port):
        if phase == "index":
            return
        snap(phase)
        if c.callbacks:
            return
        if (phase, arrival) in (("main", "between"), ("ack", "after")):
            late()

    initial = c.issue(0, 0)
    if arrival != "none":
        ident = c.issue(second, 1)
    c.post(0, 0, ident=initial)
    snap("response_0")
    if arrival == "before":
        late()
    settle(c, hook, allow_pending=True)
    snap("end")
    check(c.issued == 1 + (arrival != "none") and initial in c.retired and not c.failed,
          "first response or issue missing")
    check(c.route.next_us() is None and c.deadline is None and not c.main & c.hw_mask,
          "unconsumed wakeup")
    if not c.quiet():
        check(c.retired == {initial} and c.ports[second].active == 2,
              "wrong stranded request")
    return dict(controller_id=PCI, profile=profile, arrival=arrival,
                port=second if arrival != "none" else None,
                preserve=preserve, lag_us=lag, issued=c.issued,
                retired=len(c.retired), actions=c.route.actions,
                status="success" if c.quiet() else "no_progress", trace=log)


def search():
    # Bound: clean cold cause registers, no independent source or rescue,
    # direct NCQ, fixed initial port, tag 0 then tag 1. No persistence.
    attempts = Counter()
    witnesses = []
    for profile, phase, port in product(PROFILES, ("none", "before", "between", "after"),
                                        range(4)):
        if phase == "none" and port != 0:
            continue
        a, b = [witness(profile, phase, keep, second=port) for keep in (True, False)]
        attempts[a["issued"]] += 1
        check(a["status"] == "success", "preservation did not progress")
        if b["status"] != a["status"]:
            witnesses.append((a, b))
    check(witnesses, "no distinguishing sequence")
    a, b = min(witnesses, key=lambda pair: pair[0]["issued"])
    return dict(controller_id=PCI, one_response_pairs=attempts[1],
                two_response_pairs=attempts[2], distinct_progress=len(witnesses),
                shortest_responses=a["issued"], preserve=a, clear=b)


def state(c):
    """Include the other controller's pending IRQ, tags and accounting in the check."""
    return (c.main, c.hc, c.last_ack, c.sw_mask, c.deadline, c.pending,
            c.route.next_us(), c.route.actions, c.route.exceptions,
            c.reads, c.writes, c.irq_locks, frozenset(c.retired),
            tuple((p.active, p.req_in, p.req_out, p.rsp_in, p.rsp_out,
                   p.completions) for p in c.ports))


def profile_run(profile, *, rounds=64, reverse_arrival=False):
    """Both controllers post at the same tick, then one Orion snapshot."""
    check(profile in PROFILES_SOC and 0 < rounds <= 4096, "profile or horizon")
    controllers = {PCI: Controller("pcie")}
    devices = {PCI: (0, 1)}
    if profile != "r4_unbound":
        controllers[SOC] = Controller("soc")
        devices[SOC] = (0, 1) if profile == "sata01_active" else ()
    for key, c in controllers.items():
        for i, port in enumerate(c.ports):
            if i not in devices[key]:
                port.mode = "idle"
    sources = {c.route.hwirq: key for key, c in controllers.items()}
    snapshot = ()
    # Sample the bank after both possible propagation delays (2 and 3 us).
    # No per-handler service time is inferred. This is a functional check.
    for i in range(rounds):
        start = 10 * i
        for key in sorted(controllers, reverse=reverse_arrival):
            c = controllers[key]
            c.now = start
            for port in devices[key]:
                tag = i % 31
                ident = c.issue(port, tag)
                c.post(port, tag, ident=ident)
            c.verify()
        sample = start + 3
        mask = sum(1 << bit for bit in sources)
        cause = 0
        for key, c in controllers.items():
            c.now = sample
            due = c.route.next_us()
            if due is not None and due <= sample:
                cause |= 1 << c.route.hwirq
        snapshot = orion_snapshot(cause, mask)
        check(snapshot == ((21, 9) if profile == "sata01_active" else (9,)),
              "wrong Orion snapshot")
        for bit in snapshot:
            key = sources[bit]
            target = controllers[key]
            others = {k: state(v) for k, v in controllers.items() if k != key}
            check(target.route.consume(sample), "missing IRQ delivery")
            check(target.irq() and target.quiet(), "host did not drain")
            target.verify()
            for k, before in others.items():
                check(before == state(controllers[k]), "ACK changed other host")
    hosts = []
    for key, path, ports, bit in ((PCI, "PCIe_INTx", 4, 9), (SOC, "SoC", 2, 21)):
        c = controllers.get(key)
        host = dict(controller_id=key, path=path, ports=ports, orion_hwirq=bit,
                    physical_mapping=None, irq_linux=None, binding="unbound",
                    active_ports=None, ncq_limit=None, sata_count=None, sata_usec=None,
                    metrics=None, missing_reason="physical mapping and Linux vector unobserved")
        if c is None:
            host["missing_reason"] = "unbound controller, no measurements"
        else:
            c.verify()
            check(c.issued == len(c.retired) == len(devices[key])*rounds and
                  not c.failed and c.quiet(), "request conservation")
            if not devices[key]:
                check(not any((c.issued, c.irq_locks, c.route.actions, c.route.exceptions,
                               c.reads, c.writes, c.callbacks, c.issue_locks)),
                      "phantom storage activity")
            host.update(binding="bound", active_ports=list(devices[key]),
                        ncq_limit=31 if devices[key] else None, sata_count=0, sata_usec=0,
                        metrics=dict(issued=c.issued, retired=len(c.retired),
                                     actions=c.route.actions, reads=c.reads, writes=c.writes,
                                     per_port=[dict(port=p, completed=c.ports[p].completions)
                                               for p in devices[key]]))
            if not devices[key]:
                host["missing_reason"] += ", no drive to negotiate NCQ"
        hosts.append(host)
    return dict(profile=profile, rounds=rounds, snapshots=rounds,
                order=list(snapshot), hosts=hosts)


def report():
    files = ("sim/irq.py", "sim/edma.py", "sim/progress.py", "sim/campaign.py",
             "sim/sensitivity.py", "sim/sensitivity.tsv", "performance/study.py",
             "replay.py", "k5/storage.py")
    return dict(schema_version="sata-k5-local-v1", source_kind="simulated",
                reference=REFERENCE, units=dict(time="us", io="requests", mmio="accesses"),
                sources={p: sha256((LAB/p).read_bytes()).hexdigest() for p in files},
                historic=historic(), search=search(),
                controls=[witness(profile, phase, keep, lag=lag)
                          for profile, phase, keep, lag in (
                              ("A", "between", False, 0), ("B", "none", False, 0),
                              ("B", "after", False, 0), ("B", "between", False, 4))],
                profiles=[profile_run(p) for p in PROFILES_SOC])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
