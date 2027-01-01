# SPDX-License-Identifier: GPL-3.0-or-later
"""Adapt the RX2 block ledger to the BBL-02 p1. Never touch the source."""
import json
from pathlib import Path
import struct
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"pack2"))
import bbl
from bbl import EXT, GEOMETRY, LIB, NF, RP, S, debug, digest, need, p1, read, rx1

BBL = "bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe"
MANIFEST = "050f36e8e10500c3e620e74d6f56d7d0edd504376300dca81ec94338b9f8de6f"
FIRST_FREE = 29823
FREE = 2945


def source(lab, v2):
    folder = lab/"raid1-bbl-02/a/v2"
    report = json.loads(read(folder/"p1.json", MANIFEST))
    src = folder/"candidate.ext4"
    need(src.stat().st_size == p1.SIZE and digest(read(src)) == report["p1"] == BBL, "BBL-02")
    need(report["kernel"] == v2["BASE"]["notes"] and report["variant"] == "RAID1-BBL-02" and
         report["fdt"] == v2["DTB"] and report["signed_for_device"] is False, "BBL-02 origin")
    fixed = report["files"]
    need(len(report["changed_files"]) == 7 and len(fixed) == 33 and
         set(report["changed_files"]) <= fixed.keys() and
         all(name.startswith("/") and not name.endswith((NF, RP)) for name in fixed), "BBL witness")
    return src, fixed


def plan(data, pins):
    need(set(data) == set(pins) and set(pins) == {NF,RP}, "module set")
    maps, cursor = {}, FIRST_FREE
    for name in GEOMETRY:
        if name not in pins:
            continue
        need(digest(data[name]) == pins[name], "module pin " + name)
        _, block, count = GEOMETRY[name]
        extra = (len(data[name])+S-1)//S - count
        need(0 <= extra <= 8, "unexpected size " + name)
        maps[name] = [*range(block,block+count), *range(cursor,cursor+extra)]
        cursor += extra
    return maps, cursor-FIRST_FREE


def delta(before, after, data, pins):
    need(len(before) == len(after) == p1.SIZE and digest(before) == BBL, "base geometry")
    maps, extra = plan(data, pins)
    expected = bytearray(before)
    # This image has one group. Only the free counts, used bits, inode
    # size/extents and corresponding checksums may change outside payload.
    checksums = [(2044,4),(S+24,2),(S+30,2),(S+56,2)]
    struct.pack_into("<I",expected,1024+12,FREE-extra)
    struct.pack_into("<H",expected,S+12,FREE-extra)
    for block in range(FIRST_FREE,FIRST_FREE+extra):
        byte,bit = divmod(block,8)
        need(not expected[17*S+byte] & (1<<bit), "allocated block")
        expected[17*S+byte] |= 1<<bit
    for name,blocks in maps.items():
        inode,_,count = GEOMETRY[name]
        start = 49*S + (inode-1)*256
        checksums.extend([(start+124,2),(start+130,2)])
        struct.pack_into("<I",expected,start+4,len(data[name]))
        if len(blocks) > count:
            struct.pack_into("<I",expected,start+28,len(blocks)*8)
            struct.pack_into("<H",expected,start+42,2)
            struct.pack_into("<IHHI",expected,start+64,count,len(blocks)-count,0,blocks[count])
        for pos,block in enumerate(blocks):
            expected[block*S:(block+1)*S] = data[name][pos*S:(pos+1)*S].ljust(S,b"\0")
    for off,size in checksums:
        expected[off:off+size] = after[off:off+size]
    need(expected == after, "unexpected p1 delta")
    return dict(changed_blocks=sum(before[b:b+S] != after[b:b+S] for b in range(0,p1.SIZE,S)),
                allocated_blocks=list(range(FIRST_FREE,FIRST_FREE+extra)), free_blocks=FREE-extra)


def create(src, dst, modules, pins):
    before = read(src,BBL)
    data = {k:read(modules/k,v) for k,v in pins.items()}
    maps, _ = plan(data,pins)
    with dst.open("xb") as f:
        f.write(before)
    epoch = struct.unpack_from("<I",before,1024+48)[0]
    for name,blocks in maps.items():
        path = LIB+"kernel/"+name
        count = GEOMETRY[name][2]
        need([int(v) for v in debug(dst,"blocks "+path).split()] == blocks[:count], "original map")
        for idx in range(count,len(blocks)):
            need(int(debug(dst,f"bmap -a {path} {idx}",epoch)) == blocks[idx], "new allocation")
        debug(dst,f"sif {path} size {len(data[name])}",epoch)
        need([int(v) for v in debug(dst,"blocks "+path).split()] == blocks, "new map")
    with dst.open("r+b") as f:
        for name,blocks in maps.items():
            for idx,block in enumerate(blocks):
                f.seek(block*S)
                f.write(data[name][idx*S:(idx+1)*S].ljust(S,b"\0"))
    image = read(dst)
    report = delta(before,image,data,pins)
    sp.run(["e2fsck","-fn",dst],capture_output=True,check=True)
    for name in pins:
        need(debug(dst,"cat "+LIB+"kernel/"+name) == data[name], "ELF readback")
    return dict(report,p1=digest(image),return_p1=BBL,e2fsck=True,bytes={k:len(v) for k,v in data.items()})
