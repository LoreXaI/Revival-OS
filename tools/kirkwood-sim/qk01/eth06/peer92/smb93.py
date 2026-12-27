# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-TCP reverse, only unprivileged user in a disposable network namespace."""
import csv
import hashlib
import json
import os
from pathlib import Path
import pexpect
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

from ..analysis import require

ROOT=Path(__file__).resolve().parents[8]
LAB=ROOT/'out/lab-results'
HIST=LAB/'eth-06/a/f6-86/smb'
V2=LAB/'sys-01/close/finish-a0/owner90/p4-79-a/services/v2.py'
TRACE=LAB/'sys-01/b/operational-v1/resume-07/worker-efficiency-v1/h3-operational-v2/diagnostic-client-tree/trace-get'
LIB=ROOT/'out/smb-close/client-recovery.VULPjyjn/overlay/usr/lib/x86_64-linux-gnu'
CLIENT=ROOT/'out/smb-physical-size.DGoNy68D/client/usr/bin/smbclient'
PLAN=((8,True),(1,True),(1,False),(8,False))
ZERO='aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def factory(prepared,fd,log):
    cfg=json.loads((prepared/'plan.json').read_text())
    model=cfg['model']
    require(model in ('rtl8139','virtio-net-pci'),'model')
    require(sha(prepared/'zImage')==cfg['kernel'] and sha(CLIENT)==cfg['client'],'inputs')
    require(sha(HIST/'input.sha256')=='3819b0e803243d46f60892838d9f1674c569dbff462b1ec4ad1f4198b66b221f','inventory')
    for line in (HIST/'input.sha256').read_text().splitlines():
        h,f=line.split('  ')
        require(sha(ROOT/f)==h,'pinned service fixture')
    from types import SimpleNamespace
    src=V2.read_text().split('if __name__==')[0]
    src=src[:src.index('    trial=Path')]+'    trial=P\n'+src[src.index("    run('cp',trial"):]
    src=src[:src.index('        self.sh("echo \'10.0.2.2')] + """        self.sh("ip link set lo up && ip link set eth0 up && ip addr add 192.0.2.2/24 dev eth0 && echo 'eth0 192.0.2.2 static' >/run/interface")
""" + src[src.index('    def prepare_data('):]
    src=src[:src.index("        self.sh('revival-nfs-read-write start')")]+src[src.index('    def close('):]
    src=src.replace('10.0.2.15','192.0.2.2').replace('10.0.2.2','192.0.2.1')
    src=src.replace("'144M'","'6G'").replace('mkfs.ext4 -q /dev/md0',
            'mkfs.ext4 -q -E nodiscard,lazy_itable_init=1,lazy_journal_init=1 /dev/md0')
    src=src.replace("str(IN['kernel'])","str(kernel93)").replace("'user,id=lan,restrict=on'+fwd",
            "f'tap,id=lan,fd={fd93},vhost=off'").replace("'rtl8139,netdev=lan,romfile=,id=nic0'",
            "f'{model93},netdev=lan,romfile=,id=nic0,mac=52:54:00:00:01:02'")
    src=src.replace('netdev=lan,file={w}/pcap','netdev=lan,maxlen=128,file={w}/pcap')
    src=src.replace('self.g=pexpect.spawn(', 'self.g=GuestPTY(')
    require('tap,id=lan' in src and 'kernel93' in src and 'GuestPTY(' in src,'network')
    class GuestPTY(pexpect.spawn):
        def _spawnpty(self,args,**kw):
            return super()._spawnpty(args,pass_fds=(fd,),**kw)
    ns=dict(__file__=str(V2),__name__='lab_fixture',GuestPTY=GuestPTY,
            args=SimpleNamespace(static=False,dual=False,hub=False,cold=False),
            fd93=fd,model93=model,kernel93=prepared/'zImage')
    exec(compile(src,str(V2),'exec'),ns)
    ns['log']=log
    return ns,model


def handshake(msg,reply):
    print(msg,flush=True)
    require(sys.stdin.readline().strip()==reply,'observer handshake')


def scheduling(vm):
    result={}
    for task in (Path('/proc')/str(vm.g.pid)/'task').iterdir():
        try:
            result[task.name]=list(map(int,(task/'schedstat').read_text().split()))
        except FileNotFoundError:
            continue
    return result


def edge(vm):
    result={}
    for path in ('net/snmp','net/netstat','net/dev','stat','interrupts','softirqs','meminfo'):
        result[path]=vm.sh('cat /proc/'+path)
    result['features']=vm.sh('ethtool -k eth0',False)
    result['host_cpu']=Path('/proc/stat').read_text().splitlines()[0]
    result['tap']=next(s for s in Path('/proc/net/dev').read_text().splitlines() if 'qk93:' in s)
    result['clock']=time.monotonic_ns()
    return result


