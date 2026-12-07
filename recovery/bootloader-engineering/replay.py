#!/usr/bin/env python3
"""Execute pinned U-Boot routines on ARM926 with explicit fixtures for I/O."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from struct import iter_unpack, pack, unpack_from
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, UC_MODE_LITTLE_ENDIAN
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_926,
)

sys_dir = Path(__file__).resolve().parents[1] / "firmware-archaeology"
sys.path.insert(0, str(sys_dir))
spec = spec_from_file_location("boot_evidence", sys_dir / "boot-evidence.py")
evidence = module_from_spec(spec)
spec.loader.exec_module(evidence)

# Addresses in the two hash-pinned binaries. Console and storage boundaries
# are replaced below. The selection code, hexadecimal parser and sprintf run.
PROFILES = {
    "historical": {
        "printf": 0x644c88, "puts": 0x644bfc, "ide": 0x60bfb4,
        "part": 0x625814, "command": 0x63bb64, "set": 0x642c4c, "get": 0x642658,
    },
    "stock": {
        "printf": 0x634560, "puts": 0x6344c0, "ide": 0x60dc70,
        "part": 0x6268d0, "command": 0x629ad0, "set": 0x6313a8, "get": 0x630db4,
    },
}
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
DONE = 0x300000
ARGV = 0x310000
STACK = 0x41fff0
IMAGE = 0x800000
ENTRY = 0x900000
BOOTSTRAP_SHA = "c00d73756a7eab81498134abccddf7d5d3a0b82e4316501ceae3bead1ded9844"
DEFAULT_BOOTCMD = "cp.l 0xf8200000 0x800000 0x080000;cp.l 0xf8400000 0xa00000 0x240000;bootm 0x800000"
DEFAULT_CODE = {"historical": (0x602968, 0x602984), "stock": (0x60336c, 0x603388)}


class Replay:
    def __init__(self, label, loader, mock_commands=True):
        source, self.load, _, body, _ = loader
        self.table = {name: (offset - source + self.load, handler)
                      for name, offset, handler, _ in evidence.commands(body, source, self.load)}
        self.dispatch = PROFILES[label]["command"]
        self.io = {value: name for name, value in PROFILES[label].items()
                   if name != "command" or mock_commands}
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM | UC_MODE_LITTLE_ENDIAN)
        self.cpu.ctl_set_cpu_model(UC_CPU_ARM_926)
        self.cpu.mem_map(0x300000, 0x20000)
        self.cpu.mem_map(0x400000, 0x20000)
        self.cpu.mem_map(self.load, 0x100000)
        self.cpu.mem_write(self.load, body)
        self.cpu.mem_map(IMAGE, 0x400000)
        self.cpu.mem_write(ENTRY, pack("<II", 0xe3a0002a, 0xe12fff1e))
        for address in (*self.io, DONE, ENTRY):
            self.cpu.hook_add(UC_HOOK_CODE, self.step, begin=address, end=address)
        self.parts = {}
        self.loaded_part = None
        self.current_image = None
        self.transfers = {}
        self.boot_results = {}
        self.trace = []
        self.console = []
        self.volatile = {"bootargs": "console=ttyS0", "bootargs_root": "root=fixture"}
        self.transfer = None
        self.stop_at = DONE
        self.returned = False
        self.entry_calls = []

    def string(self, address):
        if address == 0:
            return ""
        return bytes(self.cpu.mem_read(address, 1024)).split(b"\0", 1)[0].decode("ascii")

    def reg(self, idx):
        return self.cpu.reg_read(REGS[idx])

    def return_to_caller(self, status):
        self.cpu.reg_write(UC_ARM_REG_R0, status & 0xffffffff)
        self.cpu.reg_write(UC_ARM_REG_PC, self.cpu.reg_read(UC_ARM_REG_LR))

    def step(self, cpu, address, _size, _data):
        if address == self.stop_at:
            self.returned = True
            cpu.emu_stop()
            return
        if address == ENTRY:
            self.entry_calls.append((self.reg(0), self.string(unpack_from("<I", cpu.mem_read(self.reg(1), 4))[0])))
            return
        name = self.io[address]
        status = 0
        if name in ("puts", "printf"):
            self.console.append(self.string(self.reg(0)))
        elif name == "ide":
            status = ARGV + 0x4800 if self.reg(0) == 0 else 0
        elif name == "part":
            part = self.reg(1)
            self.trace.append(f"partition {part}")
            status = -1
            if part in self.parts:
                # The real driver fills an 80-byte disk_partition_t.
                cpu.mem_write(self.reg(2), bytes(76) + bytes([self.parts[part]]) + bytes(3))
                status = 0
        elif name == "get":
            key = self.string(self.reg(0))
            if key in self.volatile:
                status = ARGV + 0x5000 + tuple(self.volatile).index(key) * 0x400
                cpu.mem_write(status, self.volatile[key].encode() + b"\0")
        elif name == "set":
            key, value = self.string(self.reg(0)), self.string(self.reg(1))
            self.volatile[key] = value
            self.trace.append(f"setenv {key}={value}")
        elif name == "boot-io":
            vector = cpu.mem_read(self.reg(3), 4 * self.reg(2))
            self.trace.append(" ".join(self.string(pointer) for (pointer,) in
                                       iter_unpack("<I", vector)))
        elif name == "command":
            command = self.string(self.reg(0))
            self.trace.append(command)
            words = command.split()
            if words[:2] == ["ext2load", "ide"]:
                self.loaded_part = int(words[2].split(":")[1], 16)
                status = self.transfers.get(self.loaded_part, 0)
                if status == 0:
                    self.current_image = self.loaded_part
            elif words and words[0] == "bootm":
                self.trace.append(f"bootm-buffer={self.current_image}")
                outcome = self.boot_results.get(self.current_image, "return")
                if outcome == "handoff":
                    self.transfer = self.current_image
                    cpu.emu_stop()
                    return
                status = 0 if outcome == "return-success" else -1
            elif words != ["ide", "reset"]:
                raise ValueError(f"unmodeled command {command!r}")
        else:
            raise ValueError(f"unmodeled hook {name}")
        self.return_to_caller(status)

    def hook(self, address, name):
        self.io[address] = name
        self.cpu.hook_add(UC_HOOK_CODE, self.step, begin=address, end=address)

    def run(self, name, *arguments):
        command, start = self.table[name]
        pointers = []
        for index, word in enumerate((name, *arguments)):
            address = ARGV + 0x100 + 0x400 * index
            self.cpu.mem_write(address, word.encode() + b"\0")
            pointers.append(address)
        self.cpu.mem_write(ARGV, pack(f"<{len(pointers)}I", *pointers))
        return self.execute(start, command, 0, len(pointers), ARGV)

    def parse(self, command):
        self.cpu.mem_write(ARGV, command.encode() + b"\0")
        return self.execute(self.dispatch, ARGV, 0)

    def execute(self, start, *arguments):
        self.returned = False
        self.cpu.reg_write(UC_ARM_REG_CPSR, 0x13)
        self.cpu.reg_write(UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(UC_ARM_REG_LR, DONE)
        for register, value in zip(REGS, arguments):
            self.cpu.reg_write(register, value)
        self.cpu.emu_start(start, DONE + 4, timeout=4000000, count=64000000)
        if self.returned:
            return self.reg(0)
        evidence.require(self.transfer is not None, f"routine {start:#x}: neither returned nor reached modeled handoff")
        return None


def exercise_ext2(label, loader):
    cases = (
        ("both-active", {1: 1, 2: 1}, {}, {}, [1], [1, 2], [1, 2], None),
        ("second-active", {1: 0, 2: 1}, {}, {}, [1, 2], [2, 1], [2, 1], None),
        ("first-absent", {2: 1}, {}, {}, [1, 2], [2, 1], [2, 1], None),
        ("neither-active", {1: 0, 2: 0}, {}, {}, [1, 2], [], [], None),
        ("failed-load-with-stale-buffer", {1: 1, 2: 1}, {1: 1}, {9: "handoff"}, [1], [1], [9], 9),
        ("failed-secondary-reuses-primary", {1: 1}, {2: 1}, {}, [1], [1, 2], [1, 1], None),
        ("first-boot-returns-zero", {1: 1, 2: 1}, {}, {1: "return-success"}, [1], [1, 2], [1, 2], None),
        ("first-boot-never-returns", {1: 1, 2: 1}, {}, {1: "handoff"}, [1], [1], [1], 1),
    )
    for name, parts, transfers, boots, probes, loads, buffers, handoff in cases:
        lab = Replay(label, loader)
        lab.parts, lab.transfers, lab.boot_results = parts, transfers, boots
        if name == "failed-load-with-stale-buffer":
            lab.current_image = 9
        status = lab.run("bootext2", "0:1,2", "800000", "/kernel", "/dev/fixture")
        expected = [f"partition {part}" for part in probes]
        expected_loads = [f"ext2load ide 0:{part} 800000 /kernel" for part in loads]
        expected_buffers = [f"bootm-buffer={image}" for image in buffers]
        boot_args = [f"setenv bootargs=console=ttyS0 root=/dev/fixture{part} ro"
                     + (" boot_failure" if index else "") for index, part in enumerate(loads)]
        evidence.require([x for x in lab.trace if x.startswith("setenv bootargs=")] == boot_args, lab.trace)
        evidence.require([x for x in lab.trace if x.startswith("partition ")] == expected, lab.trace)
        evidence.require([x for x in lab.trace if x.startswith("ext2load ")] == expected_loads, lab.trace)
        evidence.require([x for x in lab.trace if x.startswith("bootm-buffer=")] == expected_buffers, lab.trace)
        evidence.require(lab.transfer == handoff and status == (None if handoff is not None else 1), lab.trace)
        print(f"PASS {label} bootext2 {name}: status={status} trace={lab.trace}")
    for operand in ("0", "0:1", "0/1,2", "20:1,2"):
        lab = Replay(label, loader)
        evidence.require(lab.run("bootext2", operand, "800000", "/kernel", "root=fixture") == 1
                         and not lab.trace, (operand, lab.trace))
    print(f"PASS {label} bootext2 invalid tuple and out-of-range device")


def exercise_go(label, loader):
    lab = Replay(label, loader)
    evidence.require(lab.run("go", "900000", "fixture") == 1 and
                     lab.entry_calls == [(2, "900000")], (lab.console, lab.entry_calls))
    # A nonzero program return becomes shell error 1, and the real handler
    # prints that return. When the program returns zero the handler returns 0.
    lab = Replay(label, loader)
    lab.cpu.mem_write(ENTRY, pack("<I", 0xe3a00000))
    evidence.require(lab.run("go", "900000") == 0 and lab.entry_calls == [(1, "900000")],
                     ("raw ARM fixture returned zero", lab.entry_calls))
    print(f"PASS {label} go: raw ARM fixture transferred control and returned; no boot-ROM restart modeled")


def exercise_parser(label, loader, raw):
    lab = Replay(label, loader, mock_commands=False)
    lab.cpu.mem_write(ENTRY, pack("<I", 0xe3a00000))
    evidence.require(lab.parse("go 900000; go 900000 fixture") == 1 and
                     lab.entry_calls == [(1, "900000"), (2, "900000")], lab.entry_calls)
    failed = Replay(label, loader, mock_commands=False)
    evidence.require(failed.parse("revival_unknown") == 0xffffffff and not failed.entry_calls,
                     failed.console)
    print(f"PASS {label} real parser: two semicolon-delimited commands and unknown command rejection")

    start, _ = evidence.PARTS["env"]
    saved = evidence.read_environment(raw[start:start + 0x1000])
    for label_env, environment in (("saved", saved), ("missing-bootcmd", {})):
        test = Replay(label, loader)
        test.volatile.update(environment)
        start, stop = DEFAULT_CODE[label]
        test.stop_at = stop
        test.cpu.hook_add(UC_HOOK_CODE, test.step, begin=stop, end=stop)
        test.execute(start)
        expected = saved["bootcmd"] if label_env == "saved" else DEFAULT_BOOTCMD
        evidence.require(test.volatile["bootcmd"] == expected and
                         len(test.trace) == (0 if label_env == "saved" else 1), test.trace)

        autorun = Replay(label, loader, mock_commands=False)
        autorun.volatile.update(test.volatile)
        for name in ("uart1", "cp", "bootm"):
            if name in autorun.table:
                autorun.hook(autorun.table[name][1], "boot-io")
        evidence.require(autorun.run("bootd") != 0xffffffff and
                         autorun.trace == expected.split(";"), autorun.trace)
        print(f"PASS {label} {label_env} bootd: {autorun.trace}")


def legacy_image(data, offset):
    payload = unpack_from(">I", data, offset + 12)[0]
    evidence.require(payload < 0x300000 and offset + 64 + payload <= len(data), "image exceeds fixture")
    return data[offset:offset + 64 + payload]


def exercise_iminfo(loader, images):
    for name, image in images.items():
        cases = [("clean", image, 0)]
        for relative, label in ((0, "bad magic"), (4, "bad header CRC"), (64, "bad data CRC")):
            damage = bytearray(image)
            damage[relative] ^= 1
            cases.append((label, damage, 1))
        for case, blob, expected in cases:
            lab = Replay("stock", loader)
            lab.cpu.mem_write(IMAGE, bytes(blob))
            evidence.require(lab.run("iminfo", "800000") == expected, (name, case, lab.console))
            print(f"PASS stock iminfo {name} {case}: exit={expected}")


def exercise_bootm(loader, image):
    source = 0x02000000
    load, entry = unpack_from(">II", image, 16)
    evidence.require(load == entry == 0x04000000, "unexpected bootstrap load or entry")
    for damaged in (False, True):
        lab = Replay("stock", loader)
        lab.cpu.mem_map(source, 0x200000)
        lab.cpu.mem_map(load, 0x200000)
        staged = bytearray(image)
        if damaged:
            staged[-1] ^= 1
        lab.cpu.mem_write(source, bytes(staged))
        lab.stop_at = 0x641dcc  # Linux-specific dispatch, stopped before ATAG/MMIO
        lab.cpu.hook_add(UC_HOOK_CODE, lab.step, begin=lab.stop_at, end=lab.stop_at)
        # Both bounded endpoints use the real stock parser, CRC and copy.
        if damaged:
            lab.stop_at = DONE
        status = lab.run("bootm", f"{source:x}")
        copied = lab.cpu.mem_read(load, len(image) - 64)
        if damaged:
            evidence.require(status == 1 and not any(copied), (status, lab.console))
            print("PASS stock bootm: corrupt bootstrap returns before copying")
        else:
            evidence.require(copied == image[64:] and lab.reg(2) == 2, lab.console)
            print(f"PASS stock bootm: bootstrap copied from {source:#x} to {load:#x}; stop at Linux dispatch")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--historical", type=Path, required=True)
    parser.add_argument("--bootstrap", type=Path, required=True)
    args = parser.parse_args()
    samples = {label: evidence.read_shadow(getattr(args, label)) for label in PROFILES}
    for label, digest in (("stock", evidence.STOCK_SHA), ("historical", evidence.RECOVERY_SHA)):
        evidence.require(evidence.sha256(samples[label]).hexdigest() == digest, f"{label} NOR SHA")
    for label, raw in samples.items():
        loader = evidence.kwb(raw)
        exercise_ext2(label, loader)
        exercise_go(label, loader)
        exercise_parser(label, loader, raw)
    bootstrap = args.bootstrap.read_bytes()
    evidence.require(evidence.sha256(bootstrap).hexdigest() == BOOTSTRAP_SHA, "bootstrap SHA")
    stock = evidence.kwb(samples["stock"])
    exercise_iminfo(stock, {
        "stock": legacy_image(samples["stock"], 0x200000),
        "revival-bootstrap": legacy_image(bootstrap, 0),
    })
    exercise_bootm(stock, bootstrap)


if __name__ == "__main__":
    main()
