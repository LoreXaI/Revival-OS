#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""OPT-04. Isolated ARM user-mode replay on a regular file. No ATA device."""
import argparse
from hashlib import sha256, file_digest
import json
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time

IMAGE = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
QEMU = 'fb33bdb2d95dcbe87c958c98edba56ff3370fac56b9d9555d1c7c09ca60e130c'
SMART = '/usr/sbin/smartctl'
DB = '/usr/share/smartmontools/drivedb.h'
EMPTY = '/etc/empty'
DEFAULT = '/etc/default.h'
FILES = [SMART, DB, '/lib/ld-linux.so.3', '/lib/libm.so.6', '/lib/libgcc_s.so.1',
         '/lib/libc.so.6', '/usr/lib/libstdc++.so.6.0.32']
OPTIONS = {'original':[], 'plus':['-B','+'+EMPTY], 'empty':['-B',EMPTY],
           'default':['-B',DEFAULT], 'builtin':[]}
EXPECTED = {'original':[DB], 'plus':[EMPTY, DB], 'empty':[EMPTY], 'default':[DEFAULT],
            'builtin':[], 'version':[]}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    check(path.is_file(), 'regular input required')
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def prepare(root, image, emu):
    check(digest(image)==IMAGE and digest(emu)==QEMU, 'wrong p1 or qemu-arm')
    shutil.copyfile(emu, root/'qemu-arm')
    (root/'qemu-arm').chmod(0o500)
    for name in FILES:
        to = root/name[1:]
        to.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(['debugfs','-R',f'dump {name} {to}',image],check=True,capture_output=True)
        check(to.is_file() and to.stat().st_size>0, 'missing '+name)
    (root/'usr/lib/libstdc++.so.6').symlink_to('libstdc++.so.6.0.32')
    (root/SMART[1:]).chmod(0o500)
    (root/'etc').mkdir()
    (root/EMPTY[1:]).touch()
    db = (root/DB[1:]).read_bytes()
    check(db.count(b'  { "DEFAULT",')==1, 'ambiguous defaults')
    start = db.index(b'  { "DEFAULT",')
    end = db.index(b'\n  },\n',start)+len(b'\n  },\n')
    entry = db[start:end]
    check(sha256(entry).hexdigest()=='480b7f4a97911156bd67ae09726c41557f0d779265ee0fd4e2e15c97deb21a6f',
          'wrong DEFAULT entry')
    (root/DEFAULT[1:]).write_bytes(entry)
    with (root/'disk').open('xb') as f:
        f.truncate(1024*1024)
    check((root/'disk').is_file() and not (root/'dev').exists(), 'invalid sandbox')
    return {name:digest(root/name[1:]) for name in FILES+[DEFAULT, '/disk']}


