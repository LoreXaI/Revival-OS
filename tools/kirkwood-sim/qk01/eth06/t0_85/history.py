# SPDX-License-Identifier: GPL-3.0-or-later
"""Read regular, archived TS-419P+ NOR files only. No raw fields in the report."""
from collections import Counter
import json
from pathlib import Path
from struct import unpack_from
import sys

from ..f25.clock.decode import require

REGION = slice(0xc0000, 0x200000)
SIZE = REGION.stop - REGION.start
OFFSETS = {'s_mtime': (0x42c, 4), 's_wtime': (0x430, 4), 's_mnt_count': (0x434, 2),
           'inode12_i_atime': (0x2588, 4)}


def fields(b):
    def u32(i):
        return unpack_from('<I', b, i)[0]

    def u16(i):
        return unpack_from('<H', b, i)[0]

    require(len(b) == SIZE and u16(0x438) == 0xef53 and u32(0x418) == 0
            and u32(0x404) == 1024 and u32(0x414) == 1 and u32(0x428) == 128
            and u16(0x458) == 128 and u32(0x800+8) == 8
            and unpack_from('<III', b, 0x45c) == (56, 2, 1), 'ext2 layout')
    inode = u32(0x800+8)*1024 + 11*u16(0x458)
    require(inode + 8 == OFFSETS['inode12_i_atime'][0] and u32(inode+32) == 0
            and u16(inode) == 0o100644 and u32(inode+4) == 27, 'inode layout')
    return {k: int.from_bytes(b[i:i+n], 'little') for k, (i, n) in OFFSETS.items()}


def read(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size == 16 << 20,
            'expected archived image')
    return path.read_bytes()


def pair(folder, first, second):
    a = read(folder/first)
    require(a == read(folder/second), 'double read mismatch')
    return a


def differences(a, b):
    if a == b:
        return []
    return [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]


def summary(reference, rows):
    """Report differences, never normalize a dump for use as a write baseline."""
    keys = [fields(b) for b in [reference, *rows]]
    delta = [differences(a, b) for a, b in zip([reference, *rows[:-1]], rows)]
    changed = Counter(i for d in delta for i in d)
    known = {i+j for i, n in OFFSETS.values() for j in range(n)}
    require(not set(changed)-known, 'unexplained bytes outside candidate fields')
    against = [differences(reference, b) for b in rows]
    return dict(pairs=len(rows), distinct_regions=len(set(rows)),
                adjacent_identical=sum(not d for d in delta),
                offset_changes={hex(k): changed[k] for k in sorted(changed)},
                field_changes={k: sum(x[k] != y[k] for x, y in zip(keys, keys[1:]))
                               for k in OFFSETS},
                mount_increments=dict(Counter(str(y['s_mnt_count']-x['s_mnt_count'])
                                              for x, y in zip(keys, keys[1:]))),
                versus_rc11_bytes_changed=dict(Counter(str(len(d)) for d in against)),
                unclassified_bytes=0)


def inspect(root):
    root = Path(root)
    rc = pair(root, 'nor-rc11-read1.bin', 'nor-rc11-read2.bin')
    ref = rc[REGION]
    require(read(root/'nor-rc11-before.bin')[REGION] == ref, 'RC11 writer change')
    old = pair(root, 'nor-read1.bin', 'nor-read2.bin')[REGION]
    require(read(root/'nor-before.bin')[REGION] == old, 'initial writer change')
    vendor = read(root/'F_TS-419P+_20130611-1.1.10.img')
    rows, completed, sequences = [], 0, []
    for path in sorted(root.glob('qts-live-*/nor-first.bin'), key=lambda p:p.stat().st_mtime_ns):
        d = path.parent
        require(not d.is_symlink(), 'session alias')
        a = pair(d, path.name, 'nor-second.bin')
        require(a[REGION.stop:] == vendor[REGION.stop:], 'unexpected vendor body')
        require(a[:REGION.start] == rc[:REGION.start], 'loader/environment changed')
        rows.append(a[REGION])
        post = (d/'pair-read1.bin', d/'pair-read2.bin')
        if any(f.exists() for f in post):
            b = pair(d, post[0].name, post[1].name)
            require(b[:REGION.stop] == a[:REGION.stop], 'writer protected prefix')
            require(b[0x3c0000:0x400000] == a[0x3c0000:0x400000]
                    and b[0xd00000:] == a[0xd00000:], 'writer protected suffix')
            completed += 1
        sequences.append(fields(rows[-1])['s_mnt_count'])
    require(len(rows) >= 2 and sequences == sorted(sequences), 'inconsistent archive order')
    require(unpack_from('<h', ref, 0x436)[0] == -1, 'historical mount limit')
    between = summary(rows[0], rows[1:])
    del between['versus_rc11_bytes_changed']
    return dict(schema='eth06-config-history-v1', scope='historical_only',
                region_B=SIZE, fields={k:[hex(i), n] for k,(i,n) in OFFSETS.items()},
                order='archive mtime, first transition from RC11',
                history=summary(ref, rows), adjacent_qts_only=between,
                mount_limit=-1, extra_older_pair=summary(ref, [old]),
                earlier_writer_checks=2, protected_writer_pairs=completed,
                no_post_pair=len(rows)-completed, current_read=False,
                vendor_causality=None, physical_authorization=False)


if __name__ == '__main__':
    print(json.dumps(inspect(sys.argv[1]), indent=2, sort_keys=True))
