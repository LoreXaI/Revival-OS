# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone comparison. No scratch disk and no network in the guest."""

import os
import shutil
import subprocess as sp
import sys
from pathlib import Path
from statistics import median

from sim07.guest import arm926 as g

from . import HERE, check, read, sha


def switch_source():
    return sp.run(
        ["patch", "--silent", "-o", "-", HERE / "compare.c", HERE / "switch.patch"],
        check=True,
        capture_output=True,
    ).stdout


def acquire(lab, work, switched=False):
    os.umask(0o077)
    work.mkdir(parents=True, mode=0o700)
    env = dict(os.environ, TMPDIR=str(work))
    p = g.inputs(lab)
    sys.path.insert(0, str(g.QK))
    from guest import seed_dtb

    p.update(
        source=HERE / "compare.c",
        forecast=HERE / ("SWITCH.md" if switched else "COMPARE.md"),
        user=lab / "legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm",
        hostcc=Path(shutil.which("gcc")),
    )
    if switched:
        p["source"] = work / "switch.c"
        p["source"].write_bytes(switch_source())
    seed_dtb(p, work / "seeded.dtb")
    root = work / "fs"
    (root / "dev").mkdir(parents=True)

    def run(*cmd, stdout=None):
        sp.run(
            cmd,
            env=env,
            stdout=stdout,
            stderr=sp.STDOUT,
            check=True,
            timeout=240,
            stdin=sp.DEVNULL,
        )

    flags = ["-Os", "-Wall", "-Wextra", "-Werror", "-static", "-fno-builtin-memcmp"]
    run(
        p["cc"],
        *flags,
        "-march=armv5te",
        "-mfloat-abi=soft",
        "-DMC_INIT",
        p["source"],
        "-o",
        root / "init",
    )
    run(p["hostcc"], *flags, p["source"], "-o", work / "native")
    image = work / "root.ext4"
    with image.open("xb") as f:
        f.truncate(8 << 20)
    run("mkfs.ext4", "-q", "-F", "-O", "^has_journal", "-d", root, image)
    run("e2fsck", "-fn", image)
    p["native"] = work / "native"
    opts = g.OPTIONS.copy()
    opts[opts.index("-m") + 1] = "144"
    pins = g.identity(p, work)
    g.write(work / "plan.json", dict(pins=pins, flags=flags, opts=opts))
    logs = {}
    for name, cmd in {
        "host": [p["native"]],
        "user": [p["user"], "-cpu", "arm926", root / "init"],
        "system": [
            p["qemu"],
            *opts,
            "-kernel",
            p["kernel"],
            "-dtb",
            work / "seeded.dtb",
            "-drive",
            f"file={image},if=scsi,index=0,format=raw,snapshot=on",
            "-append",
            g.APPEND,
        ],
    }.items():
        log = work / (name + ".log")
        with log.open("xb") as f:
            run(*cmd, stdout=f)
        parse(log.read_text())
        logs[name] = sha(log)
        check(g.identity(p, work) == pins)
        print(name, "OK", flush=True)
    g.write(work / "end.json", dict(plan=sha(work / "plan.json"), logs=logs))


def parse(text):
    check(text.count("CMP DONE") == 1 and "COMPARE ERROR" not in text)
    rows = []
    for line in text.splitlines():
        if line.startswith("CMP ") and line != "CMP DONE":
            row = list(map(int, line.split()[1:]))
            check(len(row) == 20 and min(row[8:]) > 0)
            rows.append(row)
    n = len(rows) // 2
    check(n in (52, 75))
    for i, (a, b) in enumerate(zip(rows[:n], reversed(rows[n:]), strict=True)):
        check(a[:2] == [0, i] and b[:2] == [1, i] and a[2:8] == b[2:8])
    return rows


if __name__ == "__main__":
    acquire(
        Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), "--switch" in sys.argv
    )


