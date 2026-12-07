#!/usr/bin/env python3
"""Derive a storage-isolated DTB from the frozen TS-419/Kirkwood DTB."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess

SOC = "/ocp@f1000000"
DISABLED = (
    "/gpio_keys", "/mbus@f1000000/pcie@82000000",  # checked against the frozen base at build time
    f"{SOC}/serial@12100", f"{SOC}/poweroff@12100", f"{SOC}/i2c@11000",
    f"{SOC}/spi@10600", f"{SOC}/sata@80000", f"{SOC}/ehci@50000", f"{SOC}/watchdog-timer@20300",
    f"{SOC}/crypto@30000", f"{SOC}/xor@60800", f"{SOC}/xor@60900",
)
PORTS = (
    f"{SOC}/ethernet-controller@72000/ethernet0-port@0",
    f"{SOC}/ethernet-controller@76000/ethernet1-port@0",
)
BASE_SHA = "efed24ce092603a520508613507ec0363709bd1fceeb000392086e7a745ba799"


def read_macs(path):
    data = path.read_text()
    pairs = re.findall(r"^\[(eth[01])\]\naddress=((?:[0-9a-f]{2}:){5}[0-9a-f]{2})$", data, re.M)
    phy = re.findall(r"^\[eth([01])\][^\[]*?PHYAD:\s*(\d+)", data, re.M)
    if phy != [("0", "0"), ("1", "1")]:
        raise ValueError("stock PHY mapping differs from the Kirkwood 6282 DTB")
    macs = dict(pairs)
    if len(pairs) != 2 or set(macs) != {"eth0", "eth1"} or len(set(macs.values())) != 2:
        raise ValueError("expected two distinct, observed MAC addresses")
    if any(int(value.split(":")[0], 16) & 1 or all(octet == "00" for octet in value.split(":"))
           for value in macs.values()):
        raise ValueError("unexpected multicast or zero MAC")
    return tuple(macs[name].split(":") for name in ("eth0", "eth1"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "inventory", "fdtput", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if sha256(args.base.read_bytes()).hexdigest() != BASE_SHA:
        raise ValueError("base DTB checksum")
    macs = read_macs(args.inventory)
    if args.output.exists():
        raise FileExistsError(args.output)
    shutil.copyfile(args.base, args.output)
    args.output.chmod(0o600)
    try:
        for node in DISABLED:
            subprocess.run([args.fdtput, "-t", "s", args.output, node, "status", "disabled"], check=True)
        for node, octets in zip(PORTS, macs, strict=True):
            subprocess.run([args.fdtput, "-t", "bx", args.output, node, "local-mac-address", *octets], check=True)
    except BaseException:
        args.output.unlink()
        raise
    print(f"PASS {len(DISABLED)} DT I/O nodes disabled; both ports provisioned by PHY identity")


if __name__ == "__main__":
    main()
