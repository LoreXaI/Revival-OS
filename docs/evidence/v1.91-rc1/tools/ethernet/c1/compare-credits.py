#!/usr/bin/env python3
"""Compare r4 and four temporary C1 TX credits at a fixed NAPI budget of 64."""

import argparse
from contextlib import redirect_stdout
import csv
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


RINGS = runpy.run_path(str(Path(__file__).with_name("check.py")))
FIELDS = (
    "workload", "tx", "rx", "refill", "polls", "injections", "tx_after_injections",
    "last_tx_poll", "rx_ack_poll", "first_rx_poll", "first_refill_poll", "peak_tx",
    "peak_rx", "peak_refill", "peak_tx_rx", "peak_work", "peak_tx_queue_locks",
    "mmio_reads", "mmio_writes", "tx_queue_locks", "completions", "main_rearms",
    "accepted", "drain_polls",
)
CASES = ("mixed", "balanced", "rx-only", "sustained-ready", "sustained-raw")


def validate(row, candidate, credit):
    name = row["workload"]
    tx, rx = row["tx"], row["rx"]
    raw = name == "sustained-raw"
    groups = tx // credit
    if not candidate:
        polls = 1 + (tx + 2 * rx) // 64
    elif raw:
        polls = 1 + groups + 2 * rx // 64
    else:
        polls = 1 + max(groups, 2 * rx // 64)
    expected = {
        "polls": polls,
        "drain_polls": polls - row["injections"],
        "tx_queue_locks": (tx // 16 + 1 if tx else 0) + int(bool(row["injections"])),
        "last_tx_poll": (tx + credit - 1) // credit,
        "rx_ack_poll": 1 + groups if raw else 0,
        "first_rx_poll": 1 + groups if raw or not candidate else 1,
        "first_refill_poll": 1 + (groups if raw else 0) + rx // 64 if candidate else
                             1 + (tx + rx) // 64,
        "peak_tx": min(tx, credit),
        "main_rearms": 1, "completions": 1, "accepted": 1, "refill": rx,
    }
    for key, value in expected.items():
        if row[key] != value:
            raise ValueError(f"{name} {key}: got {row[key]}, expected {value}")


def measure(source, candidate, credit, tmp):
    if candidate:
        token = "enum { TX_CREDIT = 64, TX_QUANTUM = 16 };"
        if source.count(token) != 1:
            raise ValueError("unexpected C1 credit declaration")
        source = source.replace(token, token.replace("64", str(credit)))
    label = f"C1-{credit}" if candidate else "r4"
    print(label, hashlib.sha256(source.encode()).hexdigest(), file=sys.stderr)
    binary = RINGS["compile_rings"](source, candidate, tmp, credit=credit)
    output = subprocess.check_output([binary, "credits"], text=True, timeout=30)
    rows = list(csv.DictReader(output.splitlines(), fieldnames=FIELDS))
    if tuple(row["workload"] for row in rows) != CASES:
        raise ValueError("unexpected workload sequence")
    for row in rows:
        result = {k: v if k == "workload" else int(v) for k, v in row.items()}
        validate(result, candidate, credit)
        yield dict(variant=label, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="stock r4 Linux 6.12.119 source tree")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        with redirect_stdout(sys.stderr):
            RINGS["write_core"](args.tree, tmp)
            r4, candidate = RINGS["apply_c1"](args.tree, tmp)
        rows = list(measure(r4, False, 64, tmp))
        for credit in (16, 32, 48, 64):
            rows.extend(measure(candidate, True, credit, tmp))
    writer = csv.DictWriter(sys.stdout, fieldnames=("variant", *FIELDS),
                            delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for case in CASES:
        matched = [r for r in rows if r["workload"] == case]
        for key in ("tx", "rx", "refill", "injections", "mmio_reads", "mmio_writes",
                    "tx_queue_locks", "main_rearms", "completions"):
            if len({r[key] for r in matched}) != 1:
                raise ValueError(f"{case}: unequal {key}")
        writer.writerows(matched)


if __name__ == "__main__":
    main()