def archive(path):
    from hashlib import sha256

    result = {}
    for i, kind in enumerate(("continuous", "yielding"), 1):
        tree = path / f"bench{i}"
        plan = read(tree / "plan.json")
        end = read(tree / "end.json")
        check(sha(tree / "plan.json") == end["plan"])
        src = (HERE / "compare.c").read_bytes() if i == 1 else switch_source()
        check(sha256(src).hexdigest() == plan["pins"]["source"])
        check(
            sha(HERE / ("COMPARE.md" if i == 1 else "SWITCH.md"))
            == plan["pins"]["forecast"]
        )
        for name in ["root.ext4", "fs/init", "seeded.dtb", "native"]:
            check(sha(tree / name) == plan["pins"][name])
        raw = {}
        for name in ("host", "user", "system"):
            log = tree / (name + ".log")
            check(sha(log) == end["logs"][name])
            raw[name] = parse(log.read_text())
        result[kind] = dict(plan=plan, end=end, raw=raw)
    return result


def summarize(raw):
    n = len(raw["system"]) // 2
    table = []
    for i in range(n):
        info = raw["system"][i][2:8]
        method, gap, offset, kib, stride, span = info
        check(span % (kib * 1024) == 0 and gap >= span and stride % 2 == 1)
        entry = dict(
            method=method, gap=gap, offset=offset, kib=kib, stride=stride, span=span
        )
        for platform in ("host", "user", "system"):
            rows = raw[platform]
            check(len(rows) == 2 * n)
            a, b = rows[i], rows[-i - 1]
            check(
                a[:8] == [0, i, *info]
                and b[:8] == [1, i, *info]
                and len(a) == len(b) == 20
            )
            c = a[10::2] + b[10::2]
            w = a[11::2] + b[11::2]
            check(min(c + w) > 0)
            entry[platform] = dict(
                cpu_ns=median(c),
                wall_ns=median(w),
                forward_ns=median(c[:5]),
                reverse_ns=median(c[5:]),
            )
        table.append(entry)
    return table


def ticks(guest, shifted):
    from . import E

    old = read(E / "mem04/v1/storage.json")["series"]
    changes = {}
    for label in ["legacy", "original", "shifted"]:
        runs = {}
        if label == "legacy":
            for order, series in old.items():
                for ram, boot in series["boots"].items():
                    for item in boot["phases"]:
                        if item["file"] != [1, 0, 128] or item["policy"] not in "NS":
                            continue
                        prior = 1 if order == "later" else 2
                        ns = item["trial"] < 2
                        a, b = item["pre"], item["post"]
                        runs.setdefault((int(ram), prior, ns), {})[item["policy"]] = (
                            a["cpu"],
                            b["cpu"],
                            b["sdb"][0] - a["sdb"][0],
                            item["cpu_ns"],
                            item["end_ns"] - item["start_ns"],
                            b["ns"] - a["ns"],
                        )
        else:
            data = guest if label == "original" else shifted
            for ram, boot in data["boots"].items():
                for row in boot["rows"]:
                    mode, _, op, dose, prior, _ = row["key"].split()
                    if mode != "C" or dose != "128":
                        continue
                    a, b = row["edges"][:2]
                    r = row["reads"][0]
                    runs.setdefault((int(ram), int(prior), prior == "1"), {})[
                        dict(A="N", B="S")[op]
                    ] = (
                        a["ticks"],
                        b["ticks"],
                        b["stat"][0] - a["stat"][0],
                        r["process_ns"],
                        r["end_ns"] - r["start_ns"],
                        b["ns"] - a["ns"],
                    )
        deltas = []
        for (ram, prior, ns), pair in sorted(runs.items()):

            def costs(a, b, count, cpu, wall, total):
                t = [y - x for x, y in zip(a, b, strict=True)]
                return dict(
                    user=t[0],
                    system=t[2],
                    busy=sum(t[:3] + t[5:8]),
                    removed=count,
                    process_ns=cpu,
                    wall_ns=wall,
                    edges_ns=total - wall,
                )

            n = costs(*pair["N"])
            s = costs(*pair["S"])
            deltas.append(
                dict(
                    ram=ram, prior=prior, normal_first=ns, **{k: n[k] - s[k] for k in n}
                )
            )
        summary = {}
        for name, group in [
            ("all", deltas),
            ("common", [r for r in deltas if r["ram"] != 144]),
            (
                "matched",
                [
                    r
                    for r in deltas
                    if r["ram"] != 144 and (r["prior"] == 1) == r["normal_first"]
                ],
            ),
        ]:
            summary[name] = dict(
                MiB=128 * len(group), **{k: sum(r[k] for r in group) for k in n}
            )
        changes[label] = dict(deltas=deltas, summary=summary)
    return changes
