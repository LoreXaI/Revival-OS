# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-08. Conditional open-loop replay of MD offers against SIM-07 service chains."""

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import pairwise
from math import ceil

from sim07.model import COST, DISK, MIB, Case, Engine, stages
from sim07.storage import storage_chain
from transfer96.receiver import simulate as receiver

from .governor import simulate

PHASES = (0, 250000, 500000, 750000)
MD_MIB = 224
SMB_MIB = 49
S = 1000000
DEPTH = 31
CAPACITY = 64
ARMS = ("native", "even", "proportional", "budget", "budget40")


@dataclass(frozen=True)
class Load:
    phase_us: int = 0
    steady: bool = False
    read_kib: int = 1024
    offer_mib_s: int = 0  # closed loop if zero
    heavy: bool = True
    disk: bool = False
    mixed: bool = False
    scan_kib: int = 0
    evicted: bool = False
    ack_hold: bool = False
    detached: bool = False
    per_mib: int = 0  # extra CPU (us)
    per_read: int = 0
    per_wake: int = 0
    per_batch: int = 0
    per_state: int = 0


@lru_cache(maxsize=16)
def releases(arm, steady=False):
    """Offer times and inferred timer wakeups attached to the next release."""
    if arm == "off":
        return (), {}
    if arm == "even":
        native, _ = releases("native", steady)
        return tuple(
            native[0] + round(i * (native[-1] - native[0]) / (len(native) - 1))
            for i in range(len(native))
        ), {}
    gov = simulate(
        cap=40 if arm == "budget40" else 32,
        capacity=CAPACITY,
        depth=DEPTH,
        variant="budget" if arm == "budget40" else arm,
        size=2048 if steady else MD_MIB,
    )
    origin = 35 * S if steady else 0
    start = bisect_right(gov["events"], origin - 1, key=lambda row: row[0])
    events = gov["events"][start : start + MD_MIB * 16]
    if any(n != 64 for _, _, n in events) or len(events) != MD_MIB * 16:
        raise ValueError("unexpected MD geometry")
    return tuple(t - origin for t, _, _ in events), Counter(
        issued // 64 - start
        for _, until, _, issued in gov["suspensions"]
        if until >= origin and start <= issued // 64 < start + len(events)
    )


@lru_cache(maxsize=1)
def ack_delay():
    """Additional receiver delay only. Neither replacing SIM-07 prices nor adding wire time twice."""
    first, held = (
        receiver(credit=32, ring=128, hold_ns=h, ack_ns=20000) for h in (0, 960000)
    )
    if first["first_drop"] or held["first_drop"]:
        raise ValueError("loss-free control required")
    return round((held["completion_ns"] - first["completion_ns"]) / 1000)


def maintenance(engine, c, arm, done):
    """Unidirectional. Admitted work can lag the intended schedule under shared contention."""
    offers, wakes = releases(arm, c.steady)
    sinks = []
    state = Counter()
    if not offers:
        done()
        return sinks, state
    price = DISK("raid1-check")["background"]
    block = round(price["block_cpu_us"] / 16)
    irq = round(price["block_irq_us"] / 16)
    us = round((9000 if c.heavy else price["cpu_us"]) / 16)

    def operation(index):
        if c.detached:
            yield "delay", ceil(S / (CAPACITY * 16))
            return
        yield "task", c.per_wake * wakes.get(index, 0)
        yield "sata", ceil(S / (CAPACITY * 16))
        yield "dma", round(price["dma_us"] / 16)
        yield "irq", irq
        yield "deferred", block - irq
        yield "task", us - block

    def retire():
        sinks.append(engine.now)
        if len(sinks) == len(offers):
            done()
        elif state["started"] < state["due"]:
            start()

    def start():
        index = state["started"]
        state["started"] += 1
        state["lag"] = max(state["lag"], engine.now - offers[index])
        engine.launch("md", operation(index), retire)

    def offer():
        state["due"] += 1
        if state["started"] - len(sinks) < DEPTH:
            start()
        state["peak_backlog"] = max(
            state["peak_backlog"], state["due"] - state["started"]
        )

    for t in offers:
        engine.later(t, "md", offer)
    return sinks, state


def p95(values):
    return sorted(values)[ceil(len(values) * 0.95) - 1]


