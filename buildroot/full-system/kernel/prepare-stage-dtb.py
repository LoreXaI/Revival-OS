#!/usr/bin/env python3
"""Provision the physical MAC addresses for the first storage-capable stage."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FIRST_BOOT = ROOT / "recovery/firstboot-qualification/prepare-dtb.py"
FROZEN_DTB_SHA256 = "40fc52aee475eaff6a2b02599fde491156a69c3de98ab8807405be8c5fd11cbd"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "fdtget", "fdtput", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    identities = parser.add_mutually_exclusive_group(required=True)
    identities.add_argument("--frozen", type=Path, help="DTB of the original qualified first-boot profile")
    identities.add_argument("--inventory", type=Path, help="private Ethernet inventory for this NAS")
    args = parser.parse_args()
    os.umask(0o077)

    policy = runpy.run_path(str(FIRST_BOOT))
    soc, ports = policy["SOC"], policy["PORTS"]
    inhibited = (f"{soc}/serial@12100", f"{soc}/poweroff@12100", f"{soc}/watchdog-timer@20300")

    def prop(dtb, node, name, kind):
        return subprocess.check_output(
            [args.fdtget, "-t", kind, dtb, node, name], text=True
        ).split()

    if args.frozen and sha256(args.frozen.read_bytes()).hexdigest() != FROZEN_DTB_SHA256:
        raise ValueError("frozen physical first-boot DTB differs")
    if prop(args.base, "/", "compatible", "s") != ["qnap,ts419", "marvell,kirkwood"]:
        raise ValueError("base DTB is not QNAP TS-419")
    if prop(args.base, "/memory", "reg", "x") != ["0", "20000000"]:
        raise ValueError("base DTB memory differs from hardware first boot")
    chosen = subprocess.check_output([args.fdtget, "-p", args.base, "/chosen"], text=True).split()
    if {"rng-seed", "linux,initrd-start", "linux,initrd-end"} & set(chosen):
        raise ValueError("base DTB carries a seed or initrd range")
    partitions = f"{soc}/spi@10600/m25p128@0"
    children = subprocess.check_output(
        [args.fdtget, "-l", args.base, partitions], text=True
    ).split()
    if len(children) != 6:
        raise ValueError("expected the six stock NOR partitions")
    for child in children:
        names = subprocess.check_output(
            [args.fdtget, "-p", args.base, f"{partitions}/{child}"], text=True
        ).split()
        if "read-only" not in names:
            raise ValueError(f"base DTB NOR partition {child} is not read-only")

    with tempfile.TemporaryDirectory(prefix="revival-stage-dtb-") as directory:
        staged = Path(directory) / "stage.dtb"
        shutil.copyfile(args.base, staged)
        macs = (policy["read_macs"](args.inventory) if args.inventory else
                tuple(prop(args.frozen, port, "local-mac-address", "bx") for port in ports))
        for port, mac in zip(ports, macs, strict=True):
            subprocess.run(
                [args.fdtput, "-t", "bx", staged, port, "local-mac-address", *mac], check=True
            )
            written = prop(staged, port, "local-mac-address", "bx")
            if [int(octet, 16) for octet in written] != [int(octet, 16) for octet in mac]:
                raise ValueError(f"DTB MAC write did not persist for {port}")
        for node in inhibited:
            subprocess.run([args.fdtput, "-t", "s", staged, node, "status", "disabled"], check=True)
            if prop(staged, node, "status", "s") != ["disabled"]:
                raise ValueError(f"DTB node still enabled: {node}")
        with args.output.open("xb") as output:
            output.write(staged.read_bytes())
    print("PASS physical Ethernet identities, six read-only NOR partitions and inactive PIC UART/watchdog")


if __name__ == "__main__":
    main()
