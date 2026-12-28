# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce verified VersatilePB snapshots. No wall clock conversion to Kirkwood."""

import re
from math import ceil
from statistics import median

from . import HERE, check, read, sha

IDEAL = dict(
    zip(
        "ABCDEFGHIJKLM",
        (128, 64, 64, 32, 16, 32, 16, 32, 16, 32, 16, 32, 16),
        strict=True,
    )
)
OPS = "ABCDEFGHIJKLMNOPQTV"
SUBSET = "ABDEFG"
VM = (
    "pgscan_file",
    "pgsteal_file",
    "pgscan_direct",
    "workingset_refault_file",
    "pgactivate",
    "pgdeactivate",
    "pgfault",
    "pgmajfault",
)
MEM = (
    "MemTotal",
    "MemAvailable",
    "Active(file)",
    "Inactive(file)",
    "Cached",
    "MemFree",
)


def design():
    for order in range(2):
        for op in OPS[:: 1 - 2 * order]:
            yield f"A {order} {op} 16 0 0"
        for op in SUBSET[:: 1 - 2 * order]:
            for mode in "DUWX":
                yield f"{mode} {order} {op} {1 if mode == 'X' else 16} {int(mode == 'W')} {int(mode == 'D') + 2 * int(mode == 'U')}"
    for dose in (48, 96, 128):
        for count, ops in enumerate(("AB", "BA"), 1):
            for op in ops:
                yield f"C 0 {op} {dose} {count} 0"


def nums(line):
    return [int(v) for v in line.split()]


def edge(text):
    stamp, cpu, stat, *_ = text.splitlines()
    ns, *resident = nums(stamp)
    data = dict(
        ns=ns, pages=resident, ticks=nums(cpu.split("cpu ")[1])[:8], stat=nums(stat)
    )
    mem = dict(re.findall(r"^(\S+): +(\d+) kB$", text, re.M))
    data["KiB"] = {k: int(mem[k]) for k in MEM}
    if "MC VM\n" in text:
        vm = dict(
            re.findall(
                r"^(\w+) (\d+)$", text.split("MC VM\n")[1].split("MC END")[0], re.M
            )
        )
        data["vm"] = {k: int(vm[k]) for k in VM}
    return data


def parse(text, keys=None):
    check(text.count("MC CLOSED") == 1 and "M4 FAIL" not in text)
    attrs = dict(re.findall(r"^MC ATTR (\S+) (.+)$", text, re.M))
    rows = []
    for key, chunk in zip(
        design() if keys is None else keys, text.split("MC ROW ")[1:], strict=True
    ):
        check(chunk.splitlines()[0] == key, key)
        readers = []
        for line in re.findall(r"^MC READ (.+)$", chunk, re.M):
            start, end, proc, hint, calls, hints, vol, invol, *step = nums(line)
            readers.append(
                dict(
                    start_ns=start,
                    end_ns=end,
                    process_ns=proc,
                    advice_ns=hint,
                    calls=calls,
                    hints=hints,
                    voluntary=vol,
                    involuntary=invol,
                    MiB_ns=step,
                )
            )
        rows.append(
            dict(
                key=key,
                reads=readers,
                edges=[edge(x) for x in chunk.split("M4 EDGE ")[1:]],
            )
        )
    return dict(queue={k: v.strip() for k, v in attrs.items()}, rows=rows)


