#!/usr/bin/env python3
"""Compare only the observed no-op prefixes of the two recovery wrappers."""
from pathlib import Path
import contextlib
import fcntl
import json
import os
import subprocess as sp
import sys
import tempfile

base = Path(sys.argv[1]).resolve()/'buildroot'
cmd = [str(Path(x).resolve()) if x!='-cpu' and x!='arm926' else x for x in sys.argv[2:]]
assert cmd and __debug__ and os.getuid()!=0
os.umask(0o077)
source = (base/'full-system/revival-smb-read-only').read_text()
s1 = source[:source.index('if [ -r /usr/lib/revival/service-recovery.sh ]')]
s1 += source[source.index('owned_pid() {'):source.index('running_mode() {')]
s1 += source[source.index('        owned_pid >/dev/null && exit 3'):]
s1 = s1[:s1.index('        recovery_claim')]+'exit 75\n'
s1 = s1.replace('runtime=/run/revival-smb','runtime=smb').replace('"/proc/$pid/exe"','"mock-proc/$pid/exe"')
source = (base/'package/revival-lan-observer/S55revival-observer').read_text()
s2 = source[:source.index('if [ -r /usr/lib/revival/service-recovery.sh ]')]
s2 += source[source.index('running() {'):source.index('            recovery_claim managed')]
s2 += '            exit 75\n        fi\n        ;;\nesac\n'
s2 = s2.replace('runtime=/run/revival-observer-service','runtime=observer')
assert 'recovery_claim' not in s1+s2 and '/proc/' not in s2 and 'stop_owned' not in s1

@contextlib.contextmanager
def lock(path):
    with path.open('r') as f:
        fcntl.flock(f, fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root/'synthetic-only').touch()
    (root/'mock-proc/407').mkdir(parents=True)
    exe = root/'mock-proc/407/exe'
    names = {'observer':'S55revival-observer','smb':'revival-smb-read-write'}
    modes = {'observer':'managed','smb':'read-write'}
    for service, code, paths in [('smb',s1,['lock']),('observer',s2,['worker.lock','manage.lock'])]:
        runtime = root/service
        runtime.mkdir(0o700)
        for key in paths:
            (runtime/key).touch(0o600)
        (runtime/'recovery-intent').write_text(modes[service]+'\n')
        (root/names[service]).write_text(code.replace('"$(id -u)" = 0','"$(id -u)" = '+str(os.getuid())))
    output = {}
    def check(service, label, expected, oracle=None):
        def run(args):
            return sp.run(args, cwd=root, capture_output=True, timeout=3).returncode
        rc = run(cmd+[service,modes[service]])
        assert rc == expected, (label,rc)
        row = dict(c=rc)
        if oracle is not None:
            v = run(['busybox','sh',names[service],'recover'])
            assert v == oracle, (label,v,oracle)
            assert rc!=3 or v==3
            row['oracle_prefix']=v
        output[label] = row
    pid=root/'smb/managed.pid'
    pid.write_text('407\n')
    for backend,name in [('stock','/usr/sbin/smbd'),('cesa','/usr/libexec/revival/samba-cesa/smbd'),('s1','/usr/libexec/revival/samba-s1/smbd'),('wrong','/other/smbd')]:
        exe.unlink(missing_ok=True)
        exe.symlink_to(name)
        code = 75 if backend=='wrong' else 3
        check('smb',backend,code,code)
    exe.unlink()
    check('smb','gone',75,75)
    exe.symlink_to('/usr/sbin/smbd')
    for body, label in [('0\n','zero'),('1\n','init'),('407x\n','suffix'),('407\n407\n','two')]:
        pid.write_text(body)
        check('smb',label,75,3 if label=='two' else 75)
    pid.write_text('407\n')
    with lock(root/'smb/lock'):
        check('smb','smb-busy',75,1)
    pid.rename(root/'smb/other')
    pid.symlink_to('other')
    check('smb','symlink',75,3)
    worker = root/'observer/worker.lock'
    check('observer','worker-free',75,75)
    with lock(worker):
        check('observer','busy',3,3)
        with lock(root/'observer/manage.lock'):
            check('observer','manager-busy',75)
        intent = root/'observer/recovery-intent'
        intent.write_text('read-only\n')
        check('observer','mode',75,3)
        intent.write_text('managed\n')
        intent.chmod(0o644)
        check('observer','perms',75,3)
        intent.unlink()
        check('observer','disarmed',75,3)
    worker.unlink()
    check('observer','worker-absent',75)
    print(json.dumps(output,indent=2,sort_keys=True))
