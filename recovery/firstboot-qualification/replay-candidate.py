#!/usr/bin/env python3
"""Exercise stock parsing and bootm with a two-slot RAM copy fixture."""

import argparse
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, unpack_from
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bootloader-engineering"))
from replay import DONE, Replay, UC_HOOK_CODE, evidence

SLOT = 0x200000
SECTOR = 0x40000
STAGING = 0x800000
ROOTFS = 0xa00000
LINUX_DISPATCH = 0x641dcc
IMAGE_SHA = "c0be0313cb81b1438e2ef5565181dd55a0176a980cada2412e9f11d21ca0e9bc"


class Autoboot(Replay):
    def __init__(self, raw, candidate, corrupt=False):
        super().__init__("stock", evidence.kwb(raw), mock_commands=False)
        self.volatile = evidence.read_environment(raw[0x80000:0x81000])
        kernel_start, kernel_end = evidence.PARTS["kernel"]
        sectors = (len(candidate) + SECTOR - 1) // SECTOR
        flash_copy = candidate.ljust(sectors * SECTOR, b"\xff") + raw[kernel_start + sectors * SECTOR:kernel_end]
        if corrupt:
            flash_copy = bytearray(flash_copy)
            flash_copy[len(candidate) - 1] ^= 1
        self.kernel_slot = bytes(flash_copy)
        start, end = evidence.PARTS["rootfs1"]
        self.rootfs1 = raw[start:end]
        self.cpu.mem_map(0xc00000, 0x700000)
        self.load, self.entry = unpack_from(">II", candidate, 16)
        self.cpu.mem_map(self.load, SLOT)
        self.hook(self.table["cp"][1], "memory-copy")
        self.hook(self.table["uart1"][1], "pic-trace")
        if not corrupt:
            self.stop_at = LINUX_DISPATCH
            self.cpu.hook_add(UC_HOOK_CODE, self.step, begin=self.stop_at, end=self.stop_at)

    def step(self, cpu, address, size, data):
        mode = self.io.get(address)
        if mode not in ("memory-copy", "pic-trace"):
            return super().step(cpu, address, size, data)
        argv = cpu.mem_read(self.reg(3), 4 * self.reg(2))
        args = [self.string(value) for (value,) in iter_unpack("<I", argv)]
        self.trace.append(" ".join(args))
        if mode == "pic-trace":
            assert args == ["uart1", "0x68"]
        else:
            verb, *values = args
            source, dest, words = map(lambda item: int(item, 16), values)
            expected = {0xf8200000: (STAGING, SLOT, self.kernel_slot),
                        0xf8400000: (ROOTFS, 9 << 20, self.rootfs1)}
            address, length, contents = expected[source]
            assert verb == "cp.l" and dest == address and words * 4 == length
            cpu.mem_write(dest, contents)
        self.return_to_caller(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()
    raw = evidence.read_shadow(args.stock)
    assert sha256(raw).hexdigest() == evidence.STOCK_SHA
    candidate = args.candidate.read_bytes()
    assert sha256(candidate).hexdigest() == IMAGE_SHA and len(candidate) <= SLOT
    vm = Autoboot(raw, candidate)
    assert vm.volatile["bootargs"] == "console=ttyS0,115200 root=/dev/ram initrd=0xa00000,0x900000 ramdisk=34816"
    vm.run("bootd")
    assert vm.returned and vm.stop_at == LINUX_DISPATCH and vm.reg(2) == 2
    assert vm.cpu.mem_read(vm.load, len(candidate) - 64) == candidate[64:]
    assert vm.cpu.mem_read(ROOTFS, len(vm.rootfs1)) == vm.rootfs1
    print("PASS exact saved bootd parsed; stubbed PIC and two stock RAM copies in order")
    for command in vm.trace:
        print(f"  {command}")
    print(f"PASS original bootm validated and copied candidate from {STAGING:#x} to {vm.load:#x}")
    print("PASS original 9 MiB RootFS1 present in RAM and byte-identical; stopped at Linux dispatcher")
    print("Stock bootargs syntax includes root=/dev/ram initrd=0xa00000,0x900000; candidate policy tested separately")
    bad = Autoboot(raw, candidate, corrupt=True)
    assert bad.run("bootd") == 1 and bad.returned and bad.stop_at == DONE
    assert not any(bad.cpu.mem_read(bad.load, len(candidate) - 64))
    print("PASS corrupt candidate never copied; command returned before Linux dispatch")


if __name__ == "__main__":
    main()
