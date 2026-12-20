# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded dynamic ARM926 traces of the exact MEM-02 static libc memcpy."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from mem02.libc import digest, elf_memcpy
from mem02.words import LAYOUT
from mem02.observed import PAIRS
from ram.study import check

PROBE = "dacd8d056a5a946dc3c87fa83b6a56f12ce00286a586d1143c13e2823e77339c"
BODY = "a94c0dd46965a22ea1270da31008176f5163ca6f4f9a91c17eca09a46a215fed"
BASE = 0x257b0
# PLD (back edge target), first LDM, STMIA, branch. Indexed by source
# misalignment after the destination has been brought to a word boundary.
LOOPS = ((0x257f4, 0x257f8, 0x25800, 0x25804),
         (0x258ec, 0x258f0, 0x2593c, 0x25940),
         (0x25994, 0x25998, 0x259e4, 0x259e8),
         (0x25a3c, 0x25a40, 0x25a8c, 0x25a90))
BASIC = ((0,0), (0,1), (1,0), (1,1))
SIZES = (31,32,33,63,64,65,128,160,1500,4096)
LONG = 120 * 1024
PC = re.compile(rb"^Trace \d+: .*?\[[0-9a-f]+/([0-9a-f]+)/", re.M)
REGS = re.compile(rb"^R00=([0-9a-f]+) R01=([0-9a-f]+) R02=([0-9a-f]+)", re.M)


def build(args, work):
    def tool(name, *argv):
        return subprocess.check_output([args.prefix + name, *argv], cwd=work, timeout=10)
    body = elf_memcpy(args.symbols)
    check(len(body) == 784 and sha256(body).hexdigest() == BODY, "wrong memcpy body")
    tool("strip", "-o", "stripped", args.symbols.resolve())
    check(digest(work / "stripped") == digest(args.probe) == PROBE, "probe/ELF mismatch")
    (work / "body.bin").write_bytes(body)
    tool("as", "-march=armv5te", "-o", "one.o", Path(__file__).with_name("one.S").resolve())
    tool("ld", "-Ttext=0x25000", "-o", "one", "one.o")
    check(elf_memcpy(work / "one") == body, "linked body changed")
    dis = tool("objdump", "--disassemble=memcpy", args.symbols.resolve()).decode()
    check(f"{BASE:08x} <memcpy>" in dis, "wrong symbol location")
    for start, load, store, end in LOOPS:
        for addr, op in zip((start,load,store,end), ("pld","ldm","stm","bcs")):
            check(re.search(rf"\b{addr:x}:\s+[a-f0-9]+\s+{op}", dis), "loop changed")


