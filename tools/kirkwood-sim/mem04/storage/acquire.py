# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit acquisition only. Run once in a new private directory."""

import os
import struct
import subprocess as sp
import sys
import time
from hashlib import sha256
from pathlib import Path

from sim07.guest import arm926 as g

HERE = Path(__file__).resolve().parents[1]
PLAN = "25e8d1b2eb7d356dcc181fd8bc6ed892ba6108fef68da18e3db3a1b628afed6c"
M = 1 << 20
FILES = (("hot", 24), ("scan", 128), ("write", 8))


def pattern(f, volume):
    epoch = 4 if f == 2 else 0
    data = bytearray().join(
        struct.pack("<I", (i * 2654435761 ^ 0xA5A5A5A5) & 0xFFFFFFFF)
        for i in range(32768)
    )
    h = sha256()
    for i in range(volume * 8):
        struct.pack_into("<III", data, 0, f, i, epoch)
        h.update(data)
    return h.hexdigest()


def acquire(lab, out):
    os.umask(0o077)
    g.require("," not in str(out) and not out.exists(), "fresh private output")
    out.mkdir(mode=0o700)
    env = dict(os.environ, TMPDIR=str(out))
    p = g.inputs(lab)
    sys.path.insert(0, str(g.QK))
    from guest import seed_dtb

    g.require(
        sha256(
            (HERE / "STORAGE.md").read_bytes().split(b"\n## Risultati")[0]
        ).hexdigest()
        == PLAN,
        "freeze",
    )
    p.update(source=HERE / "storage.c", acquire=Path(__file__))
    root = out / "fs"
    for folder in ("proc", "sys", "dev", "data"):
        (root / folder).mkdir(parents=True)
    seed_dtb(p, out / "seeded.dtb")
    sp.run(
        [p["cc"], *g.FLAGS, p["source"], "-o", root / "init"],
        env=env,
        check=True,
        timeout=60,
    )
    with (out / "root.ext4").open("xb") as f:
        f.truncate(8 * M)
    sp.run(
        ["mkfs.ext4", "-q", "-F", "-O", "^has_journal", "-d", root, out / "root.ext4"],
        check=True,
        env=env,
    )
    sp.run(["e2fsck", "-fn", out / "root.ext4"], check=True, env=env)
    pins = g.identity(p, out)
    expected = {name: pattern(i, n) for i, (name, n) in enumerate(FILES)}
    g.write(
        out / "plan.json",
        {
            "freeze": PLAN,
            "inputs": pins,
            "files": expected,
            "machine": g.OPTIONS,
            "append": g.APPEND,
            "flags": g.FLAGS,
        },
    )
    for mem in (96, 192):
        case = out / str(mem)
        case.mkdir()
        disk = case / "scratch.ext4"
        with disk.open("xb") as f:
            f.truncate(224 * M)
        sp.run(
            [
                "mkfs.ext4",
                "-q",
                "-F",
                "-b",
                "4096",
                "-E",
                "lazy_itable_init=0,lazy_journal_init=0",
                disk,
            ],
            check=True,
            env=env,
        )
        opts = g.OPTIONS.copy()
        opts[opts.index("-m") + 1] = str(mem)
        argv = [
            p["qemu"],
            *opts,
            "-kernel",
            p["kernel"],
            "-dtb",
            out / "seeded.dtb",
            "-drive",
            f"file={out}/root.ext4,if=scsi,index=0,format=raw,snapshot=on",
            "-drive",
            f"file={disk},if=scsi,index=1,format=raw,cache=writeback",
            "-append",
            g.APPEND,
        ]
        g.require(g.identity(p, out) == pins, "input drift")
        g.write(
            case / "start.json",
            {
                "start_ns": time.time_ns(),
                "disk_sha256": g.sha(disk),
                "plan_sha256": g.sha(out / "plan.json"),
                "mem_MiB": mem,
            },
        )
        log = case / "console.log"
        with log.open("xb") as f:
            sp.run(
                argv,
                stdin=sp.DEVNULL,
                stdout=f,
                stderr=sp.STDOUT,
                env=env,
                check=True,
                timeout=300,
            )
        end = time.time_ns()
        g.require(
            b"M4 CLOSED" in log.read_bytes() and g.identity(p, out) == pins,
            "guest closure",
        )
        with (case / "audit.log").open("xb") as audit:
            sp.run(
                ["e2fsck", "-fn", disk],
                stdout=audit,
                stderr=sp.STDOUT,
                env=env,
                check=True,
            )
            for name, pin in expected.items():
                sp.run(
                    ["debugfs", "-R", "dump /" + name + " " + name, disk],
                    cwd=case,
                    stdout=audit,
                    stderr=sp.STDOUT,
                    env=env,
                    check=True,
                )
                g.require(g.sha(case / name) == pin, "file content")
                (case / name).unlink()
        g.write(
            case / "end.json",
            {
                "end_ns": end,
                "console_sha256": g.sha(log),
                "disk_sha256": g.sha(disk),
                "audit_sha256": g.sha(case / "audit.log"),
                "start_sha256": g.sha(case / "start.json"),
                "files": expected,
            },
        )
        print(mem, "OK", flush=True)


if __name__ == "__main__":
    acquire(*[Path(s).resolve() for s in sys.argv[1:]])
