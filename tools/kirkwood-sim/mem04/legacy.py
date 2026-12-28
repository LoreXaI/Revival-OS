# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only MEM-01 archive audit and independent R2 accounting by release time."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import random
import statistics
import subprocess
import tarfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = "29214f170259a58575da8ffac3a038b355db3cd1"
TREE = "tools/kirkwood-sim/mem01"
CAPS = (8, 16, 32, 64, 96, 128, 160, 256, 512)
CUTS = (0, 64, 96, 128, 192, 256, 384, 512)
ARMS = [("R0", 0, 0), ("R1", 0, 0), *itertools.product(("full", "half"), CAPS, CUTS)]
MODES = ("middle", "optimistic", "expensive")
FILES = "fb0dcf9e4824d2a3d71ce3de2d0ba3c951b147ba80e72400a5683d5a1f827211"


def check(ok, where):
    if not ok:
        raise ValueError(where)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed(rows):
    return json.dumps(
        rows, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def sources():
    data = git("archive", "--format=tar", BASE, "--", TREE)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        src = {
            m.name.removeprefix(TREE + "/"): archive.extractfile(m).read()
            for m in archive
            if m.isfile()
        }
    check(
        len(src) == 141 and sha(src["results/FILES.sha256"]) == FILES, "MEM-01 snapshot"
    )
    return src


def private_root():
    common = Path(
        git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    )
    return common.parent / "out" / "lab-results" / "kirkwood-sim" / "mem01-emFBKLfI"


def tsv(data):
    return list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))


def r2(cap, polls, bulk=64, limit=4096):
    """Packets specify last release delays in ns. No direct returns, clones or copy.
    Use absolute counters, not a second ptr_ring. A pointer waiting for retirement
    blocks a slot without owning a page. Only the local cache can hold fresh pages.
    """
    check(
        1 <= cap <= 16384 and 1 <= bulk <= 64 and 128 % bulk == 0 and limit >= 128,
        "unsupported geometry",
    )
    batch = 16 if cap >= 32 else 1
    given = taken = held = cached = fresh = maps = rejected = reused = 0
    calls = failures = drops = deficit = packets = peak_retired = 0
    dma = 128
    pending = Counter()
    last = -1

    def audit():
        check(
            128 + maps - rejected == dma + held + cached + given - taken,
            "unbalanced ownership",
        )

    def release(n):
        nonlocal rejected, given, held, peak_retired
        retired = (taken % cap) % batch
        peak_retired = max(peak_retired, retired)
        space = cap - (given - taken) - retired
        check(space >= 0 and 0 <= n <= held, "return accounting")
        held -= n
        given += min(space, n)
        rejected += max(0, n - space)
        audit()

    for at, delays in polls:
        check(at > last and len(delays) <= 64 and all(d >= 0 for d in delays), "poll")
        last = at
        n = min(dma, len(delays))
        packets += n
        drops += len(delays) - n
        dma -= n
        held += n
        pending.update(at + d for d in delays[:n])
        release(sum(pending.pop(t) for t in list(pending) if t <= at))
        need = min(64, 128 - dma)
        while need:
            if not cached:
                if given > taken:
                    cached = min(64, given - taken)
                    taken += cached
                    fresh = False
                else:
                    calls += 1
                    cached = min(bulk, limit - (128 + maps - rejected))
                    if not cached:
                        failures += 1
                        break
                    maps += cached
                    fresh = True
            used = min(need, cached)
            if not fresh:
                reused += used
            cached -= used
            need -= used
            dma += used
            audit()
        deficit = max(deficit, 128 - dma)
    tail = held
    release(sum(pending.values()))
    check(not held, "unreleased page")
    return {
        "packets": packets,
        "map": maps,
        "reused": reused,
        "rest_pages": 128 + maps - rejected,
        "rest_cache": cached,
        "rest_ptr": given - taken,
        "ring_full": rejected,
        "bulk_requests": calls,
        "sync_cpu": packets,
        "sync_dev": packets + maps,
        "drops": drops,
        "failures": failures,
        "max_deficit": deficit,
        "retired_max": peak_retired,
        "held_after_last_poll": tail,
    }


def pair(first, second, cap, bulk=64):
    return r2(cap, [(0, [0] * first), (1_000_000, [0] * second)], bulk)