def archive(root, variant=1):
    plan = read(root / "plan.json")
    for k, path in {
        "acquire": HERE / "acquire.py",
        "plan": HERE / "PLAN.md",
        "fixture": HERE.parent / "mem04/storage.c",
        "root.ext4": root / "root.ext4",
        "seeded.dtb": root / "seeded.dtb",
        "fs/init": root / "fs/init",
    }.items():
        check(plan["pins"][k] == sha(path), k)
    check(variant in (1, 2, 3))
    if variant == 1:
        check(plan["pins"]["source"] == sha(HERE / "guest.c"))
    else:
        import hashlib

        from .control import source

        check(
            plan["pins"]["source"] == hashlib.sha256(source(variant == 3)).hexdigest()
        )
    out = {}
    for ram in plan["ram"]:
        path = root / str(ram)
        end = read(path / "end.json")
        check(
            end["start"] == sha(path / "start.json")
            and read(path / "start.json")["plan"] == sha(root / "plan.json")
        )
        for k, f in (
            ("disk", "scratch.ext4"),
            ("log", "console.log"),
            ("audit", "audit.log"),
        ):
            check(end[k] == sha(path / f), k)
        text = (path / "console.log").read_text()
        keys = None
        if variant == 2:
            check(
                re.findall(r"^MC GAP (\d+)$", text, re.M) == ["0", "4096", "4096", "0"]
            )
            keys = controls()
        out[str(ram)] = dict(**parse(text, keys), receipt=end)
    return dict(plan=plan, boots=out)


def controls():
    return [f"W {i} {op} 16 0 0" for i in range(4) for op in "ADEEDA"]


def comparison(data):
    measures = {}
    for key, row in zip(controls(), data["boots"]["144"]["rows"], strict=True):
        m = measure(key, row)
        check(m["reads"] == m["sectors"] == m["hints"] == 0)
        gap = (0, 4096, 4096, 0)[int(key.split()[1])]
        r = row["reads"][0]
        wall = (r["end_ns"] - r["start_ns"]) / 1e6
        compare = r["advice_ns"] / 1e6  # repurposed in control.patch only
        check(0 < compare < wall)
        measures.setdefault(str(gap), {}).setdefault(key.split()[2], []).append(
            (wall, compare, wall - compare)
        )
    return {
        gap: {
            op: dict(
                zip(
                    ("wall_ms", "compare_ms", "rest_ms"),
                    map(median, zip(*samples)),
                    strict=True,
                )
            )
            for op, samples in group.items()
        }
        for gap, group in measures.items()
    }


def quantile(values, p):
    return sorted(values)[ceil(len(values) * p) - 1]


def measure(key, row):
    check(key == row["key"])
    mode, order, op, n, prior, peer = key.split()
    n = int(n)
    a, b, *reuse = row["edges"]
    readers = row["reads"]
    check(len(readers) == 1 + int(mode in "CDU") and len(reuse) == int(mode == "C"))
    for i, r in enumerate(readers):
        steps = r["MiB_ns"]
        check(len(steps) == (n if i == 0 else 24 if reuse else 16))
        left, right = (b, reuse[0]) if i and reuse else (a, b)
        check(left["ns"] <= r["start_ns"] < r["end_ns"] <= right["ns"])
        check(min(steps) > 0 and sum(steps) <= r["end_ns"] - r["start_ns"])
    check(a["pages"][1] >= n * 256 if mode == "W" else a["pages"][1] == 0)
    if mode == "C":
        check(a["pages"][0] == 6144)
    active = readers[:1] if reuse else readers
    length = max(r["end_ns"] for r in active) - min(r["start_ns"] for r in active)
    overlap = min(r["end_ns"] for r in active) - max(r["start_ns"] for r in active)
    dose = n * len(active)
    ticks = [y - x for x, y in zip(a["ticks"], b["ticks"], strict=True)]
    ios, merged, sectors, ms, writes, _, written = [
        y - x for x, y in zip(a["stat"], b["stat"], strict=True)
    ][:7]
    check(min(ios, merged, sectors) >= 0)
    main = readers[0]
    return dict(
        reads=ios,
        merges=merged,
        sectors=sectors,
        writes=writes,
        written=written,
        KiB_per_read=sectors / 2 / ios if ios else None,
        amplification=sectors / (dose * 2048),
        calls=main["calls"],
        hints=main["hints"],
        hint_ms=main["advice_ns"] / 1e6,
        overlap_ms=overlap / 1e6 if peer != "0" else None,
        process_ms_MiB=sum(r["process_ns"] for r in active) / dose / 1e6,
        busy_ticks=sum(ticks) - sum(ticks[3:5]),
        reader_MiB_s=dose * 1e9 / length,
        first_MiB_ms=main["MiB_ns"][0] / 1e6,
        max_MiB_ms=max(main["MiB_ns"]) / 1e6,
        peer_max_ms=max(readers[-1]["MiB_ns"]) / 1e6 if peer != "0" else None,
        switches=sum(r["voluntary"] + r["involuntary"] for r in active),
        scan_pages=b["pages"][1],
        hot_pages=b["pages"][0],
        more_sectors=reuse[0]["stat"][2] - b["stat"][2] if reuse else None,
        reuse_p95_ms=quantile(readers[1]["MiB_ns"], 0.95) / 1e6 if reuse else None,
        available_KiB=a["KiB"]["MemAvailable"],
        MemTotal_KiB=a["KiB"]["MemTotal"],
        vm={k: b["vm"][k] - a["vm"][k] for k in VM},
    )


