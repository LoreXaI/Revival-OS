# SPDX-License-Identifier: GPL-2.0-only
"""Verifica offline degli ELF di sviluppo Linux 6.12.119. Non chiama pidfd."""
from pathlib import Path
import hashlib
import json
import struct
import sys


def kernel(root):
    elf = (root / "vmlinux").read_bytes()
    if elf[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", elf, 18)[0] != 40:
        raise ValueError("atteso ELF32 ARM little endian")
    offset, = struct.unpack_from("<I", elf, 32)
    width, count = struct.unpack_from("<HH", elf, 46)
    sections = [struct.unpack_from("<10I", elf, offset+i*width) for i in range(count)]
    names = {p[2]: int(p[0], 16) for p in (l.split() for l in
             (root / "System.map").read_text().splitlines()) if len(p) == 3}

    def span(addr, n):
        for _, typ, flags, base, start, size, *_ in sections:
            if typ != 8 and flags & 2 and base <= addr and addr+n <= base+size:
                j = start+addr-base
                return elf[j:j+n]
        raise ValueError("sezione assente")

    table = {}
    for nr, sym in [(270, "sys_arm_fadvise64_64"), (434, "sys_pidfd_open"), (438, "sys_pidfd_getfd")]:
        target, = struct.unpack("<I", span(names["sys_call_table"] + nr*4, 4))
        if target != names[sym]:
            raise ValueError(sym)
        table[nr] = sym
    note = span(names["__start_notes"], names["__stop_notes"]-names["__start_notes"])
    config = (root / ".config").read_bytes()
    fields = ("workingset_refault_file", "pgscan_kswapd", "pgscan_direct", "pgsteal_direct",
              "allocstall_normal", "allocstall_movable", "nr_dirty", "nr_writeback")
    return dict(syscalls=table, sha256=hashlib.sha256(elf).hexdigest(),
                notes=hashlib.sha256(note).hexdigest(), config=hashlib.sha256(config).hexdigest(),
                labels=[s for s in fields if s.encode()+b"\x00" in elf],
                flags={s: ("CONFIG_"+s+"=y").encode() in config.splitlines()
                       for s in ("ADVISE_SYSCALLS", "PROC_FS", "VM_EVENT_COUNTERS",
                                 "PSI", "SECURITY", "SECCOMP", "SECCOMP_FILTER")})


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("check_elf.py OGGETTI_H3 OGGETTI_ARM926_BASE")
    print(json.dumps({"H3": kernel(Path(sys.argv[1])), "ARM926_base": kernel(Path(sys.argv[2]))}, indent=2))
