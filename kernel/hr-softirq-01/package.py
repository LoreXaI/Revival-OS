#!/usr/bin/env python3
"""Offline HR-SOFTIRQ-01 pair, 1.91 N256. No access to devices or keys.

Use the current H3 control build, two independent DIAG v2 builds, the
qualified 96 pair-forward, SATA-01B DTB, N256 p1 regular file and a new
private output directory. Both directions keep the same USB and RootFS1.
"""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import runpy
import subprocess as sp
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
PAIR = runpy.run_path(str(ROOT / "kernel/candidate-191/pair.py"))
PACK = runpy.run_path(str(ROOT / "buildroot/full-system/direct-rootfs1/pack.py"))
KIT, NOR, BOOT = (PAIR[k] for k in ("KIT", "NOR", "BOOT"))
read, digest, require = (PAIR[k] for k in ("read", "digest", "require"))

P1 = "809b8018ee4db24978fd29785d406a3a7aa28e249a14ac40bc869cf8461d8e90"
REL = "6.12.119-lcd-lab-revival-direct-services"
LIB = "lib/modules/" + REL + "/"
DTB = "5864b79f62f17c212a2459d99eed70e85aee853463e56a6f064c7c7d67e96c9a"
RETURN = "ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87"
RAM = "217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b"
IMAGE = "6f23c4f91ce9e44790cc3d2f8df6906eb9bcb3928587a40f28e1a9118e3a3b2a"
CONFIG = "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06"
SYMVERS = "daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb"
BASE = {
    "notes": "ae6beb31593c8e28ee77e7e9f441b43fd9e8e940843311ce8b42c92577f722be",
    "obj/System.map": "eec9d87e93af4268b3de9d99c5dd0d35a087eb15f113ac26f634cf2f3fafb2ae",
    "obj/vmlinux": "e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d",
    str(BOOT / "compressed/vmlinux"): "0759e30b36d2d12cbe9898b961bb1bb842c84ddf12d7564f265111bb1c51ba1b",
    str(BOOT / "zImage"): "a94678e0d7991f0738a6539902b8519e9b1a46e7880d5a50ca7a2c4e23146530",
    "obj/drivers/net/ethernet/marvell/mv643xx_eth.o":
        "79f6b2c8f1a6ebfa4f5f5271e4883ca299e98e55cad23974e5f7a053e36fb292",
}
# Digest of {relative path below kernel/: SHA256}, sorted compact JSON.
MODULES = "feb25f6a9d438df54959ee269281cd6dfedeb10ecaa60f70a02724cc4bbd0d5c"
RAID1 = "drivers/md/raid1.ko"
OLD_MODULES = "f932b34711d841a59429ed6cf79dd3c18ef3ed29dc1dfed10fdb24b587e4a2a8"
OLD_RAID1 = "017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073"
OLD_CPIO = {
    RAID1: OLD_RAID1,
    "drivers/md/md-mod.ko": "212c0b97a5dd1718cb6ec135deccc915ffec3f81f4b0984e01f4b6c5f502131c",
    "drivers/crypto/marvell/cesa/marvell-cesa.ko":
        "01da445cada7adc181c48cdfb3e3b4083affcbe9f05d0de64abeaace95c3346c",
}
OMITTED = {"crypto/sha256_generic.ko", "lib/crypto/libsha256.ko"}
EXTRA = "extra/revival/algif_skcipher.ko"
S1 = "0f11125fa86b1162ed87dc7609e876474e1312666c5123e66d9441c907e5245f"


def inventory(mods):
    return digest(json.dumps(mods, sort_keys=True, separators=(",", ":")).encode())


def elf_note(elf, section):
    sections = sp.check_output(["readelf", "-SW", elf], text=True)
    offsets = re.findall(r"\s" + re.escape(section) + r"\s+NOTE\s+\w+\s+(\w+)\s+(\w+)", sections)
    require(len(offsets) == 1, "unique ELF " + section)
    start, size = (int(value, 16) for value in offsets[0])
    blob = read(elf)[start:start + size]
    require(size and len(blob) == size, "ELF note bounds")
    return blob


