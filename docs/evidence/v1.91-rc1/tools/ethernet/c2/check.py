#!/usr/bin/env python3
"""Exercise the actual C2 poll and r4 ring helpers against the finite model."""

import argparse
from itertools import product
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE.parent / "c1/check.py"))
DRIVER = BASE["DRIVER"]
PATCH = BASE["PATCH"].with_name("c2-mv643xx-native-refill-credit.patch")
CC = BASE["CC"] + ["-Wno-unused-function", "-DC1=1"]
section = BASE["section"]
write_core = BASE["write_core"]


def apply_c2(tree, tmp):
    r4, c1 = BASE["apply_c1"](tree, tmp)
    subprocess.run(["patch", "--fuzz=0", "--batch", "--forward", "-p1", "-i", PATCH],
                   cwd=tmp, check=True)
    c2 = BASE["checked"](
        (tmp / DRIVER).read_text(),
        "7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d", "C2",
    )
    # This leaves only the new accounting helper and poll selection out.
    def unchanged(source):
        return (
            source.split("/* netdev ops and related", 1)[0],
            section(source, "static int mv643xx_eth_collect_events(", "static int mv643xx_eth_poll("),
            section(source, "int work_done;\n\n\tmp = container_of(napi", "queue_mask = mp->work_tx"),
            source.split("if (work_done < budget) {", 1)[1],
        )

    if unchanged(c1) != unchanged(c2):
        raise ValueError("unexpected changes outside refill credit accounting")
    return r4, c1, c2


def prepare_headers(source, tmp):
    """Reuse C1 stubs while changing the completion check and tracking RX maps."""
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
    (tmp / "stop.h").write_text(
        section(source, "static void rxq_disable(", "static void txq_reset_hw_ptr(")
        + section(source, "static void rxq_deinit(", "static int txq_init(")
        + section(source, "static int mv643xx_eth_stop(struct net_device *dev)\n{",
                  "static int mv643xx_eth_ioctl(")
    )
    host = (HERE.parent / "c1/credit.c").read_text()
    host = host[:host.index("static int peak_work")]
    for old, new in (
        (" + refs - ref_start + initial", " + initial"),
        ('#include "helpers.h"', '#include "dma.h"\n#include "helpers.h"'),
        ("struct net_device {", "struct net_device { int irq, phydev;"),
    ):
        if host.count(old) != 1:
            raise ValueError(f"unexpected C1 stub pattern: {old}")
        host = host.replace(old, new)
    (tmp / "host.h").write_text(host)


def traces():
    # Match the C2 subset of the finite model. Emit every positive callback,
    # including returns at exact credit, timer requests and bit confirmations.
    model = runpy.run_path(str(HERE.parent / "check-c2-refill.py"))
    axes = ((1, 8, 16, 63, 64, 65, 128), (0, 1, 16, 63, 64, 65, 129),
            (0, 1, 16, 63, 64, 65, 128), (0, 1, 16, 63, 64, 65, 128),
            (None, 1, 16, 64, 65))
    for budget, tx, rx, debt, failure in product(*axes):
        if rx + debt > 128:
            continue
        queue = model["Queue"](rx, debt, tx)
        port = model["Port"]([queue])
        yield (budget, tx, rx, debt, failure or 0)
        for i in range(512):
            s = model["poll"](port, model["C2"], budget, failure if not i else None)
            yield (s.returned, s.tx, s.rx, s.attempts, s.published, queue.holes,
                   port.oom, port.timer, queue.tx, queue.rx, queue.refill)
            if s.completed and not port.timer:
                break
        else:
            raise RuntimeError("model did not drain")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="stock r4 Linux 6.12.119 source tree")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        write_core(args.tree, tmp)
        r4, _, c2 = apply_c2(args.tree, tmp)
        if BASE["run_orion"](r4, tmp) != BASE["run_orion"](c2, tmp):
            raise ValueError("C2 changed an Orion scenario")
        print("r4 and C2: 1750 identical Orion rows", flush=True)
        prepare_headers(c2, tmp)
        binary = tmp / "test"
        subprocess.run([*CC, "-I", tmp, "-I", HERE, HERE / "test.c", "-o", binary], check=True)
        with tempfile.TemporaryFile(mode="w+") as expected:
            for row in traces():
                print(*(int(field) for field in row), file=expected)
            expected.seek(0)
            subprocess.run([binary], stdin=expected, check=True, timeout=60)


if __name__ == "__main__":
    main()
