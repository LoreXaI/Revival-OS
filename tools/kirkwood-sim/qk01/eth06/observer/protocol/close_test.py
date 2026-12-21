# SPDX-License-Identifier: GPL-3.0-or-later
"""Probe the two C readers at EOF. Fixture binaries and local pipes only."""
import json
from pathlib import Path
import selectors
import subprocess as sp
import sys
import time

from dual_test import commands, tree

BAD = (b"2", b"2\x00\n", b"2\r\n", b"2\n2\n", b"02\n", b"3\n", b"\n",
       b"2"*96+b"\n", b"cancel\n", b"2\n3", b"1\n")


def sample(root,cmd,data):
    r = sp.run(cmd, input=data, capture_output=True, timeout=5, cwd=root)
    if r.stderr:
        raise ValueError("unexpected diagnostic")
    return r.returncode, r.stdout


def verify(cmd,root):
    # The second request crosses a write boundary. A reader must wait for LF.
    one = b"1\n"
    rc, first = sample(root,cmd,one)
    if rc or first.count(b"\n") != 1 or not first.startswith(b"a="):
        raise ValueError("missing anchor")
    rc, both = sample(root,cmd,one+b"2\n")
    if rc or not both.startswith(first+b"2 ") or both.count(b"\n") != 2:
        raise ValueError("bad second response")
    if sample(root,cmd,b"") != (0,b""):
        raise ValueError("empty EOF")
    for suffix in BAD:
        # Valid complete requests before any malformed suffix must remain visible.
        expected = both if suffix.startswith(b"2\n") else first
        if sample(root,cmd,one+suffix) != (2,expected):
            raise ValueError("truncation, sequence or trailing bytes")
    p = sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE,
                 bufsize=0, cwd=root)
    try:
        p.stdin.write(one+b"2")
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            reply = bytearray()
            end = time.monotonic()+5
            while len(reply)<len(first):
                if not sel.select(max(0,end-time.monotonic())):
                    raise ValueError("pending reply")
                block=p.stdout.read(512)
                if not block:
                    raise ValueError("early EOF")
                reply.extend(block)
            if reply != first or sel.select(.05):
                raise ValueError("premature second reply")
        rest,err=p.communicate(b"\n",timeout=5)
        if p.returncode or err or reply+rest != both:
            raise ValueError("unclean close")
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
        for f in (p.stdin,p.stdout,p.stderr):
            f.close()
    return dict(valid=4,invalid=len(BAD),residual_bytes=0)


if __name__=="__main__":
    prefix=sys.argv[1:]
    if not prefix or not Path(prefix[-1]).is_absolute():
        raise ValueError("fixture path must be absolute")
    with tree() as root:
        print(json.dumps({role:verify(cmd,root) for role,cmd in commands(root,prefix).items()},
                         sort_keys=True))
