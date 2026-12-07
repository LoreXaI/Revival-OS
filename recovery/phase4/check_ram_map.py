#!/usr/bin/env python3
"""Validate offline legacy images and the provisional TS-419P+ RAM layout."""

import argparse
import gzip
from pathlib import Path
import re
import struct
import subprocess
import zlib


PHYSICAL_RAM = (0x00000000, 0x20000000)
KERNEL_DESTINATION = 0x00008000
KERNEL_STAGE = 0x02000000
ZIMAGE_ENTRY = 0x04000000
INITRD_STAGE = 0x09000000
ZIMAGE_WORKSPACE = 0x00400000
MAX_INITRD_BYTES = 0x02000000


def legacy_payload(path, image_type, compression):
    data = path.read_bytes()
    header = bytearray(data[:64])
    magic, header_crc, _, size, load, entry, payload_crc, os, arch, kind, comp = (
        struct.unpack(">7I4B32x", header)
    )
    payload = data[64:]
    if magic != 0x27051956 or size != len(payload):
        raise ValueError(f"{path.name}: wrong legacy image magic or length")
    if (os, arch, kind, comp) != (5, 2, image_type, compression):
        raise ValueError(f"{path.name}: wrong OS, architecture, image type or compression")
    header[4:8] = bytes(4)
    if zlib.crc32(header) != header_crc or zlib.crc32(payload) != payload_crc:
        raise ValueError(f"{path.name}: invalid legacy image CRC")
    return payload, load, entry


def check_dtb(zimage, dtb):
    magic, zimage_start, zimage_end = struct.unpack_from("<III", zimage, 36)
    dtb_magic, dtb_size = struct.unpack_from(">II", dtb)
    dtb_offset = zimage_end - zimage_start
    if magic != 0x016F2818 or dtb_magic != 0xD00DFEED or dtb_size != len(dtb):
        raise ValueError("unexpected zImage or DTB header")
    if dtb_offset % 8 or zimage[dtb_offset:] != dtb:
        raise ValueError("the DTB must begin at the aligned zImage end marker")
    return dtb_offset


def read_symbols(vmlinux, names):
    output = subprocess.run(
        ["readelf", "-Ws", vmlinux], check=True, capture_output=True, text=True,
    ).stdout
    symbols = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 8 and fields[-1] in names and fields[6] != "UND":
            symbols[fields[-1]] = int(fields[1], 16)
    if symbols.keys() != names:
        raise ValueError(f"missing symbols in {vmlinux.name}: {names - symbols.keys()}")
    return symbols


