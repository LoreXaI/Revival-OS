# SPDX-License-Identifier: GPL-3.0-or-later
"""Local differential fit of a single functional gate, never touches live Samba."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, os, re, subprocess, sys
HERE=Path.cwd()
SOURCE=Path(__file__).resolve().parents[3]
SOURCES=("usr/sbin/smbd","usr/libexec/revival/samba-cesa/smbd","usr/libexec/revival/samba-s1/smbd")
ROW="   1: 0F02000A:01BD 00000000:0000 0A 00000000:00000000 00:00000000 00000000  0  0  12345 1 0 0 0\n"
ADDR="0F02000A"

def program():
    source=(SOURCE/'buildroot/full-system/discovery/revival-discovery').read_text()
    assert hashlib.sha256(source.encode()).hexdigest()=='d02431794fe95eea921cb266361c5c9c730a41c4c1418b513815737dbeb43afb'
    assert (''.join(source.splitlines(True)[:69])+
            '    /usr/libexec/revival/discovery-smb-listening "$address_hex"\n'+
            ''.join(source.splitlines(True)[84:]))==(HERE/'revival-discovery').read_text()
    text=''.join(source.splitlines(True)[68:85])
    for key in ('/proc/','/run/','/usr/'):
        text=text.replace(key,'.'+key)
    return 'set -eu\naddress_hex="$1"\n'+text+'smb_listening\nexit $?\n'

def fixture(root,case):
    for name in SOURCES+('other',):
        p=root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.touch()
    pid=root/'run/revival-smb/managed.pid'
    pid.parent.mkdir(parents=True)
    pid.write_text('245\n')
    proc=root/'proc/245'
    fds=proc/'fd'
    fds.mkdir(parents=True)
    exe=proc/'exe'
    exe.symlink_to(root/({'stock':SOURCES[0],'cesa':SOURCES[1],'foreign':'other'}.get(case,SOURCES[2])))
    tcp=root/'proc/net/tcp'
    tcp.parent.mkdir()
    tcp.write_text('sl local_address rem_address st\n'+ROW)
    for fd in range(21):
        (fds/str(fd)).symlink_to('socket:[12345]' if fd==9 else 'pipe:[12345]')
    if case=='no_pid':pid.unlink()
    if case=='pid_link':
        pid.rename(pid.parent/'real')
        pid.symlink_to('real')
    if case=='pid_extra':pid.write_text('245 999\n')
    if case=='pid_multi':pid.write_text('245\n999\n')
    if case=='pid_nolf':pid.write_text('245')
    if case=='pid_one':pid.write_text('1\n')
    if case=='pid_missing_process':pid.write_text('246\n')
    if case=='missing_exe':exe.unlink()
    if case=='address':tcp.write_text(ROW.replace(ADDR,'0F02000B'))
    if case=='port':tcp.write_text(ROW.replace('01BD','05A5'))
    if case=='wildcard':tcp.write_text(ROW.replace(ADDR,'00000000'))
    if case=='established':tcp.write_text(ROW.replace(' 0A ',' 01 '))
    if case=='foreign_listener':tcp.write_text(ROW.replace('12345','12346'))
    if case=='both':tcp.write_text(ROW.replace('12345','12346')+ROW)
    if case=='missing_socket':(fds/'9').unlink()
    if case=='missing_other_fd':(fds/'6').unlink()
    if case=='prefix':
        (fds/'9').unlink()
        (fds/'9').symlink_to('socket:[12345]bad')
    if case=='tcp_missing':tcp.unlink()
    if case=='tcp_partial':tcp.write_text(ROW.rstrip())
    if case=='inode_malformed':tcp.write_text(ROW.replace('12345','foo'))
    if case=='large_inode':
        tcp.write_text(ROW.replace('12345','12400000001'))
        (fds/'9').unlink()
        (fds/'9').symlink_to('socket:[12400000001]')
    if case=='early_match':
        (fds/'0').unlink()
        (fds/'0').symlink_to('socket:[12345]')
        (fds/'9').unlink()

def run(qemu,sysroot):
    positives=['stock','cesa','s1','both','early_match','missing_other_fd','large_inode']
    negative=['no_pid','pid_link','pid_extra','pid_nolf','pid_one','pid_missing_process','foreign','missing_exe',
              'address','port','wildcard','established','foreign_listener','missing_socket','prefix','tcp_missing','inode_malformed']
    extra=['pid_multi','tcp_partial']
    commands={'reference':['busybox','sh','check.sh',ADDR],
              'host':[str(HERE/'discovery-smb-listening.host.fixture'),ADDR],
              'arm':[qemu,'-cpu','arm926','-L',sysroot,str(HERE/'discovery-smb-listening.arm.fixture'),ADDR]}
    results={}
    for case in positives+negative+extra:
        with TemporaryDirectory(dir=HERE) as tmp:
            root=Path(tmp)
            fixture(root,case)
            (root/'check.sh').write_text(program())
            stat={}
            for key,cmd in commands.items():
                res=subprocess.run(cmd,cwd=root,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},capture_output=True,timeout=5)
                expect=int(case not in positives and (key!='reference' or case not in extra))
                if res.returncode!=expect: raise ValueError((case,key,res.returncode,expect,res.stderr))
                stat[key]=res.returncode
            results[case]=stat
    print(json.dumps({'cases':results,'same':len(positives+negative),'stricter':extra},sort_keys=True,indent=2))

if __name__=='__main__':run(*sys.argv[1:])
