#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extract the pinned ETH-06 96 ARM kernel and P1 module calls offline."""
from hashlib import sha256
from pathlib import Path
import os
import re
import struct
import subprocess
import tempfile

PREFIX = os.environ['CC'][:-3]
O = Path(os.environ['O'])
P1 = Path(os.environ['P1'])
ROOT = '/lib/modules/6.12.119-lcd-lab-revival-direct-services/kernel/'
MODS = ('net/sunrpc/sunrpc.ko', 'fs/nfsd/nfsd.ko', 'fs/ext4/ext4.ko')
VMLINUX = O/'vmlinux'


def check(cond, key):
    if not cond:
        raise ValueError(key)


def output(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


def digest(data):
    return sha256(data).hexdigest()


def dis(elf, func):
    s = output(PREFIX+'objdump','-dr','--disassemble='+func,elf).decode()
    s = s.split('<'+func+'>:\n',1)[1]
    return [' '.join(l.split()) for l in s.splitlines() if re.match(r'^\s*[0-9a-f]+:',l)]


def emit(elf, func, fields):
    lines=dis(elf,func)
    print(f'[{elf.name} / {func}]')
    for addr,pattern in fields.items():
        row, = [l for l in lines if l.startswith(addr+':') and re.search(pattern,l)]
        print(row)


def tables():
    nm=output(PREFIX+'nm','-S',VMLINUX).decode()
    sections=output(PREFIX+'objdump','-h',VMLINUX).decode().splitlines()
    elf=VMLINUX.read_bytes()
    def symbol(name):
        addr,size,_,_=next(l.split() for l in nm.splitlines() if l.endswith(' '+name))
        addr,size=int(addr,16),int(size,16)
        for l in sections:
            if not re.match(r'\s*\d+\s+\.',l):
                continue
            fields=l.split()
            n,vma,off=(int(fields[i],16) for i in [2,3,5])
            if vma<=addr and addr+size<=vma+n:
                start=addr-vma+off
                return addr,elf[start:start+size]
        raise ValueError(name)
    for table,func in (('inet_stream_ops','inet_recvmsg'),('tcp_prot','tcp_recvmsg'),
                       ('shmem_file_operations','shmem_file_write_iter')):
        addr,data=symbol(table)
        dest,_=symbol(func)
        word=struct.pack('<I',dest)
        check(data.count(word)==1,table)
        print(f'{table}+0x{data.index(word):x} @ {addr+data.index(word):08x} -> {func} {dest:08x}')
    addr,data=symbol('__memcpy')
    check(addr==0xc0328720 and digest(data)=='3d04ae24c53fe42b5ce257413de40b62db6c205680f47bb34ad22ea10d940834','memcpy')
    print('__memcpy',len(data),digest(data))


def main():
    for path,pin in [(VMLINUX,'e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d'),
                     (P1,'809b8018ee4db24978fd29785d406a3a7aa28e249a14ac40bc869cf8461d8e90')]:
        check(digest(path.read_bytes())==pin,path.name)
        print('vmlinux' if path==VMLINUX else 'P1',pin)
    print('P1',ROOT)
    with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as d:
        for rel in MODS:
            out=Path(d)/Path(rel).name
            output(PREFIX+'strip','-g','-o',out,O/rel)
            data=output('debugfs','-R','cat '+ROOT+rel,P1)
            check(data and data==out.read_bytes(),rel)
            print(rel,'object',digest((O/rel).read_bytes()),'P1 = strip -g',digest(data))
    rpc,nfs,ext=(O/m for m in MODS)
    tables()
    emit(rpc,'svc_tcp_recvfrom',{'10070':'R_ARM_CALL iov_iter_kvec','1007c':'<svc_tcp_sock_recvmsg>',
                                 '101ac':'R_ARM_CALL iov_iter_bvec','101d4':'<svc_tcp_sock_recvmsg>'})
    emit(rpc,'svc_tcp_sock_recvmsg',{'fb50':'R_ARM_CALL sock_recvmsg'})
    emit(VMLINUX,'sock_recvmsg',{'c023f6c4':'<sock_recvmsg_nosec>'})
    emit(VMLINUX,'sock_recvmsg_nosec',{'c023f6a8':'ldr r4, .*#72','c023f6b0':'blx r4'})
    emit(VMLINUX,'inet_recvmsg',{'c02fcc5c':'ldr r5, .*#52','c02fcc60':'blx r5'})
    emit(VMLINUX,'tcp_recvmsg',{'c02cfdd0':'<tcp_recvmsg_locked>'})
    emit(VMLINUX,'tcp_recvmsg_locked',{a:'<skb_copy_datagram_iter>' for a in ('c02cf294','c02cf2c0','c02cf4b8')})
    emit(VMLINUX,'skb_copy_datagram_iter',{'c0253bc4':'<__skb_datagram_iter>','c0253bd0':'0xc0253848'})
    emit(VMLINUX,'__skb_datagram_iter',{'c0253908':'blx ip','c0253a80':'blx ip'})
    emit(VMLINUX,'simple_copy_to_iter',{'c0253860':'<_copy_to_iter>'})
    emit(VMLINUX,'iov_iter_bvec',{'c0177834':'#2'})
    emit(VMLINUX,'iov_iter_kvec',{'c01777bc':'#3'})
    emit(VMLINUX,'_copy_to_iter',{'c017a920':'sub r3, r3, #2','c017a928':'ldrls pc',
           'c017a930':'0xc017a940','c017a934':'0xc017a9f8','c017a998':'<__memcpy>','c017aa30':'<__memcpy>'})
    emit(nfs,'nfsd3_proc_write',{'dc8c':'R_ARM_CALL svc_fill_write_vector','dcbc':'R_ARM_CALL nfsd_write'})
    emit(nfs,'nfsd_write',{'687c':'R_ARM_CALL nfsd_vfs_write'})
    emit(nfs,'nfsd_vfs_write',{'64fc':'R_ARM_CALL iov_iter_kvec','6530':'R_ARM_CALL vfs_iter_write'})
    emit(VMLINUX,'vfs_iter_write',{'c00d539c':'<do_iter_readv_writev>'})
    emit(VMLINUX,'do_iter_readv_writev',{'c00d4e44':'ldrne r3, .*#24','c00d4e4c':'blx r3'})
    reloc=output(PREFIX+'objdump','-r',ext).decode().split('RELOCATION RECORDS FOR [.rodata]:')[1].split('\n\n')[0]
    row,=[l for l in reloc.splitlines() if 'ext4_file_write_iter' in l]
    check(row.split()==['000006d8','R_ARM_ABS32','ext4_file_write_iter'],'ext4')
    check('000006c0 00000084 R ext4_file_operations' in output(PREFIX+'nm','-S',ext).decode(),'fops')
    print('ext4_file_operations+0x18 @ .rodata',' '.join(row.split()))
    emit(ext,'ext4_file_write_iter',{'ed9c':'<ext4_buffered_write_iter>','f124':'<ext4_buffered_write_iter>'})
    emit(ext,'ext4_buffered_write_iter',{'e97c':'R_ARM_CALL generic_perform_write'})
    emit(VMLINUX,'shmem_file_write_iter',{'c008d8b4':'<generic_perform_write>'})
    emit(VMLINUX,'generic_perform_write',{'c007c178':'<copy_page_from_iter_atomic>'})
    emit(VMLINUX,'copy_page_from_iter_atomic',{'c01792c4':'sub r3, r3, #2','c01792cc':'ldrls pc',
           'c01792d4':'0xc01792e4','c01792d8':'0xc017939c','c017933c':'<__memcpy>','c01793d4':'<__memcpy>'})
    emit(VMLINUX,'__memcpy',{'c032872c':'ands ip, r0, #3','c0328730':'pld','c0328738':'ands ip, r1, #3',
           'c032874c':'ands ip, r0, #31','c0328780':'pld.*#124','c0328784':'ldm ',
           'c032878c':'stmia','c032884c':'bic r1, r1, #3',
           'c0328978':'orr .*lsl #16'})


if __name__=='__main__':
    main()
