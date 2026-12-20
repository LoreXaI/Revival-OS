#!/usr/bin/env python3
"""Offline LCD pairing against pinned, private recovery inputs. No device I/O."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess as sp
import sys
import zlib

ROOT = Path(__file__).resolve().parents[3]
X = Path(os.environ["XOR_REPO"])
OLD = X / "tools/async-tx-dma/arm/reports"
ETH = X / "tools/ethernet-consolidation/arm.json"
KIT = runpy.run_path(str(ROOT/"kit/preflight-nor.py"))
NOR = KIT["NOR"]
PACK = runpy.run_path(str(ROOT/"buildroot/full-system/direct-rootfs1/pack.py"))
RELEASE = "6.12.119-lcd-lab-revival-direct-services"
DRIVER = "drivers/net/ethernet/marvell/mv643xx_eth.o"
DTB = "d0f1a865bbe99b5a4d41a97827a1626229eb04851b00c481af2d8aea114488bb"
C0 = "f5723a04589e59d6151f28eeaf631b68a9dba6bd0ff69e2894c75883705afa93"
BASE = "b15cead0126eb8492b98bd14c1e90e92ba3592161c1e5afb43b18b8c2db35f08"
RESCUE = "8c0fe2a5822c8911756de5d0f048e3ca6d54ffce3737d01d7be2ed55da460f9a"
SIDE = {"X0":"OFF", "X1":"ON"}


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def sha(path):
    need(path.is_file() and not path.is_symlink(), path.name)
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def data(path):
    return json.loads(path.read_text())


def verify_pair(directory, kernel_pin):
    path = directory/KIT["KERNEL_NAME"]
    rootfs = directory/KIT["ROOTFS_NAME"]
    need(sha(path) == kernel_pin and sha(rootfs) == RESCUE, "pair pins")
    KIT["rescue_pair"](directory, PACK["ROOTFS1_SLOT"])
    body, load, entry = NOR["payload"](path.read_bytes(), 2, 0)
    need(load == entry == NOR["Z_ENTRY"], "entry")
    start, end = struct.unpack_from("<II", body, 40)
    dtb = body[end-start:]
    need(digest(dtb) == DTB and NOR["check_dtb"](body, dtb) == end-start, "DTB")
    return dtb


def read_p1(p1, file):
    need(p1.is_file() and p1.stat().st_size == 128 << 20, "regular p1 required")
    blob = sp.check_output(["debugfs", "-R", "cat /"+file, p1], stderr=sp.DEVNULL)
    need(blob, "p1 "+file)
    return blob


def check_boot(path, tree, p1):
    # The installed maintenance CPIO is device-specific. Never write out its
    # entries, private key material, identifiers or raw filesystem metadata.
    need(sha(path) == RESCUE, "maintenance root")
    archive = {}
    for key, _, _, blob in PACK["archive_entries"](path):
        need(key not in archive, "duplicate cpio name")
        archive[key] = blob
    cfg = "etc/revival/"
    index = cfg+"modules/"
    need(archive[index+"release"] == (RELEASE+"\n").encode(), "CPIO release")
    need(b"REVIVAL_USB_ROOT_AUTO_ATTEMPT" in archive["init"] and
         b"revival-modules usb-root" in archive["sbin/revival-usb-root"] and
         b"switch_root" in archive["sbin/revival-usb-root"] and
         archive["sbin/revival-usb-maintenance"] and archive["sbin/revival-usb-maintenance-state"],
         "maintenance profile")
    _, groups, files = PACK["module_files"](tree, True)
    for group, listing in groups.items():
        need(archive[index+group] == listing.encode(), "boot group "+group)
    usb = [line.split()[1] for line in groups["usb-root"].splitlines()]
    need(len(usb) == 12 and len(files) == 25, "rootfs modules")
    changes = []
    for file in files:
        relative = str(file.relative_to(tree))
        if archive["lib/modules/"+RELEASE+"/"+relative] != file.read_bytes():
            changes.append(relative)
    need(set(changes) == {"kernel/drivers/md/md-mod.ko", "kernel/drivers/crypto/marvell/cesa/marvell-cesa.ko"}
         and not set(usb).intersection(changes), "unexpected maintenance delta")
    stats = sp.check_output(["dumpe2fs", "-h", p1], stderr=sp.DEVNULL)
    uuid = next(s.split(b":",1)[1].strip() for s in stats.splitlines() if s.startswith(b"Filesystem UUID:"))
    need(uuid and uuid == archive[cfg+"usb-root-uuid"].strip() and
         read_p1(p1, cfg+"state-uuid") == archive[cfg+"usb-state-uuid"] and
         uuid != archive[cfg+"usb-state-uuid"].strip(), "p1/p2 binding")
    pairs = [("etc/dropbear/host_key", "etc/dropbear/host_key"),
             ("root/.ssh/authorized_keys", "root/.ssh/authorized_keys"),
             (cfg+"usb-release-signers.pem","usr/lib/revival/usb-update/release-key.pem")]
    for root, rescue in pairs:
        need(read_p1(p1, root) == archive[rescue], "maintenance identity")
    stream = zlib.decompressobj(31)
    unpacked = stream.decompress(path.read_bytes(), (32 << 20)+1)
    need(stream.eof and len(unpacked) <= 32 << 20 and not any(stream.unused_data), "RootFS1")
    return dict(usb_modules=len(usb), modules=len(files), different_outside_usb=changes,
                root_and_state_binding=True, keys_match=True, maintenance=True,
                raw_bytes=path.stat().st_size-len(stream.unused_data), expanded_bytes=len(unpacked))


def ethernet_pins(profile):
    expected = data(ETH)["lcd-"+(profile if profile not in SIDE else "R0")]["sha256"]
    if profile == "H3":
        # The consolidation archive pins the independent object, not this link.
        need(expected["mv643xx_eth.c"] == "1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd"
             and expected["mv643xx_eth.o"] == "ec2da70490dd3e97508f5230b799f371b9983ebf0ff86177cd1e7cedab1edc49",
             "r5 driver pins")
        return dict(expected,
                    zImage="2f75e1e13ab658aad9e11211d98b3ce45f85730a00e8546495d586c24a38e50f",
                    notes="9ce679ae4df0c0a17b2d8946589cc843e12a625c8c52ed77a16dbae2bb9fd7b7")
    return expected


def package(profile, build, target):
    need(profile in ("R0","H3","ETH-H","R1","X0","X1"), profile)
    c0 = Path(os.environ["C0_PAIR"])
    original = Path(os.environ["RETURN_PAIR"])
    dtb = verify_pair(original, BASE)
    need(verify_pair(c0, C0) == dtb, "C0 vs r4 DTB")
    ref = data(OLD/(SIDE.get(profile,"REF")+".json"))
    release = (build/"include/config/kernel.release").read_text().strip()
    need(release == RELEASE, "release")
    tree = target/"modroot/lib/modules"/RELEASE
    paths = {str(f.relative_to(tree)):sha(f) for f in tree.rglob("*") if f.is_file()}
    need(paths == {k:v["sha256"] for k,v in ref["modules"].items()}, "module manifest")
    need(not any(f.is_symlink() for f in tree.rglob("*")), "module symlink")
    config = build/".config"
    need("# CONFIG_BLK_DEV_LOOP is not set" in config.read_text().splitlines() and
         not list(tree.rglob("loop.ko*")), "loop change")
    expected = ethernet_pins(profile)
    need(sha(build/DRIVER) == expected["mv643xx_eth.o"], "Ethernet object")
    for f in (".config","Module.symvers","include/config/auto.conf","include/generated/autoconf.h"):
        need(sha(build/f) == ref["output"][f]["sha256"], f)
    sp.run([os.environ["CROSS_COMPILE"]+"objcopy","--dump-section",
            ".notes="+str(target/"notes"),build/"vmlinux",target/"temp.elf"], check=True)
    (target/"temp.elf").unlink()
    z = build/"arch/arm/boot/zImage"
    if profile in SIDE:
        need(sha(z) == ref["output"]["arch/arm/boot/zImage"]["sha256"] and
             sha(build/"vmlinux") == ref["output"]["vmlinux"]["sha256"], "X kernel")
    else:
        need(sha(z) == expected["zImage"] and sha(target/"notes") == expected["notes"], profile+" kernel")
    body = z.read_bytes()+dtb
    offset = NOR["check_dtb"](body, dtb)
    resident = NOR["check_decompression"](body,offset,build/"vmlinux",build/"arch/arm/boot/compressed/vmlinux")
    need(0x8000+resident < PACK["ROOTFS1_RAM"], "initrd overlap")
    rescue = check_boot(original/KIT["ROOTFS_NAME"],tree,Path(os.environ["P1"]))
    new = target/"pair"
    new.mkdir()
    image = NOR["legacy"](body,2,0,NOR["Z_ENTRY"],b"RC-INT-01 "+profile.encode())
    (new/KIT["KERNEL_NAME"]).write_bytes(image)
    shutil.copyfile(original/KIT["ROOTFS_NAME"], new/KIT["ROOTFS_NAME"])
    (new/"SHA256SUMS").write_text(f"{digest(image)}  {KIT['KERNEL_NAME']}\n{RESCUE}  {KIT['ROOTFS_NAME']}\n")
    need(verify_pair(new,digest(image)) == dtb, "generated pair")
    # Seven blocks padded with zeros in the historical QNAP procedure.
    # The generic kit would instead fill the same tail with 0xff.
    padded = image.ljust(KIT["KERNEL_PREFIX"], b"\0")
    for name in (".config","Module.symvers","System.map","vmlinux","arch/arm/boot/zImage",
                 "arch/arm/boot/compressed/vmlinux",DRIVER):
        shutil.copyfile(build/name, target/("decompressor.elf" if "/compressed/" in name else Path(name).name))
    details = dict(profile=profile,release=release,ethernet=expected["mv643xx_eth.c"],
                   config=sha(config),zimage=sha(z),notes=sha(target/"notes"),
                   wrapper=digest(image),wrapper_bytes=len(image),prefix_zero_sha256=digest(padded),
                   prefix_margin=len(padded)-len(image),slot_margin=0x200000-len(image),
                   dtb_sha256=digest(dtb),dtb_bytes=len(dtb),rootfs1=RESCUE,maintenance=rescue,
                   resident_bytes=resident,md=sha(tree/"kernel/drivers/md/md-mod.ko"),
                   index=sha(tree/"modules.dep"),exports=sha(target/"Module.symvers"),
                   module_set=SIDE.get(profile,"REF"),loop=False,physical=False)
    (target/"receipt.json").write_text(json.dumps(details,indent=2,sort_keys=True)+"\n")
    all_files = sorted(f for f in target.rglob("*") if f.is_file())
    (target/"SHA256SUMS").write_text("".join(f"{sha(f)}  {f.relative_to(target)}\n" for f in all_files))
    print("PASS",profile,"uImage",len(image),"notes",details["notes"])


if __name__ == "__main__":
    package(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
