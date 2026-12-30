#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the frozen public result and optionally two separate RX2 builds.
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

import package_rx2 as pkg
from package_rx2 import KERNEL, RAM, bbl, digest, need, p1, read, rootfs
from verify import H3, PREFIX, RAM as STOCK, SIDES, dependencies, reject


PUBLIC = "fe6bd85972311d914a9ec7429f3709d2e476ac3d2b6928eedade1e4d45fe6db7"
PRIVATE = "0638265380fbeca6c3033bbe221c5fa6a56cfc81cd3e0830677dada41e4c0f87"
RX1_BBL = "f60e4a2c930a8a0caaa766e24acacd28007c63ef9645312600fa54d86837ef77"
RETURN = "ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87"


def sums(img, ram):
    return f"{img}  {KERNEL}\n{ram}  {RAM}\n".encode()


def public(d):
    pins = json.loads(read(Path(__file__).with_name("pins.json")))
    obj = pins["artifacts"]
    need(d["receipt"] == PRIVATE and d["profile"] == pkg.PROFILE and
         d["label"] == pkg.LABEL.decode() and d["schema"] == 4, "profile")
    need(d["builds"] == d["p1_replicas"] == d["rootfs_replicas"] == 2 and
         all(d[k] is False for k in ("physical_authorization","installed","signed_for_device")),
         "unapproved offline build")
    need(d["notes"] == obj["notes"] and d["mac"] == obj[pkg.rx1.MAC] and
         d["vmlinux"] == obj["obj/vmlinux"] and d["symvers"] == pins["symvers"] and
         d["zImage"] == obj["obj/arch/arm/boot/zImage"] and
         d["prefix_free_B"] + d["image_B"] == PREFIX and d["prefix_free_B"] > 0,
         "kernel")
    need(d["exports"] == pkg.EXPORTS and d["changed_modules"] == pins["modules"] and
         d["compared_modules"] == 50 and d["p1_catalogued"] == 49 and
         d["checked_files"] == 30 and d["bbl_manifest"] == bbl.MANIFEST, "catalogue")
    need(d["return_p1"] == bbl.BBL == d["p1_build"]["return_p1"] and
         d["p1"] == d["p1_build"]["p1"] and d["p1_build"]["e2fsck"] is True and
         digest(f'{d["p1"]}  forward.ext4\n{bbl.BBL}  return.ext4\n'.encode()) ==
         d["p1_manifest"], "p1")
    c = d["cpio"]
    need(d["return_rootfs"] == STOCK == c["return_rootfs"] and d["rootfs"] != STOCK and
         d["rootfs"] == c["rootfs"] and c["archive_bytes"] <= rootfs.LIMIT and
         c["gzip_free_B"] > 0 and c["reverse_cpio"] is True and c["catalogued"] == 25 and
         len(c["usb_root"]) == 12 and set(c["usb_root"]) & pkg.HOOKS.keys() == {bbl.EXT} and
         not set(c["usb_root"]) & c["rescue_only_deltas"].keys(), "USB handoff")
    need(digest(sums(d["uImage"],d["rootfs"])) == d["forward"] and
         digest(sums(H3,STOCK)) == d["rollback"] == RETURN, "pair manifest")


def header(image, d):
    body = image[64:]
    need(len(image) == d["image_B"], "legacy size")
    raw = struct.pack(">7I4B32s",0x27051956,0,0,len(body),0x4000000,
                      0x4000000,zlib.crc32(body),5,2,2,0,pkg.LABEL)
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
                "return":(H3,STOCK,bbl.BBL)}
    need(pair == expected.get(side), "kernel, RootFS1 and p1 must agree")


def catalogue(blob, ext):
    raw = gzip.decompress(blob)
    result = sp.run(["cpio","--quiet","-i","--to-stdout",rootfs.MEMBER],
                    input=raw,capture_output=True,check=True)
    need(not result.stderr and result.stdout == ext, "pre-switch ext4 mismatch")
    return raw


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
    private = json.loads(read(a/"diag.json",PRIVATE))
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
        for idx,other in enumerate((H3,STOCK,bbl.BBL) if side=="forward" else
                                   (d["uImage"],d["rootfs"],d["p1"])):
            n += reject(binding,(*triple[:idx],other,*triple[idx+1:]),side,d)
        n += reject(binding,(*triple[:2],RX1_BBL),side,d)
        sp.run(["e2fsck","-fn",volume],capture_output=True,check=True)
        dependencies(volume)
        modules[side] = {k:p1.debug(volume,"cat "+p1.LIB+"kernel/"+k) for k in pkg.HOOKS}
        archives[side] = catalogue(ram,modules[side][bbl.EXT])
        n += reject(rootfs.expand,ram[:-1]+b"\x01")
    synthetic(a)
    image = read(a/"forward"/KERNEL)
    header(image,d)
    for offset in (4,32,64,-1):
        changed = bytearray(image)
        changed[offset] ^= 1
        n += reject(header,changed,d)
    new, old = (modules[s][bbl.EXT] for s in SIDES)
    n += reject(catalogue,read(a/"forward"/RAM),old)
    n += reject(catalogue,read(a/"return"/RAM),new)
    need(rootfs.swap(archives["forward"],new,old)==archives["return"],"inverse CPIO")
    before = read(a/"p1/return.ext4")
    after = bytearray(read(a/"p1/forward.ext4"))
    pins = d["changed_modules"]
    delta = bbl.delta(before,after,modules["forward"],pins)
    need(all(d["p1_build"][k] == v for k,v in delta.items()), "blocks")
    for block in (17,26486,26703,29810):
        after[block*p1.S] ^= 1
        n += reject(bbl.delta,before,after,modules["forward"],pins)
        after[block*p1.S] ^= 1
    for k in pins:
        tainted = dict(modules["forward"])
        tainted[k] = modules["return"][k]
        n += reject(bbl.delta,before,after,tainted,pins)
    return n


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("receipt",type=Path)
    cli.add_argument("--private",nargs=2,type=Path,metavar=("KIT","REPLICA"))
    args = cli.parse_args()
    data = json.loads(read(args.receipt,PUBLIC))
    public(data)
    n = 0
    for key,value in (("p1",RX1_BBL),("return_p1",pkg.rx1.P1_RX),("physical_authorization",True),
                      ("changed_modules",{}),("exports",[]),("notes",data["return_notes"]),
                      ("rollback",data["forward"]),("p1_manifest",""),("rootfs",STOCK),
                      ("return_rootfs",data["rootfs"]),("forward",RETURN)):
        n += reject(public,dict(data,**{key:value}))
    print(f"PASS public receipt, {n} negative controls")
    if args.private:
        count = compare(*args.private,data)
        print(f"PASS 10 files, 2 offline dependency resolutions, synthetic round trip, {count} private negatives")