def run(arm, c=Load()):
    if c.read_kib not in (256, 512, 1024, 2048, 4096, 8192) or c.scan_kib not in (
        0,
        128,
        256,
    ):
        raise ValueError("read geometry")
    if c.ack_hold and c.read_kib != 1024:
        raise ValueError("ACK perturbation restricted to SMB1")
    e = Engine()
    t0 = c.phase_us
    # Finite work. Latencies of paced peers include any backlog since scheduled arrival.
    latencies = {}
    smb = []
    preparation = []
    pending = {"md", "smb"}
    if c.mixed:
        pending.update(("nfs", "http"))
    if c.scan_kib:
        pending.update(("scan", "rival"))

    def finish(name):
        pending.remove(name)
        if not pending:
            e.stop()

    md, state = maintenance(e, c, arm, lambda: finish("md"))

    def primary():
        dose = SMB_MIB * MIB
        unit = c.read_kib * 1024
        profile = Case("smb1" if unit <= MIB else "smb8")
        block = DISK("raid1" if c.disk else "ram")["read"]
        for index, previous in enumerate(range(0, dose, unit), 1):
            n = min(unit, dose - previous)
            if c.offer_mib_s:
                due = t0 + round(previous * S / (c.offer_mib_s * MIB))
                yield "delay", max(0, due - e.now)
            prep_start = e.now
            base_md = e.cpu_done["md", "task"]
            net = COST(profile.primary, n)
            held = c.ack_hold and index % 7 == 0
            yield "task", c.per_read + round(n * c.per_mib / MIB)
            chain = stages(
                profile, replace(net, tcp_us=0) if held else net, block, n, 0, 0
            )
            for kind, us in chain:
                if kind == "GE0tx":
                    if len(preparation) < index:
                        preparation.append(
                            (e.now - prep_start, e.cpu_done["md", "task"] - base_md)
                        )
                    yield "task", c.per_batch
                if kind == "cesa":
                    yield "task", c.per_state
                yield kind, us
                if kind == "cesa":
                    yield "task", c.per_state
            if held:
                yield "delay", ack_delay()
                yield "deferred", round(net.tcp_us)
            smb.append((e.now, previous + n))

    def peer(name):
        latencies[name] = []
        network = name in ("nfs", "http")
        if network:
            size, count, period = (
                (65536, 512, 7812.5) if name == "nfs" else (16384, 80, 50000)
            )
            profile = Case("nfs" if name == "nfs" else "tx")
            net = COST(profile.primary, size)
            if name == "http":
                net = replace(net, worker_us=500)
        elif name == "rival":
            count, period = 24, 150000
        else:
            count, period = 128, 0
        for i in range(count):
            due = t0 + round(i * period) if period else e.now
            yield "delay", max(0, due - e.now)
            if network:
                yield from stages(profile, net, DISK("ram")["read"], size, 0, 0)
            elif name == "rival":
                if c.evicted:
                    yield from storage_chain(DISK("raid1")["read"], 1)
                yield "task", 1000
            else:
                for _ in range(1024 // c.scan_kib):
                    yield "task", 50
                    yield from storage_chain(DISK("raid1")["read"], c.scan_kib / 1024)
            latencies[name].append(e.now - due)

    for name in sorted(pending - {"md"}):
        chain = primary() if name == "smb" else peer(name)
        e.later(t0, name, lambda k=name, g=chain: e.launch(k, g, lambda: finish(k)))
    cpu = e.run()
    if (
        pending
        or smb[-1][1] != SMB_MIB * MIB
        or len(md) != len(releases(arm, c.steady)[0])
    ):
        raise RuntimeError("undrained work")
    gaps = [b - a for a, b in pairwise([t0] + [t for t, _ in smb])]
    total = sum(cpu.values())
    stats = {
        "joint_us": e.now,
        "cpu_us": total,
        "md_us": md[-1] if md else 0,
        "md_cpu_us": sum(v for (name, _), v in cpu.items() if name == "md"),
        "md4_kib": 64 * (bisect_right(md, t0 + 4 * S) - bisect_right(md, t0)),
        "lag_us": state["lag"],
        "backlog": state["peak_backlog"],
        "first_us": gaps[0],
        "max_us": max(gaps),
        "p95_us": p95(gaps),
        "smb_us": smb[-1][0] - t0,
        "smb4_kib": max((n // 1024 for t, n in smb if t <= t0 + 4 * S), default=0),
        "smb_cpu_us": sum(v for (name, _), v in cpu.items() if name == "smb"),
        "irq_us": sum(v for (_, k), v in cpu.items() if k == "irq"),
        "soft_us": sum(v for (_, k), v in cpu.items() if k in ("deferred", "napi")),
        "smb_wait_us": e.wait["smb", "task"],
        "prep_max_us": max(x[0] for x in preparation),
        "md_during_prep_peak_us": max(x[1] for x in preparation),
    }
    for name, times in latencies.items():
        stats[name + "_p95_us"] = p95(times)
        stats[name + "_max_us"] = max(times)
    return stats, gaps


def verdict(ref, alt):
    if not (ref["md_us"] and alt["md_us"]):
        raise ValueError("two completed checks required")
    rate = ref["md_us"] / alt["md_us"]
    pause = alt["max_us"] / ref["max_us"]
    joint = alt["joint_us"] / ref["joint_us"]
    return (
        pause <= 0.90
        and alt["md4_kib"] >= 0.95 * ref["md4_kib"]
        and 0.95 <= rate <= 1.05
        and joint <= 1.02,
        rate >= 1.10 and pause <= 1.02 and ref["smb_us"] / alt["smb_us"] >= 0.98,
        joint <= 0.98,
        alt["cpu_us"] <= 0.98 * ref["cpu_us"],
    )


def span(values):
    v = list(values)
    return [min(v), max(v)]


def compare(rows):
    by_arm = {}
    for arm in ARMS:
        tests = [verdict(row["native"], row[arm]) for row in rows]
        fields = {k: span(r[arm][k] for r in rows) for k in rows[0][arm]}
        fields.update(
            pause_pct=span(
                round(100 * (r[arm]["max_us"] / r["native"]["max_us"] - 1), 2)
                for r in rows
            ),
            ABCD=[sum(t) for t in zip(*tests, strict=True)],
        )
        by_arm[arm] = fields
    return by_arm


def interaction(baseline, pulse, without, with_ack):
    """Same ordinal cross-differences, plus independent maxima (different estimand)."""

    def cross(a, b, c, d):
        return b - a - (d - c)

    deltas = [cross(*v) for v in zip(baseline, pulse, without, with_ack, strict=True)]
    return {
        "ordinal_us": span(deltas),
        "at_7n_us": span(deltas[6::7]),
        "maximum_us": cross(*map(max, (baseline, pulse, without, with_ack))),
        "dose_us": sum(deltas),
    }


def report():
    profiles = {
        "ram": Load(heavy=False),
        "pressure": Load(),
        "storage": Load(disk=True),
        "mixed": Load(mixed=True),
        "smb8": Load(read_kib=8192),
    }
    matrix = {}
    ack = []
    cost_refs = {}
    without = run("off")[1]
    with_ack = run("off", Load(ack_hold=True))[1]
    for name, c in profiles.items():
        rows = []
        for t in PHASES:
            scenario = replace(c, phase_us=t)
            runs = {a: run(a, scenario) for a in ARMS}
            rows.append({a: v[0] for a, v in runs.items()})
            if name == "pressure":
                if t == 0:
                    cost_refs = rows[-1]
                pulse = run("native", replace(scenario, ack_hold=True))
                if pulse[0]["cpu_us"] != runs["native"][0]["cpu_us"]:
                    raise ValueError("unbalanced ACK price")
                ack.append(interaction(runs["native"][1], pulse[1], without, with_ack))
        matrix[name] = compare(rows)

    late = (137000, 583000)
    holdout = {}
    for name in ("pressure", "mixed"):
        holdout[name] = compare(
            [
                {
                    a: run(a, replace(profiles[name], steady=True, phase_us=t))[0]
                    for a in ARMS
                }
                for t in late
            ]
        )

    negative = {arm: run(arm, Load(detached=True))[1] for arm in ("native", "budget")}
    if not all(gaps == without for gaps in negative.values()):
        raise ValueError("contact without shared resources")

    geometry = {}
    for kib in (256, 512, 1024, 2048, 4096, 8192):
        c = Load(phase_us=375000, read_kib=kib, offer_mib_s=8)
        pair = [run("native", replace(c, per_read=v))[0] for v in (0, 2000)]
        geometry[str(kib)] = {
            k: [r[k] for r in pair]
            for k in ("smb_cpu_us", "max_us", "first_us", "smb_us", "smb4_kib")
        }

    costs = {}
    for arm in ("native", "budget"):
        rows = {}
        for field, amount in (
            ("per_mib", 1000),
            ("per_read", 2000),
            ("per_wake", 100),
            ("per_batch", 10),
            ("per_state", 100),
        ):
            alt = run(arm, Load(**{field: amount}))[0]
            rows[field] = [
                alt[k] - cost_refs[arm][k] for k in ("cpu_us", "max_us", "joint_us")
            ]
        costs[arm] = rows

    storage = {}
    for arm in ("off", "native", "budget"):
        storage[arm] = {}
        for miss in (False, True):
            rows = [run(arm, Load(scan_kib=k, evicted=miss))[0] for k in (128, 256)]
            storage[arm]["cold" if miss else "hot"] = {
                k: [r[k] for r in rows]
                for k in (
                    "cpu_us",
                    "joint_us",
                    "md_us",
                    "md4_kib",
                    "max_us",
                    "smb_us",
                    "scan_p95_us",
                    "rival_p95_us",
                    "lag_us",
                    "backlog",
                )
            }
    return {
        "phase_us": list(PHASES),
        "matrix": matrix,
        "late_phase_us": list(late),
        "holdout": holdout,
        "geometry": geometry,
        "costs": costs,
        "storage": storage,
        "ack": {"delay_us": ack_delay(), "phases": ack},
        "detached_max_us": max(without),
        "fit_allowed": False,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(report(), sort_keys=True, separators=(",", ":")))
