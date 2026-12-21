# SPDX-License-Identifier: GPL-3.0-or-later
"""Evidence domains for TS-419P+, Linux 6.12.119. Run from qk01.

query(**probe("X0D", "dma0", 16384, 2, reader=True))
query(**md("X1D", "check_p", selector="0011-on", diagnostic=True))
report() lists the complete keys. No optional geometry wildcard or cost lookup.
"""
from collections import defaultdict
from copy import deepcopy
import csv
from functools import lru_cache
import gzip
from hashlib import sha256
import json

from mem02.dma import contract
from mem02.dma.replay import KernelTable
from .. import avoidance, check_observed
from ..probe.count.review import validate
from . import native, native_reader, parity
from .parity import require

ROOT = native.ROOT.parent
LEGACY = "qk01/xor-v1/physical.json"
COUNT = "qk01/mem03-xor-turn-v1/qd.json"
READER = "mem03-close/v1/reader.json.gz"
NATIVE = "mem03-close/native-v1/reader.json.gz"
MD = "qk01/mem03-notify-v1/cost-raid.tsv"
CHECK = "qk01/mem03-xor-turn-v1/check.json"


def probe(profile, operation, size_B, qd=1, *, family="v3-count", reader=False):
    """Select a complete measured recipe. Change a field to test a different case."""
    require(type(reader) is bool, "reader flag")
    g = dict(profile=profile, operation=operation, family=family, size_B=size_B,
             qd=qd, cache="unobserved", reader="128KiB-ring8MiB" if reader else "none")
    if family == "v1":
        return dict(**g, reuse=True, src_mod128=64, dst_mod128=64)
    g.update(slots=8, src_offset=0, dst_offset=0)
    if family == "checkp":
        g.update(scan_B=4096, restore_B=4096, layout="restored-P-as-input" if operation == "xor_blocks"
                 else "separate-output")
    return g


def md(profile, operation, *, diagnostic=False, selector="stock"):
    """Healthy three-loop fixture. Verification and idle include their own clocks."""
    return dict(profile=profile, operation=operation, family="md", level=5, members=3,
                member_B=4194304, layout=2, chunk_B=65536, page_B=4096,
                backing="tmpfs-loop", cache="unobserved", reader="none",
                diagnostic=diagnostic, selector=selector, degraded=operation == "reconstruct")


def _row(key, status, reason, source=None, observation=None):
    return dict(query=key, status=status, reason=reason, evidence=source,
                observation=observation, coefficient_ns=None, fit_allowed=False)


def _read(name, digest):
    data = (ROOT/name).read_bytes()
    require(sha256(data).hexdigest() == digest, "evidence drift: " + name)
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


