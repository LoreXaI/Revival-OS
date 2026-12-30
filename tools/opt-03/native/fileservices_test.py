#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline synthetic filesystem, process probes limited to owned sleep children."""
import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
HERE = Path(__file__).resolve().parent
S = 'run/revival-smb'
N = 'run/revival-nfs-read-only'
WEB = 'usr/sbin/smbd'
RPC = ['rpcbind', 'rpc.mountd']


def put(p, b=b'', mode=0o600):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b if isinstance(b, bytes) else b.encode())
    p.chmod(mode)


@contextmanager
def child(argv0):
    p = sp.Popen([argv0, '180'], executable=shutil.which('sleep'))
    try:
        yield p
    finally:
        if p.poll() is None:
            p.terminate()
        p.wait()


def busybox_probe(bb, p):
    sleep = str(Path(shutil.which('sleep')).resolve())
    results = []
    for argv0 in [sleep, 'fixture-name']:
        with child(argv0) as c:
            pid = p / 'probe.pid'
            put(pid, str(c.pid) + '\n')
            for target in [sleep, 'fixture-name', 'other']:
                cmd = [*bb, 'start-stop-daemon', '-K', '-t', '-q', '-p', pid, '-x', target]
                proc = sp.run(cmd, capture_output=True, timeout=3)
                assert proc.returncode in (0, 1) and not proc.stderr and c.poll() is None
                results.append(proc.returncode)
    assert results == [0, 1, 1, 0, 0, 1], results
    return results


def create(p, pids):
    for base, short in [(S, 'smb'), (N, 'nfs')]:
        put(p / base / 'lock')
        put(p / base / 'recovery-intent', 'read-only\n')
        ro = p / ('usr/sbin/revival-' + short + '-read-only')
        put(ro, mode=0o755)
        ro.with_name(ro.name.replace('only', 'write')).symlink_to(ro.name)
    put(p / 'run/interface', 'eth0 10.1.2.3 dhcp\n')
    put(p / S / 'address', '10.1.2.3\n')
    put(p / N / 'owner', '10.1.2.4 10.1.2.3 read-only\n')
    put(p / 'proc/fs/nfsd/threads', '2\n')
    for pid, proc, name in zip(pids, ['smbd'] + RPC, [S+'/managed.pid', N+'/rpcbind.pid', N+'/rpc.mountd.pid']):
        put(p / name, str(pid) + '\n')
        exe = p / 'usr/sbin' / proc
        put(exe, mode=0o755)
        link = p / 'proc' / str(pid)
        put(link / 'cmdline', str(exe) + '\0-f\0')
        (link / 'exe').symlink_to(exe)


