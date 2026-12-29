# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a static RAM2 user binary and audit A32 instructions. Never executes it."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "raid1-opt-01"
PINS = {
    "C4.patch": "e3ad15f877465134ed764708e7eccc6f64200fa463c69e71abf1811c218ab5f8",
    "LDMIA.patch": "8013b70a65a06f8870f90886b1ef957a19a0cde21c16399ed2826c48d96c6470",
}
FLAGS = ("-fno-strict-aliasing -fno-builtin -Os -Wall -Wextra -Werror "
         "-fno-stack-protector -march=armv5te -mfloat-abi=soft -marm -mtune=xscale "
         "-mapcs -mno-sched-prolog -fno-omit-frame-pointer -fconserve-stack -static").split()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def run(*args, cwd=HERE):
    return subprocess.check_output(args, cwd=cwd, text=True, timeout=60)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def baseline():
    bodies = []
    for patch, name in zip(PINS, ("c4", "original"), strict=True):
        src = BASE / patch
        need(digest(src) == PINS[patch], patch)
        first_hunk = src.read_text().split("\n@@ ")[1]
        helper = "\n".join(line[1:] for line in first_hunk.splitlines() if line.startswith("+"))
        need(helper.count("raid1_different(") == 1, name)
        bodies.append(helper.replace("raid1_different(", name + "("))
    return "\n".join(bodies) + "\n"


def audit(words, name):
    """Match exact ARM-state opcodes and branch targets, not source strings."""
    first, = [i for i in range(len(words)) if words[i] & 0xFFF0FFFF == 0xE8B00078][:1]
    pl = name == "u32_pld"
    begin = first - (2 if pl else 0)
    ra, rb = [(words[first+i] >> 16) & 15 for i in (0,1)]
    loads = [0xE8B00078 | ra << 16, 0xE8B01380 | rb << 16]
    rest = [0x01540008, 0x01550009, 0x0156000C]
    line = loads + [0xE1530007] + rest
    step = 16 if name == "original" else 32
    if step == 32:
        line += loads + [0x01530007] + rest
    need(words[first:first+len(line)] == line, "comparison " + name)
    stop = first + len(line)
    count = (words[stop+1] >> 12) & 15
    need(len({ra, rb, count}) == 3 and {ra, rb, count} <= {0, 1, 2, 10, 11, 14}, "clobber")
    need(words[stop+1] == (0xE2500000 | count << 16 | count << 12 | step), "subs")
    def branch(pos, target):
        need(words[pos] == (0x1A000000 | ((target-pos-2) & 0xFFFFFF)), "bne")
    branch(stop+2, begin)
    exit_pos = stop+3
    if pl:
        need(words[begin:first] == [0xF5D0F020 | r << 16 for r in (ra, rb)], "pld +32")
        need(words[exit_pos:exit_pos+len(line)] == line, "unhinted tail")
        exit_pos += len(line)
        need(words[exit_pos] == (0x13A00001 | count << 12), "last mismatch")
        exit_pos += 1
    branch(stop, exit_pos)
    need(sum(w >> 28 == 15 for w in words) == 2*int(pl), "unexpected unconditional extension")
    rounds = 4096//step-int(pl)
    hints = [i*step+32 for i in range(rounds)] if pl else []
    need(all(0 <= i <= 4096-32 for i in hints), "prefetch outside")
    return dict(registers=[ra, rb, count], loop_step_B=step, rounds=rounds,
                equal_loop_slots=rounds*(stop+3-begin)+exit_pos-stop-3,
                hints_per_input=len(hints), last_hint_B=hints[-1] if hints else None)


def build(cc, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    (out/"baseline.inc").write_text(baseline())
    binary = out/"ram2"
    run(cc, *FLAGS, "-I", out, "ram.c", "-o", binary)
    od = cc.with_name(cc.name.removesuffix("gcc") + "objdump")
    elf = cc.with_name(cc.name.removesuffix("gcc") + "readelf")
    headers = run(elf, "-hlA", binary)
    need("INTERP" not in headers and "ARM" in headers and "soft-float ABI" in headers,
         "static ARM EABI")
    (out/"elf.txt").write_text(headers)
    info, parts = {}, []
    for name in ("c4","original","u32","u32_pld","abi","counted"):
        text = run(od, "-d", "--disassemble="+name, "ram2", cwd=out)
        words = [int(x, 16) for x in re.findall(r"^\s*[0-9a-f]+:\s+([0-9a-f]{8})\s",
                                               text, flags=re.MULTILINE)]
        need(words, "missing " + name)
        parts.append(text)
        summary = dict(bytes=4*len(words), body_sha256=sha256(
            b"".join(w.to_bytes(4,"little") for w in words)).hexdigest())
        if name in ("original","u32","u32_pld"):
            summary.update(audit(words, name))
        if name not in ("abi", "counted"):
            need(re.findall(r"\bbl\s+\w+ <([^>]+)>", text) == ["counted"], "fallback " + name)
        info[name] = summary
    (out/"asm.txt").write_text("".join(parts))
    result = dict(compiler=run(cc,"--version").splitlines()[0], flags=FLAGS,
                  sources={f: digest(HERE/f) for f in ("ram.c", "variants.h", "build.py")},
                  patches=PINS, files={f: digest(out/f) for f in
                                      ("baseline.inc","ram2","asm.txt","elf.txt")},
                  body=info, binary_bytes=binary.stat().st_size)
    (out/"build.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(digest(binary), digest(out/"build.json"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cc", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    build(args.cc.absolute(), args.out.absolute())
