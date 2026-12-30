# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only public receipt or two private RX kits. Mutations stay in memory."""
import argparse
from pathlib import Path
import json
import struct
import subprocess as sp
import tempfile
import zlib

import package_rx as rx
import p1
from p1 import read, digest, need

RECEIPT = "f804625a544e8ee98fad9903ba55ded0b48e09694929e2d26ab8d795e09e013a"
H3 = "6f23c4f91ce9e44790cc3d2f8df6906eb9bcb3928587a40f28e1a9118e3a3b2a"
RAM = "217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b"
KERNEL = "revival-direct.uImage"
ROOTFS = "RootFS1-stock.bin"
PREFIX = 7 * 262144
SIDES = ("forward", "return")


def public(data):
    need(data["receipt"] == rx.KIT_PIN and data["profile"] == rx.PROFILE and
         data["label"] == rx.NAME.decode(), "release")
    need(data["builds"] == data["p1_replicas"] == 2 and
         all(data[k] is False for k in ("physical_authorization","installed","signed_for_device")),
         "offline")
    need(data["p1"] == data["p1_build"]["p1"] == rx.P1_RX and data["return_p1"] == p1.OPT,
         "p1 directions")
    need(data["exports"] == sorted(rx.HOOKS[p1.NF] | rx.HOOKS[p1.RP])
         and data["changed_modules"] == p1.PINS and data["compared_modules"] == 50 and
         data["pre_switch_modules"] == 12 and data["cpio_modules"] == 25 and
         data["p1_catalogued"] == 49, "module scope")
    need(data["prefix_free_B"] + data["image_B"] == PREFIX and
         data["forward_prefix_00"] != data["forward_prefix"] and
         data["rootfs"] == RAM and data["notes"] == rx.NOTES and
         data["vmlinux"] == rx.VMLINUX and data["symvers"] == rx.SYMVERS, "kernel scope")
    for image, pin in ((data["uImage"],data["forward"]), (H3,data["rollback"])):
        need(digest(sums(image)) == pin, "pair")
    need(digest(f"{rx.P1_RX}  forward.ext4\n{p1.OPT}  return.ext4\n".encode()) ==
         data["p1_manifest"], "p1 manifest")


def sums(image):
    return f"{image}  {KERNEL}\n{RAM}  {ROOTFS}\n".encode()


def header(image, data):
    body = image[64:]
    need(len(image) == data["image_B"], "legacy size")
    raw = struct.pack(">7I4B32s", 0x27051956, 0, 0, len(body), 0x4000000,
                      0x4000000, zlib.crc32(body), 5, 2, 2, 0, rx.NAME)
    expected = raw[:4] + struct.pack(">I", zlib.crc32(raw)) + raw[8:]
    need(image[:64] == expected, "legacy header")
    need(expected[4:8].hex() == data["header_crc32"] and
         expected[24:28].hex() == data["data_crc32"], "header evidence")
    start, end = struct.unpack_from("<II", body, 40)
    size = end - start
    need(0 < size < len(body) and not size % 8 and
         digest(body[:size]) == rx.ZIMAGE and digest(body[size:]) == data["dtb"], "kernel + DTB")
    for pad, field in ((b"\xff", "forward_prefix"), (b"\x00", "forward_prefix_00")):
        need(digest(image.ljust(PREFIX,pad)) == data[field], field)


def binding(image_pin, p1_pin, side, data):
    expected = ((data["uImage"],rx.P1_RX) if side == "forward" else (H3,p1.OPT))
    need(side in SIDES and expected == (image_pin,p1_pin), "paired image and p1")


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return 1
    raise AssertionError("accepted " + fn.__name__)