def exercise(p, pids, cmd):
    results = {}

    def check(s, name, expected, replace=''):
        lock = p / (N if s == 'nfs' else S) / 'lock'
        before = lock.stat() if lock.exists() else None
        r = sp.run([*cmd, s] + ([replace] if replace else []), capture_output=True, timeout=3)
        assert not r.returncode and not r.stderr and r.stdout == f'{expected}\n'.encode(), (s, name, r)
        if replace != str(lock.relative_to(p)):
            if before is None:
                assert not lock.exists()
            else:
                after = lock.stat()
                assert (after.st_ino,after.st_mtime_ns) == (before.st_ino,before.st_mtime_ns)
        results[s + '.' + name] = expected

    for svc,base in [('smb', S), ('nfs', N)]:
        check(svc, 'ro', 1)
        intent, owner = p / base / 'recovery-intent', p / N / 'owner'
        put(intent, 'read-write\n')
        if svc == 'nfs':
            check(svc, 'wrong_mode', 0)
            put(owner, '10.1.2.4 10.1.2.3 read-write\n')
        put(p/'run/interface', 'eth1 10.1.2.3 static\n')
        check(svc, 'rw', 1)
        put(owner, '10.1.2.4 10.1.2.3 read-only\n')
        put(intent, 'read-only\n')
        lan = p / 'run/interface'
        for i,b in enumerate(['', 'eth0 10.1.2.5 dhcp\n','eth9 10.1.2.3 dhcp\n',
                              'eth0 10.1.2.3 static','eth0 10.1.2.3 dhcp extra\n',
                              'eth0 10.1.2.3 dhcp\n\n','eth0 10.1.2.3 dhcp\0\n']):
            put(lan,b)
            check(svc,'lan'+str(i),0)
        bound = p/S/'address' if svc=='smb' else owner
        old = bound.read_bytes()
        for i,ip in enumerate(['10.1.02.3','127.0.0.1','169.254.2.3','0.1.2.3','255.1.2.3','::1']):
            put(lan,'eth0 '+ip+' dhcp\n')
            put(bound,old.replace(b'10.1.2.3',ip.encode()))
            check(svc,'bad_address'+str(i),0)
        put(bound,old)
        put(lan,'eth0 10.1.2.3 dhcp\n')
        for i,t in enumerate(['read-write', 'read-only', 'read-only\nused\n', 'x'*150+'\n', 'managed\n']):
            put(intent,t)
            check(svc,'intent'+str(i),0)
        put(intent,'read-only\n')
        other = p/'temp'
        intent.rename(other)
        intent.symlink_to(other)
        check(svc,'intent_symlink',0)
        intent.unlink()
        other.rename(intent)
        for marker in ('network-edit/pending','supervision/maintenance','supervision/shutdown'):
            flag=p/'run'/('revival-'+marker)
            put(flag)
            check(svc,marker,0)
            flag.unlink()
        lock=p/base/'lock'
        with lock.open('w') as active:
            fcntl.flock(active,fcntl.LOCK_EX)
            check(svc,'busy',0)
        lock.unlink()
        check(svc,'missing_lock',0)
        put(lock,'data')
        check(svc,'lock_nonempty',0)
        assert lock.read_bytes()==b'data'
        put(lock)
        for label,target in [('swap_intent',intent), ('swap_lan',lan), ('swap_lock',lock)]:
            put(p/'replaced',target.read_bytes())
            check(svc,label,0,str(target.relative_to(p)))
        wrapper=p/'usr/sbin'/('revival-'+svc+'-read-only')
        wrapper.chmod(0o644)
        check(svc,'wrapper_disabled',0)
        wrapper.chmod(0o755)
        check(svc,'restored',1)

    for i,thread in enumerate(['0\n','-1\n','\n','1','1\n2\n','2x\n','01\n']):
        put(p/'proc/fs/nfsd/threads',thread)
        check('nfs','threads'+str(i),0)
    put(p/'proc/fs/nfsd/threads','2\n')
    for pid,role,name in zip(pids,['smbd']+RPC,[S+'/managed.pid', N+'/rpcbind.pid', N+'/rpc.mountd.pid']):
        svc='smb' if role=='smbd' else 'nfs'
        exe=p/'proc'/str(pid)/'exe'
        app=exe.readlink()
        exe.unlink()
        check(svc,'gone_'+role,0)
        exe.symlink_to(p/'usr/sbin/revival-smb-read-only')
        check(svc,'wrong_'+role,0)
        exe.unlink()
        exe.symlink_to(app)
        put(p/name,'01\n')
        check(svc,'pid_'+role,0)
        put(p/name,str(pid)+'\n')
        if svc=='nfs':
            put(exe.parent/'cmdline',str(app)+'x\0')
            check(svc,'exact_exe_distinct_argv_'+role,1)
            put(exe.parent/'cmdline',str(app)+'\0')
        else:
            for variant in ('s1','cesa'):
                alt=p/'usr/libexec/revival'/('samba-'+variant)/'smbd'
                put(alt,mode=0o755)
                exe.unlink()
                exe.symlink_to(alt)
                check(svc,variant,1)
        check(svc,'final_'+role,1)
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc',default='cc')
    parser.add_argument('--qemu-arm',type=Path)
    parser.add_argument('--arm-root',type=Path)
    parser.add_argument('--busybox',type=Path)
    args=parser.parse_args()
    if args.qemu_arm and not args.arm_root:
        parser.error('pass --arm-root for qemu-arm')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='fileservices_test') as tmp, ExitStack() as stack:
        p=Path(tmp).resolve()
        target=p/'case'
        runner=[args.qemu_arm,'-L',args.arm_root] if args.qemu_arm else []
        sp.run([args.cc,'-std=c11','-D_GNU_SOURCE','-Wall','-Wextra','-Werror','-Os',
                '-DSN_ROOT="'+str(p)+'"','-Wl,--wrap=kill',HERE/'fileservices.c',
                HERE/'fileservices_test.c','-o',target],check=True)
        args0=[stack.enter_context(child('fixture'+str(i))) for i in range(3)]
        pids=[c.pid for c in args0]
        create(p,pids)
        report={'cases':exercise(p,pids,[*runner,target])}
        if args.busybox:
            report['busybox_sha256']=hashlib.sha256(args.busybox.read_bytes()).hexdigest()
            report['ssd_rc']=busybox_probe([*runner,args.busybox],p)
        print(json.dumps(report,indent=2,sort_keys=True))


if __name__ == '__main__':
    main()
