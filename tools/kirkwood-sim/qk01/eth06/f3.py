# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline F3 read controls. No file generation, live gate or ranking."""
from hashlib import sha256
from struct import pack

from .analysis import require

BLOCK = 65536
LENGTH = 32 << 20
F1 = '998729c2397109f968b38a8a85bc1f88673cd3d1d69367610bf1c81b1d97b4f2'
LABELS = ('smb', 'http', 'https', 'sftp', 'nfs')
# Cross-protocol comparisons must not infer the effective protection from the port.
MATCH = ('candidate', 'boot', 'peer', 'path_profile', 'cache_profile', 'demand',
         'concurrency', 'protection', 'guard_profile', 'interval_definition')
CHECKS = ('guard_verified', 'private_endpoint', 'peer_restricted', 'root_isolated',
          'resident_before', 'resident_after', 'unswapped', 'no_client_cache',
          'no_compression', 'no_dedup', 'end_to_end', 'protection_verified',
          'object_stable', 'teardown_verified', 'postflight_verified')


def blocks():
    """Recreate the same F1 sequence on every path without a file/role tag."""
    buf = bytearray(BLOCK)
    state = 0x45106
    for pos in range(0, BLOCK, 4):
        state ^= (state << 13) & 0xffffffff
        state ^= state >> 17
        state ^= (state << 5) & 0xffffffff
        buf[pos:pos+4] = pack('>I', state)
    for seq in range(1, LENGTH // BLOCK + 1):
        buf[:4] = pack('>I', seq)
        buf[-4:] = pack('>I', seq ^ 0xffffffff)
        yield bytes(buf)


def fixture_digest():
    h = sha256()
    for block in blocks():
        h.update(block)
    require(h.hexdigest() == F1, 'different from matched4')
    return h.hexdigest()


def read_pair(left, right):
    """Report which controls are evidenced on two already reduced RAM reads.

    Accept anonymous labels. object_id binds boot, backing device and inode
    independently of the mount path, to catch aliases across bind mounts.
    True flags require separate custody receipts. Missing values never pass.
    """
    reasons = []
    for side, row in [('left', left), ('right', right)]:
        require(isinstance(row, dict), 'receipt')
        def check(ok, field):
            if not ok:
                reasons.append(side + '.' + field)

        check(row.get('protocol') in LABELS, 'protocol')
        for k in MATCH + ('object_id', 'window_id'):
            check(isinstance(row.get(k), str) and bool(row[k].strip()), k)
        for k in CHECKS:
            check(row.get(k) is True, k)
        for k, expected in [('status','complete'), ('origin','physical'), ('direction','read'),
                            ('backend','tmpfs'), ('source_sha256',F1), ('sink_sha256',F1),
                            ('source_B',LENGTH), ('received_B',LENGTH), ('links',1),
                            ('allocated_B',LENGTH)]:
            check(type(row.get(k)) is type(expected) and row[k] == expected, k)
        for name in ('sectors_read', 'sectors_written', 'inflight_before', 'inflight_after'):
            counts = row.get(name)
            check(type(counts) is list and len(counts) == 3 and
                  all(type(v) is int and v == 0 for v in counts), name)
    reasons.extend(k for k in MATCH if left.get(k) != right.get(k))
    reasons.extend(k for k in ('protocol','object_id','window_id') if left.get(k) == right.get(k))
    return dict(controls_match=not reasons, exclusions=reasons, promotion=False,
                fit_allowed=False, ranking=None, live_allowed=False)
