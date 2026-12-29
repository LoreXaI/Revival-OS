#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compose one private unsigned p1 from REF-96. Never mount or touch a device."""
import argparse
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess as sp
import sys
import tempfile

OLD = Path(__file__).resolve().parents[2] / "raid1-opt-01/root"
sys.path.insert(0, str(OLD))
import p1
from p1 import debug, digest, read, require

RAID, CORE = "raid1", "md-mod"
PINS = {RAID: p1.KO["REF"], CORE: "49d31b9489efe34fa69d70c2446d51f668d745d18bfd0eda290f3286a409247f"}
R = "655547eb08fa5802da790cbd552127f6a473f254d075bbd9d1ce3d84bf6e6fdb"
U = "ed2943928439275a0230b677c9e223c97c02a59ea23ac0ca16b8433390924051"
ALLOWED = {RAID: {PINS[RAID], p1.KO["C4"], p1.KO["LDMIA"], U}, CORE: {PINS[CORE], R}}
CPIO_CORE = "212c0b97a5dd1718cb6ec135deccc915ffec3f81f4b0984e01f4b6c5f502131c"
DEPS = "c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1"
SIZE = 4096
INODES = {RAID: 131*SIZE, CORE: 131*SIZE-256}
MOD = {k: "drivers/md/" + k + ".ko" for k in PINS}
FILES = {k: p1.LIB + "kernel/" + path for k, path in MOD.items()}


def boot(archive, image):
    data = p1.boot(archive, image)
    entries = p1.cpio(archive)
    require(digest(entries[FILES[CORE][1:]]) == CPIO_CORE, "CPIO core")
    raid = entries["etc/revival/modules/raid"]
    expected = b"md_mod kernel/drivers/md/md-mod.ko\nraid1 kernel/drivers/md/raid1.ko\n"
    require(raid == expected, "recovery modules")
    require(b"modprobe raid1" in debug(image, "cat /usr/sbin/revival-raid-startup"), "personality")
    data.update(md_mod_in_cpio=CPIO_CORE, md_in_usb_group=False, reject_preloaded_md=True)
    return data