def report(data):
    all_runs = {}
    check(data["plan"]["ram"] == [96, 192, 144])
    queue = data["boots"]["96"]["queue"]
    check(queue["max_segments"] == "96" and queue["max_sectors_kb"] == "1280")
    cache = []
    for ram in data["plan"]["ram"]:
        boot = data["boots"][str(ram)]
        check(boot["queue"] == queue)
        for key, row in zip(design(), boot["rows"], strict=True):
            measurement = measure(key, row)
            mode, order, op, dose, prior, _ = key.split()
            if mode == "C":
                cache.append(
                    dict(
                        ram=ram, dose=int(dose), prior=int(prior), op=op, **measurement
                    )
                )
            else:
                measurement["steps"] = [r["MiB_ns"] for r in row["reads"]]
                all_runs.setdefault(mode, {}).setdefault(op, []).append(measurement)
    groups = {}
    for mode, cases in all_runs.items():
        groups[mode] = {}
        for op, samples in cases.items():
            baseline = cases["A"]
            paired = [
                (r, c)
                for r, c in zip(samples, baseline, strict=True)
                if mode not in "DU" or min(r["overlap_ms"], c["overlap_ms"]) > 0
            ]
            m = dict(
                pairs=len(paired),
                reads=[r["reads"] for r in samples],
                sectors=[r["sectors"] for r in samples],
                merges=[r["merges"] for r in samples],
            )
            if mode == "A" and op in IDEAL:
                m.update(ideal=IDEAL[op], exact=m["reads"].count(IDEAL[op]))
            if paired:
                for index, label in enumerate(
                    ("main", "peer") if mode in "DU" else ("main",)
                ):
                    values = [t / 1e6 for r, _ in paired for t in r["steps"][index]]
                    m[label + "_pooled_MiB_ms"] = dict(
                        n=len(values),
                        maximum=max(values),
                        p50=quantile(values, 0.5),
                        p95=quantile(values, 0.95) if len(values) >= 20 else None,
                        p99=quantile(values, 0.99) if len(values) >= 100 else None,
                    )
                for k in (
                    "calls",
                    "hints",
                    "hint_ms",
                    "reader_MiB_s",
                    "process_ms_MiB",
                    "busy_ticks",
                    "first_MiB_ms",
                    "max_MiB_ms",
                    "switches",
                    "amplification",
                    "scan_pages",
                    "peer_max_ms",
                    "overlap_ms",
                ):
                    if samples[0][k] is None:
                        continue
                    m[k] = median(r[k] for r, c in paired)
                    if k in (
                        "process_ms_MiB",
                        "reader_MiB_s",
                        "max_MiB_ms",
                        "peer_max_ms",
                    ):
                        shifts = [100 * (r[k] / c[k] - 1) for r, c in paired]
                        m[k + "_vs_A_pct"] = shifts
            groups[mode][op] = m
    return dict(
        queue=queue,
        cache=cache,
        groups=groups,
        order="96 forward/reverse, 192 forward/reverse, 144 forward/reverse",
    )
