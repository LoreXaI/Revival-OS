#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the reduced RX2 result and optionally two packages.
No real NOR baseline, device, mount, module load or network is required.
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess as sp
import tempfile
import zlib

import package as pkg
from package import KERNEL, RAM, volume as vol, digest, need, p1, read, rootfs
from verify import H3, PREFIX, RAM as STOCK, SIDES, dependencies, reject
from verify_rx2 import catalogue, sums

RX2_ROOT = "3723d9ecce5dcdf5a63e4ddfad03047923f43f9b5fb0d2447a3920721cab51d5"
HISTORICAL_RX2 = "736fc776684fa754cb384a3c2662a91a6c63d3f919ead75f1aa322cd20c69471"
RETURN = "ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87"


def public(d, unified=False):
    v2 = pkg.rx1.tools()
    profile, label = (pkg.UNIFIED, pkg.UNIFIED_LABEL) if unified else (pkg.PROFILE, pkg.LABEL)
    if unified:
        need(all(d["abi"]["sources"].get(name) == pin for name,pin in pkg.UNIFIED_SOURCES.items())
             and d["mac"] == pkg.RX_MAC and d["p1"] == pkg.RX_P1, "unified provenance")
    need(d["profile"] == profile and d["label"] == label.decode() and
         d["schema"] == 5 and d["rootfs_change"] is False, "profile")
    need(d["builds"] == d["p1_replicas"] == d["rootfs_copies"] == 2 and
         all(d[k] is False for k in ("physical_authorization","installed","signed_for_device")),
         "unapproved offline build")
    need(d["config"]==v2["CONFIG"] and d["return_notes"]==v2["BASE"]["notes"] and
         d["notes"]!=d["return_notes"] and d["dtb"]==v2["DTB"] and
         d["symvers"]!=v2["SYMVERS"]==d["return_symvers"] and
         d["mac"]!=v2["BASE"][pkg.rx1.MAC] and d["abi"]["modversions"] is False and
         d["prefix_free_B"] + d["image_B"] == PREFIX and d["prefix_free_B"] > 0,
         "kernel")
    need(d["exports"] == pkg.EXPORTS and set(d["changed_modules"]) == set(pkg.HOOKS) and
         d["compared_modules"] == 50 and d["p1_catalogued"] == 49 and
         d["checked_files"] == 33 and d["bbl_manifest"] == vol.MANIFEST, "catalogue")
    need(d["return_p1"] == vol.BBL == d["p1_build"]["return_p1"] and
         d["p1"] == d["p1_build"]["p1"] and d["p1"] not in (vol.BBL,HISTORICAL_RX2) and
         d["p1_build"]["e2fsck"] is True and
         digest(f'{d["p1"]}  forward.ext4\n{vol.BBL}  return.ext4\n'.encode()) ==
         d["p1_manifest"], "p1")
    c = d["cpio"]
    need(d["return_rootfs"] == STOCK == d["rootfs"] and c["gzip_free_B"] > 0 and
         c["catalogued"] == 25 and len(c["usb_root"]) == 12 and vol.EXT in c["usb_root"] and
         set(c["rescue_only_deltas"]) == set(v2["OLD_CPIO"])|set(pkg.HOOKS) and
         not set(c["usb_root"]) & c["rescue_only_deltas"].keys(), "USB handoff")
    need(digest(sums(d["uImage"],d["rootfs"])) == d["forward"] and
         digest(sums(H3,STOCK)) == d["rollback"] == RETURN, "pair manifest")