def execute(vm,w,output,model,log):
    vm.connect()
    vm.setup()
    vm.prepare_data()
    driver=vm.sh('readlink /sys/class/net/eth0/device/driver')
    require(('8139cp' if model=='rtl8139' else 'virtio_net') in driver,'driver')
    vm.sh('mount -t tmpfs -o size=53m,mode=0755 tmpfs /srv/revival/data/probe && '
          'cd /srv/revival/data/probe && dd if=/dev/zero of=testdata bs=1048576 count=49 2>/dev/null && chmod 644 testdata')
    template='/etc/revival/smb-read-only.conf'
    vm.sh('cp '+template+' /run/control.conf')
    mounted=False
    for i,(cap,one) in enumerate(PLAN,1):
        vm.sh('revival-smb-read-write stop')
        if mounted:
            vm.sh('umount '+template)
            mounted=False
        if cap==1:
            vm.sh("sed '1a\\    smb2 max read = 1048576' /run/control.conf >/run/diagnostic.conf && mount -o bind /run/diagnostic.conf "+template)
            mounted=True
        sig=sha(HIST/f'{cap*1024}.conf')
        vm.sh('sha256sum '+template+" | grep -q '^"+sig+" ' && revival-smb-read-write start")
        require('/usr/sbin/smbd' in vm.sh('for pid in $(pidof smbd); do readlink /proc/$pid/exe; done'),'daemon')
        scratch=w/str(i)
        scratch.mkdir()
        dst=scratch/'file'
        env=dict(os.environ,LD_LIBRARY_PATH=f'{LIB}:{LIB}/samba')
        argv=[TRACE,scratch/'trace.csv',dst,CLIENT,'-s','/dev/null','//192.0.2.2/data',
              '-p','445','--client-protection=encrypt','-A',w/'auth','-E']
        if one:
            argv+=['-b',str(cap<<20)]
        before=edge(vm)
        handshake('ARM 445','READY')
        before['qemu']=scheduling(vm)
        begin=time.monotonic_ns()
        task=subprocess.run(argv+['-c','get probe/testdata '+str(dst)],env=env,capture_output=True,timeout=60,cwd=scratch)
        end=time.monotonic_ns()
        schedule=scheduling(vm)
        time.sleep(.15)
        handshake('STOP','STOPPED')
        require(task.returncode==0,'encrypted client rc '+str(task.returncode))
        after=edge(vm)
        after['qemu']=schedule
        require(dst.stat().st_size==49<<20 and sha(dst)==ZERO,'digest')
        rows=list(csv.DictReader((scratch/'trace.csv').read_text().splitlines()))
        submits=[r for r in rows if r['event']=='submit']
        require(len(submits)==(49 if cap==1 else 7) and all(int(r['cipher_id'])==1 and
                int(r['max_read'])==cap<<20 for r in submits),'negotiation')
        for leaf in ('trace.csv','read-tree.csv'):
            shutil.copyfile(scratch/leaf,output/f'{i:02}-{leaf}')
        (output/f'{i:02}-edges.json').write_text(json.dumps(dict(pre=before,post=after,
             start=begin,end=end,config=sig,sha256=ZERO,model=model,cap_MiB=cap,qd1=one)))
        dst.unlink()
        log('verified',slot=i)
    require(not mounted,'template')
    vm.sh('cmp '+template+' /run/control.conf && rm testdata && cd / && revival-smb-read-write stop && umount /srv/revival/data/probe')
    log('release',restored=True)


def main(prepared,output,fd):
    os.umask(0o077)
    require(os.geteuid()!=0 and {k for i,k in socket.if_nameindex()}=={'lo','qk93'},'isolated')
    os.chdir(ROOT)
    os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin'
    os.environ['LC_ALL']='C'
    os.set_inheritable(fd,True)
    with (output/'log.jsonl').open('x') as out, tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        def log(event,**values):
            print(json.dumps(dict(event=event,**values)),file=out,flush=True)
        w=Path(tmp)
        os.environ['TMPDIR']=tmp
        ns,model=factory(prepared,fd,log)
        root=ns['prep'](w)
        vm=ns['Trial'](w)
        try:
            execute(vm,w,output,model,log)
        finally:
            vm.close()
        ns['R']['check_root'](root,w/'disk')
        shutil.copyfile(w/'pcap',output/'tap.pcap')
        log('closed',kernel=sha(prepared/'zImage'))
    print('DONE',flush=True)


if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    main(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
