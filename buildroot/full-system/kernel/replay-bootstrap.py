#!/usr/bin/env python3
"""Replay the exact published native bootstrap using the stock U-Boot fixture."""

import argparse
from hashlib import sha256
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[3]
STOCK_REPLAY = ROOT / "recovery/firstboot-qualification/replay-candidate.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    args = parser.parse_args()
    replay = runpy.run_path(str(STOCK_REPLAY))
    evidence = replay["evidence"]
    raw = evidence.read_shadow(args.stock)
    if sha256(raw).hexdigest() != evidence.STOCK_SHA:
        raise ValueError("expected the exact frozen stock NOR dump")
    candidate = args.candidate.read_bytes()
    digest = sha256(candidate).hexdigest()
    hashes = dict(line.split("  ", 1)[::-1] for line in args.candidate.with_name("SHA256SUMS").read_text().splitlines())
    if digest != hashes.get(args.candidate.name) or len(candidate) > replay["SLOT"]:
        raise ValueError("candidate does not match its manifest or the kernel slot")
    boot = replay["Autoboot"]
    vm = boot(raw, candidate)
    vm.run("bootd")
    assert vm.returned and vm.stop_at == replay["LINUX_DISPATCH"] and vm.reg(2) == 2
    assert vm.cpu.mem_read(vm.load, len(candidate) - 64) == candidate[64:]
    assert vm.cpu.mem_read(replay["ROOTFS"], len(vm.rootfs1)) == vm.rootfs1
    corrupt = boot(raw, candidate, corrupt=True)
    assert corrupt.run("bootd") == 1 and corrupt.returned and corrupt.stop_at == replay["DONE"]
    assert not any(corrupt.cpu.mem_read(corrupt.load, len(candidate) - 64))
    print(f"PASS stock bootm dispatches {digest} with its expected payload and preserves stock RootFS1")
    print("PASS stock bootm refuses the damaged candidate before dispatch")


if __name__ == "__main__":
    main()
