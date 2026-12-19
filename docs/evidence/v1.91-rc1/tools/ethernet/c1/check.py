#!/usr/bin/env python3
"""Verify C1 against the unmodified mv643xx_eth driver from Linux 6.12.119."""

import argparse
import csv
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[5]
DRIVER = Path("drivers/net/ethernet/marvell/mv643xx_eth.c")
PATCH = REPO / "kernel/patches/6.12/ethernet/experiments/c1-mv643xx-native-tx-credit.patch"
IRQ = HERE.parent / "irq-lifecycle"
sys.path.insert(0, str(IRQ))
propagation = runpy.run_path(str(IRQ / "check-propagation.py"))
section = propagation["section"]

CC = [
    "cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
    "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-no-pie",
]


def checked(data, expected, description):
    digest = hashlib.sha256(data.encode()).hexdigest()
    if digest != expected:
        raise ValueError(f"{description}: unexpected SHA-256 {digest}")
    print(f"{description}: {digest}", flush=True)
    return data


def apply_c1(tree, tmp):
    original = checked(
        (tree / DRIVER).read_text(),
        "4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b", "r4",
    )
    target = tmp / DRIVER
    target.parent.mkdir(parents=True)
    target.write_text(original)
    subprocess.run(["patch", "--fuzz=0", "--batch", "--forward", "-p1", "-i", PATCH],
                   cwd=tmp, stdout=sys.stdout, check=True)
    candidate = checked(
        target.read_text(),
        "f52d4cb79ddeeee88383b229d45a50422c885685d2afd995d58a2130a643cee4", "C1",
    )

    def unchanged_parts(source):
        before, body = source.split("static int mv643xx_eth_poll(")
        prologue = section(body, "int work_done;", "queue_mask = mp->work_tx")
        tail = body.split("if (work_done < budget) {", 1)[1]
        return before, prologue, tail

    if unchanged_parts(original) != unchanged_parts(candidate):
        raise ValueError("unexpected changes outside poll accounting")
    return original, candidate


def write_core(tree, tmp):
    # Reuse the same Orion and generic IRQ extracts as the propagation fixture.
    (tmp / "core.h").write_text(propagation["extract_core"](tree)[0])
    netdevice = (tree / "include/linux/netdevice.h").read_text()
    dev = (tree / "net/core/dev.c").read_text()
    enums = section(netdevice, "enum {\n\tNAPI_STATE_SCHED", "enum gro_result {")
    complete = section(dev, "bool napi_complete_done(struct napi_struct *n, int work_done)",
                       "EXPORT_SYMBOL(napi_complete_done);")
    checked(complete, "9675675c2f1eab23b2f144551196693c0c49834a30c4610fccc30f10dff953a4",
            "napi_complete_done")
    (tmp / "napi.h").write_text(enums + complete)


def run_orion(source, tmp):
    for name, body in propagation["extract"](source, True).items():
        (tmp / name).write_text(body)
    binary = tmp / "orion"
    subprocess.run([*CC, "-I", tmp, "-DSTAGE_R4", IRQ / "propagation.c", "-o", binary],
                   check=True)
    result = subprocess.check_output([binary], text=True, timeout=30)
    rows = list(csv.DictReader(result.splitlines(), fieldnames=propagation["FIELDS"]))
    if len(rows) != 1750 or any(None in row or None in row.values() for row in rows):
        raise ValueError("unexpected Orion output")
    propagation["verify"](rows, "R4")
    return result


def compile_rings(source, candidate, tmp, *, credit=64):
    definitions = (
        section(source, "#define PORT_STATUS", "#define TXQ_BW_TOKENS")
        + section(source, "/*\n * RX/TX descriptors.", "#define GEN_CRC")
        + section(source, "struct rx_queue {", "/* port register accessors")
    )
    helpers = (
        section(source, "static void txq_reset_hw_ptr(", "static void txq_disable(")
        + section(source, "static void txq_maybe_wake(", "/* tx ****")
        + section(source, "static void txq_kick(", "/* tx rate control")
    )
    (tmp / "types.h").write_text(definitions)
    (tmp / "helpers.h").write_text(helpers)
    (tmp / "ops.h").write_text(section(source, "/* netdev ops and related", "static void port_start("))
    binary = tmp / "rings"
    subprocess.run([*CC, "-I", tmp, f"-DC1={int(candidate)}", f"-DTEST_TX_CREDIT={credit}",
                    HERE / "credit.c", "-o", binary],
                   check=True)
    return binary


def run_rings(source, candidate, tmp):
    binary = compile_rings(source, candidate, tmp)
    subprocess.run([binary], check=True, timeout=30)
    # This adversarial input must reach the read limit inside the first poll.
    control = subprocess.run([binary, "persistent-ext"], timeout=10)
    if control.returncode != 64:
        raise ValueError(f"persistent EXT control failed with status {control.returncode}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="stock r4 Linux 6.12.119 source tree")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        write_core(args.tree, tmp)
        r4, c1 = apply_c1(args.tree, tmp)
        if run_orion(r4, tmp) != run_orion(c1, tmp):
            raise ValueError("C1 changed an Orion scenario")
        print("r4 and C1: 1750 identical Orion rows", flush=True)
        run_rings(r4, False, tmp)
        run_rings(c1, True, tmp)


if __name__ == "__main__":
    main()