def check_modules(build):
    require((build / "modules" / LIB / "kernel").is_dir(), "module release")
    mods = PAIR["modules"](build)
    require(len(mods) == 50 and inventory(mods) == MODULES, "H3 plus LDMIA-U modules")
    require(inventory({**mods, RAID1: OLD_RAID1}) == OLD_MODULES, "96 module delta")
    return mods


def check_p1(image, mods):
    require(digest(KIT["read_file"](image, 128 << 20)) == P1, "N256 p1")

    def get(path):
        result = sp.run(["debugfs", "-R", "cat /" + path, image], check=True, capture_output=True)
        require(len(result.stderr.splitlines()) == 1 and result.stdout, "p1 " + path)
        return result.stdout

    expected = {"kernel/" + path: pin for path, pin in mods.items() if path not in OMITTED}
    expected[EXTRA] = S1
    dep = get(LIB + "modules.dep").decode("ascii").splitlines()
    require(len(dep) == len(expected) and {s.partition(":")[0] for s in dep} == expected.keys(),
            "p1 module catalogue")
    for path, pin in expected.items():
        require(digest(get(LIB + path)) == pin, "p1 " + path)
    files = ("usr/lib/libtorrent.so.21.0.0", "usr/lib/revival/samba-s1/tx.so",
             "usr/sbin/revival-nfs-read-only", "usr/sbin/revival-raid-read-write",
             "usr/sbin/revival-raid-startup", "usr/sbin/revival-storage-maintenance",
             "usr/share/revival/samba-s1/SHA256SUMS")
    return dict(catalogued=len(expected), modules_digest=inventory(expected),
                files={"/" + path: digest(get(path)) for path in files})


def check_cpio(path, mods):
    # The rescue archive has older RAID/crypto modules. None are used by usb-root.
    archive = {name: data for name, _, _, data in PACK["archive_entries"](path)}
    prefix = LIB + "kernel/"
    entries = {k[len(prefix):]: digest(v) for k, v in archive.items() if k.endswith(".ko")}
    selected = [s.split()[1].removeprefix("kernel/") for s in
                archive["etc/revival/modules/usb-root"].decode("ascii").splitlines()]
    require(len(entries) == 25 and entries.keys() <= mods.keys(), "CPIO module set")
    require({k: v for k, v in entries.items() if v != mods[k]} == OLD_CPIO, "CPIO delta")
    require(len(selected) == len(set(selected)) == 12 and
            all(entries.get(k) == mods[k] for k in selected), "pre-switch modules")
    return dict(catalogued=len(entries), usb_root=selected, rescue_only_deltas=OLD_CPIO)


def check_build(build, diag):
    read(build / "obj/.config", CONFIG)
    read(build / "obj/Module.symvers", SYMVERS)
    require(read(build / "obj/include/config/kernel.release") == (REL + "\n").encode(), "UTS")
    artifacts = {path: digest(read(build / path)) for path in BASE}
    if diag:
        require(all(artifacts[k] != BASE[k] for k in BASE), "diagnostic artifacts")
    else:
        require(artifacts == BASE, "96 built-in control")
    elf = build / "obj/vmlinux"
    require(elf_note(elf, ".notes") == read(build / "notes"), "ELF notes")
    if diag:
        symbols = sp.check_output(["readelf", "-Ws", elf], text=True).splitlines()
        matches = [line.split() for line in symbols if line.endswith(" hr_diag_control")]
        require(len(matches) == 1 and matches[0][2:5] == ["4", "OBJECT", "GLOBAL"] and
                matches[0][6] != "UND", "hr_diag_control")
        require(re.search(rb"^[0-9a-f]+ B hr_diag_control$", read(build / "obj/System.map"), re.M),
                "control starts in BSS")
    return artifacts, check_modules(build)


