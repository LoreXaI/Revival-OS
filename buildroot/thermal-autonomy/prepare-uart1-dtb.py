#!/usr/bin/env python3
"""Derive an offline thermal DTB with UART1 enabled and the PIC still isolated."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess

SOC = "/ocp@f1000000"
UART0 = f"{SOC}/serial@12000"
UART1 = f"{SOC}/serial@12100"


def block(tree, name):
    pattern = rf"^(\t+)({re.escape(name)} \{{\n.*?^\1\}};)"
    entries = list(re.finditer(pattern, tree, re.MULTILINE | re.DOTALL))
    if len(entries) != 1:
        raise ValueError(f"expected one {name} node")
    return entries[0]


def install_aliases(tree):
    aliases = block(tree, "aliases")
    for field in ("serial0", "serial1"):
        if re.search(rf"\b{field}\s*=", aliases[0]):
            raise ValueError(f"input {field} already present")
    indent = aliases[1] + "\t"
    new = aliases[0].rsplit("\n", 1)[0]
    new += f'\n{indent}serial0 = "{UART0}";\n{indent}serial1 = "{UART1}";'
    new += "\n" + aliases[1] + "};"
    return tree[:aliases.start()] + new + tree[aliases.end():]


def enable(tree):
    if 'compatible = "qnap,ts419", "marvell,kirkwood";' not in tree:
        raise ValueError("expected QNAP TS-419 series")
    if f'stdout-path = "{UART0}";' not in block(tree, "chosen")[0]:
        raise ValueError("unexpected console path")
    if 'status = "okay";' not in block(tree, "thermal@10078")[0]:
        raise ValueError("thermal sensor unavailable in the input DTB")
    for name in ("poweroff@12100", "watchdog-timer@20300"):
        if 'status = "disabled";' not in block(tree, name)[0]:
            raise ValueError(f"{name} must stay disabled")
    node = block(tree, "serial@12100")
    if node[0].count('status = "disabled";') != 1 or 'compatible = "ns16550a";' not in node[0]:
        raise ValueError("unexpected UART1 layout")
    new = node[0].replace('status = "disabled";', 'status = "okay";', 1)
    return install_aliases(tree[:node.start()] + new + tree[node.end():])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dtb", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dtc", default="dtc")
    args = parser.parse_args()
    before = sha256(args.dtb.read_bytes()).hexdigest()
    source = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    updated = enable(source)
    wire = subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-"],
                          input=updated.encode(), capture_output=True, check=True).stdout
    restored = subprocess.run([args.dtc, "-q", "-I", "dtb", "-O", "dts", "-"],
                              input=wire, capture_output=True, check=True).stdout.decode()
    if restored != updated:
        raise ValueError("compiled DTB failed the semantic round trip")
    if sha256(args.dtb.read_bytes()).hexdigest() != before:
        raise ValueError("input DTB changed during the check")
    os.umask(0o077)
    with args.output.open("xb") as output:
        output.write(wire)
    print("PASS UART1 enabled with serial1 alias, UART0 remains console with serial0 alias.")
    print("PASS PIC power-off and watchdog remain disabled, thermal sensor remains active.")
    print(f"Review DTB {len(wire)} B, SHA-256 {sha256(wire).hexdigest()}")


if __name__ == "__main__":
    main()
