"""Synthetic fixture runner: python3 -B check_health.py [QEMU OPTIONS] ABSOLUTE_FIXTURE_ELF"""
from contextlib import contextmanager
from pathlib import Path
import fcntl, os, select, subprocess, sys, tempfile
from hashlib import sha256
from fixture import args, create_health, locked, digest, MD, THERM, PROTECTION, SERVICE, CHECKPOINT
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'listener'))
from listener_fixture import create_listener, tcp
if not __debug__ or len(sys.argv)<2:
    raise SystemExit('Need non-optimized Python and a fixture executable')
here=Path(__file__).resolve().parent
tested=0
def expect(reply,rc=0,request=b'1\n',arguments=None):
    global tested
    cmd=sys.argv[1:]+(args(root) if arguments is None else arguments)
    q=subprocess.run(cmd,capture_output=True,timeout=10,input=request)
    assert (q.returncode,q.stdout,q.stderr)==(rc,reply,b''),(q.returncode,q.stdout,q.stderr)
    tested+=1
def ok(i):
    return prefix(i)+f'{i} {digest(root)} standby=3210,3205,30 81,3200 82,1410 obs=3210.50,-,0,0,0\n'.encode()
def prefix(i):
    return b'a=407,1000 ' if i==1 else b''
def fail(stage,i=1):
    return prefix(i)+f'{i} fail={stage},1\n'.encode()
@contextmanager
def change(key,value):
    p=root/key
    existed=p.is_file()
    old=p.read_bytes() if existed else None
    mode=p.stat().st_mode&0o777 if existed else None
    if value is None:
        p.unlink()
    else:
        p.write_bytes(value)
    try:yield
    finally:
        if existed:
            p.write_bytes(old)
            p.chmod(mode)
        else:p.unlink()