def returns(src):
    dis = json.loads(src["model/discontinuity.json"])
    count = 0
    for series in dis["comparisons"]:
        for row in series["rows"]:
            a = pair(series["first"], series["second"], row["capacity"])
            for left, right in (
                ("allocated", "map"),
                ("mapping", "map"),
                ("hits", "reused"),
                ("full", "ring_full"),
                ("rest_pages", "rest_pages"),
                ("rest_cache", "rest_cache"),
            ):
                check(row[left] == a[right], (series, left))
            count += 1
    long = tsv(src["results/long.tsv"])
    for row in long:
        n, size, life, cap = (int(row[k]) for k in ("turns", "group", "life_us", "cap"))
        a = r2(cap, ((i * 1_000_000, [life * 1000] * size) for i in range(n)))
        check(
            a["map"] == int(row["maps"])
            and abs(a["reused"] / a["packets"] - float(row["reused"])) <= 5.01e-7,
            row,
        )
    lives = [r for r in tsv(src["results/lives.tsv"]) if r["series"] == "R2"]
    for row in lives:
        ns = int(row["life_us"]) * 1000
        delays = [ns] * 32
        if row["release"] == "spread":
            delays = [ns + sign * i * (ns // 16) for i in range(16) for sign in (1, -1)]
        a = r2(int(row["capacity"]), ((i * 1_000_000, delays) for i in range(16)))
        check(
            a["map"] == int(row["maps"])
            and a["sync_cpu"] == int(row["sync_cpu"])
            and a["sync_dev"] == int(row["sync_dev"])
            and abs(100 * a["reused"] / 512 - float(row["reused_pct"])) <= 5.01e-7,
            row,
        )
    # Same 128 releases, mean delay 0.5 ms. Only their correlation with the poll changes.
    matched = {
        name: r2(79, [(0, [x] * 64), (1_000_000, [y] * 64)])
        for name, x, y in (("together", 1_000_000, 0), ("apart", 0, 1_000_000))
    }
    cases = [(15, 31, 31), (15, 31, 32), (16, 31, 32), (15, 64, 78), (15, 64, 79)]
    witnesses = [
        dict(first=x, second=y, slots=z, bulk=b, **pair(x, y, z, b))
        for x, y, z in cases
        for b in (16, 64)
    ]
    return {
        "double_checks": count,
        "long_checks": len(long),
        "life_checks": len(lives),
        "witnesses": witnesses,
        "equal_lifetime": matched,
    }


def filters(a, base, mode):
    """Unrounded common constraints against R0. Failure reasons overlap."""
    bad = []
    if (
        a["failures"]
        or a["drops"]
        or a.get("map_errors")
        or a.get("end_ring", 128) != 128
    ):
        bad.append("service")
    check(bad == a["errors"], "service label")
    if (a["packets"], a["bytes"]) != (base["packets"], base["bytes"]):
        bad.append("work")
    for field, delta in (("peak_bytes", 524288), ("rest_bytes", 393216)):
        if a[field] - base[field] > delta:
            bad.append(field)
    for field in ("p95", "p99", "maximum", "rx"):
        old = base[mode][field]
        if a[mode][field] - old > max(old // 10, 10000):
            bad.append(field)
    if a[mode].get("overload"):
        bad.append("time")
    check(a["exclude"][mode] == bad, (mode, bad, a["exclude"][mode]))
    return bad


def baseline(data):
    ids, admitted, total = set(), Counter(), Counter()
    counts = Counter()
    configs = [("R0", 0), ("R1", 0), *itertools.product(("R2", "R2T", "R3"), CAPS)]
    for name in sorted(data):
        if (
            not name.startswith("run/")
            or not name.endswith(".jsonl")
            or name == "run/pilot.jsonl"
        ):
            continue
        for line in data[name].splitlines():
            row = json.loads(line)
            ids.add(row["parent"])
            arms = row["arms"]
            check([(a["series"], a["cap"]) for a in arms] == configs, "M1 arm")
            total[row["partition"]] += 1
            if not arms[0]["exclude"]["middle"]:
                admitted[row["partition"]] += 1
            for a in arms:
                check(
                    a["init_maps"] + a["map"] == a["unmap"] + a["close_unmaps"],
                    "map lifetime",
                )
                life = a["little"]
                check(
                    life["area_ns"] + life["tail_ns"] == life["offered_hold_ns"]
                    and life["pool_area_ns"] + life["pool_tail_ns"]
                    == life["pool_hold_ns"],
                    "residence time",
                )
                for m in ("cheap", "middle", "expensive"):
                    filters(a, arms[0], m)
                if not arms[0]["exclude"]["middle"] and not a["exclude"]["middle"]:
                    counts[f"{a['series']}/{a['cap']}"] += 1
    check(len(ids) == sum(total.values()) == 360, "M1 parents")
    return {
        "traces": dict(total),
        "common": dict(admitted),
        "cells": len(ids) * len(configs),
        "eligible_middle": dict(counts),
    }


def generator(src):
    """Reuse only the digest-pinned synthetic stimuli, never the old decision rules."""
    code = src["hybrid.py"]
    check(
        sha(code) == "454dddbe9e6c3e85a0b41dd1c4a82848412bcb0f672d1e5f199eb71b021f81d5",
        "trace generator",
    )
    body = code[code.index(b"def trace(") : code.index(b"def measure(")]
    context = {"__builtins__": {"range": range, "dict": dict}, "Random": random.Random}
    exec(compile(body, "MEM-01/hybrid.py:trace", "exec"), context)  # noqa: S102 - digest-pinned Git fixture, no imports
    return context["trace"]


def check_trace(row, source):
    events, delays, params = source
    check(
        params == row["params"] and sha(packed([events, delays])) == row["parent"],
        "trace",
    )
    sizes = [f[0] for _, packets in events for f in packets]
    masks = {cut: tuple(s for s in sorted(set(sizes)) if s <= cut) for cut in CUTS}
    decisions, outcomes = {}, set()
    for (v, cap, cut), a in zip(ARMS, row["arms"], strict=True):
        token = v, cap, bool(cut), masks[cut]
        check(decisions.setdefault(token, a) == a, "same decisions")
        outcomes.add((v, cap, bool(cut), packed(a)))
        check(a["packets"] + a["drops"] == len(sizes), "dose")
        if not a["drops"]:
            check(
                sum(sizes) == a["bytes"]
                and a["copies"] + a["copy_fallback"] == sum(s <= cut for s in sizes),
                "copy threshold",
            )
        split = v == "half"
        if cap:
            check(
                a["sync_cpu"] == a["packets"]
                and a["sync_dev"] == a["map"] + a["packets"] // (2 if split else 1)
                and a["unmap"] == a["ring_full"],
                "ownership",
            )
            check(
                a["sync_cpu_B"] == a["sync_cpu"] * (2048 if split else 1536)
                and a["sync_dev_B"] == a["sync_dev"] * (4096 if split else 1536),
                "sync",
            )
            if not cut:
                check(
                    (64 if split else 128) + a["map"] - a["unmap"] == a["rest_pages"],
                    "pages",
                )
                if not split:
                    polls = [(t, [f[1] for f in frames]) for t, frames in events]
                    b = r2(cap, polls, params["bulk_limit"], params["budget_pages"])
                    for k in b.keys() & a.keys():
                        check(b[k] == a[k], (row["seed"], cap, k, b[k], a[k]))
        else:
            check(a["map"] == a["publish"] and a["unmap"] == a["packets"], "legacy DMA")
        check(
            a["expensive"]["cpu"] - a["middle"]["cpu"]
            == 2 * a["copy_bytes"] + (60 * a["packets"] if split else 0),
            "copy cost",
        )
    check(
        row["executed"] == len(decisions)
        and row["control"] == int(len(decisions) < len(ARMS)),
        "choice count",
    )
    return len(decisions) - len(outcomes)


def contrast(common, left, right, mode="middle"):
    """Keep admission changes separate from cost over the paired intersection."""
    i, j = ARMS.index(left), ARMS.index(right)
    both = []
    counts = Counter()
    for r in common:
        a, b = r["arms"][i], r["arms"][j]
        x, y = not a["exclude"][mode], not b["exclude"][mode]
        counts["both" if x and y else "left" if x else "right" if y else "neither"] += 1
        if x and y:
            both.append((a, b))
    return {
        "control": list(left),
        "variant": list(right),
        "base": len(common),
        "admission": dict(counts),
        "wins": sum(b[mode]["cpu"] < a[mode]["cpu"] for a, b in both),
        "ties": sum(b[mode]["cpu"] == a[mode]["cpu"] for a, b in both),
        "saving_pct": round(
            statistics.mean(
                100 * (1 - b[mode]["cpu"] / a[mode]["cpu"]) for a, b in both
            ),
            6,
        )
        if both
        else None,
    }


def winners(rows, mode, joint):
    wins, coverage, common, copies, invalid = Counter(), Counter(), [], [], []
    for r in rows:
        a = r["arms"]
        eligible = [i for i, arm in enumerate(a) if not filters(arm, a[0], mode)]
        expected = joint[r["seed"], mode]
        check(
            r["parent"] == expected["parent"]
            and (expected["valid"] == "True") == (0 in eligible and 1 in eligible),
            "joint parent",
        )
        if 0 not in eligible or 1 not in eligible:
            invalid.append(r["seed"])
            continue
        common.append(r)
        coverage.update(eligible)
        cpu = min(a[i][mode]["cpu"] for i in eligible)
        ties = [i for i in eligible if a[i][mode]["cpu"] == cpu]
        v, cap, cut = ARMS[ties[0]]
        arm = a[ties[0]]
        gain = 100 * (1 - cpu / a[1][mode]["cpu"])
        check(
            (v, cap, cut)
            == (expected["series"], int(expected["capacity"]), int(expected["cut"]))
            and len(ties) == int(expected["ties"])
            and abs(gain - float(expected["gain"])) < 5.01e-7
            and arm["copies"] == int(expected["copied"])
            and arm["packets"] == int(expected["packets"]),
            "joint winner",
        )
        label = (
            ("R3C" if cut else "R2")
            if v == "full"
            else (("R4C" if cut else "R4") if v == "half" else v)
        )
        wins[label] += 1
        if cut:
            copies.append(
                {
                    "seed": r["seed"],
                    "capacity": cap,
                    "cut": cut,
                    "packets": arm["packets"],
                    "copied": arm["copies"],
                    "ties": len(ties),
                    "saving_pct": round(gain, 6),
                }
            )
    return {
        "wins": dict(wins),
        "invalid": invalid,
        "base": len(common),
        "copy_wins": copies,
        "best_pool_coverage": max(coverage[i] for i in range(2, len(ARMS))),
        "universal_pools": sum(coverage[i] == len(common) for i in range(2, len(ARMS))),
    }


def hybrid(src, data):
    m = json.loads(src["results/hybrid/manifest.json"])
    check([tuple(a) for a in m["arms"]] == ARMS, "HYBRID arm list")
    for path, digest in m["code"].items():
        # This document acquired the results at publication, after the freeze.
        doc = (
            git("show", "201750c2eecc876e4b84a9396b645ae259d4c700:" + TREE + "/" + path)
            if path == "HYBRID.md"
            else src[path]
        )
        check(sha(doc) == digest, path)
    gen = generator(src)
    rows, collisions = [], {}
    for i, (name, pin) in enumerate(zip(m["profiles"], m["sha256"], strict=True)):
        part = json.loads(data["hybrid/" + name + ".json"])
        check(
            part["code"] == m["code"]
            and sha(packed(part["rows"])) == part["hash"] == pin,
            name,
        )
        for j, r in enumerate(part["rows"]):
            check(r["profile"] == name and r["seed"] == 17_000_000 + i * 100 + j, name)
            extra = check_trace(r, gen(i, j))
            if extra:
                collisions[str(r["seed"])] = extra
            rows.append(r)
    check(
        len(rows) == len({r["parent"] for r in rows}) == m["parents"] == 75,
        "parent count",
    )
    for key in ("executed", "control"):
        check(
            sum(r[key] for r in rows) == m[key if key == "executed" else "controls"],
            key,
        )
    joint = {
        (int(r["seed"]), r["scale"]): r for r in tsv(src["results/hybrid/joint.tsv"])
    }
    check(len(joint) == 225, "joint rows")
    by_mode = {mode: winners(rows, mode, joint) for mode in MODES}
    common = [r for r in rows if r["seed"] not in by_mode["middle"]["invalid"]]
    quick = [r for r in common if r["life"] == "now"]
    one = ("full", 64, 0)
    contrasts = [
        contrast(common, one, ("full", 64, 96)),
        contrast(common, one, ("half", 64, 0)),
        contrast(common, ("half", 64, 0), ("half", 64, 96)),
        contrast(common, ("full", 32, 0), one),
        contrast(common, ("full", 16, 0), ("full", 32, 0)),
    ]
    return {
        "cells": len(rows) * len(ARMS),
        "executions": m["executed"],
        "checks": m["controls"],
        "equal_outputs_despite_distinct_decisions": collisions,
        "r2_checked": 9 * len(rows),
        "modes": by_mode,
        "paired_middle": contrasts,
        "immediate": contrast(quick, ARMS[1], one),
    }


def windows(reads, shift, prior):
    """Compare only adjacent announcements, with a new sequence origin per READ."""
    transitions = shrinks = field_shrinks = 0
    for r in reads:
        acks = r["acks"] if prior else r["acks"][1:]
        for old, new in itertools.pairwise(acks):
            check(new[0] >= old[0] and new[1] >= old[1], "reordered sample")
            transitions += 1
            field_shrinks += new[2] < old[2]
            shrinks += new[1] + (new[2] << shift) < old[1] + (old[2] << shift)
    return {
        "transitions": transitions,
        "field_decreases": field_shrinks,
        "retractions": shrinks,
    }


def historical():
    evidence = ROOT / "wiki/docs/testing/evidence"
    raw = (evidence / "eth06/char-94-v1/counts.json").read_bytes()
    check(
        sha(raw) == "94450338b8267b1c7112d16e573db19cf632f7e046b5bf4d93df32083fe13c63",
        "counts",
    )
    counts = json.loads(raw)
    views = {
        r["direction"]: r["counts"]
        for r in counts
        if r["positions"] == list(range(2, 15, 2)) and r["profile"] == "001/010"
    }
    tx, rx = views["tx"], views["rx"]
    check(
        tx["puts"] + tx["fclone"] == tx["tx_napi"]
        and rx["heads"] == 16 * rx["batches"],
        "physical SKB",
    )
    raw = (evidence / "sim07c/v1/windows.json").read_bytes()
    check(
        sha(raw) == "37fc4e88143cdf2efca8036e44026f415b1f66edc316faabcc89171e66d8298a",
        "windows",
    )
    trace = json.loads(raw)
    pairs = trace["pairs"]
    reads, shift = trace["reads"], trace["shifts"][0]
    edges = {}
    for name, pair_data in pairs.items():
        first, last = pair_data["samples"]
        edges[name] = {
            k: last[k] - first[k]
            for k in (
                "data_segs_out",
                "pc_data_segs_in",
                "total_retrans",
                "rwnd_limited",
                "total_rto",
            )
        }
        edges[name]["wnd_B"] = [first["snd_wnd"], last["snd_wnd"]]
    return {
        "tx": {k: tx[k] for k in ("tx_napi", "fclone", "puts", "flushes")},
        "rx": {k: rx[k] for k in ("gets", "batches", "heads", "changed", "empty_bulk")},
        "endpoints": edges,
        "shift": shift,
        "reads": len(reads),
        "with_prior": windows(reads, shift, True),
        "within_read": windows(reads, shift, False),
    }


def public(src):
    panel = json.loads(src["frag/panel.json"])["rows"]
    split = {
        r["case"] + "_" + r["variant"]: {
            k: r[k]
            for k in (
                "peak_pages",
                "residual_pages",
                "cpu_sync_B",
                "dev_sync_B",
                "packets",
            )
        }
        for r in panel
        if r["case"] in ("pair", "alternate", "ack")
    }
    return {
        "base": BASE,
        "files": len(src),
        "index": FILES,
        "returns": returns(src),
        "fragment_archive": split,
        "historical": historical(),
    }


def report(archive=None):
    src = sources()
    folder = Path(archive) if archive else private_root()
    data = {}
    for line in src["results/FILES.sha256"].decode().splitlines():
        digest, name = line.split("  ", 1)
        data[name] = (folder / name).read_bytes()
        check(sha(data[name]) == digest, name)
    check(len(data) == 64, "private index")
    return dict(
        **public(src),
        private_files=len(data),
        m1=baseline(data),
        hybrid=hybrid(src, data),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--public", action="store_true")
    source.add_argument("--archive", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            public(sources()) if args.public else report(args.archive),
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
    )
