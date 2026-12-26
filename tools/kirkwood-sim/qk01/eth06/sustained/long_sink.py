# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Linux destination for the ETH-06 long object. No network or cleanup.

The external supervisor owns timeouts, client lifetime, source readiness,
workspace admission and retention. Use one private directory per attempt.
"""
import hashlib
import os
import stat
import time

from . import MIB, measure, require


SIZE = (1 << 32) + MIB
SHA256 = 'afda47ace9aafd768ec4df9a234ab29cf4301af2046da8785b6fdacd0185ea74'
BLOCK = 65536


def _write_all(fd, data):
    pending = memoryview(data)
    while pending:
        n = os.write(fd, pending)
        require(n > 0, 'write')
        pending = pending[n:]


def receive(directory, source_fd, finish, emit, receipt):
    """Call after authorization, with an empty receipt and a binary pipe.

    finish() must wait for the real producer's return code under supervision.
    emit(event, cumulative_bytes, monotonic_ns) must raise on delivery failure.
    Retain receipt on failure. Only the caller can attest final custody.
    """
    require(not receipt and stat.S_ISFIFO(os.fstat(source_fd).st_mode), 'source')
    directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        private = os.fstat(directory_fd)
        require(private.st_uid == os.geteuid() and private.st_mode & 0o077 == 0,
                'private destination')
        _receive(directory_fd, source_fd, finish, emit, receipt, SIZE, SHA256)
    finally:
        os.close(directory_fd)


def _receive(root, source, finish, emit, receipt, size, expected):
    clock = time.monotonic_ns
    digest = hashlib.sha256()
    total = 0
    rows = []
    receipt.update(complete=False, rows=rows, received_B=0, expected_B=size,
                   cadence_B=MIB, read_size_B=BLOCK, sync_ns=None)
    fd = os.open('payload', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=root)
    try:
        start = receipt['start_ns'] = clock()
        emit('APP_BEGIN', 0, start)
        while True:
            read_at = clock()
            data = os.read(source, min(BLOCK, MIB-total%MIB, size-total+1))
            returned = clock()
            if not data:
                receipt['eof_ns'] = returned
                break
            require(total+len(data) <= size, 'oversize')
            _write_all(fd, data)
            written = clock()
            total += len(data)
            rows.append((read_at-start, returned-start, written-start, total))
            receipt['received_B'] = total
            digest.update(data)
            # Reads stop at each boundary even on fragmented pipes.
            if total == size or total % MIB == 0:
                emit('PROGRESS', total, written)
        require(total == size, 'truncated')
        rc = receipt['client_rc'] = finish()
        receipt['client_done_ns'] = clock()
        require(type(rc) is int and rc == 0, 'client')
        receipt['sha256'] = digest.hexdigest()
        require(receipt['sha256'] == expected, 'digest')
        receipt['sync_start_ns'] = clock()
        os.fsync(fd)
        receipt['sync_ns'] = clock() - receipt['sync_start_ns']
        meta = os.fstat(fd)
        require(meta.st_size == size and meta.st_nlink == 1 and
                stat.S_ISREG(meta.st_mode) and meta.st_blocks*512 >= size, 'file')
        receipt['allocated_B'] = meta.st_blocks * 512
    finally:
        os.close(fd)
        receipt['closed_ns'] = clock()
    final = os.stat('payload', dir_fd=root, follow_symlinks=False)
    require((final.st_dev, final.st_ino, final.st_size, final.st_nlink, final.st_ctime_ns)
            == (meta.st_dev, meta.st_ino, size, 1, meta.st_ctime_ns), 'changed')
    done = receipt['done_ns'] = clock()
    emit('TRANSFER_DONE', total, done)
    receipt['complete'] = True


def reduce_sink(receipt):
    """Delivery and write completions on the same PC clock. Exclude fsync."""
    require(receipt['complete'] and receipt['client_rc'] == 0 and
            receipt['sha256'] == SHA256 and receipt['expected_B'] ==
            receipt['received_B'] == SIZE, 'incomplete')
    rows = receipt['rows']
    prev = 0
    for a, b, c, _ in rows:
        require(prev <= a < b < c, 'clock')
        prev = c
    require(receipt['start_ns'] + prev <= receipt['eof_ns'] <=
            receipt['client_done_ns'] <= receipt['sync_start_ns'] <=
            receipt['sync_start_ns'] + receipt['sync_ns'] <=
            receipt['closed_ns'] <= receipt['done_ns'], 'closure')
    return dict(pipe=measure([(a, b, n) for a,b,c,n in rows], SIZE),
                destination=measure([(b, c, n) for a,b,c,n in rows], SIZE),
                flush_ns=receipt['sync_ns'],
                after_write_ns=receipt['done_ns']-receipt['start_ns']-prev)
