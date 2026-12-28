#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay the pinned 96/DIAG comparator and delimit S5/S7 attribution, offline."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from reduce import decode, md, require

CONFIG = "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06"
RAID1 = "017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073"
MODULE = "/lib/modules/6.12.119-lcd-lab-revival-direct-services/kernel/drivers/md/raid1.ko"
BUILDS = {
    "96": ("e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d",
           "b4a5403abf2528fe82fd61ae058fe2ba23d5756993fce432f3ccea2c14aa54c2"),
    "diag_v1": ("7c6da053e5d2f5fc1388316f8122f8dc181d56eea34a686898cfde179db437aa",
                "9e3f6bfd7f5dfa35168f81ee76fd5cb8217c99cc7bb89273610dbb14cecdd35c"),
}
GUEST = "e934143f1e28e3c2f6c7be0591d123108f2d57e9557288c6039e274ecec279b4"
SOLO = "b8f265fee7103bf78e585ea73bbbc729373098d94e9ab846031d8cd17aaeec11"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, expected):
    require(path.is_file(), "regular file")
    data = path.read_bytes()
    require(sha(data) == expected, "input changed")
    return data


def run(*argv):
    return sp.check_output(argv, text=True, timeout=30, stderr=sp.PIPE)


def audit(obj, p1, name, prefix, tmp):
    kernel, image = BUILDS[name]
    config = checked(obj / ".config", CONFIG).decode()
    keys = ("CPU_32v5", "CPU_FEROCEON", "PAGE_SIZE_4KB", "MD_RAID1", "PREEMPT_NONE",
            "HIGHMEM", "HAVE_EFFICIENT_UNALIGNED_ACCESS", "IRQ_TIME_ACCOUNTING")
    options = dict(re.findall(r"^CONFIG_(\w+)=(\w+)$", config, re.M))
    flags = {k: options.get(k, "n") for k in keys}
    require(list(flags.values()) == ["y","y","y","m","y","n","n","n"], "wrong target")
    checked(obj / "vmlinux", kernel)
    checked(p1, image)
    data = sp.check_output(["debugfs", "-R", "cat " + MODULE, p1], stderr=sp.PIPE)
    require(sha(data) == RAID1, "module")
    mod = tmp / "raid1.ko"
    mod.write_bytes(data)
    asm = run(prefix+"objdump", "-dr", mod)
    calls = re.findall(r"^\s*([0-9a-f]+): R_ARM_CALL\s+(memcmp|bcmp)\s*$", asm, re.M)
    require(calls == [("57e8","memcmp")] and "phy01_" not in asm, "unexpected call")
    owner = re.findall(r"^([0-9a-f]+) <([^>]+)>:", asm.split("57e8: R_ARM_CALL")[0], re.M)[-1]
    require(owner == ("00004df0","raid1d") and "<process_checks>:" not in asm, "caller")
    syms = run(prefix+"nm", "-S", obj / "vmlinux")
    addresses = {}
    for symbol in ("memcmp","bcmp"):
        addr, size = re.findall(rf"^(\w+) (\w+) T {symbol}$", syms, re.M)[0]
        addresses[symbol] = addr
        require(f"__ksymtab_{symbol}" in syms, "export")
        if symbol == "memcmp":
            require(int(size,16) == 64, "unexpected length")
    fn = run(prefix+"objdump", "-d", "--disassemble=memcmp", obj / "vmlinux")
    words = re.findall(r"^([0-9a-f]+):\s+([0-9a-f]{8})\s+", fn, re.M)
    pc = int(addresses["memcmp"],16)
    require([int(a,16) for a,_ in words] == list(range(pc,pc+64,4)), "incomplete code")
    code = b"".join(int(w,16).to_bytes(4,"little") for _,w in words)
    return code, dict(vmlinux_sha256=kernel, p1_sha256=image, symbols=addresses,
                      comparator_sha256=sha(code), module_sha256=sha(data), config=flags,
                      call="raid1d+0x9f8 (.text+0x57e8) R_ARM_CALL memcmp",
                      compiler=re.search('CONFIG_CC_VERSION_TEXT="([^"]+)"',config)[1])


