# SPDX-License-Identifier: GPL-3.0-or-later
"""A second reduction of the sealed maintenance window, without controller access."""

import json
from itertools import pairwise
from statistics import median

from phy01.reevaluate import score
from sim08.governor import simulate

from . import PHY, check, read, sha

RAW = "9656db77d91337e39f5c4079f4d065847691871c70ba8fea572f718de72e0dd7"


def archive(root):
    for name, pin in read(PHY / "manifest.json")["raw_sha256"].items():
        check(sha(root / name) == pin, name)
    directory = root / "physical/md96"
    file = directory / "phy01-r2-md96-solo-03/check.jsonl"
    review = read(directory / "solo-03-review-B.json")["evidence"]["check"]
    check(sha(file) == RAW == review["raw_sha256"])
    rows = [json.loads(line) for line in file.read_bytes().splitlines()]
    result = []
    for r in rows:
        check(r["sync_action"] == "check" and r["coherent"] and r["guard_verified"])
        check(not any(r[k] for k in ("degraded", "ext4_errors", "mismatch_cnt")))
        result.append(
            dict(
                cs=round(100 * (r["uptime"] - rows[0]["uptime"])),
                span_cs=round(100 * (r["uptime_end"] - r["uptime"])),
                progress_KiB=r["done_kib"] - rows[0]["done_kib"],
                members=[member["stat"] for member in r["members"]],
                cpu=r["cpu"][:8],
                irq=r["irq"]["storage"],
                available_KiB=r["mem_available_kib"],
            )
        )
    check(review["cpu_ticks"] == read(PHY / "solo.json")["solo"]["cpu_ticks"])
    return dict(
        raw=RAW, review=sha(directory / "solo-03-review-B.json"), samples=result
    )


def diff(a, b):
    return [y - x for x, y in zip(a, b, strict=True)]


