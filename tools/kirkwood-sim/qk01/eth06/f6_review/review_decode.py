# SPDX-License-Identifier: GPL-3.0-or-later
"""Check actual ARM samples and strict rejection of corrupt or mixed evidence."""
from pathlib import Path
from hashlib import sha256
import struct
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from eth06.f25.sim.decoder import poll_decode
from eth06.f6_driver import decode


def inspect(work):
    rows = []
    for p, idx, mode in ((0, 3, '000'), (1, 7, '100')):
        page = (work / f'ge{p}.page').read_text('ascii')
        raw = (work / f'ge{p}.poll').read_bytes()
        stats = (work / f'ge{p}.stats').read_text('ascii')
        rows.append((page, raw, stats, idx, mode))
    for p, row in enumerate(rows):
        if not p:
            poll_decode.capture(row[0], row[1], 256, False)
        else:
            reject(poll_decode.capture, (row[0], row[1], 256, False))
        decoded = decode.capture(*row)
        checks = [r['rearm_ns'] is not None for r in decoded['polls']]
        for key, raw in zip(('page', 'stream', 'witness'), row[:3]):
            data = raw.encode('ascii') if isinstance(raw, str) else raw
            if decoded[key + '_sha256'] != sha256(data).hexdigest():
                raise ValueError('derived data escaped into evidence hash')
        if checks != [not p, True, not p] or decoded['bank'] != 1-p:
            raise ValueError('inverted bank or wrong MMIO attribution')
    rejected = 0
    for p, (page, raw, stats, idx, mode) in enumerate(rows):
        # Alter the third record, which is not represented in the text page.
        delta = bytearray(raw)
        offset = 2*poll_decode.RECORD.size
        done, = struct.unpack_from('<Q', delta, offset+24)
        struct.pack_into('<Q', delta, offset+32, done if p else 0)
        lines = page.splitlines()
        printed = lines[9].split()
        printed[12] = printed[11] if p else '0'
        lines[9] = ' '.join(printed)
        faults = [
            ('\n'.join(lines)+'\n', raw, stats, idx, mode),
            (page, raw, rows[1-p][2], idx, mode),
            (page, raw, stats, idx, rows[1-p][4]),
            (page, raw, stats, rows[1-p][3], mode),
            (page, raw[:-1], stats, idx, mode),
            (page, bytes(delta), stats, idx, mode),
            (page, raw, stats[:-2] + ('0' if p else '2') + '\n', idx, mode),
        ]
        for fault in faults:
            reject(decode.capture, fault)
            rejected += 1
    return {'paired': 2, 'corrupt_rejected': rejected, 'denials_per_port': 2,
            'mmio_rearms_per_port': [3, 1], 'ifindex': [3, 7], 'banks': [1, 0]}


def reject(function, args):
    try:
        function(*args)
    except ValueError:
        return
    raise ValueError('invalid capture accepted')