def replay(code, prefix, qemu, tmp):
    # Both functions are identical, position-independent and have no external calls.
    # No C compiler, libc or generated substitute comparator participates.
    (tmp/"cmp.bin").write_bytes(code)
    asm = tmp/"test.S"
    obj, elf = tmp/"test.o", tmp/"test"
    asm.write_text("""
    .syntax unified
    .arm
    .text
    .global _start
_start:
    ldr r4, =left
    ldr r5, =right
    mov r6, #0
again:
    mov r0, r4
    mov r1, r5
    mov r2, #4096
    bl actual
    cmp r0, #0
    bne failure
    add r6, r6, #1
    cmp r6, #2
    blt again
    mov r0, #0
    b exit
failure:
    mov r0, #1
exit:
    mov r7, #1
    svc #0
    .ltorg
actual:
    .incbin "cmp.bin"
    .data
    .balign 4096
left:
    .fill 1024,4,0x80f53ca1
right:
    .fill 1024,4,0x80f53ca1
""")
    run(prefix+"as", "-march=armv5te", "-I", tmp, "-o", obj, asm)
    run(prefix+"ld", "-static", "-o", elf, obj)
    nm = run(prefix+"nm", elf)
    def address(label):
        return int(re.search(rf"^(\w+) . {label}$", nm, re.M)[1],16)
    require(address("left") % 4096 == 0 and address("right")-address("left")==4096, "pages")
    pc = address("actual")
    log = tmp/"pc.log"
    run(qemu,"-cpu","arm926","-one-insn-per-tb","-d","exec,nochain","-D",log,elf)
    path = [int(a,16)-pc for a in re.findall(r"Trace \d+: .*?\[[0-9a-f]+/([0-9a-f]+)/",log.read_text())
            if pc <= int(a,16) < pc+64]
    # The conditional return occupies a slot but does not restore registers on equality.
    iteration = [24,28,40,44,48,52,56,60]
    page = list(range(0,24,4))+iteration*4096+[24,28,32,36]
    require(path == 2*page, "unexpected control flow")
    return dict(cpu="arm926", qemu=run(qemu,"--version").splitlines()[0],
                identical_calls=2, page_bytes=4096, equal_loop_offsets=iteration,
                slots_per_call=len(page), predicated_returns_not_taken=page.count(52),
                byte_loads=page.count(40)+page.count(44), result=0)


def worker(rows):
    done = [(pid,x) for _,pid,n,x in rows if n == "md_done_sync"]
    require(done and len({p for p,_ in done}) == 1, "ambiguous worker")
    target = done[0][0]
    start, current, spans = None, None, []
    count = 0
    for ns,pid,name,x in rows:
        if name == "sched_switch":
            require(pid == x["prev"] and current in (None,pid), "broken switches")
            current = x["next"]
            if pid == target:
                require(start is not None and ns>=start, "missing switch in")
                spans.append((ns-start,count))
                start = None
                count = 0
            if current == target:
                start = ns
        if name == "md_done_sync":
            require(start is not None and current==target and x["ok"]==1 and x["sectors"]==128,
                    "uncovered or abnormal completion")
            count += 1
    require(start is None and sum(c for _,c in spans)==len(done), "partial interval")
    return dict(completions=len(done), complete_slices=len(spans),
                slices_by_completions={str(k):v for k,v in Counter(c for _,c in spans).items()},
                scheduled_ns=sum(t for t,_ in spans),
                scheduled_ns_in_slices_with_completions=sum(t for t,c in spans if c),
                comparison_ns=None)


def budget(solo, trace):
    require(solo["span_s"]>0 and solo["progress_KiB"]>0, "missing dose")
    rate = solo["progress_KiB"] * 1024 / solo["span_s"]
    blocks = rate/65536
    return dict(source_progress_KiB=solo["progress_KiB"], source_span_s=round(solo["span_s"],2),
                equivalent_blocks_s=round(blocks,4), equivalent_pages_s=round(rate/4096,4),
                load_bytes_s=round(rate*2), slots_s=round(trace["slots_per_call"]*rate/4096),
                cycles_per_byte_available_at_1600MHz=round(1.6e9/rate,4),
                for_half_core_cycles_per_byte=round(8e8/rate,4),
                page_pair_seconds_to_65535_records_if_alone=round(65535/(rate/4096*2),3),
                pp_per_us_of_extra_work_per_block=round(100*blocks/1e6,5),
                per_page_two_events_B_s=round(rate/4096*2*64),
                per_block_two_events_B_s=round(blocks*2*64),
                per_block_one_event_B_s=round(blocks*64),
                one_summary_every_64_blocks_B_s=round(blocks),
                share_pct_by_assumed_cycles_per_byte={str(c):round(100*c*rate/1.6e9,3)
                                                       for c in (4,8,12,16,20)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base","p1","diag","p1diag","guest","solo"):
        parser.add_argument(key,type=Path)
    parser.add_argument("prefix")
    parser.add_argument("qemu")
    a = parser.parse_args()
    with TemporaryDirectory() as work:
        tmp = Path(work)
        code, normal = audit(a.base,a.p1,"96",a.prefix,tmp)
        other, diag = audit(a.diag,a.p1diag,"diag_v1",a.prefix,tmp)
        require(code==other, "different comparators")
        trace = replay(code,a.prefix,a.qemu,tmp)
    hdr, rows = decode(checked(a.guest,GUEST),80,0)
    require(hdr["lost"]==0 and hdr["reason"]==1 and md(rows)["checked"]==343, "guest")
    solo = json.loads(checked(a.solo,SOLO))["solo"]
    print(json.dumps(dict(schema="phy01-raid1-compare-v1", config_sha256=CONFIG,
        base=normal,diag=diag, arm=trace, guest_sha256=GUEST, guest=worker(rows),
        solo_sha256=SOLO, conditional=budget(solo,trace),
        limits="Equal full pages on a healthy two-member mirror assumed for dose. "
               "No Feroceon cycle count, throughput gain or physical timing inferred."),
        indent=2,sort_keys=True))


if __name__=="__main__":
    main()