def invoke(root, name, witness, records, label):
    # No host paths in the guest. The synthetic namespace even omits /proc and /dev.
    cmd = ['bwrap','--unshare-user','--unshare-all','--disable-userns','--die-with-parent',
           '--new-session','--cap-drop','ALL','--clearenv','--ro-bind',str(root),'/']
    if name=='builtin':
        cmd += ['--tmpfs','/usr/share/smartmontools','--remount-ro','/usr/share/smartmontools']
    cmd += ['--chdir','/','--','/qemu-arm','-cpu','arm926','-L','/']
    if witness:
        cmd += ['-strace']
    else:
        cmd = ['strace','-qq','-f','-ttt','-e','trace=openat,close']+cmd
    cmd += [SMART]
    if name=='version':
        cmd += ['--version']
    else:
        cmd += OPTIONS[name]+['-d','sat,16','-n','standby,90,91','/disk']
    start = time.monotonic_ns()
    run = subprocess.run(cmd, input=b'', capture_output=True, timeout=10,
                         env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    elapsed = (time.monotonic_ns()-start)//1000
    if records:
        (records/(label+'.out')).write_bytes(run.stdout)
        (records/(label+'.trace')).write_bytes(run.stderr)
    check(run.returncode==(0 if name=='version' else 90), 'unexpected exit '+name)
    check(run.stdout.startswith(b'smartctl 7.4 2023-08-01 r5530 [armv5tel-linux-'), 'unexpected build')
    if name!='version':
        check(run.stdout.endswith(b'Device is in SLEEP mode, exit(90)\n'), 'unexpected synthetic result')
        check((b'Warning:' in run.stdout)==(name=='empty'), 'warning')
    return elapsed,run.stdout,run.stderr.decode()


def witness(trace, name):
    lines = trace.splitlines()
    check(not any('"/dev/' in l for l in lines), 'device path')
    opens = [(i,re.search(r'openat\(AT_FDCWD,"([^"]+)"',l).group(1))
             for i,l in enumerate(lines) if 'openat(AT_FDCWD,"' in l and ' = 3' in l]
    dbs = [x for x in opens if x[1] in (EMPTY,DEFAULT,DB)]
    check([path for _,path in dbs]==EXPECTED[name], 'database order')
    counts = {}
    for at,path in dbs:
        end = next(i for i in range(at+1,len(lines)) if 'close(3) = 0' in lines[i])
        size = sum(int(l.split(' = ')[1]) for l in lines[at+1:end] if 'read(3,' in l)
        check(size=={DB:242321,EMPTY:0,DEFAULT:2970}[path], 'database bytes')
        counts[path]=size
    disks = [i for i,path in opens if path=='/disk']
    ios = [(i,line) for i,line in enumerate(lines) if ' ioctl(' in line]
    if name=='version':
        check(not disks and not ios,'version I/O')
    else:
        check(len(disks)==1 and len(ios)==3 and 'O_RDONLY' in lines[disks[0]],'synthetic target')
        check(all(i<disks[0] for i,_ in dbs) and all(
            i>disks[0] and 'ioctl(3,0x2285,' in line and 'errno=25 ' in line for i,line in ios),
            'SG_IO order or result')
    return dict(database_bytes=counts, sg_io_enotty=len(ios), exit_status=0 if name=='version' else 90)


def timing(trace, name):
    # Host openat and close entry timestamps, separate invocation without QEMU -strace.
    events=[]
    for line in trace.splitlines():
        match = re.match(r'^\[pid\s+(\d+)\]\s+(\d+)\.(\d{6}) (.*)$',line)
        if match:
            pid,s,f,op=match.groups()
            events.append((pid,int(s)*1000000+int(f),op))
    def opening(path):
        result=[(pid,ns) for pid,ns,op in events if op.startswith(f'openat(AT_FDCWD, "{path}", O_RDONLY')]
        check(len(result)==1, 'openat '+path)
        return result[0]
    pid,start=opening(SMART)
    disk,stop=opening('/disk')
    check(pid==disk and start<stop, 'guest timing')
    previous=start
    spans={}
    for path in EXPECTED[name]:
        task,opened=opening(path)
        closed=next(ns for p,ns,op in events if p==pid and ns>=opened and op.startswith('close(3)'))
        check(task==pid and previous<=opened<=closed<=stop,'DB timing')
        spans[path]=closed-opened
        previous=closed
    return dict(to_target_us=stop-start, database_open_to_close_us=spans)


def replay(root, records):
    result = {}
    for name in ['version',*OPTIONS]:
        _,out,trace=invoke(root,name,True,records,'witness-'+name)
        if name=='original':
            ref=out
        elif name not in ('version','empty'):
            check(out==ref, 'output changed')
        result[name]=witness(trace,name)
    samples=[]
    for n in range(6):
        order=list(OPTIONS)
        if n%2:
            order.reverse()
        for name in order:
            elapsed,out,trace=invoke(root,name,False,records,f'{n}-{name}')
            if name!='empty':
                check(out==ref, 'traced output changed')
            samples.append(dict(round=n,profile=name,elapsed_us=elapsed,**timing(trace,name)))
    medians={}
    for name in OPTIONS:
        rows=[s for s in samples if s['profile']==name]
        medians[name]=dict(to_target_us=statistics.median(s['to_target_us'] for s in rows),
                           database_us=statistics.median(sum(s['database_open_to_close_us'].values()) for s in rows))
    return dict(observed=result, rounds=samples, medians=medians)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('p1',type=Path)
    parser.add_argument('qemu_arm',type=Path)
    parser.add_argument('--records',type=Path,help='new private directory for raw stdout and traces')
    args=parser.parse_args()
    if args.records:
        args.records.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix='opt04-smart-') as tmp:
        root=Path(tmp)
        files=prepare(root,args.p1,args.qemu_arm)
        report=replay(root,args.records)
        check(digest(root/'disk')==files['/disk'],'file changed')
    print(json.dumps(dict(schema='opt04-startup-1',p1=IMAGE,emu=QEMU,sha256=files,**report),indent=2,sort_keys=True))


if __name__=='__main__':
    main()