def pair(change_stage,patch,second):
    global tested
    proc=subprocess.Popen(sys.argv[1:]+args(root),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        proc.stdin.write(b'1\n')
        proc.stdin.flush()
        assert select.select([proc.stdout],[],[],10)[0]
        assert proc.stdout.readline()==ok(1)
        with patch:
            reply,err=proc.communicate(b'2\n',timeout=10)
        assert not err and reply==second and proc.returncode==int(change_stage!='ok'),change_stage
        tested+=1
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait()
        for f in [proc.stdout,proc.stderr,proc.stdin]:f.close()
with tempfile.TemporaryDirectory(dir=here) as name:
    root=Path(name)
    create_listener(root)
    create_health(root)
    store='run/revival-storage-health/'
    inp=store+'protection-input'
    d0=store+'diagnostic-0'
    d1=store+'diagnostic-1'
    pub=b'3205\n81 x standby - - passed good x x\n82 x standby - - passed good x x\n'
    diag=b'81 passed good 3200 yes\n{}\n'
    (root/inp).write_bytes(pub)
    (root/d0).write_bytes(diag)
    (root/d1).write_bytes(b'82 passed good 1410 yes\n{}\n')
    expect(fail('thermal-maintenance'),1)
    with locked(root) as locks:
        expect(ok(1)+ok(2),request=b'1\n2\n')
        with change(THERM+'/state',b'REVIVAL_THERMAL_CHECK observed full-write=submitted sensor=ok mC=54999 uptime_s=3195\n'):
            expect(ok(1))
        cfg=args(root)
        cfg[2]='full-only'
        expect(b'',2,arguments=cfg)
        for marker in ('pending','overflow'):
            key='run/revival-storage-protection/'+marker
            pair('storage',change(key,b'queued'),fail('storage',2))
            with change(key,b''):
                expect(fail('storage'),1)
            path=root/key
            path.symlink_to('not-present')
            try:expect(fail('storage'),1)
            finally:path.unlink()
            expect(ok(1))
        pair('storage',change(PROTECTION,b'storage-protection fixture\n'),fail('storage',2))
        for script,stage in [(PROTECTION,'storage'),(SERVICE,'thermal-maintenance'),(CHECKPOINT,'thermal-maintenance')]:
            path=root/script
            mode=path.stat().st_mode&0o777
            path.chmod(0o600)
            try:expect(fail(stage),1)
            finally:path.chmod(mode)
            with change(script,None):expect(fail(stage),1)
            pair(stage,change(script,b'wrong version'),fail(stage,2))
        for key,bad,stage in [
            ('run/revival-storage-protection/gate',b'v1 2879 0 0 0 0 0\n','storage'),
            ('run/revival-storage-protection/gate',b'v1 3210 0 0 1 0 0\n','storage'),
            ('proc/mounts',b'/dev/md0 /srv/revival/data ext4 ro,nodev 0 0\n','storage'),
            (MD+'/degraded',None,'storage'),(MD+'/mismatch_cnt',b'1\n','storage'),
            (MD+'/sync_action',b'repair\n','storage'),(MD+'/raid_disks',b'2\n2\n','storage'),
            ('sys/fs/ext4/md0/errors_count',b'1\n','storage'),
            ('proc/tty/driver/serial',b'1: mmio:0xf1012000\n','thermal-maintenance'),
            ('dev/ttyS1',None,'thermal-maintenance'),
            ('bin/setsid',None,'thermal-maintenance'),
            (THERM+'/threshold',b'35000\n','thermal-maintenance'),
            (THERM+'/state',b'REVIVAL_THERMAL_CHECK pending stopped\n','thermal-maintenance'),
            (THERM+'/stop',b'','thermal-maintenance'),
            ('run/revival-storage-maintenance/active',b'','thermal-maintenance'),
            ('var/lib/revival-state/storage-maintenance-journal/active',b'','thermal-maintenance'),
            ('run/revival-storage-maintenance/status.json',b'{"status":"idle","volumes":[{"status":"running"}]}\n','thermal-maintenance'),
            ('run/revival-smb/managed.pid',b'999\n','listener'),
            ('proc/12345/maps',b'\n','listener'),
            ('proc/net/tcp6',(root/'proc/net/tcp6').read_bytes()+tcp(state='01',width=32).encode(),'clients'),
            ('sys/kernel/notes',b'fixture\0\n','kernel'),
            ('sys/class/net/eth0/carrier',b'0\n','carrier'),
            (MD+'/rd0/state',b'faulty\n','storage'),
            ('run/revival-storage-health/protection-input',b'3205\n81 x spinning 1410 x passed good x x\n82 x spinning 3190 x passed good x x\n','storage'),
            ('run/revival-supervision/shutdown',b'','storage'),
            ('var/lib/revival-state/storage-layout-integrity-pending',b'','storage'),
            ('sys/block/md0/diskseq',b'\0\n','identity'),
            (MD+'/uuid',None,'identity'),
            ('proc/irq/30/spurious',b'count 0\nunhandled 0\nlast_unhandled 0 s\n','spurious'),
        ]:
            with change(key,bad):expect(fail(stage),1,request=b'1\n2\n')
        for f in locks:
            fcntl.flock(f,fcntl.LOCK_UN)
            expect(fail('thermal-maintenance'),1)
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for link,stage,target in [
              ('sys/block/md0/slaves/disk0','identity','../md/rd1/block'),
              ('proc/2061/fd/25','listener','socket:[999]'),
              ('proc/12345/fd/25','listener','socket:[999]'),
              ('proc/2061/exe','listener','/run/example'),
              ('proc/12345/exe','listener','/run/example')]:
            p=root/link
            dest=os.readlink(p)
            p.unlink()
            p.symlink_to(target)
            try:expect(fail(stage),1)
            finally:
                p.unlink()
                p.symlink_to(dest)
        for text in (b'1',b'2\n',b'\n',b'1\x00\n',b'01\n',b'1.0\n',b'1\r\n'):
            expect(b'',2,text)
        expect(ok(1),2,b'1\n1\n')
        expect(b'',2,arguments=['health',str(root),'unknown',*args(root)[3:]])
        with change('.health-fixture',None):expect(b'',1)
        with change('proc/407/stat',b'407 (health) S 1\n'):expect(b'',1)
        pair('carrier',change('sys/class/net/eth0/carrier',b'0\n'),fail('carrier',2))
        pair('thermal-maintenance',change(THERM+'/stop',b''),fail('thermal-maintenance',2))
        pair('kernel',change('sys/kernel/notes',b'another\n'),fail('kernel',2))
        pair('ok',change('proc/irq/30/spurious',b'count 17\nunhandled 1\nlast_unhandled 2 ms\n'),
             ok(2).replace(b',-,0,0,0\n',b',-,17,1,2\n'))
        with change(MD+'/uuid',b'different\n'):
            expect(ok(1).replace(digest(root).encode(),
                   sha256(('boot-test\n80\ndifferent\n'+str(root/MD/'rd0/block')+'\n81\n'+str(root/MD/'rd1/block')+'\n82').encode()).hexdigest().encode()))
        # No active SMART age on this profile. Prove the inclusive cache
        # boundary at 1800 s and that an older cache is still identified.
        for age in (1799,1800,1801,3210):
            stamp=str(3210-age).encode()
            with change(d1,b'82 passed good '+stamp+b' yes\n{}\n'):
                expect(ok(1).replace(b'82,1410',b'82,'+stamp))
        with change(d0,diag[:diag.index(b'\n')+1]):
            expect(ok(1))  # The historical oracle reads only the first line.
        with change(d0,diag[:-3]+b'{' + b'x'*65536 + b'}\n'):
            expect(ok(1))
        with change(d0,diag.replace(b'3200',b'2880')), change(inp,pub.replace(b'3205',b'2880')):
            expect(ok(1).replace(b'3205',b'2880').replace(b'3200',b'2880'))
        for key,bad in [
            (inp,None), (d0,None), (d1,None), (d1,diag), (d0,b''),
            (d0,diag.replace(b'yes',b'no')), (d0,diag.replace(b'good',b'unknown')),
            (d0,diag.replace(b'passed',b'failed')), (d0,diag.replace(b'3200',b'03200')),
            (d0,diag.replace(b'3200',b'3206')), (d0,diag.replace(b'81',b'081')),
            (d0,diag.replace(b'yes',b'yes x')), (d0,diag.replace(b'yes',b'yes\x00')),
            (d0,diag.splitlines()[0]), (d0,b'x'*129+b'\n'), (d0,diag.replace(b'\n',b'\r\n')),
            (inp,pub.replace(b'3205',b'3211')), (inp,pub.replace(b'3205',b'2879')),
            (inp,pub.replace(b'81 ',b'82 ')), (inp,pub.split(b'82 ')[0]),
            (inp,pub+pub.splitlines(keepends=True)[1]),
            (inp,pub.replace(b'standby',b'spinning',1)), (inp,pub.replace(b'standby',b'unknown',1)),
            (inp,pub.replace(b'- -',b'3199 -')), (inp,pub.replace(b'- -',b'- 31')),
            (inp,pub.replace(b'good',b'critical',1)), (inp,pub.replace(b'passed',b'failed',1)),
            (MD+'/rd1/diskseq',b'81\n'), (MD+'/rd1/diskseq',b'0\n'),
        ]:
            with change(key,bad):expect(fail('storage'),1,request=b'1\n2\n')
        for key in [inp,d0,d1,store]:
            path=root/key
            old=path.with_name(path.name+'-old')
            path.rename(old)
            path.symlink_to(old.name)
            try:expect(fail('storage'),1)
            finally:
                path.unlink()
                old.rename(path)
        pair('storage',change(d0,diag.replace(b'3200',b'3201')),fail('storage',2))
        pair('storage',change(inp,pub.replace(b'3205',b'3204')),fail('storage',2))
        pair('storage',change('proc/uptime',b'3209.50 25.11\n'),fail('storage',2))
        pair('ok',change(inp,pub.replace(b'3205',b'3206')),ok(2).replace(b'3205',b'3206'))
print(f'standby health PASS {tested} cases on synthetic data')