def run(qemu, n, s, d, work, blocks=False, registers=False):
    check(31 <= n <= (LONG if blocks else 4096) and 0 <= s <= 63 and 0 <= d <= 63, "bounds")
    single = [] if blocks else ["-one-insn-per-tb"]
    cpu = not blocks and (registers or n in (160,4096))
    mode = "exec,nochain,cpu" if cpu else "exec,nochain"
    p = subprocess.run([qemu,"-cpu","arm926",*single,"-d",mode,"-dfilter","0x257b0..0x25abf","./one"],
                       cwd=work, input=struct.pack("<III",n,s,d), capture_output=True,
                       check=True, timeout=10)
    pattern = (bytes(range(256))*((n+255)//256))[:n]
    check(p.stdout == bytes(64+d) + pattern + bytes(64-d), "copy or guard failure")
    pcs = [int(x,16) for x in PC.findall(p.stderr)]
    check(pcs and pcs[0] == BASE and pcs.count(BASE) == 1
          and all(BASE <= x < BASE+784 and not x%4 for x in pcs), "invalid trace")
    if cpu:
        regs = [tuple(int(x,16) for x in r) for r in REGS.findall(p.stderr)]
        check(len(regs) == len(pcs) and (regs[0][0]%64, regs[0][1]%64, regs[0][2]) == (d,s,n),
              "register trace mismatch")
    else:
        regs = None
    return pcs, regs


def analyze(pcs, regs, n, s, d):
    prefix = -d % 4
    shift = (s + prefix) % 4
    start, load, store, end = LOOPS[shift]
    turns, tail = divmod(n-prefix,32)
    check((0x25884 in pcs) == bool(prefix) and (0x258b4 in pcs) == bool(shift), "prologue")
    check(pcs[-1] == 0x25880 and pcs.count(store) == turns and pcs.count(load) == turns
          and sum(pcs.count(loop[2]) for loop in LOOPS) == turns, "loop count or return")
    check(pcs.count(start) == turns - int(turns > 0 and n-prefix < 128), "PLD count")
    width = (end - start)//4 + 1
    if turns > 1:
        i = pcs.index(end)+1
        check(pcs[i:i+width*(turns-1)] == list(range(start,end+4,4))*(turns-1), "back edge")
    phases = None
    if regs:
        dst, src, _ = regs[0]
        phase = src + prefix + ((-shift)%4)
        ldm = [r[1] for pc,r in zip(pcs, regs) if pc == load]
        stm = [r[0] for pc,r in zip(pcs, regs) if pc == store]
        check(ldm == [phase + 32*i for i in range(turns)], "LDM alignment")
        check(stm == [dst + prefix + 32*i for i in range(turns)], "STM alignment")
        phases = [ldm[0]%32, stm[0]%32]
    return [len(pcs), turns, tail], phases


def measure(qemu, s, d, work):
    rows = {}
    prefix = -d % 4
    shift = (s+prefix)%4
    start, _, _, end = LOOPS[shift]
    width = (end-start)//4 + 1
    for n in (SIZES if (s,d) in BASIC else (160,4096)):
        pcs, regs = run(qemu,n,s,d,work)
        row, phases = analyze(pcs,regs,n,s,d)
        rows[str(n)] = row
        if n == 160:
            reference, addresses = pcs, phases
        if n == 4096:
            check(phases == addresses, "register phases changed")
    # Long case uses one log entry per translation block. Its branch trace
    # must equal the 160 B trace with only extra trips around the same loop.
    short, _ = run(qemu,160,s,d,work,True)
    long, _ = run(qemu,LONG,s,d,work,True)
    extra = (LONG - 160)//32
    i = short.index(start)
    check(short.count(start) == rows["160"][1]-1 and long == short[:i]+[start]*extra+short[i:],
          "unexpected large-copy control flow")
    check(rows["4096"][0] == len(reference) + ((4096-160)//32)*width, "4096 B slope")
    return dict(prefix_B=prefix, shift_bits=8*shift, ldm_stm_mod32=addresses, steady_slots=width,
                single_step=rows, tb_120KiB_back_edges=long.count(start),
                inferred_slots_120KiB=len(reference)+width*extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--symbols", type=Path, required=True)
    parser.add_argument("--prefix", required=True, help="Absolute ARM GNU binutils prefix")
    parser.add_argument("--qemu", required=True, help="Absolute path or name in PATH")
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.work) as tmp:
        work = Path(tmp)
        build(args, work)
        rows = {f"{s}/{d}":measure(args.qemu,s,d,work) for s,d in BASIC+LAYOUT+PAIRS+((2,0),(0,4),(0,16),(0,24),(0,31),(0,32),(0,33))}
        for d in (4,16,24,32):
            cmp = rows[f"0/{d}"]
            check(cmp["single_step"]["4096"] == rows["0/0"]["single_step"]["4096"]
                  and cmp["ldm_stm_mod32"] == [0,d%32], "word-offset control")
        check(rows["0/33"]["single_step"]["4096"] == rows["0/1"]["single_step"]["4096"]
              and rows["0/33"]["ldm_stm_mod32"] == [4,4]
              and rows["0/31"]["ldm_stm_mod32"] == [4,0], "boundary control")
        for s,d in PAIRS:
            case = rows[f"{s}/{d}"]
            check(case["inferred_slots_120KiB"] == 19230 and case["ldm_stm_mod32"] == [s%32,d%32], "observed S1 phases")
        from mem02.asm.suffix import verify
        suffix = verify(args.qemu, work)
        print(json.dumps(dict(schema="mem02-arm-trace-v1", source_kind="emulated", fit_allowed=False,
                              memcpy_sha256=BODY, fields=["pc_visits","turns_32B","tail_B"], rows=rows, matched_suffix=suffix),
                         separators=(",",":")))


if __name__ == "__main__":
    main()
