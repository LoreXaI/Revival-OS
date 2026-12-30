#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Loss or backpressure in a laboratory pipe must not change service checks."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import core_test as core

LAUNCH = ('import os,sys; f=int(sys.argv[1]); os.dup2(f,7,inheritable=True); '
          'os.set_inheritable(7,True); os.execv(sys.argv[2],sys.argv[2:])')


def replay(cc, runner):
    cases = {}
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        root = d / 'root'
        with core.seed(root):
            sup = core.prepare(root)
            core.compile_fixture(cc, d, root, '-DSN_MEASURE')
            cmd = ([runner, '-cpu', 'arm926'] if runner else []) + [d/'worker', 'run']
            for situation in ('ok', 'busy', 'control', 'no_reader', 'blocked', 'full', 'regular'):
                with contextlib.ExitStack() as stack:
                    if situation == 'regular':
                        w = stack.enter_context(tempfile.TemporaryFile(dir=d)).fileno()
                        r = None
                    else:
                        r, w = os.pipe2(0 if situation == 'blocked' else os.O_NONBLOCK)
                        stack.callback(os.close, w)
                        if situation == 'no_reader':
                            os.close(r)
                            r = None
                        else:
                            stack.callback(os.close, r)
                    if situation == 'full':
                        size = fcntl.fcntl(w, fcntl.F_GETPIPE_SZ)
                        assert os.write(w, b'X'*size) == size
                    if situation == 'busy':
                        lock = stack.enter_context((sup/'check.lock').open())
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if situation == 'control':
                        stack.enter_context(core.altered(sup/'maintenance', ''))
                    result = subprocess.run([sys.executable, '-c', LAUNCH, str(w), *cmd],
                                            pass_fds=(w,), cwd=d, capture_output=True, timeout=5)
                    assert result.returncode == 0 and not result.stdout and not result.stderr, result
                    (sup/'shutdown').unlink()
                    assert (sup/'called').exists() == (situation == 'control')
                    if (sup/'called').exists():
                        assert (sup/'called').read_text() == 'check\n'
                        (sup/'called').unlink()
                    if situation in ('ok', 'busy', 'control'):
                        raw = os.read(r, 1024).decode()
                        mask = 31 if situation == 'ok' else 0
                        fallback = int(situation == 'control')
                        m = re.fullmatch(r'SN_CYCLE start_ns=(\d+) stop_ns=(\d+) '
                                         f'reason={situation} mask={mask} fallback={fallback} rc=0\n', raw)
                        assert m and 0 < int(m[1]) <= int(m[2]), raw
                    elif situation == 'full':
                        assert os.read(r, size + 1) == b'X'*size
                    elif situation == 'regular':
                        assert os.fstat(w).st_size == 0
                    elif situation == 'blocked':
                        import select
                        assert not select.select([r], [], [], 0)[0]
                    cases[situation] = 'pass'
    return cases


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc',default='cc')
    parser.add_argument('--runner')
    args = parser.parse_args()
    print(json.dumps(replay(args.cc, args.runner),sort_keys=True))
