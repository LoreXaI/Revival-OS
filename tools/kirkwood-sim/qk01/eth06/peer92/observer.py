#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""One short-lived observer on the qualified test PC. IPv4, one client SYN, no payload."""
import argparse
import ctypes
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import select
import socket
import sys
import time

# Derivation in btf_offsets.py. Never apply offsets from a different kernel.
BTF = 'cdb40b0932f69219012f6fcc36e6d0226eeb219106543517c79826b6eec4702c'
OBJECT = None
RECORD = 96
CAPACITY = 16 << 20


def emit(**info):
    print(json.dumps(info, sort_keys=True), flush=True)


def ip(text):
    addr = ipaddress.IPv4Address(text)
    if not addr.is_private or addr.is_loopback or addr.is_multicast or addr.is_unspecified:
        raise ValueError('private test network only')
    return int.from_bytes(addr.packed, 'little')


def run():
    from base64 import b64decode
    import zlib
    parser = argparse.ArgumentParser()
    parser.add_argument('interface', choices=['eno1', 'qk92'])
    parser.add_argument('local', type=ip)
    parser.add_argument('remote', type=ip)
    parser.add_argument('port', type=int)

    args = parser.parse_args()
    tap = args.interface == 'qk92'
    if tap and (args.local != ip('192.0.2.1') or args.remote != ip('192.0.2.2')
                or args.port not in range(10005,10009)):
        raise ValueError('guest scope')
    if (args.local == args.remote or not 1 <= args.port <= 65535
            or sys.byteorder != 'little' or not sys.flags.isolated
            or hashlib.sha256(Path('/sys/kernel/btf/vmlinux').read_bytes()).hexdigest() != BTF
            or not tap and Path('/sys/class/net/eno1/device/driver').resolve().name != 'igb'
            or not tap and Path('/sys/class/net/eno1/mtu').read_text().strip() != '1500'):
        raise ValueError('host, BTF, port or address')
    index = socket.if_nametoindex(args.interface)
    if not OBJECT:
        raise ValueError('use pack.py with offline compiled object')
    image=zlib.decompress(b64decode(OBJECT,validate=True))
    cfg=(ctypes.c_uint * 5)(index,args.local,args.remote,args.port,os.stat('/proc/self/ns/net').st_ino)
    data = bytearray()
    invalid = 0

    def append(_, ptr, size):
        nonlocal invalid
        if size != RECORD or len(data)+size > CAPACITY:
            invalid += 1
        else:
            data.extend(ctypes.string_at(ptr,size))
        return 0

    Ptr, Int, Str, Size = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_size_t
    callback_type=ctypes.CFUNCTYPE(Int,Ptr,Ptr,Size)
    callback=callback_type(append)
    lib=ctypes.CDLL('libbpf.so.1',use_errno=True)

    def bind(name, result, *args):
        f=getattr(lib,name)
        f.argtypes=args
        f.restype=result
        return f

    def check(value, step):
        if not value or value >= 2**64-4095:
            raise OSError(ctypes.get_errno(),step)
        return value

    open_mem=bind('bpf_object__open_mem',Ptr,Ptr,Size,Ptr)
    close_obj=bind('bpf_object__close',None,Ptr)
    load=bind('bpf_object__load',Int,Ptr)
    map_fd=bind('bpf_object__find_map_fd_by_name',Int,Ptr,Str)
    update=bind('bpf_map_update_elem',Int,Int,Ptr,Ptr,ctypes.c_uint64)
    lookup=bind('bpf_map_lookup_elem',Int,Int,Ptr,Ptr)
    prog_next=bind('bpf_object__next_program',Ptr,Ptr,Ptr)
    section=bind('bpf_program__section_name',Str,Ptr)
    attach=bind('bpf_program__attach',Ptr,Ptr)
    destroy=bind('bpf_link__destroy',Int,Ptr)
    new_ring=bind('ring_buffer__new',Ptr,Int,callback_type,Ptr,Ptr)
    consume=bind('ring_buffer__consume',Int,Ptr)
    free=bind('ring_buffer__free',None,Ptr)
    owner=check(open_mem(image,len(image),None),'open')
    ring=None
    links=[]
    try:
        if load(owner):
            raise OSError(ctypes.get_errno(),'bpf_prog_load')
        fds={k:map_fd(owner,k.encode()) for k in ('meta','config','peer','counts')}
        key=ctypes.c_uint(0)
        if min(fds.values())<0 or update(fds['config'],ctypes.byref(key),cfg,0):
            raise OSError(ctypes.get_errno(),'map')
        ring=check(new_ring(fds['meta'],callback,None,None),'ring')
        programs={}
        prog=None
        while (prog:=prog_next(owner,prog)):
            name=section(prog).decode('ascii')
            if name in programs:
                raise ValueError('duplicate section')
            programs[name]=prog
        packet={'raw_tp/netif_receive_skb_entry' if tap else 'raw_tp/napi_gro_receive_entry',
                'raw_tp/net_dev_start_xmit'}
        timers={'raw_tp/tcp_retransmit_skb'} | {k+'/'+f for k in ('fentry','fexit')
                    for f in ('tcp_schedule_loss_probe','tcp_send_loss_probe')}
        if set(programs)!=packet|timers and (tap or set(programs)!=packet):
            raise ValueError('hook scope')
        hooks=[]
        for name,prog in programs.items():
            links.append(check(attach(prog),'attach '+name))
            prefix,fn=name.split('/')
            hooks.append({'raw_tp':'','fentry':'kfunc__','fexit':'kretfunc__'}[prefix]+fn)
        start=time.monotonic_ns()
        emit(state='READY',monotonic_ns=start,hooks=hooks,record_size=RECORD,
             schema='eth06-peer92-v1',ram_B=CAPACITY,filter='one outbound SYN',
             loader='libbpf',sections=list(programs))
        ready=select.select([0],[],[],90)[0]
        msg=os.read(0,16) if ready else None
        reason={None:'timeout',b'':'eof',b'STOP\n':'stop'}.get(msg,'invalid')
        while links:
            if destroy(links.pop()):
                raise OSError('detach')
        end=time.monotonic_ns()
        if consume(ring)<0:
            raise OSError('ring consume')
        counts=(ctypes.c_uint64*9)()
        if lookup(fds['counts'],ctypes.byref(key),counts):
            raise OSError('counter map')
        totals=dict(zip('seen lost bad nonlinear fragment other rx tx timer'.split(),counts,strict=True))
        number=ctypes.c_uint(0)
        lookup_rc=lookup(fds['peer'],ctypes.byref(key),ctypes.byref(number))
        if lookup_rc and ctypes.get_errno()!=2:
            raise OSError('peer map')
        port=None if lookup_rc else number.value
    finally:
        while links:
            destroy(links.pop())
        if ring:
            free(ring)
        close_obj(owner)
    emit(state='STOPPED', reason=reason, monotonic_ns=end, start_ns=start,
         tuple_bound=port is not None, client_port=port, counters=totals, invalid=invalid,
         drop_count=totals['lost']+invalid, bytes=len(data),
         sha256=hashlib.sha256(data).hexdigest())
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    return int(reason != 'stop' or totals['lost'] or invalid or totals['bad']
               or totals['seen']*RECORD != len(data))


if __name__ == '__main__':
    sys.exit(run())
