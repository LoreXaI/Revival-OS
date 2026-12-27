# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-TCP with a real, unprivileged Linux sender on a disposable private TAP."""
import asyncio as aio
from contextlib import AsyncExitStack
import fcntl
import json
import os
from pathlib import Path
import socket
import struct
import sys
from time import monotonic_ns

from ..analysis import require
from ..f6_native import Witness, counters, DOSE, command, wait_for

# Fixed controls repeated in the same order. Only the last delays ACK delivery.
CASES = ((5792, False, 0), (5792, True, 0), (65160, True, 0), (5792, False, 18000000))
BLOCK = bytes(((i*73+11) ^ (i >> 8)) & 255 for i in range(65536))


def info(sock):
    raw = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 256)
    fields = dict(mss_B=16, unacked=24, srtt_us=68, cwnd=80, total_retrans=100,
                  notsent_B=144, data_segs_out=156, dsack_dups=216)
    data = {k:struct.unpack_from('<I',raw,n)[0] for k,n in fields.items()}
    for key, off in [('bytes_retrans',208),('bytes_acked',120)]:
        data[key] = struct.unpack_from('<Q',raw,off)[0]
    return dict(data, total_rto=struct.unpack_from('<H',raw,240)[0], ca=raw[1],
                ns=monotonic_ns(), raw_hex=raw.hex())


def header(frame, side, ns):
    head = 14+(frame[14]&15)*4
    seq, ack, size, flags, win = struct.unpack_from('!IIBBH',frame,head+4)
    hlen = (size>>4)*4
    return dict(ns=ns,kind=1 if side else 2,seq=seq,ack=ack,win=win,flags=flags,
                length=int.from_bytes(frame[16:18],'big')-head+14-hlen,
                opts=frame[head+20:head+hlen].hex())


class Relay:
    def __init__(self, fd, sock):
        self.fd, self.sock = fd, sock
        self.link = self.error = None
        self.queue = []
        self.hold_ns = self.until = 0

    def send(self, frame):
        require(os.write(self.fd,frame)==len(frame),'tap short write')

    def flush(self):
        try:
            for frame in self.queue:
                self.send(frame)
            self.queue.clear()
            self.released_ns = monotonic_ns()
        except Exception as exc:
            self.error = exc

    def move(self, side):
        try:
            frame = self.sock.recv(65536) if side else os.read(self.fd,65536)
            require(0 < len(frame) <= 1518,'frame size')
            link = self.link
            if link:
                n = len(link.capture)
                link.observe(side,frame)
                if side and self.hold_ns and n<len(link.capture) and link.pending:
                    if not self.until:
                        self.until = monotonic_ns()+self.hold_ns
                        aio.get_running_loop().call_later(self.hold_ns/1e9,self.flush)
                    if monotonic_ns()<self.until or self.queue:
                        self.queue.append(frame)
                        return
            if side:
                self.send(frame)
            else:
                require(self.sock.send(frame)==len(frame),'QEMU short write')
        except Exception as exc:
            self.error = exc


def control(request, expected):
    print(request,flush=True)
    require(sys.stdin.readline().strip()==expected,'observer handshake')


