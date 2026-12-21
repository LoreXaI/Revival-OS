# SPDX-License-Identifier: GPL-3.0-or-later
"""Linux host regression with two C fixture readers, local pipes and a test driver."""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
from select import select
import signal
import subprocess as sp
import sys
from time import monotonic as now, sleep

from dual_test import tree, commands, fixture

# period, max silence since last reply, max wait for first reply, seconds
PROFILE = {"health": (4, 9, 10), "irq": (1, 3, 8)}
ANCHOR = {"health": "a=407,1000 ", "irq": "a=408,1001 "}


@contextmanager
def pair(binary):
    with tree() as root, ExitStack() as cleanup:
        readers = {}
        for role, cmd in commands(root, [binary]).items():
            child = cleanup.enter_context(sp.Popen(cmd, cwd=root, stdin=sp.PIPE,
                          stdout=sp.PIPE, stderr=sp.PIPE, bufsize=0))
            cleanup.callback(child.kill)
            readers[role] = child
        yield root, readers


def send(child, n):
    msg = f"{n}\n".encode()
    sent = now()
    assert child.stdin.write(msg) == len(msg)
    return sent


def sample(root, readers, role, n, end, silent=None):
    child = readers[role]
    sent = send(child, n)
    streams = [child.stdout] + ([silent.stdout] if silent else [])
    prefix = ANCHOR[role] if n == 1 else ""
    fields = " passed,good,10 passed,good,20" if role == "health" else ""
    irq = "-" if role == "health" else "190"
    expected = (f"{prefix}{n} {fixture.digest(root)}{fields} "
                f"obs=3210.50,{irq},0,0,0\n").encode()
    reply = b""
    while len(reply) < len(expected):
        assert select(streams, [], [], max(0, end - now()))[0] == [child.stdout]
        block = child.stdout.read(512)
        assert block
        reply += block
    received = now()
    assert reply == expected and received <= end
    return sent, received


def close(child, rc=0):
    child.stdin.close()
    assert child.wait(timeout=2) == rc
    for stream in (child.stdout, child.stderr):
        if not stream.closed:
            assert select([stream], [], [], 1)[0] == [stream]
            assert stream.read(512) == b""


def suspend(child):
    child.send_signal(signal.SIGSTOP)
    limit = now() + 1
    while now() < limit:
        info = os.waitid(os.P_PID, child.pid, os.WSTOPPED | os.WNOHANG)
        if info is not None:
            assert info.si_status == signal.SIGSTOP
            return
        sleep(.005)
    raise RuntimeError("no stop confirmation")


def stall(binary, target, first):
    peer = "irq" if target == "health" else "health"
    period, silence, startup = PROFILE[target]
    with pair(binary) as (root, readers):
        child = readers[target]
        sent, received = sample(root, readers, peer, 1, now() + PROFILE[peer][2])
        if not first:
            before, after = sample(root, readers, target, 1, now() + startup)
        suspend(child)
        due = now() if first else before + period
        expiry = due + startup if first else after + silence
        count, pending = 1, False
        while now() < expiry:
            tick = max(received, sent + PROFILE[peer][0])
            event = min(expiry, tick, expiry if pending else due)
            assert not select([p.stdout for p in readers.values()], [], [],
                              max(0, event - now()))[0]
            if now() >= expiry:
                break
            if not pending and now() >= due:
                attempted = send(child, 1 if first else 2)
                pending = True
                if first:
                    expiry = attempted + startup
            if now() >= tick and tick + .25 < expiry:
                count += 1
                sent, received = sample(root, readers, peer, count,
                      min(expiry, received + PROFILE[peer][1]), child)
            elif tick + .25 >= expiry and pending:
                assert not select([child.stdout], [], [], max(0, expiry - now()))[0]
        assert pending and attempted < expiry <= now() < expiry + .5
        assert count >= (8 if target == "health" else 1)
        child.stdin.close()
        child.terminate()
        try:
            child.wait(timeout=.1)
        except sp.TimeoutExpired:
            child.kill()
        close(child, -signal.SIGKILL)
        close(readers[peer])


def disconnect(binary, target, broken):
    with pair(binary) as (root, readers):
        child = readers[target]
        sample(root, readers, target, 1, now() + 2)
        if broken:
            child.stdout.close()
            send(child, 2)
            close(child, -signal.SIGPIPE)
        else:
            assert child.stdin.write(b"2") == 1
            child.terminate()
            close(child, -signal.SIGTERM)
        close(readers["irq" if target == "health" else "health"])


def healthy(binary):
    with pair(binary) as (root, readers):
        first = {k:sample(root, readers, k, 1, now()+2) for k in PROFILE}
        boundary = now()
        for i in range(2, 6):
            sleep(max(0, first["irq"][0] + 1 - now()))
            first["irq"] = sample(root, readers, "irq", i, first["irq"][1]+3)
        sleep(max(0, first["health"][0] + 4 - now()))
        first["health"] = sample(root, readers, "health", 2, first["health"][1]+9)
        assert all(t > boundary for t, _ in first.values())
        for p in readers.values():
            close(p)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2 or not Path(sys.argv[1]).is_absolute():
        raise ValueError("use assertions and an absolute fixture path")
    path = sys.argv[1]
    healthy(path)
    for role in PROFILE:
        for option in (False, True):
            disconnect(path, role, option)
            stall(path, role, option)
    print(json.dumps(dict(profile_s=PROFILE, pair_post_window=1, sigpipe=2,
          sigterm_partial=2, first_timeout=2, silence_timeout=2,
          children_reaped=18, residual_bytes=0, physical=False, fit_allowed=False),
          sort_keys=True))
