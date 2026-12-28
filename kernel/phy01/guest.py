#!/usr/bin/env python3
"""Isolated guest, host works only on disposable regular files."""
import argparse
import runpy
import shutil
import subprocess as sp
import tempfile
from pathlib import Path
from hashlib import sha256
import os

here=Path(__file__).resolve().parent
fix=runpy.run_path(str(here.parents[1]/'buildroot/full-system/test-raid-startup-qemu.py'))
def main():
    parser=argparse.ArgumentParser()
    for arg in ('images','qemu','kernel','cc','output'):
        parser.add_argument(arg,type=Path)
    mode_args=parser.add_mutually_exclusive_group()
    mode_args.add_argument('--extra',action='store_true')
    mode_args.add_argument('--control',action='store_true')
    mode_args.add_argument('--sched',choices=['native','diag','plus'])
    a=parser.parse_args()
    base=a.output.resolve()
    base.mkdir(mode=0o700)
    mode=a.sched or ('control' if a.control else ('extra' if a.extra else 'diag'))
    for f in (a.images/'rootfs.ext4',a.images/'versatile-pb.dtb',a.qemu,a.cc,a.kernel):
        print(f.name,sha256(f.read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory() as tmp, (base/'console').open('w',buffering=1) as log:
        work=Path(tmp)
        system=fix['make_system'](a.images,work)
        files=work/'tools'
        files.mkdir()
        for src in ('collect','reap' if a.extra else 'fixture'):
            sp.run([a.cc,'-Os','-Wall','-Werror','-static','-s',here/(src+'.c'),'-o',files/src],check=True)
            print(src,sha256((files/src).read_bytes()).hexdigest())
        if a.sched:
            sp.run([a.cc,'-Os','-Wall','-Werror','-static','-s',here/'sched/cost.c','-o',files/'cost'],check=True)
            print('cost',sha256((files/'cost').read_bytes()).hexdigest())
            shutil.copyfile(here/'sched/test.sh',files/'test')
        else:
            shutil.copyfile(here/'guest.sh',files/'test')
        sp.run(['mkfs.ext4','-Fq','-d',files,work/'tools.raw','16M'],check=True)
        sp.run(['mkfs.ext4','-Fq',work/'results.raw','64M'],check=True)
        cmd=['-M','versatilepb','-cpu','arm926','-m','256','-nographic','-no-reboot',
             '-kernel',str(a.kernel),'-dtb',str(a.images/'versatile-pb.dtb'),
             '-drive',f'file={system},if=scsi,format=raw','-audio','none','-netdev','user,id=labnet,restrict=on','-device','rtl8139,netdev=labnet,romfile=',
             '-append','root=/dev/sda1 rootwait ro rootflags=noload console=ttyAMA0,115200',
             '-device','lsi53c895a,id=lab']
        for i,name in enumerate(('member0','member1','tools','results')):
            disk=work/(name+'.raw')
            if i<2:
                fix['mbr_disk'](disk,64<<20,[(0,0,0),(0,0,0),(0xfd,2048,131072-2048)])
            cmd+=['-drive',f'file={disk},id={name},if=none,format=raw'+(',readonly=on' if i==2 else ''),
                  '-device',f'scsi-hd,bus=lab.0,drive={name},serial=PHY01-{i}']
        def check(g):
            fix['shell'](g,'mount -o ro,noload /dev/sdd /mnt')
            if a.extra:
                fix['shell'](g,'/mnt/reap')
            if a.sched:
                fix['shell'](g,'sh -ex /mnt/test '+mode+' proc')
            fix['shell'](g,'sh -ex /mnt/test '+mode)
            fix['shell'](g,'umount /mnt')
        fix['boot'](str(a.qemu),cmd,log,check)
        if not a.control:
            names=['tcp'+str(i) for i in range(1,6)]+['g'+str(i) for i in (1,2,4,8,32,64,127)]
            exports = ['solo'] if a.extra else names+['md','filter','burst']
            if a.sched:
                exports=['cost','native-before','native-after']
                if a.sched!='native':
                    exports+=['check']
            for name in exports:
                target=base/(name+'.bin')
                sp.run(['debugfs','-R','dump /'+target.name+' '+target.name,work/'results.raw'],cwd=base,check=True)
                if target.stat().st_size<64:
                    raise ValueError('incomplete guest export')
if __name__=='__main__':
    os.umask(0o077)
    main()