async def case(rx,relay,port,prefix,read_now,delay):
    loop = aio.get_running_loop()
    on = 10005 <= port <= 10008
    link = relay.link = Witness(port)
    relay.hold_ns, relay.until, relay.released_ns = delay,0,0
    rx.stdin.write(f'{port} {prefix} {int(read_now)} 0\n'.encode())
    await wait_for(rx,'LISTEN')
    if on:
        control(f'ARM {port}','READY')
    with socket.socket() as sock:
        sock.setblocking(False)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        await loop.sock_connect(sock,('192.0.2.2',port))
        local, client = sock.getsockname()
        require(local=='192.0.2.1','source')
        start=monotonic_ns()
        for i in range(9):
            await aio.sleep(max(0,(start+15625000*i-monotonic_ns())/1e9))
            await loop.sock_sendall(sock,BLOCK if i<8 else BLOCK[:prefix])
        await wait_for(rx,'PREFIX')
        while (link.last_ack != DOSE-65536+prefix or
               fcntl.ioctl(sock,0x5411,bytes(4)) != bytes(4)):
            await aio.sleep(.0005)
        rx.stdin.write(b'1\n')
        await wait_for(rx,'ARMED')
        pre = info(sock)
        link.pending=True
        if prefix<65160:
            require(sock.send(BLOCK[prefix:65160])==65160-prefix,'suffix')
        require(sock.send(BLOCK[65160:])==376,'tail')
        sent = info(sock)
        await aio.wait_for(link.covered.wait(),3)
        await aio.sleep(.025)
        rx.stdin.write(b'1\n')
        rxvals = counters(list(map(int,await wait_for(rx,'RX '))))
        post = info(sock)
        link.pending=False
        require(not relay.queue and not relay.error,'relay fault')
        transcript = link.transcript(prefix)
        rx.stdin.write(b'1\n')
        await wait_for(rx,'CLOSED')
    await aio.sleep(.050)
    if on:
        control('STOP','STOPPED')
    relay.link=None
    require(not relay.error and post['bytes_acked']-pre['bytes_acked']==65536-prefix,'ACK')
    tap = [header(frame,side,t) for t,side,frame in link.capture]
    require(pre['mss_B']==post['mss_B']==1448 and
            not any(rxvals['delta'][k] for k in rxvals['delta'] if k.startswith('rx_')), 'MSS or drop')
    return dict(port=port,client=client,on=on,prefix=prefix,immediate=read_now,
                hold_ns=delay,release_ns=relay.released_ns,due_ns=relay.until,
                start_ns=start,origin=link.seq0,pre=pre,sent=sent,post=post,
                rx=rxvals,verified_B=DOSE,tap=tap,transcript=transcript)


async def run(disk,output):
    os.umask(0o077)
    require(os.geteuid()!=0 and {name for _,name in socket.if_nameindex()}=={'lo','qk92'},
            'unprivileged isolated lab only')
    data=json.loads((disk/'prepared.json').read_text())
    p={k:Path(v) for k,v in data['p'].items()}
    loop=aio.get_running_loop()
    async with AsyncExitStack() as stack:
        fd=os.open('/dev/net/tun',os.O_RDWR|os.O_NONBLOCK|os.O_CLOEXEC)
        stack.callback(os.close,fd)
        fcntl.ioctl(fd,0x400454ca,struct.pack('16sH',b'qk92',0x1002))
        left,right=socket.socketpair(type=socket.SOCK_DGRAM)
        stack.callback(left.close)
        for s in (left,right):
            s.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,1024*1024)
        left.setblocking(False)
        with right:
            rx=await aio.create_subprocess_exec(*command(p,disk,right.fileno(),1),
                pass_fds=(right.fileno(),),stdin=aio.subprocess.PIPE,stdout=aio.subprocess.PIPE,
                stderr=aio.subprocess.STDOUT)
        stack.push_async_callback(rx.wait)
        stack.callback(lambda: rx.kill() if rx.returncode is None else None)
        relay=Relay(fd,left)
        for side,source in enumerate((fd,left)):
            loop.add_reader(source,relay.move,side)
            stack.callback(loop.remove_reader,source)
        await wait_for(rx,'INIT')
        rx.stdin.write(b'1\n')
        await wait_for(rx,'READY')
        for i,scenario in enumerate(CASES*3):
            port=10001+i
            row=await aio.wait_for(case(rx,relay,port,*scenario),15)
            with (output/f'tap-{port}.json').open('x') as out:
                json.dump(row,out,sort_keys=True)
    print('DONE',flush=True)


if __name__=='__main__':
    aio.run(run(*map(Path,sys.argv[1:])))