def interval(a, b):
    sec = (b["cs"] - a["cs"]) / 100
    mib = (b["progress_KiB"] - a["progress_KiB"]) / 1024
    ticks = diff(a["cpu"], b["cpu"])
    irq = b["irq"] - a["irq"]
    check(min(mib, sec, irq) > 0 and min(ticks) >= 0)
    members = []
    for x, y in zip(a["members"], b["members"], strict=True):
        d = diff(x, y)
        n, merges, sectors, ms = d[:4]
        check(min(d[:8] + d[9:]) >= 0 and n > 0 and not d[4] and not d[6])
        check(sectors % 128 == 0 and x[8] == y[8] == 0)
        units = sectors // 128
        members.append(
            dict(
                reads=n,
                merges=merges,
                sectors=sectors,
                units64=units,
                KiB_per_read=sectors / 2 / n,
                mean_queue=d[10] / (1000 * sec),
                busy_pct=d[9] / (10 * sec),
                mean_ms=ms / n,
                residual=units - n - merges,
                only64_128_feasible=n <= units <= 2 * n,
                min_over128_if_whole=max(0, (units - 2 * n + 17) // 18),
            )
        )
    ios = sum(v["reads"] for v in members)
    physical = sum(v["sectors"] for v in members) / 2048
    busy = sum(ticks) - sum(ticks[3:5])
    return dict(
        seconds=sec,
        logical_MiB=mib,
        logical_MiB_s=mib / sec,
        physical_MiB=physical,
        storage_irq=irq,
        reads=ios,
        reads_per_irq=ios / irq,
        irq_per_physical_MiB=irq / physical,
        KiB_per_read=physical * 1024 / ios,
        read_minus_irq=ios - irq,
        irq_s=irq / sec,
        members=members,
        cpu_ticks=ticks,
        global_ms_per_logical_MiB=10 * busy / mib,
        busy_pct=100 * busy / sum(ticks),
        iowait_pct=100 * ticks[4] / sum(ticks),
    )


def report(counters):
    raw = read(PHY / "solo.json")
    old = raw["solo"]
    rows = counters["samples"]
    check(len(rows) == 9 and counters["raw"] == RAW)
    parts = [interval(a, b) for a, b in pairwise(rows)]
    full = interval(rows[0], rows[-1])
    halves = [interval(rows[i], rows[i + 4]) for i in [0, 4]]
    for r, s in zip(parts, raw["intervals"], strict=True):
        check(abs(r["logical_MiB_s"] - s["logical_MiB_s"]) < 1e-8)
        check(
            [v["reads"] for v in r["members"]] == [v["read_ios"] for v in s["members"]]
        )
    check(
        full["storage_irq"] == old["irq_groups"]["storage"]
        and full["cpu_ticks"] == old["cpu_ticks"]
    )
    for a, b in zip(full["members"], old["members"], strict=True):
        for k, z in [
            ("reads", "read_ios"),
            ("sectors", "read_sectors"),
            ("mean_queue", "mean_queue"),
            ("busy_pct", "busy_pct"),
            ("mean_ms", "read_ms_per_io"),
        ]:
            check(abs(a[k] - b[z]) < 1e-8)
    check(
        abs(full["global_ms_per_logical_MiB"] - old["global_busy_ms_per_check_MiB"])
        < 1e-8
    )
    queue = read(PHY / "queues.json")["queue"]
    check(queue == raw["inventory"]["queue"] and queue["member0"] == queue["member1"])
    buddy = []
    for edge in [read(PHY / "queues.json"), raw["inventory"]]:
        (zone,) = edge["buddy"]
        total = sum(
            b * n for b, n in zip(zone["block_KiB"], zone["free_blocks"], strict=True)
        )
        check(total == zone["listed_free_KiB"])
        buddy.append(dict(listed_KiB=total, order10_KiB=zone["free_blocks"][10] * 4096))
    edges = read(PHY / "edges.json")["edges"]
    reg = read(PHY / "register.json")
    groups = reg["original_questions"] + reg["extensions"]
    check(len(set(x["id"] for x in groups)) == 66)
    legacy = []
    for capacity in [32, 64, 96]:
        v = simulate(cap=None, capacity=capacity, size=1723, wheel=True)["summary"]
        legacy.append(
            dict(
                capacity=capacity,
                projected=v["speed_MiB_s"],
                sleeps=v["sleeps"],
                error_MiB_s=v["speed_MiB_s"] - full["logical_MiB_s"],
            )
        )
    # Multiple exact decompositions of the *same* fitted CPU total are possible.
    basis = []
    for key in ["reads", "storage_irq", "logical_MiB"]:
        unit = 10000 * sum(full["cpu_ticks"]) / full[key]
        basis.append(
            dict(
                only=key,
                us_per_unit=unit,
                errors_ms=[
                    unit * p[key] / 1000 - 10 * sum(p["cpu_ticks"]) for p in parts
                ],
            )
        )
    delta = read(PHY.parent / "sata-v1/deltas.json")
    check(
        delta["raw_sha256"] == RAW
        and delta["storage_irq_deltas"] == [p["storage_irq"] for p in parts]
    )
    return dict(
        scope="96 isolated check, no throughput prediction for competing clients",
        measured=dict(
            queue=queue,
            buddy=buddy,
            priorities=edges[-1]["observed"],
            available_KiB=[r["available_KiB"] for r in rows],
            intervals=parts,
            halves=halves,
            full=full,
        ),
        unknown=dict(
            msi_runtime=None, coalescing=None, nfs_max_block_size=None, fifo_batch=None
        ),
        check_profile=dict(
            previous_SIM08_native_scenarios=legacy,
            exclusive_extremes=basis,
            first_half_prediction_error_pct=100
            * (halves[0]["logical_MiB_s"] / halves[1]["logical_MiB_s"] - 1),
        ),
        registered=len(groups),
        smb=smb(),
    )


def smb():
    report = read(PHY / "report.json")
    fit = score()
    check(fit == read(PHY / "score.json"))
    rows = []
    for a, d, t, e in zip(
        report["inverse"]["rows"],
        report["inverse"]["details"],
        report["transport"],
        fit["errors"],
        strict=True,
    ):
        tx, pc = t["tcp"]["nas"], t["tcp"]["pc"]
        longest = d["longest"]
        i = longest["read"] - 1
        times = a["proxy"]["header_to_drain_ns"]
        check(times[i] == longest["drain_ns"])
        check(
            sum(v for k, v in longest.items() if k.endswith("_ns") and k != "gap_ns")
            == longest["gap_ns"]
        )
        residual = -e["pred_minus_observed_ms"]["duration"]
        # Arithmetic sensitivity only. Same-length replies within this GET.
        peers = [
            v for j, v in enumerate(times) if j != i and j < 49 // (a["cap_B"] >> 20)
        ]
        extra = (times[i] - median(peers)) / 1e6
        rows.append(
            dict(
                slot=t["slot"],
                read_MiB=a["cap_B"] >> 20,
                worker_ms=a["worker"]["worker_ms"],
                duration_ms=a["app_ns"] / 1e6,
                longest=longest,
                median_other_full_drain_ns=median(peers),
                excess_drain_ms=extra,
                unexplained_ms=residual - extra,
                previous_error_ms=e["pred_minus_observed_ms"],
                tcp_nas=tx,
                pc_ooo=pc["rcv_ooopack"],
                pc_retrans=pc["total_retrans"],
                gap_segments=t["gap_segments"],
            )
        )
    return rows