def blocks(data, inode, size):
    """Only allow depth-zero extents, ordered and without holes or unwritten pages."""
    magic, count, limit, depth = struct.unpack_from("<4H", data, inode+40)
    require(magic == 0xf30a and limit == 4 and 0 < count <= limit and not depth, "extent header")
    ids = []
    for n in range(count):
        logical, length, high, first = struct.unpack_from("<IHHI", data, inode+52+12*n)
        require(logical == len(ids) and 0 < length < 128 and high == 0 and
                26254 <= first < first + length <= 32768, "extent range")
        ids.extend(range(first, first+length))
    require(len(ids) == len(set(ids)) == (size+SIZE-1)//SIZE, "extent coverage")
    return ids


def delta(original, trial, modules):
    """Reconstruct every changed byte, except checksums verified separately by e2fsck."""
    require(len(original) == len(trial) == 128 << 20, "p1 size")
    expected = bytearray(original)
    old, new = set(), set()
    permitted = [(0x578, 8), (0x7fc, 4)]
    for name, module in modules.items():
        inode = INODES[name]
        old_size, = struct.unpack_from("<I", original, inode+4)
        old.update(blocks(original, inode, old_size))
        ids = blocks(trial, inode, len(module))
        require(not new.intersection(ids), "shared block")
        new.update(ids)
        struct.pack_into("<I", expected, inode+4, len(module))
        struct.pack_into("<I", expected, inode+28, len(ids)*8)
        count, = struct.unpack_from("<H", trial, inode+42)
        struct.pack_into("<H", expected, inode+42, count)
        end = inode+52+12*count
        expected[inode+52:end] = trial[inode+52:end]
        expected[end:inode+100] = bytes(inode+100-end)
        permitted.extend([(inode+124, 2), (inode+130, 2)])
        for n, block in enumerate(ids):
            data = module[n*SIZE:(n+1)*SIZE]
            expected[block*SIZE:(block+1)*SIZE] = data.ljust(SIZE, b"\0")
    # Group 0 only. A released block must remain byte-identical to REF.
    if new != old:
        for i in old ^ new:
            byte, bit = divmod(i, 8)
            offset = 17*SIZE + byte
            require(bool(original[offset] & (1 << bit)) == (i in old), "allocation collision")
            expected[offset] ^= 1 << bit
        for fmt, offset in (("<I", 0x40c), ("<H", SIZE+12)):
            free, = struct.unpack_from(fmt, original, offset)
            struct.pack_into(fmt, expected, offset, free+len(old)-len(new))
        permitted.extend([(SIZE+24, 2), (SIZE+30, 2), (SIZE+56, 2)])
    for offset, length in permitted:
        expected[offset:offset+length] = trial[offset:offset+length]
    require(trial == expected, "unexplained p1 delta")
    return [i for i in sorted({0, 1, 17, 130, 131} | new)
            if original[i*SIZE:(i+1)*SIZE] != trial[i*SIZE:(i+1)*SIZE]]


def metadata(data):
    # The first section must be an allocated NOTE at 0x34, as on H3.
    require(len(data) >= 88, "ELF size")
    headers, = struct.unpack_from("<I", data, 32)
    require(headers+80 <= len(data) and struct.unpack_from("<5I", data, headers+44) ==
            (7, 2, 0, 52, 36), "allocated GNU note")
    note = data[52:88]
    require(data[:6] == b"\x7fELF\x01\x01" and data[16:20] == b"\x01\x00\x28\x00" and
            note[:16].hex() == "040000001400000003000000474e5500", "ELF32 ARM note")
    return dict(sha256=digest(data), bytes=len(data), build_id=note[16:].hex(), note_sha256=digest(note))


def module_check(name, source, replacement):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / (name + ".ko")

        def fields(data):
            path.write_bytes(data)
            return [sp.check_output(["modinfo", "-F", key, path])
                    for key in ("name", "vermagic", "depends", "alias", "license")]

        require(fields(source) == fields(replacement), "module identity " + name)


def catalog(image, expected, changed):
    for name in FILES:
        require(digest(expected[name]) in ALLOWED[name], "unqualified " + name)
    if CORE not in changed:
        dep = p1.catalog(image, expected[RAID])
    else:
        # --lcd-r4 is a literal hash of the old core. Retain the standard
        # dependency validator and pin BOTH module readbacks independently.
        with tempfile.TemporaryDirectory() as work:
            tree = Path(work) / p1.REL
            tree.mkdir()
            deps = debug(image, "cat " + p1.LIB + "modules.dep")
            require(digest(deps) == DEPS, "modules.dep")
            (tree / "modules.dep").write_bytes(deps)
            for line in deps.decode().splitlines():
                path = line.split(":", 1)[0]
                target = tree / path
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(debug(image, "cat " + p1.LIB + path))
            read(tree / "kernel" / MOD[CORE], R)
            sp.run([sys.executable, "-B", p1.ROOT / "buildroot/full-system/kernel/check-raid-modules.py",
                    tree], check=True, stdout=sp.DEVNULL)
            dep = digest(deps)
    require(dep == DEPS, "module index")
    for name, path in FILES.items():
        require(debug(image, "cat " + path) == expected[name], "readback " + name)
    return dep


def build(args):
    tool = args.phy01 / "kernel/phy01/package.py"
    read(tool, p1.OVERLAY)
    overlay = runpy.run_path(str(tool))["overlay"]
    original = read(args.image, p1.P1["REF"])
    startup = boot(args.archive, args.image)
    source = {k: debug(args.image, "cat " + path) for k, path in FILES.items()}
    require({k: digest(v) for k,v in source.items()} == PINS, "REF modules")
    catalog(args.image, source, {})
    modules = {}
    for name, path in ((CORE,args.md_mod), (RAID,args.raid1)):
        if path is None:
            continue
        data = read(path)
        require(digest(data) in ALLOWED[name], "module outside OPT-02 " + name)
        if data == source[name]:
            continue
        require(metadata(data)["build_id"] != metadata(source[name])["build_id"], "build-id collision")
        module_check(name, source[name], data)
        modules[name] = data
    require(modules, "no module change")
    expected = {**source, **modules}
    args.out.mkdir(mode=0o700)
    image = args.out / "candidate.ext4"
    with image.open("xb") as out:
        out.write(original)
    overlay(image, {MOD[k]: v for k,v in modules.items()}, {MOD[k]: PINS[k] for k in modules})
    trial = read(image)
    changed = delta(original, trial, modules)
    dep = catalog(image, expected, modules)
    read(args.image, p1.P1["REF"])
    return dict(campaign="RAID1-OPT-02", phy01_overlay=p1.OVERLAY, boot=startup,
                changed_modules=sorted(modules), changed_4KiB_blocks=changed,
                source={k: metadata(v) for k,v in source.items()},
                target={k: metadata(v) for k,v in expected.items()}, modules_dep=dep,
                p1=digest(trial), rollback=p1.P1["REF"], signed_for_device=False, installed=False)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("phy01","image","archive","out"):
        cli.add_argument(key, type=lambda s: Path(s).absolute())
    cli.add_argument("--raid1", type=Path)
    cli.add_argument("--md-mod", type=Path)
    args = cli.parse_args()
    report = json.dumps(build(args), indent=2, sort_keys=True) + "\n"
    (args.out / "p1.json").write_text(report)
    print(report, end="")
