"""Audit stand-alone ARMv5TE predicates. No workload, guest or target access."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from learn import rules


FLAGS = ["-march=armv5te", "-marm", "-mfloat-abi=soft", "-O2", "-ffreestanding",
         "-std=c11", "-Wall", "-Werror", "-fno-lto", "-fno-stack-protector"]


def source(catalog):
    lines = ["_Static_assert(sizeof(unsigned) == 4, \"word\");",
             "unsigned dynamic(unsigned x, unsigned m) {return (m >> x) & 1u;}"]
    for mask, item in catalog.items():
        expr = item["c"]
        lines.append(f"unsigned p{mask}(unsigned x) {{(void)x; return {expr};}}")
        for x in range(32):
            expanded = re.sub(r"\bx\b", f"{x}u", expr)
            lines.append(f'_Static_assert(({expanded}) == {(mask >> x) & 1}, "p{mask}/{x}");')
    return "\n".join(lines) + "\n"


def evaluate(code, regs):
    """Interpret only the observed straight-line subset, failing closed on changes."""
    z = None
    executed = 0
    for raw, op, args in code[:-1]:
        name = op.removesuffix("eq").removesuffix("ne")
        if name not in ("mov", "mvn", "lsr", "clz", "cmp", "tst", "and", "sub", "subs", "eor"):
            raise ValueError(f"unverified instruction {raw} {op}")
        if name != op:
            if z is None:
                raise ValueError("uninitialized flags")
            if z != op.endswith("eq"):
                continue
        executed += 1
        dest, *inputs = args.split(", ")
        if name in ("cmp", "tst"):
            inputs.insert(0, dest)
        elif dest not in {"r0", "r1", "r2", "r3", "ip"}:
            raise ValueError(f"unexpected register {dest}")
        values = [int(x[1:], 0) if x.startswith("#") else regs[x] for x in inputs]
        if name in ("mov", "mvn", "clz"):
            x, = values
            value = {"mov": x, "mvn": ~x, "clz": 32 - x.bit_length()}[name]
        else:
            x, y = values
            if name in ("cmp", "tst"):
                z = x == y if name == "cmp" else (x & y) == 0
                continue
            if name == "lsr":
                if not 0 < y < 32 and not (y == 0 and not inputs[1].startswith("#")):
                    raise ValueError("unverified shift")
                value = x >> y
            elif name == "and":
                value = x & y
            elif name == "eor":
                value = x ^ y
            else:
                value = x - y
        regs[dest] = value & 0xffffffff
        if name == "subs":
            z = regs[dest] == 0
    return regs["r0"], executed


def audit(code, masks, dynamic=False):
    if not code or code[-1] != ("e12fff1e", "bx", "lr"):
        raise ValueError("missing ARM return")
    active = []
    for mask in masks:
        for x in range(32):
            result, count = evaluate(code, {"r0": x, "r1": mask} if dynamic else {"r0": x})
            if result != ((mask >> x) & 1):
                raise ValueError(f"bad result for {mask}/{x}")
            active.append(count)
    return dict(checks=len(active), bytes=4*len(code), body_slots=len(code)-1,
                active_body_min=min(active), active_body_max=max(active),
                disassembly=[" ".join(row) for row in code])


def scan(text):
    blocks = {}
    for line in text.split("Disassembly of section .text:\n", 1)[1].splitlines():
        if not line.strip():
            continue
        if header := re.fullmatch(r"[a-f0-9]+ <(p\d+|dynamic)>:", line):
            key = header.group(1)
            if key in blocks:
                raise ValueError("duplicate symbol")
            blocks[key] = []
            continue
        insn = re.fullmatch(r"\s*[a-f0-9]+:\s+([a-f0-9]{8})\s+(\w+)\s+([^;]+)", line)
        if not insn:
            raise ValueError(f"unexpected instruction or relocation {line}")
        blocks[key].append(insn.groups())
    return blocks


def run(cc):
    if not cc.is_absolute() or not cc.name.endswith("gcc"):
        raise ValueError("provide absolute path to arm-linux-gcc")
    prefix = str(cc)[:-3]
    catalog = rules()
    if len(catalog) != 8:
        raise ValueError("unexpected catalog")
    c = source(catalog)
    with tempfile.TemporaryDirectory() as tmp:
        def tool(*args):
            return subprocess.check_output(args, cwd=tmp, text=True,
                                           env=dict(os.environ, LC_ALL="C", TMPDIR=tmp))
        Path(tmp, "policy.c").write_text(c, encoding="ascii")
        tool(cc, *FLAGS, "-c", "policy.c", "-o", "policy.o")
        attrs = tool(prefix+"readelf", "-A", "policy.o")
        if "Tag_CPU_arch: v5TE\n" not in attrs or "Tag_ARM_ISA_use: Yes" not in attrs:
            raise ValueError("wrong ISA")
        blocks = scan(tool(prefix+"objdump", "-dr", "policy.o"))
        if set(blocks) != {"dynamic", *(f"p{m}" for m in catalog)}:
            raise ValueError("unexpected symbols")
        return dict(compiler=tool(cc, "--version").splitlines()[0],
                    objdump=tool(prefix+"objdump", "--version").splitlines()[0],
                    flags=FLAGS, arch="ARMv5TE", source_sha256=sha256(c.encode()).hexdigest(),
                    object_sha256=sha256(Path(tmp, "policy.o").read_bytes()).hexdigest(),
                    dynamic=audit(blocks["dynamic"], catalog, True),
                    rules={m:dict(item, **audit(blocks[f"p{m}"], [m])) for m,item in catalog.items()},
                    units="bytes include bx lr, body slots exclude return, active excludes false predicates",
                    limits="Static predicates with inputs in registers. No signal collection, memory traffic "
                           "for inputs, yield, caller, scheduler, inlining, cycle or per-MiB estimate.")


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2, sort_keys=True))
