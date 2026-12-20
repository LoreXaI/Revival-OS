# SPDX-License-Identifier: GPL-2.0-or-later
"""Test each intermediate on the MEM-01 fixture, checking C2 historical outcomes."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from split import once, series

HERE = Path(__file__).resolve().parent


def section(s, first, last):
    a = s.index(first)
    return s[a:s.index(last, a)]


def check(s, stage, tmp, mem, alt=False, stock_cases=None):
    base = mem / "driver"
    shim = once((base / "shim.h").read_text(), "struct tx_queue { int id; };",
                "struct tx_queue { int tx_ring_size; };")
    host = (base / "host.c").read_text().split("int main(void)")[0]
    start = "static int rxq_process("
    extract = "".join((
        section(s, "struct rx_queue {", "struct tx_queue {"), shim,
        (HERE / "inject.h").read_text(),
        section(s, start, "/* tx ***"),
        section(s, "static int rxq_init(", "static int txq_init("),
        "" if stock_cases else section(s, "static int mv643xx_eth_refill_turn(", "static int mv643xx_eth_collect_events("),
        section(s, "static void handle_link_event(", "static void port_start("),
        section(s, "static void port_start(", "static int mv643xx_eth_ioctl("),
        section(s, "static int mv643xx_eth_change_mtu(", "static void tx_timeout_task("),
    ))
    (tmp / "extract.h").write_text(extract)
    (tmp / "host.c").write_text(host + (stock_cases or (HERE / "cases.c").read_text()))
    cmd = [os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
           "-Wno-sign-compare", "-Wno-unused-parameter", "-Wno-unused-function", "-O1",
           "-fno-omit-frame-pointer", "-no-pie", "-fsanitize=address,undefined",
           "-fno-sanitize-recover=all", f"-DSTAGE={stage}", "-o", str(tmp / "check"), str(tmp / "host.c")]
    if stage < 4:
        cmd.append("-DR0")  # fixture alias for rx_skb
    if alt:
        cmd.append("-DALT_ALIGN")
    subprocess.run(cmd, check=True)
    stats = json.loads(subprocess.check_output([tmp / "check"], timeout=15,
                                               env=dict(os.environ, ASAN_OPTIONS="detect_leaks=1")))
    return dict(driver_sha256=sha256(s.encode()).hexdigest(),
                mtu_reopens=[1500, 3772, 3773, 9500, 1500], **stats)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("c2", type=Path)
    cli.add_argument("mem", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory() as work:
        tmp = Path(work)
        bodies = series(args.c2, args.mem, tmp / "parts")
        results = {k:check(s, i, tmp, args.mem) for i, (k, s) in enumerate(bodies.items())}
        for i,k in ((5,"R1"),(6,"R1B")):
            results[k + "-align0"] = check(bodies[k], i, tmp, args.mem, True)
    if len({r["checksum"] for r in results.values()}) != 1:
        raise RuntimeError("differential mismatch")
    print(json.dumps(results, sort_keys=True, indent=2))
