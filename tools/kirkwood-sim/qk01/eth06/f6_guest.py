# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated ARM926 replay. From qk01, LAB and CC as for QK-TCP:
$PY -B -m eth06.f6_guest "$LAB" > guest.json
"""
import asyncio as aio
from contextlib import AsyncExitStack
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
from time import monotonic_ns

import guest
import inputs
from .analysis import require
from .qk_tcp.run import command, wait_for
from .sequence import _options

FIELDS = 'DelayedACKLost TCPDSACKOldSent TCPDSACKOfoSent DelayedACKs DelayedACKLocked'.split()
DOSE = 9*65536
REPEAT_NS = 3947170


def prepare(lab, disk):
    p = {k:lab/v for k,v in inputs.LAB.items()}
    manifest = json.loads(Path('inputs.json').read_text())['sha256']
    pins = {}
    for key in ('qemu', 'system_arm', 'kconfig', 'kernel', 'dtc', 'dtb'):
        pins[key] = inputs.sha(p[key])
        require(pins[key] == manifest[key], key)
    guest.seed_dtb(p, disk/'seed.dtb')
    root = disk/'root'
    for name in ('dev', 'proc', 'sys'):
        (root/name).mkdir(parents=True)
    subprocess.run([os.environ['CC'], '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-static', '-s', 'eth06/f6_guest.c', '-o', root/'init'], check=True)
    (root/'init').chmod(0o755)
    subprocess.run(['mkfs.ext4', '-q', '-F', '-d', root, '-E', 'root_owner=0:0',
                    disk/'disk.ext4', '8192'], check=True)
    pins['init'] = inputs.sha(root/'init')
    for name in ('f6_guest.c','f6_guest.py','qk_tcp/endpoint.c','qk_tcp/run.py','sequence.py'):
        pins[name] = inputs.sha(Path('eth06')/name)
    return p, pins


def option_kinds(data):
    kinds = []
    while data and data[0]:
        kinds.append(data[0])
        n = 1 if data[0] == 1 else data[1]
        require(0 < n <= len(data), 'option length')
        data = data[n:]
    return kinds


class Link:
    """Only keep relative boundaries, capability bits and local relay times."""
    def __init__(self, port):
        self.port = port
        self.seq0 = None
        self.modes = []
        self.ready, self.covered, self.dsack = (aio.Event() for _ in range(3))
        self.acks = []
        self.tail = None
        self.last_ack = 0
        self.suffix = []
        self.pending = False
        self.intermediate = []

    def observe(self, side, frame):
        if frame[12:14] != b'\x08\x00' or frame[23] != 6:
            return
        offset = 14 + (frame[14]&15)*4
        src, dst, seq, ack, head, flags = struct.unpack_from('!HHIIBB', frame, offset)
        if (dst,src)[side] != self.port:
            return
        n = (head >> 4)*4
        opts = frame[offset+20:offset+n]
        size = 14 + int.from_bytes(frame[16:18],'big') - offset - n
        if flags & 2:
            kinds = option_kinds(opts)
            self.modes.append(dict(ts=8 in kinds, sack_permitted=4 in kinds))
            if side == 0:
                self.seq0 = seq + 1
        if self.pending and not side and size:
            self.suffix.append(((seq-self.seq0) % 2**32, size))
        if side == 0 and size and (seq+size-self.seq0) % 2**32 == DOSE:
            if self.tail is not None:
                return  # admitted only on exact geometry and zero suffix retransmissions
            self.tail = frame
            self.tail_info = dict(size_B=size, timestamp=8 in option_kinds(opts),
                                  flags=flags, psh_ack=flags==24, last_ack_B=self.last_ack-(DOSE-65536))
            self.ready.set()
        if side == 1 and flags == 16:
            edge = (ack-self.seq0) % 2**32
            self.last_ack = edge
            if self.pending and edge < DOSE:
                self.intermediate.append(edge-(DOSE-65536))
            if edge == DOSE:
                _, sacks = _options(opts, flags)
                exact = any((ack-a) % 2**32 == 376 and b == ack for a,b in sacks)
                self.acks.append((monotonic_ns(), exact))
                self.covered.set()
                if exact:
                    self.dsack.set()


async def relay(pair, side, current):
    loop = aio.get_running_loop()
    while True:
        frame = await loop.sock_recv(pair[side],65536)
        require(14 <= len(frame) < 65536, 'frame')
        link = current[0]
        if link:
            link.observe(side, frame)
        if link and frame is link.tail:
            link.sent = monotonic_ns()
        await loop.sock_sendall(pair[1-side],frame)


async def case(guests, pair, current, port, prefix, defer, mode):
    tx, rx = guests
    link = current[0] = Link(port)
    args = f'{port} {prefix} {int(defer)}\n'.encode()
    rx.stdin.write(args)
    await wait_for(rx,'LISTEN')
    tx.stdin.write(args)
    drain, _ = await aio.gather(wait_for(tx,'DRAIN'),wait_for(rx,'PREFIX'))
    require(link.last_ack == DOSE-65536+prefix, 'prefix acknowledgement')
    rx.stdin.write(b'1\n')
    await wait_for(rx,'ARMED')
    link.pending = True
    tx.stdin.write(b'1\n')
    await aio.wait_for(link.ready.wait(), 3)
    require(link.tail_info['size_B']==376, 'tail geometry')
    injected = None
    if mode == 'after_ack':
        await aio.wait_for(link.covered.wait(), 2)
    if mode != 'native':
        await aio.sleep(max(0, link.sent + REPEAT_NS - monotonic_ns()) / 1e9)
        injected = monotonic_ns()
        await aio.get_running_loop().sock_sendall(pair[1],link.tail)
        await aio.wait_for(link.dsack.wait(), 2)
    await aio.wait_for(link.covered.wait(), 2)
    await aio.sleep(.015)
    rx.stdin.write(b'1\n')
    counters = dict(zip(FIELDS,map(int,await wait_for(rx,'RX ')),strict=True))
    tx.stdin.write(b'1\n')
    link.pending = False
    mss,retrans = map(int,await wait_for(tx,'TX '))
    require(mss == 1448 and len(link.modes)==2, 'profile drift')
    retrans -= int(drain[0])
    for g in guests:
        g.stdin.write(b'1\n')
    await aio.gather(*(wait_for(g,'CLOSED') for g in guests))
    await aio.sleep(.025)
    current[0] = None
    expected = [(i, min(1448, DOSE-i)) for i in range(DOSE-65536+prefix, DOSE, 1448)]
    return dict(prefix_B=prefix, suffix_segments=len(link.suffix),
                exact_geometry=link.suffix==expected, intermediate_ack_B=link.intermediate, quickack_zero=defer, mode=mode, syn=link.modes,
                original=link.tail_info, duplicate_identical=injected is not None,
                eligible=(not retrans and link.suffix==expected and link.tail_info['timestamp'] and all(
                    m['ts'] and m['sack_permitted'] for m in link.modes)),
                injected_ns=injected-link.sent if injected else None,
                covering_acks=[dict(ns=t-link.sent, exact_tail_dsack=d) for t,d in link.acks],
                mss=mss, pre_arm_retrans=int(drain[0]), sender_retrans=retrans, verified_B=DOSE, counters=counters)


async def run(lab, disk):
    p,pins = prepare(lab, disk)
    async with AsyncExitStack() as stack:
        guests, pair, current, rows = [], [], [None], []
        for side in range(2):
            left, right = socket.socketpair(type=socket.SOCK_DGRAM)
            right.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024*1024)
            with right:
                proc = await aio.create_subprocess_exec(*command(p,disk,right.fileno(),side),
                    pass_fds=(right.fileno(),),stdin=aio.subprocess.PIPE,stdout=aio.subprocess.PIPE,
                    stderr=aio.subprocess.STDOUT)
            guests.append(proc)
            stack.push_async_callback(proc.wait)
            stack.callback(lambda g=proc: g.kill() if g.returncode is None else None)
            left.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024*1024)
            left.setblocking(False)
            pair.append(left)
            stack.callback(left.close)
        for side in range(2):
            task=aio.create_task(relay(pair,side,current))
            stack.callback(task.cancel)
        for side,g in enumerate(guests):
            await wait_for(g,'INIT')
            g.stdin.write(f'{side}\n'.encode())
            await wait_for(g,'READY')
        for prefix in (65160,63712,5792):
            for defer in (False,True):
                for mode in ('native','after_ack','early'):
                    row=await aio.wait_for(case(guests,pair,current,10001+len(rows),
                                                prefix,defer,mode), 6)
                    print(json.dumps(row), file=sys.stderr, flush=True)
                    rows.append(row)
        return dict(schema='eth06-qk-duplicate-v1', origin='emulated', fit_allowed=False,
                    pins=pins, rows=rows, requested_copy_delay_ns=REPEAT_NS,
                    clock='Relay monotonic ns relative to forwarding the original 376 B.',
                    scope='Unmodified ARM926 Linux. Eight warmup writes at 15.625 ms, ninth split after prefix ACK. TCP_NODELAY. Last 376 B in separate send with no wait. Read suffix only after counters.',
                    limits='Whole guest counters. Relay duplicates one frame. No sender timer cause, MAC timing or production recommendation.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        print(json.dumps(aio.run(run(Path(sys.argv[1]),Path(tmp))), sort_keys=True, indent=2))
