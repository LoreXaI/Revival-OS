#!/usr/bin/env python3
"""Generate a prospective offline MEM-03 schedule and verify CPU guest receipts."""

import argparse
import json
from pathlib import Path
import sys

DEPTHS = (1, 2, 4, 8)
REPEATS = {4096: 2048, 16384: 1024, 122880: 256, 262144: 64}
OPS = ("copy", "xor3")


def build():
    cases = []

    def add(phase, mode, op, size, reps, depth, replica):
        cases.append({
            "id": f"mem03-{len(cases) + 1:03d}", "phase": phase, "replica": replica,
            "command": f"{mode} {op} {size} {reps} 00 reuse8 {depth}",
        })

    for mode in ("dma0", "dma1"):
        for size in (4096, 262144):
            for op in OPS:
                for depth in DEPTHS:
                    add("pilot", mode, op, size, 8, depth, 0)
    modes = (("cpu", 1), *(("dma0", depth) for depth in DEPTHS))
    for replica in range(len(modes)):
        sizes = tuple(REPEATS)
        sizes = sizes[replica % len(sizes):] + sizes[:replica % len(sizes)]
        for size in sizes:
            for op in OPS:
                shift = (replica + tuple(REPEATS).index(size) + OPS.index(op)) % len(modes)
                for mode, depth in modes[shift:] + modes[:shift]:
                    add("matrix", mode, op, size, REPEATS[size], depth, replica + 1)
    return {"schema": "mem03-xor-plan-v1", "source_kind": "planned",
            "fit_allowed": False, "cases": cases}


def reduced():
    cases = []
    cells = (("copy", 4096), ("xor3", 4096), ("xor3", 16384), ("xor3", 262144))
    modes = (("cpu", 1), ("dma0", 1), ("dma0", 2))
    for phase in ("pilot", "matrix"):
        for replica in range(1 if phase == "pilot" else 3):
            for index in range(len(cells)):
                offset = (index + replica) % len(cells)
                op, size = cells[offset]
                shift = (replica + offset) % len(modes)
                reps = 8 if phase == "pilot" else REPEATS[size]
                for mode, depth in modes[shift:] + modes[:shift]:
                    cases.append({
                        "id": f"mem03-x0d-short-{len(cases) + 1:02d}", "phase": phase,
                        "replica": replica + 1 if phase == "matrix" else 0,
                        "command": f"{mode} {op} {size} {reps} 00 reuse8 {depth}",
                    })
    return {"schema": "mem03-xor-plan-v1", "source_kind": "planned", "profile": "X0D",
            "fit_allowed": False, "cpu_shared_between_depths": True, "cases": cases}


def verify_guest(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()
            if line.startswith('{"schema":"xor-lab-v3"')]
    if len(rows) != 6 or rows[0] != rows[1] or rows[0]["seq"] != 0:
        raise ValueError("invalid input changed the guest state")
    if rows[-1] != {**rows[-2], "sealed": True} or rows[-2]["sealed"]:
        raise ValueError("seal changed the final sample")
    for seq, (row, (op, size, reps, src, dst, slots)) in enumerate(zip(
        rows[2:-1], (("copy", 1500, 16, 0, 1, 8),
                     ("xor3", 16384, 128, 1, 0, 128),
                     ("xor3", 262144, 8, 0, 0, 8)), strict=True
    ), 1):
        expected = dict(seq=seq, op=op, size_B=size, reps=reps, depth=1,
                        slots=slots, src_offset=src, dst_offset=dst, issued=0,
                        maps=0, unmaps=0, callbacks=0, waves=0,
                        peak_pending_at_return=0, early_waves=0, completed=reps,
                        checked=reps, logical_B=size * reps, verified=True,
                        held=False, sealed=False, error=0, mode="cpu")
        if any(row[key] != value for key, value in expected.items()):
            raise ValueError(f"CPU oracle mismatch at seq {seq}")
        if row["start_ns"] >= row["end_ns"]:
            raise ValueError("guest clock")
    if "MEM03_PASS" not in path.read_text() or "MEM03_EXIT=0" not in path.read_text():
        raise ValueError("guest did not close")
    return {"invalid_points_rejected": 6, "cpu_points_verified": 3,
            "seal_verified": True, "dma_exercised": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--guest", type=Path)
    modes.add_argument("--reduced", action="store_true")
    args = parser.parse_args()
    if args.guest:
        result = verify_guest(args.guest)
    else:
        result = reduced() if args.reduced else build()
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
