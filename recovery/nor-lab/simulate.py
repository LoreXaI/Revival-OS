#!/usr/bin/env python3
"""Assemble and replay TS-419P+ NOR copies on a PC. This program only opens regular files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from recovery.phase4.check_ram_map import check_decompression, check_dtb  # noqa: E402


MIB = 1 << 20
SECTOR = 0x40000
FLASH = 0xF8000000
SIZE = 16 * MIB
ENV = 0x80000
K_STAGE = 0x02000000
R_STAGE = 0x09000000
Z_ENTRY = 0x04000000
ENV_END = ENV + 0x1000
IMAGE_HEADER = struct.Struct(">7I4B32s")
STOCK = (
    ("U-Boot", 0, 0x80000), ("Kernel", 0x200000, 2*MIB), ("RootFS1", 0x400000, 9*MIB),
    ("RootFS2", 0xD00000, 3*MIB), ("U-Boot Config", ENV, SECTOR), ("NAS Config", 0xC0000, 0x140000),
)
DUAL = (
    ("U-Boot", 0, 0x80000), ("Kernel", 0x200000, 4*MIB), ("RootFS1", 0x600000, 6*MIB),
    ("Rescue kernel", 0xC00000, 2*MIB), ("U-Boot Config", ENV, SECTOR), ("NAS Config", 0xC0000, 0x140000),
    ("Rescue initramfs", 0xE00000, 2*MIB),
)
EMBEDDED = (
    ("U-Boot", 0, 0x80000), ("Kernel", 0x200000, 3*MIB), ("Reserved", 0x500000, 8*MIB),
    ("Rescue kernel", 0xD00000, 3*MIB), ("U-Boot Config", ENV, SECTOR), ("NAS Config", 0xC0000, 0x140000),
)
COMMUNITY = (
    ("uboot", 0, 0x80000), ("Kernel", 0x100000, 3*MIB), ("RootFS1", 0x400000, 12*MIB),
    ("Kernel_legacy", 0x200000, 2*MIB), ("U-Boot_Config", ENV, SECTOR), ("NAS_Config", 0xC0000, SECTOR),
)


def read(path):
    if not path.is_file():
        raise ValueError(f"expected a regular file: {path}")
    return path.read_bytes()


def env(blob):
    crc, = struct.unpack_from("<I", blob, ENV)
    data = blob[ENV + 4:ENV_END]
    if zlib.crc32(data) != crc or b"\0\0" not in data:
        raise ValueError("environment CRC or terminator invalid")
    entries = {}
    for line in data.split(b"\0\0", 1)[0].split(b"\0"):
        key, value = line.decode("ascii").split("=", 1)
        if key in entries:
            raise ValueError("duplicate environment key")
        entries[key] = value
    return entries


def change_env(blob, entries):
    data = b"\0".join(f"{key}={value}".encode("ascii") for key, value in entries.items()) + b"\0\0"
    if len(data) > 4092:
        raise ValueError("environment exceeds 4 KiB")
    data = data.ljust(4092, b"\0")
    blob[ENV:ENV_END] = struct.pack("<I", zlib.crc32(data)) + data
    if env(blob) != entries:
        raise RuntimeError("environment round-trip failed")


def legacy(data, kind, compression, load, name):
    args = [0x27051956, 0, 0, len(data), load, load, zlib.crc32(data), 5, 2, kind, compression, name]
    args[1] = zlib.crc32(IMAGE_HEADER.pack(*args))
    return IMAGE_HEADER.pack(*args) + data


def payload(content, kind, comp):
    if len(content) < IMAGE_HEADER.size:
        raise ValueError("short image")
    header = bytearray(content[:64])
    magic, hcrc, _, size, load, entry, dcrc, os_id, arch, image_type, compression, _ = IMAGE_HEADER.unpack(header)
    header[4:8] = bytes(4)
    data = content[64:64 + size]
    if magic != 0x27051956 or (os_id, arch, image_type, compression) != (5, 2, kind, comp):
        raise ValueError("bad legacy magic or format")
    if not size or size != len(data) or zlib.crc32(header) != hcrc or zlib.crc32(data) != dcrc:
        raise ValueError("bad legacy length or CRC")
    return data, load, entry


def inflate_gzip(data):
    stream = zlib.decompressobj(31)
    raw = stream.decompress(data, 64*MIB)
    if not stream.eof:
        raise ValueError("incomplete or oversized gzip")
    return raw


def check_layout(layout):
    spans = sorted((offset, offset + size) for _, offset, size in layout)
    edge = 0
    for start, end in spans:
        if start != edge or start % SECTOR or end % SECTOR or end <= start:
            raise ValueError("layout has a gap, overlap or unaligned boundary")
        edge = end
    if edge != SIZE:
        raise ValueError("layout does not cover 16 MiB")


def boot(blob, label, injected_hang=False):
    """Interpret flash-to-RAM copies and the pre-handoff subset of the legacy boot script."""
    settings = env(blob)
    ram = {}
    results = []

    def window(address):
        for dest, data in ram.items():
            if dest <= address < dest + len(data):
                return data[address - dest:]
        raise ValueError(f"unloaded RAM at {address:#x}")

    for command in settings["bootcmd"].split(";"):
        name, *fields = command.split()
        if name == "cp.l":
            src, dest, words = [int(arg, 16) for arg in fields]
            offset = src - FLASH
            length = words * 4
            if offset < 0 or offset + length > SIZE or dest + length > 0x20000000:
                raise ValueError("copy outside mapped flash or DRAM")
            if any(dest < base + len(data) and base < dest + length for base, data in ram.items() if base != dest):
                raise ValueError("copies overlap in RAM")
            ram[dest] = blob[offset:offset + length]
        elif name == "bootm":
            address = int(fields[0], 16)
            try:
                kernel, load, entry = payload(window(address), 2, 0)
                if load != entry:
                    raise ValueError("legacy load and entry differ")
            except ValueError as exc:
                results.append(f"reject {address:#x}: {exc}")
                continue
            if len(fields) == 2:
                rd = int(fields[1], 16)
                try:
                    initrd, _, _ = payload(window(rd), 3, 1)
                except ValueError as exc:
                    results.append(f"reset {rd:#x} during ARM ramdisk handling: {exc}")
                    break
                if not inflate_gzip(initrd).startswith(b"070701"):
                    raise ValueError("expected newc initramfs")
                detail = f"legacy ramdisk {rd + 64:#x}, {len(initrd)} bytes"
            elif initrd_arg := re.search(r"\binitrd=(0x[0-9a-f]+),(0x[0-9a-f]+)", settings["bootargs"]):
                rd, length = [int(arg, 16) for arg in initrd_arg.groups()]
                fs = inflate_gzip(window(rd)[:length])
                if fs[1080:1082] != b"\x53\xef":
                    raise ValueError("expected stock ext2 initrd")
                detail = f"stock gzip/ext2 {rd:#x}, {len(fs)} bytes inflated"
            else:
                detail = "no external ramdisk"
            status = "handoff then hang (no return)" if injected_hang else "handoff"
            results.append(f"{status} {address:#x} -> {entry:#x}, {len(kernel)} kernel bytes, {detail}")
            break
        elif name not in {"echo", "uart1"}:
            raise ValueError(f"unexpected command {name}")
    print(f"{label}: {' | '.join(results)}")
    return results


def copied(offset, length, dest):
    return f"cp.l {FLASH + offset:#x} {dest:#x} {length // 4:#x}"


def stock_to_community(original, nas_config):
    settings = env(original)
    settings["bootcmd_backup"], settings["bootargs_backup"] = settings["bootcmd"], settings["bootargs"]
    substitutions = (
        (copied(0x200000, 2*MIB, 0x800000), copied(0x100000, 3*MIB, 0x800000)),
        (copied(0x400000, 9*MIB, 0xA00000), copied(0x400000, 12*MIB, 0xB00000)),
    )
    for before, after in substitutions:
        if settings["bootcmd"].count(before) != 1:
            raise ValueError("stock bootcmd differs from upstream pattern")
        settings["bootcmd"] = settings["bootcmd"].replace(before, after)
    settings["bootcmd"] += ";echo Kernel_legacy layout fallback;bootm 0x900000"
    if "initrd=0xa00000,0x900000" not in settings["bootargs"]:
        raise ValueError("stock bootargs differ from upstream pattern")
    parts = (
        "spi0.0:512k@0(uboot)ro,3M@0x100000(Kernel),12M@0x400000(RootFS1),"
        "2M@0x200000(Kernel_legacy),256k@0x80000(U-Boot_Config),256k@0xc0000(NAS_Config)"
    )
    settings["bootargs"] = settings["bootargs"].replace("initrd=0xa00000,0x900000", "initrd=0xb00000,0xc00000")
    settings["bootargs"] += f" cmdlinepart.mtdparts={parts} mtdparts={parts}"
    if len(nas_config) != 128 * 1024 or nas_config[1080:1082] != b"\x53\xef":
        raise ValueError("expected inspected shrink of NAS Config to 128 ext2 blocks")

    kernel = original[0x200000:0x400000]
    image = bytearray(original)
    image[0xC0000:0x100000] = nas_config.ljust(SECTOR, b"\xff")
    image[0x100000:0x200000] = kernel[:MIB]
    expect(boot(image, "community after NAS Config and kernel head"), "handoff 0x800000")
    change_env(image, settings)
    mid = boot(image, "community after environment")
    expect(mid, "reject 0x800000", "handoff 0x900000")
    damaged = image.copy()
    damaged[0x200000:0x200000 + SECTOR] = b"\xff" * SECTOR
    expect(boot(damaged, "community interrupted erase of old kernel"), "reject 0x800000", "reject 0x900000")
    image[0x200000:0x300000] = kernel[MIB:]
    expect(boot(image, "community relocated kernel"), "handoff 0x800000")
    recovered = image.copy()
    recovered[0x200000:] = original[0x200000:]
    expect(boot(recovered, "community after legacy TFTP overlay"), "reject 0x800000", "handoff 0x900000")
    return image


def expect(results, *starts):
    if len(results) != len(starts) or not all(line.startswith(prefix) for line, prefix in zip(results, starts)):
        raise ValueError(f"boot model mismatch: {results}")


def make_dtb(base, layout, output, dtc):
    check_layout(layout)
    text = read(base).decode()
    nodes = "\n".join(
        f'partition@{start:x} {{ reg = <0x{start:x} 0x{size:x}>; label = "{name}"; read-only; }};'
        for name, start, size in layout
    )
    pattern = r"\bpartition@[0-9a-f]+\s*\{\s*reg\s*=\s*<[^>]+>;\s*label\s*=\s*\"[^\"]+\";\s*read-only;\s*\};"
    matches = list(re.finditer(pattern, text))
    if len(matches) != 6 or re.sub(r"\s+", "", re.sub(pattern, "", text[matches[0].start():matches[-1].end()])):
        raise ValueError("expected six consecutive stock NOR partitions")
    dts = output.with_suffix(".dts")
    dts.write_text(text[:matches[0].start()] + nodes + text[matches[-1].end():])
    subprocess.run([dtc, "-q", "-I", "dts", "-O", "dtb", "-o", output, dts], check=True)
    resolved = subprocess.check_output([dtc, "-q", "-I", "dtb", "-O", "dts", output], text=True)
    slots = [(name, int(start, 16), int(size, 16)) for start, size, name in re.findall(
        r"partition@[0-9a-f]+\s*\{\s*reg\s*=\s*<(0x[0-9a-f]+) (0x[0-9a-f]+)>;\s*label\s*=\s*\"([^\"]+)\";\s*read-only;", resolved
    )]
    if tuple(slots) != layout:
        raise ValueError("compiled DTB disagrees with offline layout")
    return read(output)


def put(image, offset, size, data):
    if len(data) > size:
        raise ValueError(f"payload {len(data)} exceeds slot {size} at {offset:#x}")
    image[offset:offset + size] = data.ljust(size, b"\xff")


def bundle_payload(kernel, dtb, rd, output):
    zimage = read(kernel / "zImage")
    appended = zimage + dtb
    end = check_dtb(appended, dtb)
    resident = check_decompression(appended, end, kernel / "vmlinux", kernel / "decompressor.elf")
    workspace = 4*MIB  # Bound enforced by check_decompression, including DTB growth.
    if 0x8000 + resident > K_STAGE or Z_ENTRY + len(appended) + workspace > R_STAGE:
        raise ValueError("decompression overlaps the staging plan")
    if R_STAGE + 6*MIB > 0x20000000:
        raise ValueError("RAM staging exceeds 512 MiB")
    print(f"{output.name}: resident end {0x8000 + resident:#x}, decompressor end {Z_ENTRY + len(appended) + workspace:#x}")
    k = legacy(appended, 2, 0, Z_ENTRY, b"Revival kernel")
    output.with_suffix(".uImage").write_bytes(k)
    if rd is None:
        return k, None
    r = legacy(rd, 3, 1, R_STAGE, b"Revival initramfs")
    output.with_suffix(".uInitrd").write_bytes(r)
    return k, r


def native(original, layout, kernel, rescue, dts, ramdisk, rescue_ramdisk, output, dtc):
    dtb = make_dtb(dts, layout, output / "native.dtb", dtc)
    k, r = bundle_payload(kernel, dtb, ramdisk, output / "native")
    image = bytearray(original)
    pairs = [(layout[1], layout[2], k, r)]
    if rescue:
        k, r = bundle_payload(rescue, dtb, rescue_ramdisk, output / "rescue")
        pairs.append((layout[3], layout[6], k, r))
    commands = ["uart1 0x68"]
    for (_, ko, ks), (_, ro, rs), k, r in pairs:
        put(image, ko, ks, k)
        put(image, ro, rs, r)
        commands.extend((copied(ko, ks, K_STAGE), copied(ro, rs, R_STAGE), f"bootm {K_STAGE:#x} {R_STAGE:#x}"))
    settings = env(original)
    settings["bootcmd"] = ";".join(commands)
    settings["bootargs"] = "console=ttyS0,115200n8 rdinit=/init"
    settings["verify"] = "y"
    change_env(image, settings)
    expect(boot(image, "native valid image"), "handoff 0x2000000")
    expect(boot(image, "native valid image with injected hang", injected_hang=True), "handoff then hang")
    if rescue:
        damaged_kernel = image.copy()
        damaged_kernel[layout[1][1] + 70] ^= 1
        expect(boot(damaged_kernel, "native damaged primary kernel"), "reject 0x2000000", "handoff 0x2000000")
        damaged_ramdisk = image.copy()
        damaged_ramdisk[layout[2][1] + 70] ^= 1
        expect(boot(damaged_ramdisk, "native damaged primary initramfs"), "reset 0x9000000")
    return image


def embedded(original, layout, primary, rescue, dts, ramdisks, output, dtc):
    dtb = make_dtb(dts, layout, output / "embedded.dtb", dtc)
    image = bytearray(original)
    commands = ["uart1 0x68"]
    for (_, offset, size), profile, archive, name in zip(
        (layout[1], layout[3]), (primary, rescue), ramdisks, ("native-embedded", "rescue-embedded")
    ):
        expected = inflate_gzip(archive)
        if read(profile / "initramfs_inc_data") != expected or expected not in read(profile / "Image"):
            raise ValueError("linked Image does not carry the expected initramfs")
        wrapped, _ = bundle_payload(profile, dtb, None, output / name)
        put(image, offset, size, wrapped)
        commands += [copied(offset, size, K_STAGE), f"bootm {K_STAGE:#x}"]
    settings = env(original)
    settings.update(bootcmd=";".join(commands), bootargs="console=ttyS0,115200n8 rdinit=/init", verify="y")
    change_env(image, settings)
    expect(boot(image, "embedded valid image"), "handoff 0x2000000")
    expect(boot(image, "embedded valid image with injected hang", injected_hang=True), "handoff then hang")
    damaged = image.copy()
    damaged[layout[1][1] + 70] ^= 1
    expect(boot(damaged, "embedded damaged primary CRC"), "reject 0x2000000", "handoff 0x2000000")
    damaged[layout[3][1] + 70] ^= 1
    expect(boot(damaged, "embedded primary and rescue CRC failures"), "reject 0x2000000", "reject 0x2000000")
    return image


def save(output, name, blob, original, expected):
    changed = [offset for offset in range(0, SIZE, SECTOR) if original[offset:offset+SECTOR] != blob[offset:offset+SECTOR]]
    if any(not any(start <= offset < end for start, end in expected) for offset in changed):
        raise ValueError("image differs outside the declared eraseblocks")
    restored = bytearray(blob)
    for offset in changed:
        restored[offset:offset+SECTOR] = original[offset:offset+SECTOR]
    if restored != original:
        raise ValueError("offline inverse transformation did not restore the original")
    (output / name).write_bytes(blob)
    print(f"{name}: {len(changed)} changed eraseblocks, inverse byte-for-byte verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("original", "nas-config", "kernel", "rescue", "dts", "ramdisk", "rescue-ramdisk", "output"):
        parser.add_argument(f"--{argument}", type=Path, required=True)
    parser.add_argument("--embedded-kernel", type=Path)
    parser.add_argument("--embedded-rescue", type=Path)
    parser.add_argument("--dtc", default="dtc")
    args = parser.parse_args()
    if bool(args.embedded_kernel) != bool(args.embedded_rescue):
        parser.error("provide both embedded profiles")
    os.umask(0o077)
    original = read(args.original)
    if len(original) != SIZE or not original[:1] == b"\x5a":
        raise ValueError("expected a 16 MiB QNAP Kirkwood NOR copy")
    args.output.mkdir(mode=0o700)
    expect(boot(original, "original stock"), "handoff 0x800000")
    transition = stock_to_community(original, read(args.nas_config))
    save(args.output, "community-transition.bin", transition, original, ((0x80000, 0x300000),))
    rescue_ramdisk = read(args.rescue_ramdisk)
    shadow = native(original, DUAL, args.kernel, args.rescue, args.dts, read(args.ramdisk), rescue_ramdisk, args.output, args.dtc)
    save(args.output, "revival-dual-shadow.bin", shadow, original, ((0x80000, 0xC0000), (0x200000, SIZE)))
    compact = args.output / "stock-geometry"
    compact.mkdir()
    shadow = native(original, STOCK, args.rescue, None, args.dts, rescue_ramdisk, None, compact, args.dtc)
    save(args.output, "revival-stock-geometry-shadow.bin", shadow, original, ((0x80000, 0xC0000), (0x200000, 0xD00000)))
    layouts = {"stock": STOCK, "community": COMMUNITY, "revival-dual": DUAL}
    if args.embedded_kernel:
        combined = embedded(original, EMBEDDED, args.embedded_kernel, args.embedded_rescue, args.dts,
                            (read(args.ramdisk), rescue_ramdisk), args.output, args.dtc)
        save(args.output, "revival-embedded-shadow.bin", combined, original,
             ((0x80000, 0xC0000), (0x200000, 0x500000), (0xD00000, SIZE)))
        layouts["revival-embedded"] = EMBEDDED
        embedded_stock = args.output / "embedded-stock"
        embedded_stock.mkdir()
        combined = embedded(original, STOCK, args.embedded_kernel, args.embedded_rescue, args.dts,
                            (read(args.ramdisk), rescue_ramdisk), embedded_stock, args.dtc)
        save(args.output, "revival-embedded-stock-shadow.bin", combined, original,
             ((0x80000, 0xC0000), (0x200000, 0x400000), (0xD00000, SIZE)))
        overlay = combined.copy()
        overlay[0x200000:] = original[0x200000:]
        after_tftp = boot(overlay, "embedded stock after legacy TFTP overlay, environment retained")
        expect(after_tftp, "handoff 0x2000000 -> 0x8000")
        if not after_tftp[0].endswith("no external ramdisk"):
            raise ValueError("the overlay unexpectedly restored QTS initrd selection")
        overlay[ENV:ENV + SECTOR] = original[ENV:ENV + SECTOR]
        if overlay != original:
            raise ValueError("stock overlay and original environment did not recover the image")
        expect(boot(overlay, "embedded stock after legacy overlay and stock environment restore"),
               "handoff 0x800000 -> 0x8000")
    (args.output / "layouts.json").write_text(json.dumps(layouts, indent=2) + "\n")
    inputs = {"original": hashlib.sha256(original).hexdigest(),
              "candidate_zImage": hashlib.sha256(read(args.kernel / "zImage")).hexdigest()}
    (args.output / "INPUTS.json").write_text(json.dumps(inputs, indent=2) + "\n")
    (args.output / "SIMULATION_ONLY.txt").write_text("Offline research. These files contain private QNAP settings and are not flash or TFTP payloads.\n")
    files = sorted(path for path in args.output.rglob("*") if path.is_file())
    (args.output / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(read(path)).hexdigest()}  {path.relative_to(args.output)}\n" for path in files
    ))


if __name__ == "__main__":
    main()
