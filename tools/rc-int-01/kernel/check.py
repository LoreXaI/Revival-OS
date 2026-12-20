#!/usr/bin/env python3
"""Check a private lab bundle against one final p1. Static boot prerequisites only."""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from bundle import (KIT, NOR, OLD, ETH, SIDE, RELEASE, RESCUE,
                    data, digest, need, sha, verify_pair, check_boot)


def inspect(kernel_base, roots, profile, label, expected):
    target = kernel_base/profile
    p1 = roots/(label+".ext4")
    need(sha(p1) == expected, "p1 digest")
    need(p1.stat().st_size == 128 << 20, "p1 size")
    sp.run(["e2fsck","-fn",p1], stdout=sp.DEVNULL, check=True)
    receipt = data(target/"receipt.json")
    need(receipt["profile"] == profile and receipt["release"] == RELEASE, "kernel profile")
    files = sorted(f for f in target.rglob("*") if f.is_file() and f != target/"SHA256SUMS")
    need(not any(f.is_symlink() for f in target.rglob("*")), "unexpected link")
    checksums = "".join(f"{sha(f)}  {f.relative_to(target)}\n" for f in files)
    need((target/"SHA256SUMS").read_text() == checksums, "bundle drift")
    ref = data(OLD/(SIDE.get(profile, "REF")+".json"))
    eth = data(ETH)["lcd-"+(profile if profile not in SIDE else "R0")]["sha256"]
    need(receipt["ethernet"] == eth["mv643xx_eth.c"] and
         sha(target/"mv643xx_eth.o") == eth["mv643xx_eth.o"], "driver")
    need(sha(target/".config") == ref["output"][".config"]["sha256"] and
         sha(target/"Module.symvers") == ref["output"]["Module.symvers"]["sha256"], "config/export")
    if profile in SIDE:
        need(sha(target/"vmlinux") == ref["output"]["vmlinux"]["sha256"] and
             sha(target/"zImage") == ref["output"]["arch/arm/boot/zImage"]["sha256"], "X kernel")
    else:
        need(sha(target/"notes") == eth["notes"] and sha(target/"zImage") == eth["zImage"], "R kernel")
    pair = target/"pair"
    dtb = verify_pair(pair, receipt["wrapper"])
    body = (target/"zImage").read_bytes()+dtb
    image = NOR["legacy"](body,2,0,NOR["Z_ENTRY"],b"RC-INT-01 "+profile.encode())
    need((pair/KIT["KERNEL_NAME"]).read_bytes() == image, "wrong boot image")
    need(digest(image.ljust(KIT["KERNEL_PREFIX"], b"\0")) == receipt["prefix_zero_sha256"],
         "kernel prefix")
    need(NOR["check_decompression"](body,NOR["check_dtb"](body, dtb),target/"vmlinux",
                                    target/"decompressor.elf") == receipt["resident_bytes"] and
         0x8000+receipt["resident_bytes"] < 0xa00000, "initrd overlap")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sp.run([os.environ["CROSS_COMPILE"]+"objcopy", "--dump-section",
                ".notes="+str(tmp/"notes"),target/"vmlinux",tmp/"copy.elf"], check=True)
        need(sha(tmp/"notes") == sha(target/"notes") == receipt["notes"], "boot notes")
        work = tmp/"read"
        work.mkdir()
        sp.run(["debugfs","-R","rdump /lib/modules/"+RELEASE+" .",p1.resolve()],
               cwd=work, stdout=sp.DEVNULL, stderr=sp.DEVNULL, check=True)
        actual = {str(f.relative_to(work/RELEASE)):sha(f) for f in (work/RELEASE).rglob("*") if f.is_file()}
    tree = target/"modroot/lib/modules"/RELEASE
    stage = {str(f.relative_to(tree)):sha(f) for f in tree.rglob("*") if f.is_file()}
    need(stage == {p:x["sha256"] for p,x in ref["modules"].items()}, "staging drift")
    need(actual == stage, "p1 kernel/modules mismatch")
    need((profile in SIDE and label == profile) or
         (profile not in SIDE and label in ("S0","S1")), "unauthorized pairing")
    need(check_boot(pair/KIT["ROOTFS_NAME"],tree,p1) == receipt["maintenance"], "rescue drift")
    need(sha(p1) == expected and sha(pair/KIT["ROOTFS_NAME"]) == RESCUE, "media drift")
    return dict(kernel=profile, root=label, p1=expected, files=len(actual), boot="offline checks",
                notes=receipt["notes"], wrapper=receipt["wrapper"], firmware_manifest=sha(target/"SHA256SUMS"))


if __name__ == "__main__":
    os.environ["LC_ALL"] = "C"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel_base",type=Path)
    parser.add_argument("roots",type=Path)
    parser.add_argument("profile",choices=["R0","ETH-H","R1","X0","X1"])
    parser.add_argument("label",choices=["S0","S1","X0","X1"])
    parser.add_argument("expected")
    with redirect_stdout(sys.stderr):
        result = inspect(**vars(parser.parse_args()))
    print(json.dumps(result,sort_keys=True))
