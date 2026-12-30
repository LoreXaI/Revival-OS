#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Interrupt a real blocking read in place of the simulated NFSD input."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile

import core_test as core
from marker_test import LAUNCH

INJECT = r'''
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <sys/stat.h>
#include <fcntl.h>
#include <errno.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#ifndef SN_FIXTURE
#error "isolated fixture only"
#endif
_Static_assert(sizeof(SN_ROOT) > 2, "isolated root only");
ssize_t __real_read(int, void *, size_t);
ssize_t __wrap_read(int fd, void *b, size_t n) {
    static int injected;
    struct stat target, current;
    int turnover = !access(SN_ROOT "/swap", F_OK);
    int preview = !access(SN_ROOT "/pre", F_OK);
    if (injected || stat(preview ? SN_ROOT "/run/revival-supervision/snapshot" :
                        turnover ? SN_ROOT "/run/revival-rtorrent/managed.pid" :
                        SN_ROOT "/proc/fs/nfsd/threads", &target) || fstat(fd, &current) ||
        target.st_dev != current.st_dev || target.st_ino != current.st_ino)
        return __real_read(fd, b, n);
    injected = 1;
    if (turnover) {
        if (rename(SN_ROOT "/swap", SN_ROOT "/run/interface")) _exit(80);
        return __real_read(fd, b, n);
    }
    if (preview) {
        char go;
        if (write(1, "PRE\n", 4) != 4 || __real_read(0, &go, 1) != 1 || go != 'G') _exit(83);
        return __real_read(fd, b, n);
    }
    int pipefd[2];
    if (pipe(pipefd) || write(1, "READ\n", 5) != 5) _exit(81);
    if (__real_read(pipefd[0], b, n) != -1 || errno != EINTR) _exit(82);
    close(pipefd[0]);
    close(pipefd[1]);
    errno = EINTR;
    return -1;
}
'''


def exercise(cc, runner):
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        root = d / 'root'
        with core.seed(root):
            sup = core.prepare(root)
            shim = d/'stall.c'
            shim.write_text(INJECT)
            core.compile_fixture(cc, d, root, '-DSN_MEASURE', '-Wl,--wrap=read', shim)
            command = ([runner, '-cpu', 'arm926'] if runner else []) + [d/'worker', 'run']
            for mode in ('changed', 'deadline', 'shutdown'):
                r, w = os.pipe2(os.O_NONBLOCK)
                if mode == 'changed':
                    core.put(root/'swap', (root/'run/interface').read_text())
                if mode == 'shutdown':
                    core.put(root/'pre', '')
                try:
                    with subprocess.Popen([sys.executable, '-c', LAUNCH, str(w), *command],
                                          cwd=d, pass_fds=(w,), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE) as p:
                        try:
                            if mode == 'shutdown':
                                assert select.select([p.stdout], [], [], 3)[0]
                                assert p.stdout.readline() == b'PRE\n'
                                with (sup/'check.lock').open() as quiesce:
                                    fcntl.flock(quiesce, fcntl.LOCK_EX | fcntl.LOCK_NB)
                                    (sup/'shutdown').touch()
                                for path in core.LOCKS:
                                    with (root/path).open() as stop:
                                        fcntl.flock(stop, fcntl.LOCK_EX | fcntl.LOCK_NB)
                                assert not (sup/'called').exists()
                                p.stdin.write(b'G')
                                p.stdin.flush()
                            if mode == 'deadline':
                                assert select.select([p.stdout], [], [], 3)[0]
                                assert p.stdout.readline() == b'READ\n'
                                with (sup/'check.lock').open() as competing:
                                    try:
                                        fcntl.flock(competing, fcntl.LOCK_EX | fcntl.LOCK_NB)
                                    except BlockingIOError:
                                        pass
                                    else:
                                        raise AssertionError('check lock absent')
                                    # A competing quiesce command waits for the same lock.
                                    # Use a separate open description and a bounded wait.
                                    proc = subprocess.Popen(['flock', '-x', '-w', '3', str(sup/'check.lock'),
                                                             'touch', str(sup/'shutdown')])
                                    assert proc.wait(timeout=4) == 0
                            out, err = p.communicate(timeout=4)
                            assert not out and not err and not p.returncode, (out, err, p.returncode)
                        finally:
                            if p.poll() is None:
                                p.kill()
                    row = os.read(r, 1024).decode()
                    m = re.fullmatch(r'SN_CYCLE start_ns=(\d+) stop_ns=(\d+) '
                                     f'reason={mode} mask=(\\d+) fallback={int(mode != "shutdown")} rc=0\n', row)
                    assert m and 0 < int(m[1]) <= int(m[2]), row
                    if mode == 'deadline':
                        assert int(m[2])-int(m[1]) >= 990_000_000 and int(m[3]) == 1
                    elif mode == 'shutdown':
                        assert int(m[3]) == 0 and not (sup/'called').exists()
                        continue
                    else:
                        assert int(m[3]) == 31, row
                    assert (sup/'called').read_text() == 'check\n'
                    (sup/'called').unlink()
                    (sup/'shutdown').unlink()
                finally:
                    os.close(r)
                    os.close(w)
    return dict(replaced_same_bytes='fallback_once', blocked='interrupted',
                fallback='once', quiesce='lock_released', preview_stop='no_service_lock_or_recovery')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc',default='cc')
    parser.add_argument('--runner')
    args = parser.parse_args()
    print(json.dumps(exercise(args.cc, args.runner), sort_keys=True))
