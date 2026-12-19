#!/usr/bin/env python3
"""Exercise interrupt delivery under explicit synthetic line and summary rules."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def section(src, begin, end):
    start = src.index(begin)
    return src[start:src.index(end, start)]


def extract(src):
    # Keep driver types, real interrupt / NAPI protocol and open / stop ordering.
    # Hardware, queues, stack delivery and Linux scheduling are supplied by host.c.
    stop = section(src, "static int mv643xx_eth_stop(struct net_device *dev)\n{", "static int mv643xx_eth_ioctl(")
    mask = section(stop, "spin_lock_irq(", "napi_disable(")
    return {
        "defs.h": section(src, "#define TXQ_COMMAND", "#define TX_FIFO_URGENT_THRESHOLD")
                  + section(src, "struct mv643xx_eth_private {", "\n};") + "\n};\n",
        "driver.h": section(src, "/* netdev ops and related", "static void handle_link_event(")
                    + section(src, "#define MV643XX_POLL_QUANTUM", "static void port_start(")
                    + section(src, "static int mv643xx_eth_open(struct net_device *dev)\n{",
                              "static void port_reset(")
                    + stop
                    + "static void stop_mask(void) { struct mv643xx_eth_private *mp=&p;\n"
                    + mask + "}\n",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, help="verify-lab.sh artifacts directory")
    parser.add_argument("--a", type=Path, help="ETH-05A mv643xx_eth.c")
    parser.add_argument("--b", type=Path, help="ETH-05B mv643xx_eth.c")
    parser.add_argument("--controls", action="store_true", help="also check detection of two host faults")
    args = parser.parse_args()
    if args.controls and not args.b:
        parser.error("--controls requires --b")
    base = args.artifacts / "eth04-on" / "mv643xx_eth.c"
    if base.read_bytes() != (args.artifacts / "eth04-off" / base.name).read_bytes():
        raise ValueError("ETH-04 source mismatch")
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "irq"
        for label, path in (("04", base), ("05A", args.a), ("05B", args.b)):
            if not path:
                continue
            data = path.read_bytes()
            print(label, hashlib.sha256(data).hexdigest(), flush=True)
            for name, body in extract(data.decode()).items():
                (Path(tmp) / name).write_text(body)
            build = ["cc", "-std=gnu11", "-Wall", "-Werror", "-O1",
                     "-fsanitize=undefined,address", "-fno-sanitize-recover=all",
                     "-no-pie", "-I", tmp, "-DSTAGE_" + label, HERE / "host.c", "-o", binary]
            env = dict(os.environ, TMPDIR=tmp)
            subprocess.run(build, check=True, env=env)
            result = subprocess.run([binary], timeout=10)
            if result.returncode:
                failures.append(label)
            if label == "05B" and args.controls:
                for fault, case, check in (
                    ("FAULT_HIDE_EXT", "initial event", "served == ev"),
                    ("FAULT_LOSE_LATE", "event during ACK or rearm", "sent == served"),
                ):
                    subprocess.run(build + ["-D" + fault], check=True, env=env)
                    run = subprocess.run([binary], timeout=10, capture_output=True, text=True)
                    if run.returncode != 2 or case not in run.stderr or check not in run.stderr:
                        raise RuntimeError(f"Unexpected {fault} result: {run.stderr}")
                    print(f"Detected {fault} in {case}")
    if failures:
        raise SystemExit("Failed: " + ", ".join(failures))


if __name__ == "__main__":
    main()
