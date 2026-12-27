# SPDX-License-Identifier: GPL-3.0-or-later
"""Native QK-TCP ACK controls. No relay injection, pacing or filtering.
From qk01 with QK-01 LAB, CC and PY:
$PY -B -m eth06.f6_native "$LAB" > native.json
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
from .f6_guest import command, wait_for, DOSE, FIELDS, Link, relay, option_kinds
from .sequence import analyse

COUNTERS = FIELDS + ['TCPLossProbes','TCPLossProbeRecovery','TCPFastRetrans','TCPTimeouts',
                    'TCPRetransFail','rx_dropped','rx_errors','rx_missed_errors','rx_fifo_errors']
INFO = ('mss_B srtt_us rttvar_us rto_us unacked notsent_B cwnd ca_state total_retrans '
        'bytes_retrans dsack_dups total_rto bytes_acked data_segs_out retransmits options').split()
PLAN = [(prefix, read_now, timer) for timer in (False,True)
        for prefix in (5792,65160) for read_now in (False,True)]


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
                    '-static', '-s', 'eth06/f6_native.c', '-o', root/'init'], check=True)
    (root/'init').chmod(0o755)
    subprocess.run(['mkfs.ext4', '-q', '-F', '-d', root, '-E', 'root_owner=0:0',
                    disk/'disk.ext4', '8192'], check=True)
    pins['init'] = inputs.sha(root/'init')
    for name in ('f6_native.c','f6_native.py','f6_guest.py','qk_tcp/endpoint.c','qk_tcp/run.py','sequence.py'):
        pins[name] = inputs.sha(Path('eth06')/name)
    return p, pins


class Witness(Link):
    def __init__(self, port):
        super().__init__(port)
        self.capture = []

    def observe(self, side, frame):
        if frame[12:14] != b'\x08\x00' or frame[23] != 6:
            return
        offset = 14+(frame[14]&15)*4
        src, dst = struct.unpack_from('!HH',frame,offset)
        if (dst,src)[side] == self.port:
            self.capture.append((monotonic_ns(),side,frame))
            super().observe(side,frame)

    def transcript(self, prefix):
        conn, = analyse(self.capture,65536)['connections']
        tx,rx = conn['directions']
        require(tx['unique_B']==DOSE and tx['origin']=='syn', 'payload')
        origin = DOSE-65536
        base = next(e['ns'] for e in tx['events'] if e['payload_B'] and e['seq']==origin+prefix)
        events = []
        origins = [None,None]
        for side, direction in enumerate((tx,rx)):
            frames = (f for t,s,f in self.capture if s==side)
            for e, frame in zip(direction['events'],frames,strict=True):
                if e['ns']<base:
                    continue
                head = 14+(frame[14]&15)*4
                opts = frame[head+20:head+(frame[head+12]>>4)*4]
                event = dict(ns=e['ns']-base,flags=e['flags'],options=option_kinds(opts))
                # Separate TSval origins per direction, starting at suffix delivery.
                # ACK echo refers to the sender. Do not retain absolute TCP TS.
                while opts and opts[0]:
                    if opts[0] == 8:
                        require(opts[1]==10,'timestamp option')
                        value, echo = struct.unpack_from('!II',opts,2)
                        if origins[side] is None:
                            origins[side] = value
                        event['ts_delta']=(value-origins[side])%2**32
                        if side:
                            event['echo_delta']=(echo-origins[0]+2**31)%2**32-2**31
                        break
                    opts=opts[1 if opts[0]==1 else opts[1]:]
                if side:
                    event.update(ack=e['ack']-origin,dsack=e['dsack'],
                                 sacks=[[l-origin,r-origin] for l,r in e['sack']])
                elif e['payload_B']:
                    event.update(seq=e['seq']-origin,end=e['end']-origin,repeat=e['repeated_B'])
                else:
                    continue
                events.append(event)
        return sorted(events,key=lambda e:e['ns'])


def counters(raw):
    before, after = [dict(zip(COUNTERS, part, strict=True))
                     for part in (raw[:len(COUNTERS)], raw[len(COUNTERS):])]
    return dict(pre=before,post=after,delta={k:after[k]-v for k,v in before.items()})


async def case(guests,pair,current,port,prefix,read_now,timer):
    tx,rx = guests
    link=current[0]=Witness(port)
    args=f'{port} {prefix} {int(read_now)} {int(timer)}\n'.encode()
    rx.stdin.write(args)
    await wait_for(rx,'LISTEN')
    tx.stdin.write(args)
    await aio.gather(wait_for(tx,'DRAIN'),wait_for(rx,'PREFIX'))
    require(link.last_ack==DOSE-65536+prefix,'prefix acknowledgement')
    rx.stdin.write(b'1\n')
    await wait_for(rx,'ARMED')
    link.pending=True
    tx.stdin.write(b'1\n')
    await aio.wait_for(link.covered.wait(),3)
    await aio.sleep(.025)
    rx.stdin.write(b'1\n')
    rxvals = counters(list(map(int,await wait_for(rx,'RX '))))
    tx.stdin.write(b'1\n')
    tr,left,span,*data=map(int,await wait_for(tx,'TX '))
    link.pending=False
    n=len(INFO)
    pre,sent,post = (dict(zip(INFO,data[i*n:i*n+n],strict=True)) for i in range(3))
    txvals=counters(data[3*n:])
    events=link.transcript(prefix)
    for g in guests:
        g.stdin.write(b'1\n')
    await aio.gather(*(wait_for(g,'CLOSED') for g in guests))
    await aio.sleep(.030)
    current[0]=None
    delta = {k:post[k]-pre[k] for k in ('total_retrans','bytes_retrans','dsack_dups',
                                       'total_rto','bytes_acked','data_segs_out')}
    fresh=[(e['seq'],e['end']) for e in events if 'seq' in e and not e['repeat']]
    expected=[(k,min(k+1448,65536)) for k in range(prefix,65536,1448)]
    copies=[e for e in events if e.get('repeat')]
    drops = sum(c['delta'][k] for c in (rxvals,txvals) for k in COUNTERS[-4:])
    exact = (fresh==expected and all(e['repeat']==376 and e['seq']==65160 for e in copies)
             and delta['bytes_acked']==65536-prefix and delta['bytes_retrans']==376*len(copies)
             and delta['total_retrans']==len(copies) and delta['data_segs_out']==len(expected)+len(copies)
             and not drops and pre['mss_B']==post['mss_B']==1448)
    return dict(prefix_B=prefix,reader='immediate' if read_now else 'after_covering_ack',
                timer_snapshot=dict(tr=tr,remaining_user_ticks=left) if timer else None,
                local_snapshot_span_ns=span, tx_socket=dict(pre=pre,sent=sent,post=post,delta=delta),
                tx_guest=txvals,rx_guest=rxvals,negotiated=link.modes,events=events,
                exact=exact,verified_B=DOSE)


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
        for args in PLAN:
            row = await aio.wait_for(case(guests,pair,current,10001+len(rows),*args), 8)
            print(json.dumps(row),file=sys.stderr,flush=True)
            rows.append(row)
        hz, = [int(x[10:]) for x in p['kconfig'].read_text().splitlines() if x.startswith('CONFIG_HZ=')]
        return dict(schema='eth06-qk-native-v1', origin='emulated', fit_allowed=False,
                    pins=pins, rows=rows, hz=hz, source='QK-TCP ARM926 6.12.119',
                    clock='Relay elapsed ns from first suffix data. Snapshot span uses sender guest time only.',
                    scope='TCP_NODELAY, eight paced warmup writes and prefix drain. 376 B separate send. Exact sequence relative to ninth block.',
                    limits='Guest MIBs are global. tr=1 combines RETRANS, REO and LOSS_PROBE. A sampled state cannot date timer expiry.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        print(json.dumps(aio.run(run(Path(sys.argv[1]),Path(tmp))), sort_keys=True, indent=2))