def header(image, d):
    body = image[64:]
    need(len(image) == d["image_B"], "legacy size")
    raw = struct.pack(">7I4B32s",0x27051956,0,0,len(body),0x4000000,
                      0x4000000,zlib.crc32(body),5,2,2,0,d["label"].encode("ascii"))
    expected = raw[:4] + struct.pack(">I",zlib.crc32(raw)) + raw[8:]
    need(image[:64] == expected and expected[4:8].hex() == d["header_crc32"] and
         expected[24:28].hex() == d["data_crc32"], "U-Boot")
    start,end = struct.unpack_from("<II",body,40)
    size = end - start
    need(0 < size < len(body) and not size % 8 and
         digest(body[:size]) == d["zImage"] and digest(body[size:]) == d["dtb"], "kernel + DTB")
    for pad, field in ((b"\xff", "forward_prefix"), (b"\x00", "forward_prefix_00")):
        need(digest(image.ljust(PREFIX,pad)) == d[field], field)


def binding(pair, side, d):
    expected = {"forward":(d["uImage"],d["rootfs"],d["p1"]),
                "return":(H3,STOCK,vol.BBL)}
    need(pair == expected.get(side), "kernel, RootFS1 and p1 must agree")


def synthetic(folder):
    # Exercise the existing offline preflight against generated inert bytes.
    kit = pkg.rx1.tools()["KIT"]
    table = "dev:    size   erasesize  name\n"
    for i,(name,_,length) in enumerate(kit["LAYOUT"]):
        label = "RootFS" if name == "RootFS1" else name
        table += f'mtd{i}: {length:08x} 00040000 "{label}"\n'
    def composed(side):
        data = bytearray(b"\xa5" * (16 << 20))
        data[2<<20:(2<<20)+PREFIX] = read(folder/side/KERNEL).ljust(PREFIX,b"\xff")
        data[4<<20:13<<20] = read(folder/side/RAM)
        return data
    with tempfile.TemporaryDirectory() as tmp:
        layout,first,second = (Path(tmp)/k for k in ("layout","first","second"))
        layout.write_text(table)
        baseline = composed("return")
        before = baseline
        for side in SIDES:
            first.write_bytes(before)
            second.write_bytes(before)
            report = kit["report"](layout,first,second,folder/side)
            after = composed(side)
            need(report["nor"]["expected_sha256"] == digest(after) and
                 [(r["offset_bytes"],r["length_bytes"]) for r in report["replacement_ranges"]]
                 == [(2<<20,PREFIX),(4<<20,9<<20)], "two NOR regions")
            changes = [r for r in report["replacement_ranges"]
                       if r["before_sha256"] != r["expected_sha256"]]
            need(len(changes) == 1 and changes[0]["region"] == "mtd1 prefix" and
                 before[4<<20:13<<20] == after[4<<20:13<<20], "unexpected mtd2 change")
            before = after
        need(before == baseline, "return")


