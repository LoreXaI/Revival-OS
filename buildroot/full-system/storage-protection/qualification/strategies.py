#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Linux host experiment. Compare admission snapshots and shared handoff locks.

    JSON_PREFIX=/path/to/jansson python3 -B qualification/strategies.py > results.json

The evaluator and admission code operate on fixtures only. Two locks are
experimental additions to the reader in this test, never installed. Times
include harness overhead. No CPU, RPC, hardware or fairness extrapolation.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import runpy
import select
import shlex
import signal
import statistics
import subprocess as sp
import tempfile
import time

HERE = Path(__file__).resolve().parents[1]
Case = runpy.run_path(str(HERE/'test-gate-transaction.py'))['Case']
STRATEGIES = ('marker', 'shared', 'hybrid')
POINTS = ('work', 'acquired', 'reading')
ACTIONS = ('slow', 'stopped', 'killed')

# The real evaluator makes two blocking acquisitions, to enqueue then commit.
# Emit a start witness before the blocking call, time the call separately.
TIMING = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <signal.h>
#include <time.h>
static long long ns(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return t.tv_sec*1000000000LL+t.tv_nsec;
}
int __real_flock(int fd,int op);
int __wrap_flock(int fd,int op)
{
    static int count=0;
    if (op!=LOCK_EX) return __real_flock(fd,op);
    ++count;
    printf("start %d\n",count);
    fflush(stdout);
    long long t=ns();
    int rc=__real_flock(fd,op), error=errno;
    long long end=ns();
    printf("done %d %lld %lld\n",count,t,end);
    fflush(stdout);
    if (!rc && count==1 && getenv("WRITER_STOP")) raise(SIGSTOP);
    errno=error;
    return rc;
}
"""

# The first reader step opens a ticket. The second authenticates it just
# before the simulated local decision. The "reading" cut is after both
# descriptors are open and bytes read, before the final metadata checks.
PRE = r"""
#define _GNU_SOURCE
#include <sys/file.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
static const char *point, *action;
static int observing;
static void cut(const char *where)
{
    if (!observing || strcmp(point,where)) return;
    puts("ready");
    fflush(stdout);
    if (!strcmp(action,"slow")) {
        if (getchar()!='x') abort();
    } else raise(SIGSTOP);
}
static int fake_time(struct timespec *uptime)
{
    cut("reading");
    uptime->tv_sec=100;
    uptime->tv_nsec=0;
    return 0;
}
"""
POST = r"""
static int take(int fd)
{
    if (!flock(fd,LOCK_SH|LOCK_NB)) return 0;
    if (errno!=EWOULDBLOCK) abort();
    return 1;
}
int main(int argc, char **argv)
{
    if (argc!=4) return 98;
    int shared=!strcmp(argv[1],"shared");
    int hybrid=!strcmp(argv[1],"hybrid");
    point=argv[2];
    action=argv[3];
    int fd=-1;
    if (shared || hybrid) {
        fd=open(REVIVAL_GATE_DIR "handoff.lock",O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
        if (fd<0) abort();
    }
    if (shared && take(fd)) return 75;
    if (shared) {
        observing=1;
        cut("acquired");
        observing=0;
    }
    struct revival_ticket ticket;
    if (!revival_permit(&ticket)) return 2;
    observing=1;
    cut("work");
    if (hybrid && take(fd)) return 75;
    if (!shared) cut("acquired");
    int rc=revival_revalidate(&ticket) ? 0 : 1;
    if (fd>=0 && close(fd)) abort();
    return rc;
}
"""


def compile_pair(tmp):
    cc = shlex.split(os.environ.get('CC', 'cc'))
    cc += ['-std=c11', '-O2', '-D_FILE_OFFSET_BITS=64', '-Werror', '-Wall', '-Wextra']
    prefix = Path(os.environ['JSON_PREFIX']).resolve()
    (tmp/'timing.c').write_text(TIMING)
    sp.run(cc + ['-I'+str(prefix/'include'), HERE/'storage-protection.c', tmp/'timing.c',
                 prefix/'lib/libjansson.a', '-Wl,--wrap=flock', '-o', tmp/'writer'], check=True)
    header = (HERE/'admission.h').read_text()
    for before, after in (('"/run/revival-storage-protection/"','"run/revival-storage-protection/"'),
                          ('"/run/revival-storage-protection"','"run/revival-storage-protection"'),
                          ('status.st_uid==0','status.st_uid==geteuid()'),
                          ('status.st_gid==0','status.st_gid==getegid()'),
                          ('s.st_uid==0','s.st_uid==geteuid()'), ('s.st_gid==0','s.st_gid==getegid()'),
                          ('clock_gettime(CLOCK_BOOTTIME,&uptime)', 'fake_time(&uptime)')):
        assert header.count(before) == 1, before
        header = header.replace(before, after)
    (tmp/'observe.c').write_text(PRE + header + POST)
    sp.run(cc + [tmp/'observe.c', '-o', tmp/'observe'], check=True)


def line(proc):
    if not select.select([proc.stdout], [], [], 5)[0]:
        raise TimeoutError('fixture rendezvous')
    return proc.stdout.readline().decode().strip()


def stopped(p):
    until = time.monotonic()+5
    while time.monotonic() < until:
        pid, status = os.waitpid(p.pid, os.WNOHANG | os.WUNTRACED)
        if pid:
            assert os.WIFSTOPPED(status), status
            return
        time.sleep(.001)
    raise TimeoutError('fixture stop')


@contextlib.contextmanager
def process(cmd, path, **extra):
    with sp.Popen(cmd, cwd=path, stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0,
                  env=dict(os.environ, **extra)) as p:
        try:
            yield p
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)


def reader(stack, tmp, f, strategy, point, action):
    p = stack.enter_context(process([tmp/'observe', strategy, point, action], f.path))
    assert line(p) == 'ready'
    if action != 'slow':
        stopped(p)
    return p


def resume(p, action, expected):
    if action == 'slow':
        p.stdin.write(b'x')
    elif action == 'killed':
        p.kill()
        expected = -signal.SIGKILL
    else:
        p.send_signal(signal.SIGCONT)
    result = p.wait(timeout=5)
    assert result == expected, (p.args, result, expected)
    return result


def writer(stack, tmp, f, stop=False):
    f.mount.write_bytes(b'')  # an actual P, I, M veto on the next evaluation
    start = time.monotonic_ns()
    env = {'WRITER_STOP': '1'} if stop else {}
    p = stack.enter_context(process(f.argv('evaluate'), f.path, **env))
    assert line(p) == 'start 1'
    if stop:
        stopped(p)
    return p, start


def finish(p, f, start):
    times = []
    for i in (1, 2):
        if i > 1:
            assert line(p) == 'start '+str(i)
        label, number, before, after = line(p).split()
        assert label == 'done' and int(number) == i
        times.append((int(before), int(after)))
    assert p.wait(timeout=5) == 0
    elapsed = time.monotonic_ns()-start
    assert f.gate.read_bytes() == b'v1 100 1 1 1 0 0\n' and not f.pending.exists()
    assert f.proof.read_text() == f.read('history')['gate_proof']
    return dict(admit_flock_ns=times[0][1]-times[0][0],
                commit_flock_ns=times[1][1]-times[1][0], writer_elapsed_ns=elapsed)


@contextlib.contextmanager
def fixture(tmp):
    with tempfile.TemporaryDirectory(dir=tmp) as path:
        f = Case(Path(path), {'current': [tmp/'writer']})
        f.proof = f.r/'gate-proof'
        f.at(100)
        (f.h/'protection-input').write_text(f.frame(100, 28))
        sp.run(f.argv('evaluate'), check=True, stdout=sp.DEVNULL, timeout=5)
        assert f.gate.read_bytes() == b'v1 100 0 0 0 0 0\n'
        yield f


def wait_witness(p):
    # Read only our own fixture child. Kernels may hide wchan or expose
    # another symbol name, so record absence rather than inferring a sleep.
    path = Path('/proc')/str(p.pid)/'wchan'
    try:
        return 'lock' in path.read_text()
    except OSError:
        return None


def scenario(tmp, strategy, point, action, delay, chain=False):
    held = strategy == 'shared' or (strategy == 'hybrid' and point != 'work')
    with fixture(tmp) as f, contextlib.ExitStack() as stack:
        r = reader(stack, tmp, f, strategy, point, action)
        f.call('drain', rc=75 if held else 0)
        p, start = writer(stack, tmp, f)
        ready = time.monotonic_ns()
        # With no shared lock, deliberately let the writer complete before
        # resuming the first reader. This orders the race, it is not a rate.
        timing = None if held else finish(p, f, start)
        released = 0
        witnesses = []
        for i in range(3 if chain else 1):
            time.sleep(delay/1000)
            if held:
                assert p.poll() is None and not f.pending.exists()
                assert not select.select([p.stdout], [], [], 0)[0]
                witnesses.append(wait_witness(p))
            nxt = None
            if chain and i < 2:
                # A late reader can still see the initial permit while an
                # exclusive writer is queued. This is a Linux flock probe.
                if held:
                    nxt = reader(stack, tmp, f, strategy, point, action)
                else:
                    check = sp.run([tmp/'observe', strategy, 'none', action],
                                   cwd=f.path, timeout=5)
                    assert check.returncode == 2
            if r is not None:
                if i == 0:
                    released = time.monotonic_ns()-ready
                result = resume(r, action, 0 if held else 1)
            r = nxt
        if held:
            timing = finish(p, f, start)
        return dict(strategy=strategy, phase=point, action=action, chain=chain,
                    delay_ms=delay, lock_held=held, writer_finished_before_release=not held,
                    drain_rc=75 if held else 0, reader_rc=result,
                    observed_waits=witnesses,
                    readers_started=3 if chain else 1,
                    late_readers_denied=(2 if chain and not held else 0),
                    first_release_after_witness_ns=released, **timing)


def inverted(tmp, strategy):
    # The writer owns handoff before creating pending. A marker-only
    # snapshot of the old published permit is still legitimate at this cut.
    with fixture(tmp) as f, contextlib.ExitStack() as stack:
        p, start = writer(stack, tmp, f, stop=True)
        assert not f.pending.exists()
        f.call('drain', rc=75)
        r = sp.run([tmp/'observe', strategy, 'none', 'slow'], cwd=f.path, timeout=5)
        assert r.returncode == (0 if strategy == 'marker' else 75)
        p.send_signal(signal.SIGCONT)
        finish(p, f, start)
        return dict(strategy=strategy, reader_rc=r.returncode, drain_rc=75)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--delay-ms', type=int, default=25, choices=range(5, 101), metavar='5..100')
    parser.add_argument('--reps', type=int, default=3, choices=range(1, 11), metavar='1..10')
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Assertions required')
    os.environ.pop('WRITER_STOP', None)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        compile_pair(tmp)
        rows = []
        for n in range(args.reps):
            for point in POINTS:
                for action in ACTIONS:
                    for s in STRATEGIES[n%3:] + STRATEGIES[:n%3]:
                        rows.append(dict(rep=n+1, **scenario(tmp, s, point, action, args.delay_ms)))
        chains = [scenario(tmp, s, 'reading', 'stopped', args.delay_ms, True) for s in STRATEGIES]
        inverse = [inverted(tmp, s) for s in STRATEGIES]
    stats = []
    for s in STRATEGIES:
        for point in POINTS:
            cases = [r for r in rows if r['strategy']==s and r['phase']==point]
            values = [r['admit_flock_ns'] for r in cases]
            stats.append(dict(strategy=s, phase=point, n=len(cases), max_admit_ns=max(values),
                              median_admit_ns=statistics.median(values), min_admit_ns=min(values)))
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
               (HERE/'storage-protection.c', HERE/'admission.h', HERE/'generation.h', Path(__file__))}
    result = dict(schema='handoff-host-v1', synthetic=True, fit_allowed=False,
                  clock='CLOCK_MONOTONIC', sources=sources, cases=rows, summary=stats,
                  overlapping_readers=chains, exclusive_writer=inverse)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
