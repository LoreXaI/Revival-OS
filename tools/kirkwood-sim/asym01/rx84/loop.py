#!/usr/bin/env python3
"""Offline IPv4 loopback only. No configuration or access to a NAS."""
import argparse
import hashlib
import json
from pathlib import Path
import select
import socket
import struct
import subprocess as sp
import sys
import time

BLOCK = 65536
ORDER = "full copy trunc splice splice trunc copy full base scan scan base".split()


def need(cond, message):
    if not cond:
        raise ValueError(message)


def pattern():
    x = 0x45106
    buf = bytearray(BLOCK)
    for pos in range(0, BLOCK, 4):
        x ^= (x << 13) & 0xffffffff
        x ^= x >> 17
        x ^= (x << 5) & 0xffffffff
        struct.pack_into('!I', buf, pos, x)
    return buf


def trial(cmd, mode, mib, fault=''):
    # Connect before starting the timer. Write only after the child's signal.
    buf = pattern()
    with socket.socket() as listen, socket.socket() as source:
        listen.bind(('127.0.0.1',0))
        listen.listen(1)
        source.settimeout(8)
        source.connect(listen.getsockname())
        with listen.accept()[0] as stream:
            fd = stream.fileno()
            argv = [sys.executable,'-c',
                    'import os,sys; f=int(sys.argv[1]); os.dup2(f,3); '
                    'os.set_inheritable(3,True); os.execv(sys.argv[2],sys.argv[2:])',
                    str(fd), *cmd, mode, str(mib)]
            if fault=='pending':
                source.sendall(b'x')
            with sp.Popen(argv,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,
                          pass_fds=(fd,),bufsize=0) as child:
                stream.close()
                try:
                    need(select.select([child.stdout],[],[],8)[0], 'start timeout')
                    line = child.stdout.readline()
                    if fault!='pending':
                        need(line==b'ARMED\n', f'{mode} before start {line!r}')
                    if mode not in ('base','scan') and fault!='pending':
                        begin = time.monotonic_ns()
                        for i in range(1,16*mib+1):
                            struct.pack_into('!I',buf,0,i)
                            struct.pack_into('!I',buf,BLOCK-4,i^0xffffffff)
                            if i==16*mib and fault=='corrupt':
                                buf[12345] ^= 1
                            source.sendall(buf[:-1] if i==16*mib and fault=='short' else buf)
                        if fault=='extra':
                            source.sendall(b'x')
                        source.shutdown(socket.SHUT_WR)
                        elapsed = time.monotonic_ns()-begin
                    else:
                        elapsed = 0
                    # Keep stdin open through the control poll and drain output.
                    need(select.select([child.stdout],[],[],15)[0], 'body timeout')
                    raw = child.stdout.readline()
                    rc = child.wait(timeout=4)
                    err = child.stderr.read()
                    if fault:
                        need(rc==2 and not raw and err.startswith(b'VETO '), (fault,err))
                        return fault
                    need(not rc and not err, (mode,rc,err))
                    r = json.loads(raw)
                    need(r['mode']==mode and r['mib']==mib and
                         r['verified']==(mode=='full'), 'mode')
                    need(len(r['gaps_ns'])==16*mib-1 and r['cpu_ns']>0, 'clock')
                    if mode not in ('base','scan'):
                        need(r['reads']>=16*mib and 0<r['first_ns']<=r['elapsed_ns'], 'dose')
                    if mode=='splice':
                        need(r['drains']>=r['reads'] and r['pipe_B']>0, 'splice')
                    r['sender_ns']=elapsed
                    return r
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('elf',type=Path)
    parser.add_argument('--qemu',type=Path)
    parser.add_argument('--mib',type=int,choices=(1,16,256),default=16)
    a = parser.parse_args()
    cmd = ([str(a.qemu.resolve()),'-cpu','arm926'] if a.qemu else [])+[str(a.elf.resolve())]
    tests = [trial(cmd,'full',1,f) for f in ('pending','short','extra','corrupt')]
    rows = [trial(cmd,mode,a.mib) for mode in ORDER]
    if not a.qemu:
        need(all(r['changed_B']==0 for r in rows), 'MSG_TRUNC writes')
    print(json.dumps(dict(elf=hashlib.sha256(a.elf.read_bytes()).hexdigest(),
                          platform='qemu-user-arm926' if a.qemu else 'host',
                          tests=tests,rows=rows), sort_keys=True))


if __name__ == '__main__':
    main()