def dependencies(img):
    # Explicitly stage only files of the verified image. Both kmod options
    # prevent module loading. Do not inherit host modprobe.d or module paths.
    dep = p1.debug(img,"cat "+p1.LIB+"modules.dep").decode().splitlines()
    names = [line.partition(":")[0] for line in dep]
    need(len(names) == len(set(names)) == 49, "module paths")
    names += ["modules."+suffix for suffix in
              ("dep","dep.bin","alias.bin","symbols.bin","softdep","builtin.bin",
               "builtin.alias.bin","builtin.modinfo","weakdep")]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/p1.LIB[1:]
        for name in names:
            need(not Path(name).is_absolute() and ".." not in Path(name).parts, "relative path")
            destination = root/name
            destination.parent.mkdir(parents=True,exist_ok=True)
            with destination.open("xb") as f:
                f.write(p1.debug(img,"cat "+p1.LIB+name))
        result = sp.run(["modprobe","--dry-run","--show-depends","-C","/dev/null",
                         "-d",tmp,"-S",p1.REL,"nfsd"], capture_output=True, check=True,
                        text=True,env={"LC_ALL":"C","PATH":"/usr/bin:/usr/sbin:/bin:/sbin"})
        order = [p1.RP,"fs/nfs_common/grace.ko","fs/lockd/lockd.ko",p1.NF]
        need(not result.stderr and [line.split() for line in result.stdout.splitlines()] ==
             [["insmod",str(root/"kernel"/file)] for file in order], "offline NFSD dependency order")


def compare(a, b, data):
    names = {"diag.json", "p1/SHA256SUMS"}
    for side in SIDES:
        names.update([side+"/"+f for f in (KERNEL,ROOTFS,"SHA256SUMS")])
        names.add("p1/"+side+".ext4")
    for root in (a,b):
        paths = list(root.rglob("*"))
        need(not root.is_symlink() and not any(p.is_symlink() for p in paths), "symlink")
        need({str(p.relative_to(root)) for p in paths} == names | {"p1",*SIDES}, "file set")
    for name in sorted(names):
        need(not (a/name).samefile(b/name) and read(a/name) == read(b/name), name)
    private = json.loads(read(a/"diag.json",rx.KIT_PIN))
    for k in data.keys() & private.keys():
        need(data[k] == private[k], "receipt mismatch " + k)
    read(a/"p1/SHA256SUMS",data["p1_manifest"])
    for side in SIDES:
        image = read(a/side/KERNEL)
        volume = read(a/"p1"/(side+".ext4"))
        binding(digest(image),digest(volume),side,data)
        dependencies(a/"p1"/(side+".ext4"))
        read(a/side/ROOTFS,RAM)
        need(read(a/side/"SHA256SUMS") == sums(digest(image)), "pair readback")
    del volume
    image = read(a/"forward"/KERNEL)
    header(image, data)
    n = 0
    for offset in (4,32,64,-1):
        changed = bytearray(image)
        changed[offset] ^= 1
        n += reject(header,changed,data)
    n += reject(binding, H3, rx.P1_RX, "return", data)
    n += reject(binding, data["uImage"], p1.OPT, "forward", data)
    before = read(a/"p1/return.ext4")
    after = bytearray(read(a/"p1/forward.ext4"))
    modules = {k:p1.debug(a/"p1/forward.ext4","cat "+p1.LIB+"kernel/"+k) for k in p1.PINS}
    blocks = p1.verify_delta(before, after, modules)
    need(len(blocks) == data["p1_build"]["changed_blocks"], "blocks")
    for block in (17, 26703, 29798):
        after[block*p1.S] ^= 1
        n += reject(p1.verify_delta, before, after, modules)
        after[block*p1.S] ^= 1
    # Mutate one module and leave the other valid.
    for k in p1.PINS:
        tainted = dict(modules)
        tainted[k] = p1.debug(a/"p1/return.ext4","cat "+p1.LIB+"kernel/"+k)
        n += reject(p1.verify_delta, before, after, tainted)
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt",type=Path)
    parser.add_argument("--private",nargs=2,type=Path,metavar=("KIT","REPLICA"))
    args = parser.parse_args()
    data = json.loads(read(args.receipt, RECEIPT))
    public(data)
    n = 0
    for key,value in (("p1",p1.OPT),("return_p1",rx.P1_RX),("physical_authorization",True),
                      ("changed_modules",{}),("exports",[]),("notes",data["return_notes"]),
                      ("rollback",data["forward"]),("p1_manifest","")):
        n += reject(public,dict(data,**{key:value}))
    print(f"PASS public receipt, {n} negative controls")
    if args.private:
        count = compare(*args.private,data)
        print(f"PASS 10 independent files, 2 offline dependency resolutions, {count} additional negative controls")


if __name__ == "__main__":
    main()