def compare(a, b, d):
    names = {"diag.json","p1/SHA256SUMS"}
    for side in SIDES:
        names.update([side+"/"+f for f in (KERNEL,RAM,"SHA256SUMS")])
        names.add("p1/"+side+".ext4")
    for root in (a,b):
        paths = list(root.rglob("*"))
        need(not root.is_symlink() and not any(p.is_symlink() for p in paths), "symlink")
        need({str(p.relative_to(root)) for p in paths} == names | {"p1",*SIDES}, "file set")
    for name in sorted(names):
        need(not (a/name).samefile(b/name) and read(a/name) == read(b/name), name)
    private = json.loads(read(a/"diag.json",d["receipt"]))
    for k in d.keys() & private.keys():
        need(d[k] == private[k], "receipt mismatch " + k)
    read(a/"p1/SHA256SUMS",d["p1_manifest"])
    modules, archives = {}, {}
    n = 0
    for side in SIDES:
        img = read(a/side/KERNEL)
        ram = read(a/side/RAM)
        volume = a/"p1"/(side+".ext4")
        triple = (digest(img), digest(ram), digest(read(volume)))
        binding(triple,side,d)
        need(read(a/side/"SHA256SUMS") == sums(*triple[:2]), "pair readback")
        for idx,other in enumerate((H3,STOCK,vol.BBL) if side=="forward" else
                                   (d["uImage"],d["rootfs"],d["p1"])):
            if idx == 1:
                other = RX2_ROOT
            n += reject(binding,(*triple[:idx],other,*triple[idx+1:]),side,d)
        n += reject(binding,(*triple[:2],HISTORICAL_RX2),side,d)
        sp.run(["e2fsck","-fn",volume],capture_output=True,check=True)
        dependencies(volume)
        modules[side] = {k:p1.debug(volume,"cat "+p1.LIB+"kernel/"+k) for k in pkg.HOOKS}
        ext = p1.debug(volume,"cat "+p1.LIB+"kernel/"+vol.EXT)
        need(digest(ext)==d["ext4"], "stock ext4.ko")
        archives[side] = catalogue(ram,ext)
        n += reject(catalogue,ram,ext[:-1])
        n += reject(rootfs.expand,ram[:-1]+b"\x01")
    synthetic(a)
    image = read(a/"forward"/KERNEL)
    header(image,d)
    for offset in (4,32,64,-1):
        changed = bytearray(image)
        changed[offset] ^= 1
        n += reject(header,changed,d)
    need(archives["forward"] == archives["return"], "RootFS1 archives")
    before = read(a/"p1/return.ext4")
    after = bytearray(read(a/"p1/forward.ext4"))
    pins = d["changed_modules"]
    delta = vol.delta(before,after,modules["forward"],pins)
    need(all(d["p1_build"][k] == v for k,v in delta.items()), "blocks")
    for block in (17,26486,26703,29823):
        after[block*p1.S] ^= 1
        n += reject(vol.delta,before,after,modules["forward"],pins)
        after[block*p1.S] ^= 1
    for k in pins:
        tainted = dict(modules["forward"])
        tainted[k] = modules["return"][k]
        n += reject(vol.delta,before,after,tainted,pins)
    return n


def verify(args):
    raw = read(args.receipt)
    d = json.loads(raw)
    seal = pkg.rx1.encode({"sha256":digest(raw), "private":d["receipt"]})
    if not args.freeze:
        need(read(args.seal) == seal, "receipt pin")
    public(d,args.unified)
    n = 0
    if args.unified:
        n += reject(public,d,False)
        n += reject(public,dict(d,label=pkg.LABEL.decode()),True)
        n += reject(public,dict(d,profile=pkg.PROFILE),True)
        for key in pkg.UNIFIED_SOURCES:
            old = dict(d["abi"]["sources"], **{key:pkg.REDUCED_SOURCES[key]})
            n += reject(public,dict(d,abi=dict(d["abi"],sources=old)),True)
    for key,value in (("p1",HISTORICAL_RX2),("return_p1",pkg.rx1.P1_RX),
                      ("physical_authorization",True),("changed_modules",{}),("exports",[]),
                      ("notes",d["return_notes"]),("rollback",d["forward"]),
                      ("p1_manifest",""),("rootfs",RX2_ROOT),("return_rootfs",RX2_ROOT),
                      ("rootfs_change",True),("forward",RETURN),("bbl_manifest","")):
        n += reject(public,dict(d,**{key:value}),args.unified)
    print(f"PASS public receipt, {n} negative controls")
    if args.private:
        count = compare(*args.private,d)
        print(f"PASS 10 files, 2 offline dependency resolutions, synthetic round trip, {count} private negatives")
    if args.freeze:
        need(args.private is not None, "two packages required before freeze")
        with args.freeze.open("xb") as f:
            f.write(seal)
        print("SHA256",digest(raw))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("receipt",type=Path)
    cli.add_argument("--unified",action="store_true",help="RX2R with exclusive GROW512")
    cli.add_argument("--private",nargs=2,type=Path,metavar=("KIT","REPLICA"))
    gate = cli.add_mutually_exclusive_group(required=True)
    gate.add_argument("--freeze",type=Path,help="new local seal after checking two outputs")
    gate.add_argument("--seal",type=Path,help="previously verified seal")
    verify(cli.parse_args())