def _probes():
    templates = "mem03-close/v1/kernel-templates.json"
    bench = _read(templates, "b351afec14b5fcb1c724fafc965301460ad4a600c98a4bf39de1c6208fa002b9")
    require(bench["benchmark"] == "do_2" and bench["check_raid5_three_members"] == "do_3",
            "different numbers of XOR inputs")
    yield _row(dict(profile="X1D", operation="template_selection", family="boot",
                    size_B=4096, cache="unobserved", routine="do_2"), "supported",
               "template choice only, no do_3 rate", templates,
               dict(selected=[r["selected"] for r in bench["records"]]))
    # Keep the older QD1 geometry separate even where size and channel coincide.
    for profile in ("X0D", "X1D"):
        table = KernelTable(ROOT/LEGACY, profile)
        for size in contract.SIZES:
            for mode in contract.MODES:
                points = table.cost("xor3", size, mode)
                key = probe(profile, "scalar" if mode == "cpu" else mode, size, family="v1")
                yield _row(key, "supported", "v1 isolated XOR3, reused addresses", LEGACY,
                           dict(ids=[r["id"] for r in points], reps=points[0]["reps"]))

    doc = _read(COUNT, "87422b801f7432a6f114c47c0eea5af48532a1cd2fcfe9252ccb64cb3db68b60")
    rows = [dict(zip(doc["fields"], r, strict=True)) for r in doc["rows"]]
    require(validate(rows) == 48, "pilot and matrix")
    groups = defaultdict(list)
    for x in rows[12:]:
        if x["op"] == "xor3":
            groups[x["mode"], x["size_B"], x["depth"]].append(x)
    for (mode, size, qd), trials in groups.items():
        key = probe("X0D", "scalar" if mode == "cpu" else mode, size, qd)
        yield _row(key, "supported", "isolated XOR3, no reader timing", COUNT,
                   dict(seq=[r["seq"] for r in trials], reps=trials[0]["reps"],
                        wall_ns=[r["end_ns"]-r["start_ns"] for r in trials],
                        waves_both=[r["pending_at_last_return"][2] for r in trials]))

    samples = _read(READER, "827acb5bcb42b37f5561784091ccef4f095bfa4e4ee33f6b1655286bf8cbb926")
    groups.clear()
    for r in parity.report(samples)["rows"]:
        groups[r["arm"], r["size_B"]].append(r)
    for (arm, size), trials in groups.items():
        key = probe("X0D", "scalar" if arm == "cpu" else "dma0", size,
                    2 if arm == "qd2" else 1, reader=True)
        yield _row(key, "supported", "XOR3 with reader, pending callbacks are software depth",
                   READER, dict(ids=[r["id"] for r in trials], reps=16777216//size,
                                wall_ns=[r["xor_wall_ns"] for r in trials],
                                waves_both=[r["waves_both"] for r in trials],
                                reader_B_500ms=[r["reader_bytes_H"] for r in trials]))

    manifest = _read("mem03-close/native-v1/manifest.json",
                     "33f373e749ce30d6be378b0b1cae180e7d2322a90f3742e505a262ac151343e0")
    require(manifest["profile"] == "X0D" and manifest["template"] == "arm4regs",
            "native XOR template")
    data = _read(NATIVE, "dc6edb1a6b63ee10c5952f74b76930b5f19d57c4e7eb1e143ca6a38ee39a2b07")
    result = native_reader.reduce_series(data["records"], data["first_seq"])
    for arm, operation in (("xor_blocks", "xor_blocks"), ("dma0_qd1", "dma0")):
        trials = [r for r in result["rows"] if r["arm"] == arm]
        key = probe("X0D", operation, 4096, family="checkp", reader=True)
        path = "arm4regs do_3, P plus two data inputs" if arm == "xor_blocks" else "DMA0, blocking wait"
        yield _row(key, "supported", path + ", includes restore and scan", NATIVE,
                   dict(ids=[r["id"] for r in trials], reps=2048,
                        wall_ns=[r["wall_ns"] for r in trials],
                        reader_B_500ms=[r["spans"][500]["B"] for r in trials]))
    yield _row(probe("X0D", "dma0", 4096, 2, reader=True), "unmeasured",
               "4 KiB QD2 isolated only, reader series starts at 16 KiB")
    yield _row(probe("X0D", "scalar", 4096, reader=True), "unmeasured",
               "4 KiB reader control uses kernel xor_blocks, not scalar XOR3")


