# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a standalone test, optionally verify both functions against H3/96."""

import hashlib
import os
import re
import subprocess as sp
import sys
from pathlib import Path

from phy01.sata_cost.measure import paths

from . import HERE, check, dump, sha

LINUX = {
    "lib/bitmap.c": "c616e82207126892621e6285f1d29690b1da0c8f167cab3b9ec898b559942806",
    "drivers/md/raid1.c": "2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00",
}
FLAGS = "-DEXTRACTED_MD -fno-strict-aliasing -fno-builtin -Os -Wall -Wextra -Werror -fno-stack-protector".split()
ARM = "-march=armv5te -mfloat-abi=soft -marm -mtune=xscale -mapcs -mno-sched-prolog -fno-omit-frame-pointer -fconserve-stack -static".split()
NAMES = ("reference", "single", "four", "bitmap", "lines")
CASES = [(4096, -1), (4096, 0), (4096, 31), (4096, 4095), (3584, -1), (511, 510)]
VMLINUX = "e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d"


def run(*cmd):
    return sp.check_output(list(map(str, cmd)), timeout=150, text=True)


def body(od, binary, symbol):
    text = run(od, "-d", "--disassemble=" + symbol, binary)
    words = {
        int(a, 16): w
        for a, w in re.findall(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s", text, re.M)
    }
    check(len(words) > 0, symbol)
    return words


def execute(tree, cc, qemu, work, vmlinux=None):
    os.umask(0o077)
    work.mkdir(parents=True, mode=0o700)
    for name, pin in LINUX.items():
        check(sha(tree / name) == pin, name)
    for name, src, key, prefix in [
        ("bitmap", "lib/bitmap.c", "bool __bitmap_equal(", "FN "),
        ("checks", "drivers/md/raid1.c", "static void process_checks(", ""),
    ]:
        code = (tree / src).read_text()
        start = code.index(key)
        (work / (name + ".inc")).write_text(
            prefix + code[start : code.index("\n}", start) + 2] + "\n"
        )
    binary = work / "page-arm"
    od = cc.with_name(cc.name.removesuffix("gcc") + "objdump")
    run(cc, *FLAGS, *ARM, "-I", work, HERE / "page.c", "-o", binary)
    run(
        "gcc",
        *FLAGS,
        "-O2",
        "-fsanitize=address,undefined",
        "-fno-sanitize-recover=all",
        "-no-pie",
        "-I",
        work,
        HERE / "page.c",
        "-o",
        work / "host",
    )
    funcs = {key: body(od, binary, key) for key in (*NAMES, "__bitmap_equal")}
    hashes = {}
    for name, original in [
        ("reference", "memcmp"),
        ("__bitmap_equal", "__bitmap_equal"),
    ]:
        words = list(funcs[name].values())
        hashes[name] = hashlib.sha256(
            b"".join(bytes.fromhex(w)[::-1] for w in words)
        ).hexdigest()
        if vmlinux is not None:
            check(sha(vmlinux) == VMLINUX)
            check(words == list(body(od, vmlinux, original).values()), name)
    pre = [qemu, "-cpu", "arm926"]
    for platform, cmd, count in [
        ("host", [work / "host"], 552),
        ("arm", [*pre, binary], 690),
    ]:
        text = run(*cmd)
        check(
            text.splitlines()[:2] == ["predicates 159746", f"decisions {count}"],
            platform,
        )
        (work / (platform + ".txt")).write_text(text)
    nm = run("nm", "-n", binary)
    bounds = [
        int(re.search(r"^([0-9a-f]+) . cost_" + k + "$", nm, re.M)[1], 16)
        for k in ("first", "last")
    ]
    rows = []
    for n, pos in CASES:
        for i, key in enumerate(NAMES):
            log = work / "trace"
            run(
                *pre,
                "-one-insn-per-tb",
                "-d",
                "exec,nochain",
                "-D",
                log,
                binary,
                i,
                n,
                pos,
            )
            path = paths(log.read_text(), *bounds)
            log.unlink()
            slots = {
                name: sum(v in addresses for v in path)
                for name, addresses in funcs.items()
            }
            check(slots[key] > 0)
            if n == 4096:
                check(bool(slots["reference"]) == (i == 0))
                check(bool(slots["__bitmap_equal"]) == (i == 3))
            if n < PAGE and key in ("bitmap", "lines"):
                check(slots["reference"] > 0)
            rows.append(
                dict(
                    method=key,
                    length=n,
                    difference=pos,
                    slots=slots,
                    steps=sum(slots.values()),
                    outside=len(path) - sum(slots.values()),
                )
            )
    check(len(set(r["outside"] for r in rows)) == 1)
    result = dict(
        hashes=hashes,
        flags=FLAGS + ARM,
        source=LINUX,
        functions_B={k: 4 * len(f) for k, f in funcs.items()},
        predicates=159746,
        decisions_host=552,
        decisions_arm=690,
        rows=rows,
        compiler=run(cc, "-dumpfullversion").strip(),
        qemu=run(qemu, "--version").splitlines()[0],
    )
    (work / "page.json").write_text(dump(result))
    return result


PAGE = 4096
if __name__ == "__main__":
    print(dump(execute(*[Path(v).absolute() for v in sys.argv[1:]])), end="")


def verify(data):
    check(data["source"] == LINUX and data["flags"] == FLAGS + ARM)
    check(
        data["hashes"]
        == dict(
            reference="63127aed706bc12c3477f4fbf4722ba28edf6ffa7f567a3f815f8fc279a6fcde",
            __bitmap_equal="7e4a9441aeb3618cce783a481d235773dcc63e2076ea2c4d6984b4d981d6269b",
        )
    )
    check(
        (data["predicates"], data["decisions_host"], data["decisions_arm"])
        == (159746, 552, 690)
    )
    for (n, pos, key), row in zip(
        ((n, pos, k) for n, pos in CASES for k in NAMES), data["rows"], strict=True
    ):
        check((row["length"], row["difference"], row["method"]) == (n, pos, key))
        slots = row["slots"]
        check(
            set(slots) == set(NAMES) | {"__bitmap_equal"} and min(slots.values()) >= 0
        )
        check(
            slots[key] > 0
            and row["steps"] == sum(slots.values())
            and row["outside"] == 5
        )
        if key == "reference":
            check(row["steps"] == (8 * n + 10 if pos < 0 else 8 * pos + 12))
        if key == "bitmap":
            check((slots["__bitmap_equal"] > 0) == (n == 4096))
            check((slots["reference"] > 0) == (n != 4096))
        if n == 4096 and pos < 0 and key != "reference":
            check(row["steps"] < 32778 / 2)
