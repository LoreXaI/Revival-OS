"""Two QK-01 ARM guests. No host IP endpoint, forwarding, TAP or shared clock."""
import asyncio as aio
from contextlib import AsyncExitStack
import json
from pathlib import Path
import socket
import time
import sys
import inputs
from .link import Conditioner, summary

FIELDS = ('port mss_start mss_end elapsed_ns body_ns max_lag_ns syscalls retrans '
          'retrans_B data_segs_out dsack_dups global_loss_probes ooo rtt_us rto_us rx_packets rx_dropped rx_errors rx_missed rx_fifo').split()


async def wait_for(guest, token):
    while True:
        raw = await aio.wait_for(guest.stdout.readline(), 60)
        if not raw:
            raise RuntimeError('guest quit')
        line = raw.decode(errors='replace').strip()
        if 'FAILED' in line or 'Kernel panic' in line:
            raise RuntimeError(line)
        if line.startswith(token):
            return line.split()[1:]
        if line:
            print(line,file=sys.stderr)


def command(p, disk, fd, side):
    return [p['qemu'], '-M','versatilepb','-cpu','arm926','-smp','1','-m','256',
            '-nographic','-no-reboot','-audio','none','-monitor','none',
            '-kernel',p['kernel'],'-dtb',disk/'seed.dtb',
            '-drive',f'file={disk}/disk.ext4,if=scsi,format=raw,snapshot=on',
            '-append','console=ttyAMA0,115200 root=/dev/sda rootwait ro rootflags=noload init=/init panic=-1',
            '-netdev',f'dgram,id=lab,local.type=fd,local.str={fd}',
            '-device',f'rtl8139,netdev=lab,romfile=,mac=52:54:00:00:01:0{side+1}']


async def relay(pair, side, state, queue):
    loop = aio.get_running_loop()
    while True:
        frame = await loop.sock_recv(pair[side],65536)
        if not 14 <= len(frame) < 65536:
            raise ValueError('frame')
        now = time.monotonic_ns()
        state['frames'].append((now,side,frame))
        link=state.get('link')
        due=link.when(now,side,frame) if link else now
        if due is not None:
            if link:
                link.pending+=1
            await queue.put((frame, due, link))


async def forward(sock, queue):
    loop = aio.get_running_loop()
    while True:
        frame,due,link=await queue.get()
        wait=due-time.monotonic_ns()
        if wait>0:
            await aio.sleep(wait/1e9)
        await loop.sock_sendall(sock,frame)
        if link:
            link.pending-=1
            link.max_error=max(link.max_error,time.monotonic_ns()-due)


async def run(lab, disk, plan):
    p = {k:lab/v for k,v in inputs.LAB.items()}
    async with AsyncExitStack() as stack:
        guests, pair = [], []
        state = dict(frames=[])
        for side in range(2):
            left, right = socket.socketpair(type=socket.SOCK_DGRAM)
            with right:
                guest = await aio.create_subprocess_exec(*command(p,disk,right.fileno(),side),
                    pass_fds=(right.fileno(),),stdin=aio.subprocess.PIPE,stdout=aio.subprocess.PIPE,
                    stderr=aio.subprocess.STDOUT)
            guests.append(guest)
            stack.push_async_callback(guest.wait)
            stack.callback(lambda g=guest: g.kill() if g.returncode is None else None)
            left.setblocking(False)
            pair.append(left)
            stack.callback(left.close)
        tasks=[]
        for side in range(2):
            queue=aio.Queue(1024)
            tasks.extend([aio.create_task(relay(pair,side,state,queue)),
                          aio.create_task(forward(pair[1-side],queue))])
        for task in tasks:
            stack.callback(task.cancel)
        for side,g in enumerate(guests):
            await wait_for(g,'INIT')
            g.stdin.write(f'{side}\n'.encode())
            await wait_for(g,'READY')
        for i,case in enumerate(plan):
            port=10001+i
            source=case['source']
            link=Conditioner(case)
            state.update(case=case,frames=[],link=link)
            for tx in (0,1):
                g=guests[source if tx else 1-source]
                args=[tx,port,case['size'],case['count'],case['rate'],case['writes'],
                      int(case.get('load_side')==(source if tx else 1-source)),case.get('pause_ms',0)]
                g.stdin.write((' '.join(map(str,args))+'\n').encode())
                if not tx:
                    await wait_for(g,'LISTEN')
            values=await aio.gather(*(wait_for(g,'RESULT ') for g in guests))
            result=[dict(zip(FIELDS,map(int,row),strict=True)) for row in values]
            await aio.sleep(.1)
            for task in tasks:
                if task.done():
                    task.result()
            if link.pending or any(r.pop('port')!=port for r in result):
                raise ValueError('incomplete')
            trace=summary(case,state['frames'],result)
            print(json.dumps(dict(case=case,results=result,trace=trace,
                                  link=link.metrics(),frames=len(state['frames']))),flush=True)


if __name__=='__main__':
    aio.run(run(Path(sys.argv[1]),Path(sys.argv[2]),json.loads(Path(sys.argv[3]).read_bytes())))