def check_decompression(zimage, zimage_body_size, vmlinux, decompressor):
    _, table_magic, table = struct.unpack_from("<III", zimage, 48)
    if table_magic != 0x45454545 or table + 28 > zimage_body_size:
        raise ValueError("missing ARM zImage layout metadata")
    count, marker, size_offset, kernel_bss, text_offset, heap, last = (
        struct.unpack_from("<7I", zimage, table)
    )
    if (count, marker, last) != (6, 0x5A534C4B, 0) or size_offset + 4 > zimage_body_size:
        raise ValueError("unexpected ARM zImage layout metadata")
    if text_offset != KERNEL_DESTINATION:
        raise ValueError("ARM zImage TEXT_OFFSET disagrees with the physical memory plan")
    inflated, = struct.unpack_from("<I", zimage, size_offset)
    kernel_symbols = read_symbols(vmlinux, {"_text", "_end"})
    resident = kernel_symbols["_end"] - kernel_symbols["_text"]
    if resident != inflated + kernel_bss:
        raise ValueError("linked kernel size disagrees with compressed image metadata")

    decompressor_symbols = read_symbols(decompressor, {"_start", "_edata"})
    base = decompressor_symbols["_start"]
    if decompressor_symbols["_edata"] - base != zimage_body_size:
        raise ValueError("compressed ELF disagrees with the zImage payload size")
    sections = subprocess.run(
        ["readelf", "-SW", decompressor], check=True, capture_output=True, text=True,
    ).stdout
    extents = {
        name: int(start, 16) - base + int(size, 16)
        for name, start, size in re.findall(
            r"\s(\.bss|\.stack)\s+NOBITS\s+([0-9a-fA-F]+)\s+\S+\s+([0-9a-fA-F]+)", sections
        )
    }
    if extents.keys() != {".bss", ".stack"}:
        raise ValueError("missing workspace sections in the compressed ELF")
    dtb_bytes = len(zimage) - zimage_body_size
    converted_dtb = min(1 << 20, max(1 << 15, (dtb_bytes * 3 // 2 + 7) & ~7))
    workspace = max(extents.values()) - zimage_body_size + heap + converted_dtb
    if workspace < 0 or workspace > ZIMAGE_WORKSPACE:
        raise ValueError("decompressor workspace exceeds the provisional budget")
    print(f"Decompressor workspace bound: {workspace:,} B within {ZIMAGE_WORKSPACE:,} B reserved")
    return resident


def parse_reservation(value):
    try:
        low, high = (int(address, 0) for address in value.split(":"))
    except ValueError as error:
        raise argparse.ArgumentTypeError("use START:END with exclusive END") from error
    return low, high


def validate_intervals(intervals, print_map=True):
    physical_start, physical_end = PHYSICAL_RAM
    previous_end = physical_start
    for start, end, name in sorted(intervals):
        if not physical_start <= start < end <= physical_end:
            raise ValueError(f"{name} lies outside the assumed 512 MiB DRAM range")
        if start < previous_end:
            raise ValueError(f"{name} overlaps a preceding interval")
        if print_map:
            print(f"{start:#010x}..{end:#010x}  {end - start:>10,} B  {name}")
        previous_end = end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", type=Path, required=True)
    parser.add_argument("--ramdisk", type=Path, required=True)
    parser.add_argument("--dtb", type=Path, required=True)
    parser.add_argument("--vmlinux", type=Path, required=True)
    parser.add_argument("--decompressor", type=Path, required=True, help="arch/arm/boot/compressed/vmlinux")
    parser.add_argument("--reserve", type=parse_reservation, action="append", default=[],
                        help="reservation that must remain intact after Linux takes control")
    parser.add_argument("--loader-reserve", type=parse_reservation, action="append", default=[],
                        help="temporary workspace released by U-Boot before Linux takes control")
    args = parser.parse_args()

    kernel, load, entry = legacy_payload(args.kernel, image_type=2, compression=0)
    initrd, initrd_load, initrd_entry = legacy_payload(args.ramdisk, image_type=3, compression=1)
    if load != ZIMAGE_ENTRY or entry != ZIMAGE_ENTRY or KERNEL_STAGE == load:
        raise ValueError("kernel legacy load/entry must be distinct from its staging address")
    if initrd_load != INITRD_STAGE + 64 or initrd_entry != INITRD_STAGE + 64:
        raise ValueError("ramdisk header load/entry must match the in-place payload address")
    dtb_offset = check_dtb(kernel, args.dtb.read_bytes())
    expanded = gzip.decompress(initrd)
    if not expanded.startswith(b"070701") or len(expanded) > MAX_INITRD_BYTES:
        raise ValueError("initramfs must be newc and within the 32 MiB expansion budget")
    resident = check_decompression(kernel, dtb_offset, args.vmlinux, args.decompressor)
    print(f"zImage body {dtb_offset:,} B, appended DTB {len(kernel) - dtb_offset:,} B")
    print(f"Linked kernel footprint {resident:,} B, expanded initramfs {len(expanded):,} B")

    intervals = [
        (0, 0x4000, "low boot parameters and ATAG budget"),
        (KERNEL_STAGE, KERNEL_STAGE + 64 + len(kernel), "TFTP kernel stage with header"),
        (load, load + len(kernel) + ZIMAGE_WORKSPACE, "executing zImage, DTB and workspace budget"),
        (INITRD_STAGE, INITRD_STAGE + 64 + len(initrd), "TFTP external initramfs"),
    ]
    intervals.extend((low, high, "persistent reservation") for low, high in args.reserve)
    loader_only = [(low, high, "temporary bootloader reservation") for low, high in args.loader_reserve]
    validate_intervals([*intervals, *loader_only], print_map=False)
    linux_only = [
        (0x4000, KERNEL_DESTINATION, "ARM early page-table budget"),
        (KERNEL_DESTINATION, KERNEL_DESTINATION + resident, "decompressed kernel including BSS"),
    ]
    validate_intervals([*intervals, *linux_only])
    for start, end, name in loader_only:
        print(f"{start:#010x}..{end:#010x}  {end - start:>10,} B  {name} (before handoff only)")
    print("Offline map verified. Live U-Boot reservations and fork behavior still require confirmation.")


if __name__ == "__main__":
    main()