def _array():
    # The historical check and 0011 are separate boots, even for selector OFF.
    hist = native.historical()  # pins cost-raid.tsv
    stages = list(csv.DictReader((ROOT/MD).read_text().splitlines(), delimiter="\t"))
    for d, run in enumerate(hist):
        for i, profile in enumerate(("X0D", "X1D")):
            key = md(profile, "check_p", diagnostic=bool(d))
            yield _row(key, "supported", "check to observed idle, no per-stripe timing", MD,
                       dict(logical_pages=1024, read_sectors_per_member=7808,
                            multi=run["submitted"][i], check_ns=run["check_ns"][i]))
            count = run["submitted"][i]
            yield _row(dict(key, operation="check_p_dma"),
                       "unmeasured" if count is None else "supported" if count else "avoided",
                       "counter off" if count is None else "DMA count during check, no wait duration",
                       MD, dict(multi=count))
            stage, = (r for r in stages if r["profile"] == profile and r["flag"] == run["diagnostics"])
            for part, size, offset in (("full", 393216, 0), ("partial", 4096, 4096)):
                count = stage["multi_"+part]
                key = md(profile, part+"_write", diagnostic=bool(d))
                yield _row(key, "supported" if count else "unmeasured",
                           "multi-source DMA count only" if count else "counter disabled, IRQ cannot replace it",
                           MD, dict(write_B=size, offset_B=offset, multi=int(count) if count else None))

    raw = _read(CHECK, "7cd75e761ea7bfc82a1f5eec6d7d54b38b260e703abe7b4ac1830f774c385207")
    classified = check_observed.pair(raw)
    require(classified["full_contrast"], "unresolved selector contrast")
    for item, obs in zip(classified["stages"], native.native_check(), strict=True):
        key = md("X1D", "check_p", diagnostic=item["diagnostic"],
                 selector="0011-on" if item["cpu_selected"] else "0011-off")
        yield _row(key, "supported", "logical P check still performed, polling unknown", CHECK,
                   dict(logical_pages=1024, read_sectors_per_member=7808, check_ns=obs["check_ns"],
                        multi=item["multi_completed"], bypasses=item["bypasses"]))
        status = {"unknown": "unmeasured", "avoided_by_0011": "avoided", "executed": "supported"}
        yield _row(dict(key, operation="check_p_dma"), status[item["dma_check"]],
                   item["dma_check"], CHECK, dict(multi=item["multi_completed"]))

    for profile in ("X0D", "X1D"):
        yield _row(md(profile, "reconstruct"), "unmeasured",
                   "no degraded member, full-stripe writes and initial sync are different paths")
        yield _row(dict(md(profile, "check_p"), reader="128KiB-ring8MiB"), "unmeasured",
                   "MD check with reader was not run")
        yield _row(md(profile, "repair"), "unmeasured",
                   "healthy check found no mismatch and requested no repair")
    yield _row(md("H3", "check_p_dma"), "avoided",
               "H3 Async TX DMA disabled for independent P checks, even with RAID456 modules")
    yield _row(md("H3", "check_p"), "unmeasured", "no H3 RAID5 loop timing")
    mirror = dict(profile="H3", family="md", level=1, members=2, backing="7042",
                  cache="unobserved", degraded=False)
    yield _row(dict(mirror, operation="check_p"), "avoided",
               "RAID1 has no parity P, mirror verification remains")
    yield _row(dict(mirror, operation="check"), "unmeasured", "no matched mirror cost in XOR series")


def _signature(key):
    # JSON keeps true distinct from 1, as required for diagnostic and depth.
    return json.dumps(key, sort_keys=True, allow_nan=False)


@lru_cache(maxsize=1)
def _catalog():
    rows = [*_probes(), *_array()]
    index = {_signature(r["query"]): r for r in rows}
    require(len(index) == len(rows), "ambiguous evidence key")
    return index


def query(profile, operation, **geometry):
    """Look up one *complete* recipe. Missing data never wildcard a dimension."""
    key = dict(profile=profile, operation=operation, **geometry)
    row = _catalog().get(_signature(key))
    if row:
        return deepcopy(row)
    if geometry.get("cache") != "unobserved":
        reason = "cache residency is unobserved, no hot/cold transfer"
    elif profile not in ("X0D", "X1D", "H3"):
        reason = "kernel profile not covered"
    else:
        reason = "no matching operation, profile and complete geometry"
    return _row(key, "out_of_domain", reason)


def biofill(profile, **request):
    """Per-chunk conditional work. Failed direct read does not prove a copy."""
    if profile not in ("X0D", "X1D", "H3"):
        raise ValueError("kernel profile")
    segments = avoidance.read(**request)
    for row in segments:
        row.update(profile=profile, coefficient_ns=None)
    return segments


def report():
    """Explicit domain map. Supported = observed here, never a transferable rate."""
    direct = dict(healthy=True, no_reshape=True, stripe_cached=False, member_usable=True,
                  badblock=False, read_ok=True)
    examples = biofill("X1D", request_id="conditional", sector=120, sectors=16,
                       chunk=128, previous=128, conditions=[direct, dict(direct, read_ok=False)])
    hot = probe("X0D", "xor_blocks", 4096, family="checkp", reader=True)
    return dict(schema="mem03-transfer-v1", kernel="6.12.119", board="TS-419P+",
                fit_allowed=False, promotion=False,
                rows=deepcopy(list(_catalog().values())),
                conditional_biofill=examples,
                exclusions=[query(**probe("H3", "scalar", 4096)),
                            query(**dict(hot, cache="hot")),
                            query(**dict(md("X1D", "check_p"), level=6, members=4))])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
