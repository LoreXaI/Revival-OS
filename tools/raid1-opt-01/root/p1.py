#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""RAID1-OPT-01. Pinned offline images only, no mount, key or device."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[3]
REL = "6.12.119-lcd-lab-revival-direct-services"
LIB = "/lib/modules/" + REL + "/"
MD = "drivers/md/raid1.ko"
MODULE = LIB + "kernel/" + MD
RAM = "217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b"
OVERLAY = "5024ea147f3526d31d707121526dfc0cb9ec6403d2aa15814e19f0c4c64a53f4"
P1 = {
    "REF": "b4a5403abf2528fe82fd61ae058fe2ba23d5756993fce432f3ccea2c14aa54c2",
    "C4": "65e2d0f07fb3b0f8560f21b1b0842da5d895d708583167ad10b80ff650b4f9a5",
    "LDMIA": "fa8d7e5148ceb31fcec34e20c157c1d6e6c2cad0d6dd247e17d225fbacf319b8",
}
KO = {
    "REF": "017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073",
    "C4": "ec36bd659e35f6daae067df0260eb43bbebb4c3763a7d62a557fa961d97ed062",
    "LDMIA": "f0c88ebc429789028ccc377d7a8c728cb8c64af87a254ed7ece925d5bdd9016e",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def read(path, pin=None):
    require(not path.is_symlink() and path.is_file(), path.name)
    data = path.read_bytes()
    require(pin is None or digest(data) == pin, "unexpected " + path.name)
    return data


def debug(image, cmd):
    result = sp.run(["debugfs", "-R", cmd, image], capture_output=True, check=True)
    require(len(result.stderr.splitlines()) == 1, cmd)
    return result.stdout


def cpio(archive):
    raw = zlib.decompress(read(archive, RAM), 31)

    entries = {}
    pos = 0
    while True:
        require(raw[pos:pos+6] == b"070701", "CPIO header")
        size = int(raw[pos+54:pos+62], 16)
        n = int(raw[pos+94:pos+102], 16)
        name = raw[pos+110:pos+110+n-1].decode()
        if name == "TRAILER!!!":
            break
        start = (pos + 110 + n + 3) & ~3
        entries[name] = raw[start:start+size]
        pos = (start + size + 3) & ~3

    return entries


def boot(archive, image):
    entries = cpio(archive)
    require(digest(entries[MODULE[1:]]) == KO["REF"], "CPIO raid1")
    usb = entries["etc/revival/modules/usb-root"].splitlines()
    require(len(usb) == 12 and not any(b"/md/" in row for row in usb), "usb-root")
    require(b"md-already-loaded" in entries["init"], "init")
    bridge = entries["sbin/revival-usb-root"]
    for marker in (b"revival-modules usb-root", b"[ ! -e /proc/mdstat ] || return 1",
                   b"-o ro,noload", b"modules.dep", b"switch_root"):
        require(marker in bridge, "bridge")
    startup = debug(image, "cat /usr/sbin/revival-raid-startup")
    require(startup == read(ROOT / "buildroot/full-system/revival-raid-startup"), "startup")
    require(b'Fast link dest: "/usr/sbin/revival-raid-startup"' in
            debug(image, "stat /etc/init.d/S37revival-raid-startup"), "S37")
    require(b"ensure-personality" in debug(image, "cat /etc/init.d/S37revival-sata"), "S37 SATA")
    return dict(rootfs1=RAM, raid1_in_cpio=KO["REF"], usb_modules=len(usb),
                usb_bridge=digest(bridge), images_marker=b".revival-usb-maintenance-images" in bridge,
                startup=digest(startup), p1_release=REL)


def catalog(image, expected):
    # Reuse the release's MD closure test and compare the indexed files to p1.
    with tempfile.TemporaryDirectory() as work:
        tree = Path(work) / REL
        tree.mkdir()
        deps = debug(image, "cat " + LIB + "modules.dep")
        (tree / "modules.dep").write_bytes(deps)
        paths = [line.split(":", 1)[0] for line in deps.decode().splitlines()]
        require(len(set(paths)) == len(paths) == 49, "module count")
        for path in paths:
            require(path.startswith(("kernel/", "extra/")) and ".." not in Path(path).parts,
                    "module path")
            target = tree / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(debug(image, "cat " + LIB + path))
        require((tree / "kernel" / MD).read_bytes() == expected, "p1 readback")
        sp.run(["python3", "-B", ROOT / "buildroot/full-system/kernel/check-raid-modules.py",
                "--lcd-r4", tree], check=True, stdout=sp.DEVNULL)
        return digest(deps)


def delta(original, trial, module):
    """Independent byte audit of this one 128 MiB filesystem geometry."""
    require(len(original) == len(trial) == 128 << 20, "p1 size")
    block, inode, data = 4096, 131 * 4096, 26292 * 4096
    extent = 10 * block
    require(9*block < len(module) <= extent, "extent")
    require(trial[data:data+extent] == module.ljust(extent, b"\0"), "data/slack")
    require(int.from_bytes(trial[inode+4:inode+8], "little") == len(module), "inode size")
    # Filter only s_kbytes_written, superblock checksum, i_size_lo,
    # i_checksum_lo/hi and the one extent. e2fsck verifies the checksums.
    spans = [(0x578, 8), (0x7fc, 4), (inode+4, 4), (inode+124, 2),
             (inode+130, 2), (data, extent)]
    cursor = 0
    before, after = memoryview(original), memoryview(trial)
    for offset, length in spans:
        require(before[cursor:offset] == after[cursor:offset], "unexpected p1 delta")
        cursor = offset + length
    require(before[cursor:] == after[cursor:], "unexpected p1 delta")
    return [i for i in [0, 131, *range(26292, 26302)]
            if original[i*block:(i+1)*block] != trial[i*block:(i+1)*block]]


def build(args):
    tool = args.phy01 / "kernel/phy01/package.py"
    read(tool, OVERLAY)
    overlay = runpy.run_path(str(tool))["overlay"]
    original = read(args.image, P1["REF"])
    deps = boot(args.archive, args.image)
    results = {}
    args.out.mkdir(mode=0o700)
    for variant, pin in KO.items():
        folder = args.modules / variant
        module = read(folder / "raid1.ko", pin)
        # Allocated GNU note in these exact ARM32 relocatable objects.
        note = read(folder / "note")
        require(module[52:88] == note and note[:16].hex() == "040000001400000003000000474e5500",
                "ELF note")
        target = args.image
        changed = []
        if variant != "REF":
            target = args.out / (variant + ".ext4")
            with target.open("xb") as dest:
                dest.write(original)
            overlay(target, {MD: module}, {MD: KO["REF"]})
            trial = read(target)
            changed = delta(original, trial, module)
            require(digest(trial) == P1[variant], "unexpected p1 identity")
        else:
            sp.run(["e2fsck", "-fn", target], check=True, stdout=sp.DEVNULL)
            delta(original, original, module)
        dep = catalog(target, module)
        results[variant] = dict(p1=P1[variant], module=pin, bytes=len(module),
                                note_sha256=digest(note), build_id=note[16:].hex(),
                                modules_dep=dep, changed_4KiB_blocks=changed)
    require(len({v["note_sha256"] for v in results.values()}) == 3, "note collision")
    require(len({v["modules_dep"] for v in results.values()}) == 1, "index changed")
    read(args.image, P1["REF"])
    return dict(campaign="RAID1-OPT-01", phy01_overlay=OVERLAY, boot=deps, variants=results,
                rollback=P1["REF"], signed_for_device=False, installed=False)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("phy01", "image", "archive", "modules", "out"):
        parser.add_argument(key, type=lambda s: Path(s).absolute())
    args = parser.parse_args()
    report = json.dumps(build(args), indent=2, sort_keys=True) + "\n"
    (args.out / "p1.json").write_text(report)
    print(report, end="")