def make_image(build, dtb, diag):
    body = read(build / BOOT / "zImage") + dtb
    offset = NOR["check_dtb"](body, dtb)
    resident = NOR["check_decompression"](body, offset, build / "obj/vmlinux",
                                           build / BOOT / "compressed/vmlinux")
    gap = PACK["ROOTFS1_RAM"] - (0x8000 + resident)
    require(gap > 0, "decompression overlaps RootFS1")
    label = b"Revival HR-SOFTIRQ-01 DIAG v2" if diag else b"Revival 1.91 H3 NAPI 01B"
    image = NOR["legacy"](body, 2, 0, NOR["Z_ENTRY"], label)
    require(NOR["payload"](image, 2, 0) == (body, NOR["Z_ENTRY"], NOR["Z_ENTRY"]), "legacy CRC")
    free = KIT["KERNEL_PREFIX"] - len(image)
    require(0 <= free < KIT["ERASEBLOCK"], "seven eraseblocks")
    return image, dict(resident_B=resident, before_rootfs_free_B=gap, image_B=len(image),
                       prefix_free_B=free, uImage=digest(image))


def transition(forward, back, ram, dtb):
    # Only the seven prefix blocks may differ. No NOR dumps or unknown bytes here.
    prefix = KIT["KERNEL_PREFIX"]
    for image in (forward, back):
        body, load, entry = NOR["payload"](image, 2, 0)
        require(load == entry == NOR["Z_ENTRY"] and len(body) + 64 == len(image),
                "legacy length or entry")
        require(prefix - KIT["ERASEBLOCK"] < len(image) <= prefix, "kernel prefix")
        NOR["check_dtb"](body, dtb)
    padded = [image.ljust(prefix, b"\xff") for image in (forward, back)]
    require(padded[0] != padded[1] and digest(back) == IMAGE and digest(ram) == RAM,
            "exact return")
    return [digest(data) for data in padded]


def build(a):
    old, ram_path = a.stock / PAIR["KERNEL"], a.stock / PAIR["INIT"]
    read(a.stock / "SHA256SUMS", RETURN)
    KIT["rescue_pair"](a.stock, 9 << 20)
    old_image, ram = read(old, IMAGE), read(ram_path, RAM)
    dtb = read(a.dtb, DTB)
    _, modules = check_build(a.base, False)
    rebuilt, previous = make_image(a.base, dtb, False)
    require(rebuilt == old_image, "qualified return rebuilt")
    p1 = check_p1(a.p1, modules)
    cpio = check_cpio(ram_path, modules)
    for path in BASE:
        require(not (a.first / path).samefile(a.second / path), "independent builds " + path)
    first, first_modules = check_build(a.first, True)
    second, second_modules = check_build(a.second, True)
    require(first == second and modules == first_modules == second_modules, "repeated build")
    image, target = make_image(a.first, dtb, True)
    prefix_hashes = transition(image, old_image, ram, dtb)
    md = a.base / "modules" / LIB / "kernel/drivers/md"
    notes = {name: digest(elf_note(md / (name + ".ko"), ".note.gnu.build-id"))
             for name in ("md-mod", "raid1")}
    stream = zlib.decompressobj(31)
    stream.decompress(ram)
    a.output.mkdir(mode=0o700)
    pair = {}
    for name, data, pin in zip(("forward", "return"), (image, old_image), prefix_hashes):
        path = a.output / name
        pair[name] = PAIR["emit"](path, data, ram)
        kernel, rootfs = KIT["rescue_pair"](path, 9 << 20)
        require(digest(kernel) == pin and rootfs == ram, name + " readback")
    require(pair["return"] == RETURN, "96 pair")
    return dict(schema=2, installed=False, signed_for_device=False, artifacts=first,
                baseline=previous, return_notes=BASE["notes"], module_notes=notes,
                config=CONFIG, symvers=SYMVERS, compared_modules=len(modules),
                modules_digest=inventory(modules), dtb=DTB, rootfs=RAM,
                rootfs_free_B=len(stream.unused_data), cpio=cpio, p1=P1, return_p1=P1,
                p1_details=p1, forward=pair["forward"], rollback=pair["return"],
                forward_prefix=prefix_hashes[0], return_prefix=prefix_hashes[1], **target)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "first", "second", "stock", "dtb", "p1", "output"):
        cli.add_argument(key, type=Path)
    with redirect_stdout(sys.stderr):
        args = cli.parse_args()
        report = build(args)
    text = json.dumps(report, sort_keys=True, indent=2) + "\n"
    (args.output / "diag.json").write_text(text)
    print(text, end="")
