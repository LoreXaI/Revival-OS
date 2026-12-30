# SPDX-License-Identifier: GPL-3.0-or-later
"""Private, reproducible p1 profiles based on the frozen BBL image only."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"pack"))
import package_rx as rx1
import p1
from p1 import NF, RP, S, LIB, debug, digest, need, read


BBL = "162452671d958dcd62f2b15339bd646cca65e8cfecdc972cdab7282e5abb8ac3"
MANIFEST = "9522a18ddbcdd9c7db129a3b0de953f3abd8f9fa66e861a0940ee74e35d7efa4"
EXT = "fs/ext4/ext4.ko"
# inode number, first block, number of blocks
GEOMETRY = {NF:(1345,26671,32), RP:(1358,26751,73), EXT:(1336,26486,131)}
FIRST_FREE = 29810


def source(lab, v2):
    folder = lab/"raid1-bbl-01/c/final"
    report = json.loads(read(folder/"p1.json", MANIFEST))
    src = folder/"candidate.ext4"
    need(src.stat().st_size == p1.SIZE and digest(read(src)) == report["p1"] == BBL, "BBL")
    need(report["kernel"] == v2["BASE"]["notes"] and report["source"] == p1.OPT and
         report["fdt"] == v2["DTB"] and report["signed_for_device"] is False, "BBL origin")
    need(len(report["changed_files"]) == 18 and
         set(report["changed_files"]) <= report["files"].keys(), "BBL witness")
    return src, report["files"]


def plan(data, pins):
    need(set(data) == set(pins) and set(pins) in ({NF,RP}, {NF,RP,EXT}), "module set")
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
    struct.pack_into("<I",expected,1024+12,2958-extra)
    struct.pack_into("<H",expected,S+12,2958-extra)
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
                allocated_blocks=list(range(FIRST_FREE,FIRST_FREE+extra)), free_blocks=2958-extra)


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


def preserve(src, dst, pin):
    need(src.is_file() and not src.is_symlink() and digest(read(src))==pin, "verified input")
    with src.open("rb") as source_file, dst.open("xb") as output_file:
        shutil.copyfileobj(source_file,output_file)
    read(dst,pin)


def control(lab, work, output):
    v2 = rx1.tools()
    src, fixed = source(lab,v2)
    need(not output.exists() and not output.is_symlink(), "new private output")
    base = lab/"hr-softirq-01/a/base"
    _, old = v2["check_build"](base,False)
    p1.catalogue(src,old,fixed,v2)
    builds = [work/"target",work/"replica"]
    for path in (base,src.parent,*builds,lab/"diag-v3-rx/c/kit"):
        need(not output.resolve().is_relative_to(path.resolve()), "immutable input")
    modules = [rx1.verify_build(v2,base,old,path) for path in builds]
    need(modules[0] == modules[1], "repeated RX1")
    need(all(not (builds[0]/key).samefile(builds[1]/key) for key in v2["BASE"]), "independent")
    with tempfile.TemporaryDirectory() as tmp:
        images = [Path(tmp)/(p.name+".ext4") for p in builds]
        trials = [create(src,d,p/"modules"/v2["LIB"]/"kernel",p1.PINS)
                  for p,d in zip(builds,images,strict=True)]
        need(trials[0] == trials[1] and read(images[0]) == read(images[1]), "replicas")
        cat = p1.catalogue(images[0],modules[0][1],fixed,v2)
        original = lab/"diag-v3-rx/c/kit/diag.json"
        read(original,rx1.KIT_PIN)
        result = dict(trials[0],control="RX1-BBL",rx1_reference=rx1.KIT_PIN,
                      kernel_notes=rx1.NOTES, bbl_manifest=MANIFEST, catalogued=cat["catalogued"],
                      modules=p1.PINS, checked_files=len(fixed), bbl_changed_files=18,
                      builds=2, installed=False, physical_authorization=False, signed_for_device=False)
        output.mkdir(mode=0o700)
        preserve(images[0],output/"candidate.ext4",result["p1"])
        (output/"p1.json").write_bytes(rx1.encode(result))
        return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("lab","work","output"):
        parser.add_argument(name,type=Path)
    print(json.dumps(control(**vars(parser.parse_args())),sort_keys=True,indent=2))
