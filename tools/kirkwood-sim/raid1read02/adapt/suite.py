# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed mechanical sensitivities and separate transfer controls."""
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from raid1read.mech.model import M

from .model import Scenario, Replay

NATIVE = ("REF", "GLOBAL512", "GLOBAL1024")
CORE = ("STREAM", "RATE", "DEVICE", "PRESSURE", "HYBRID")
BASIC = ("COOP4", "COOP8", *CORE)
ABLATE = ("NO_PROBE", "NO_HYST", "NO_COOP")
RELEASE = (1250, 8*M, 8*M, 1, 0)
CUT = (500, 512, 4*M, 0, 1)


def experiment():
    base = Scenario()
    yield "central", base, (*BASIC, "SINGLE4", "SINGLE8", "SEQUENTIAL", *ABLATE)
    for name, changes in (
        ("short", dict(size=24*M)), ("stop13", dict(stop=13*M)),
        ("stop20", dict(stop=20*M)), ("seek40", dict(seek_at=40*M)),
        ("slow", dict(reader=13)), ("cpu", dict(cpu_us_MiB=17000)),
        ("capped", dict(demand=M)), ("asymmetric", dict(rates=(80, 40))),
        ("fragmented", dict(extent=4*M, gap=4*M)), ("zone", dict(zone_pct=60)),
        ("outage", dict(outage_ms=250)), ("probe", dict(probe=True)),
        ("priority", dict(probe=True, priority=True)),
        ("wide", dict(max_command=M)),
        ("three", dict(rates=(80, 80, 80))),
        ("four", dict(rates=(80, 80, 80, 80))),
        ("burst", dict(pause_ms=50)),
    ):
        extra = ABLATE if name in ("burst", "wide") else ()
        yield name, replace(base, **changes), (*BASIC, *extra)
    twins = replace(base, second=32*M)
    yield "two", twins, (*BASIC, "PIN", "BATCH", "PIN512")
    yield "two_slow", replace(twins, rates=(80, 20)), ("HYBRID", "PIN", "BATCH", "PIN512")
    ssd = replace(base, rates=(240, 240), seek_ms=0, rotation_ms=0, ssd=True)
    yield "ssd", ssd, BASIC
    yield "ssd_misclassified", replace(ssd, ssd=False), ("HYBRID", "DEVICE")
    yield "ssd_two", replace(ssd, second=32*M), ("COOP8", "HYBRID", "PIN", "PIN512")
    for ms in (16, 64, 128):
        yield f"time{ms}", replace(base, target_ms=ms), ("RATE", "HYBRID")
    for cap in (4, 8, 16, 32):
        yield f"budget{cap}", replace(base, budget=cap*M, target_ms=256, stop=90*M), (
            "RATE", "HYBRID", "COOP8")
    for name, changes in (
        ("cut", (CUT, RELEASE)),
        ("limit", ((500, M, 8*M, 1, 0), RELEASE)),
        ("deny", ((500, 8*M, 8*M, 0, 0), RELEASE)),
        ("pulse", (CUT, (750, 8*M, 8*M, 1, 0), (1000, 512, 4*M, 0, 1), RELEASE)),
    ):
        yield name, replace(base, instructions=changes), ("COOP8", "HYBRID")
    yield "superseded", replace(base, reader=13, instructions=(CUT, (750, 8*M, 8*M, 1, 0))), (
        "COOP8", "HYBRID")
    yield "pool", replace(twins, instructions=((750, 8192, 4*M, 1, 0), RELEASE)), (
        "COOP8", "HYBRID", "PIN", "PIN512")
    for i, (rates, cost) in enumerate((((72, 72), 7), ((94, 61), 13), ((110, 82), 16)), 1):
        yield f"transfer{i}", replace(base, size=320*M, rates=rates, reader=106,
                                      seek_ms=cost-4), (*BASIC, *ABLATE)


def objections(a, ref):
    """All limits before comparison. Percentages applied to equal useful doses."""
    failed = []
    if 11 * a["end_ns"] > 10 * ref["end_ns"]:
        failed.append("gain")
    if 10 * a["cpu_ns"] > 11 * ref["cpu_ns"]:
        failed.append("cpu")
    if a["first_us"] > ref["first_us"] + 20000:
        failed.append("start")
    for k in ("p95_us", "max_us", "second_p95_ns", "probe_p95_ns"):
        if ref[k] and 4 * a[k] > 5 * ref[k]:
            failed.append(k)
    return failed


def suite():
    rows, labels, views, summary = [], {}, {}, {}
    defaults = asdict(Scenario())
    columns = None
    for name, case, policies in experiment():
        labels[name] = {k: v for k, v in asdict(case).items() if v != defaults[k]}
        family = {}
        for p in (*NATIVE, *policies):
            trial = Replay(p, case)
            out = trial.run()
            if columns is None:
                columns = list(out)
            family[p] = out
            if (name, p) in (("central", "HYBRID"), ("burst", "HYBRID"),
                             ("cut", "HYBRID"), ("seek40", "HYBRID"),
                             ("two", "PIN"), ("superseded", "COOP8")):
                views[name + "/" + p] = [r.levels for r in trial.readers]
        best = min(NATIVE, key=lambda p: family[p]["end_ns"])
        summary[name] = best
        for p, out in family.items():
            fails = None if p in NATIVE else objections(out, family[best])
            rows.append([name, p, [out[k] for k in columns], fails])
    return dict(campaign="RAID1-READ-02", scope="hypothetical temporal model only",
                freeze={f: sha256(Path(__file__).with_name(f).read_bytes()).hexdigest()
                        for f in ("PLAN.md", "CHECK.md", "AFFINITY.md")},
                defaults=defaults, changes=labels, fastest_native=summary,
                columns=columns, rows=rows, levels=views)
