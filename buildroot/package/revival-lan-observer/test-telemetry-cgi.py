"""Compare the C CGI with the stock wrapper in an unmodified r5 checkout."""
import json
import hashlib
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

CC = os.environ.get('HOST_CC', 'cc')
if len(sys.argv) not in (2,4):
    sys.exit("usage: test-telemetry-cgi.py ORIGINAL_REPO [QEMU_ARM ARM_SYSROOT]")
ROOT = Path(sys.argv[1]).resolve()
if sys.flags.optimize:
    sys.exit("assertions required")
SHELL = ["busybox", "ash"]
if len(sys.argv) == 4:
    root = Path(sys.argv[3]).resolve()
    SHELL = [str(Path(sys.argv[2]).resolve()), "-cpu", "arm926", "-L", str(root),
             str(root/"busybox"), "ash"]
HERE = Path(__file__).resolve().parent

checks = 0
paired = 0

def pinned(path, digest):
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    return path.read_text()

def setup():
    s = (HERE.parents[2] / 'ui/phase4/telemetry.c').read_text()
    for path in ('/run/', '/proc/', '/sys/', '/usr/lib/revival/', '/etc/revival/'):
        s = s.replace('"'+path, '"./'+path[1:])
    # Redirected fixture metadata only. Emulate root-owned files on a non-root host.
    s = s.replace('int main(', 'int entry(').replace('static int sample(void)\n{', '''static int sample(void)
{
    const char *fault = getenv("FAULT");
    if (fault && !strcmp(fault, "stop")) {
        signal(SIGTERM, SIG_IGN);
        for (;;) pause();
    }
    if (fault && !strcmp(fault, "bad")) {
        puts("partial"); fflush(stdout);
        return EXIT_SUCCESS;
    }
    if (fault && !strcmp(fault, "rc")) return EXIT_FAILURE;
''')
    s += '''
#include <sys/resource.h>
uid_t __wrap_getuid(void) { return getenv("RROOT") ? 0 : 1002; }
uid_t __wrap_geteuid(void) { return getenv("EROOT") ? 0 : 1002; }
int __real_fstat(int fd, struct stat *st);
int __real_fstatat(int fd, const char *file, struct stat *st, int flags);
int __wrap_fstat(int fd, struct stat *st) {
    int r = __real_fstat(fd, st);
    if (!r) {
        st->st_uid = (S_ISDIR(st->st_mode) ? getenv("OWNERDIR") : getenv("OWNERFILE")) ? 1 : 0;
        if (S_ISREG(st->st_mode) && getenv("RACE")) ++st->st_ino;
    }
    return r;
}
int __wrap_fstatat(int fd, const char *p, struct stat *st, int flags) {
    if (!strcmp(p,"workload.json") && getenv("NO_WORKLOAD")) abort();
    int r = __real_fstatat(fd,p,st,flags);
    if (!r) st->st_uid = getenv("OWNERFILE") ? 1 : 0;
    return r;
}
int main(int argc, char **argv) {
    int result = entry(argc,argv);
    if (waitpid(-1,NULL,WNOHANG) != -1 || errno != ECHILD) abort();
    for (int i=3;i<256;i++) if (fcntl(i,F_GETFD) != -1) abort();
    return result;
}
'''
    Path('fixture.c').write_text(s)
    sp.run([CC,'-O2','-std=c11','-Wall','-Wextra','-Werror','fixture.c','-o','fixture',
            '-Wl,--wrap=getuid,--wrap=geteuid,--wrap=fstat,--wrap=fstatat'],check=True)
    old = pinned(ROOT/'buildroot/package/revival-lan-observer/telemetry-cgi',
                 'bd75c497624ef914e6086221b4c9ac6bb6b43c7f38d9b2bb5bfe96630ada55d3')
    helper = pinned(ROOT/'buildroot/full-system/storage-events/storage-alert-cache.sh',
                    '222e3d45c699b29430c56d3b525e0ae035dee57abdc26adcaa434fab0efe6222')
    old = old.replace('/usr/libexec/revival-telemetry','./fixture').replace('/bin/busybox timeout','timeout')
    old = old.replace('/run','./run').replace('/usr/lib/revival/', './usr/lib/revival/').replace('/etc/revival/','./etc/revival/')
    old = old.replace('$3==0',f'$3=={os.getuid()}').replace('$(id -u)','1002')
    Path('oracle').write_text(old)
    for p in ('proc','usr/lib/revival','etc/revival'):
        Path(p).mkdir(parents=True)
    Path('usr/lib/revival/storage-alert-cache.sh').write_text(helper.replace('/proc/uptime','./proc/uptime'))
    Path('proc/uptime').write_text('1000.20 330.50\n')

def check(q='',method='GET',match=True,error=0,**kwargs):
    global checks,paired
    env=dict(PATH='/usr/bin:/bin',REQUEST_METHOD=method,QUERY_STRING=q,LC_ALL='C',**kwargs)
    def run(*cmd):
        return sp.run(cmd,env=env,capture_output=True,check=True,timeout=8).stdout
    out=run('./fixture','--cgi')
    if match:
        orig=run('/bin/sh','oracle')
        assert out==orig,(out[:450],orig[:450])
        paired+=1
    head,body=out.split(b'\r\n\r\n')
    doc=json.loads(body)
    if error:
        assert head.startswith(f'Status: {error} '.encode()) and doc=={'error':'Telemetry unavailable'}
    else:
        assert head==b'Content-Type: application/json; charset=utf-8'
        assert doc['runtime']=='native' and doc['schema']==1 and doc['mode']=='read-only'
    checks+=1
    return doc

def check_wrapper():
    script = pinned(HERE/'telemetry-cgi',
                    '0599d8e7b77a8e26dffc5618395c550faff607f8b1501dd70ca0e489625d561b')
    Path('wrapper').write_text(script.replace('/usr/libexec/revival-telemetry','./program'))
    def check(method,want):
        env={'PATH':'/usr/bin:/bin','REQUEST_METHOD':method,'LC_ALL':'C'}
        reply = sp.run([*SHELL,'wrapper'],env=env,capture_output=True,timeout=8,check=True)
        if want:
            error='Status: '+want+'\r\nContent-Type: application/json\r\n\r\n'
            assert reply.stdout==(error+'{"error":"Telemetry unavailable"}\n').encode(),reply
        else:
            assert reply.stdout==sp.check_output(['./fixture','--cgi'],env=env)
    program=Path('program')
    check('POST','405 Method Not Allowed')
    check('GET','503 Service Unavailable')
    program.write_text('#!/bin/sh\nexit 1\n')
    program.chmod(0o644)
    check('GET','503 Service Unavailable')
    program.chmod(0o755)
    check('GET','503 Service Unavailable')
    program.write_text('#!/no/such/interpreter\n')
    check('GET','503 Service Unavailable')
    program.unlink()
    program.symlink_to('fixture')
    check('GET',None)
    print('PASS 6 BusyBox wrapper cases, including missing, mode, rc=1, invalid interpreter and method')

def run():
    setup()
    check_wrapper()
    check(method='POST',error=405)
    for k in ('RROOT','EROOT'):check(match=False,error=503,**{k:'yes'})
    for k in ('rc','bad'):check(match=False,error=503,FAULT=k)
    beginning=time.monotonic()
    check(match=False,error=503,FAULT='stop')
    assert 3.9 <= time.monotonic()-beginning < 6
    assert check()['release'] is None
    d=Path('run/revival-storage-events')
    files = [('storage-health',24576), ('storage-maintenance',16384), ('storage-events',8192),
             ('smart-trends',8192), ('storage-protection',4096), ('storage-maintenance',2048)]
    def cache(n):
        p,limit=files[n]
        return Path('run/revival-'+p)/('workload.json' if limit==2048 else 'status.json')
    for n,(name,limit) in enumerate(files):
        f=cache(n)
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text('{"schema":1,"num":%d}\n'%n)
    check(NO_WORKLOAD='yes')
    assert check('x=workload=1',NO_WORKLOAD='yes')['storage_workload'] is None
    assert check('workload=1')['storage_workload']['num']==5
    for n,(name,limit) in enumerate(files):
        key='storage_workload' if n==5 else name.replace('-','_')
        f=cache(n)
        good=f.read_text()
        exact='{"schema":1,"n":"'+'x'*(limit-19)+'"}'
        assert len(exact)==limit
        f.write_text(exact)
        assert check('workload=1')[key]
        f.write_text(exact+'\n')
        if name=='storage-protection':
            assert check('workload=1',match=False)[key]
        else:
            assert check('workload=1')[key] is None
        f.write_text(good)
    # Synthetic boundary, not a physical configuration. At the producer limits
    # eight mirrored arrays with BBL metadata and their mounted volumes can
    # exceed r5's 4096 bytes. Keep its exact-boundary check, except that only
    # the current reader should now accept 4097 bytes.
    limit=8192
    bbl=dict(status="overlap",affected=3,unknown=0,sectors=[123456789012,987654321012],
             pending=[123456789012,987654321012],flags=[1,2],overlap=123456789012)
    large=dict(schema=1,sample_uptime=200000,mode="warning",reason="raid-bbl-overlap",
               reason_volume=None,shutdown_armed=False,evaluated_generation=123456,
               arrays=[dict(name=f"md{127+i}",level="raid1",state="active-idle",sync_action="idle",missing=0,
                            tolerance_remaining=0,availability="read-write",smart_failed_members=0,bbl=bbl)
                       for i in range(8)],
               volumes=[dict(mountpoint=f"/srv/revival/volumes/00000000-0000-0000-0000-{i:012x}",device=f"md{127+i}",
                             availability="read-write",used_percent=20,space="normal",services=[]) for i in range(8)])
    serialized=json.dumps(large,separators=(',',':'))
    assert 4096<len(serialized)<limit,len(serialized)
    f=cache(4)
    good=f.read_text()
    for size in (len(serialized),limit):
        f.write_text(serialized+"\n"*(size-len(serialized)))
        assert check(match=False)['storage_protection']==large
    f.write_text(f.read_text()+'\n')
    assert check(match=False)['storage_protection'] is None
    f.write_text(good)
    h=cache(0)
    good=h.read_text()
    for bad in ['','{"schema":2,"x":1}','{"schema":1,"x":3','[1]','{}','  '+good]:
        h.write_text(bad)
        assert check()['storage_health'] is None
    h.write_bytes(b'{"schema":1,"x":"\x00"}')
    assert check(match=False)['storage_health'] is None
    h.write_text(good)
    h.chmod(0o664)
    assert check()['storage_health'] is None
    h.chmod(0o644)
    h.parent.chmod(0o775)
    assert check()['storage_health'] is None
    h.parent.chmod(0o755)
    for k in ('OWNERFILE','OWNERDIR','RACE'):
        assert check(match=False,**{k:'1'})['storage_health'] is None
    link=h.with_name('other')
    os.link(h,link)
    assert check()['storage_health'] is None
    h.unlink()
    h.symlink_to(link.name)
    assert check()['storage_health'] is None
    h.unlink()
    os.mkfifo(h)
    assert check()['storage_health'] is None
    h.unlink()
    link.rename(h)
    h.parent.rename('run/displaced')
    h.parent.symlink_to('displaced')
    assert check()['storage_health'] is None
    h.parent.unlink()
    Path('run/displaced').rename(h.parent)
    for label,valid in [('1.91-r5',True),('x'*48,True),('x'*49,False),('a_b',False),('',False)]:
        Path('etc/revival/release').write_text(label+'\n')
        assert check()['release']==(label if valid else None)
    Path('etc/revival/release').write_text('abc')
    assert check()['release'] is None
    tag='ab'*16
    alert=d/'active-alert'
    ack=d/'alert-acknowledged'
    for text,valid in [('670 warning heat 2',True),('669 warning heat 2',False),
                        ('669 error heat 2',True),('0 error smart-failure -',True),
                        ('1001 error heat 1',False),('000 error heat 1',False),
                        ('980 warning unknown 1',False),('990 info space-low 4',True),
                        ('998 error heat 5',False),('999 error heat 0',False)]:
        alert.write_text('v2 '+text+' '+tag+'\n')
        assert bool(check()['storage_alert'])==valid
    valid='v2 775 error raid-degraded - '+tag+'\n'
    for bad in (valid[:-1],valid+'x',valid+'\n',valid.replace('v2','v1'),valid.replace(tag,tag.upper())):
        alert.write_text(bad)
        assert check()['storage_alert'] is None
    alert.write_text(valid)
    ack.write_text(tag)
    assert check()['storage_alert']['acknowledged'] is False
    ack.write_text(('0'*32+'\n')*31+tag+'\n')
    assert check()['storage_alert']==dict(id=tag,code='raid-degraded',severity='error',bay=None,acknowledged=True)
    # Extend the pinned historical comparisons with the current shell reader.
    helper = (HERE.parents[1]/'full-system/storage-events/storage-alert-cache.sh').read_text()
    Path('usr/lib/revival/storage-alert-cache.sh').write_text(helper.replace('/proc/uptime','./proc/uptime'))
    for code in ('raid-bbl', 'raid-bbl-unknown', 'raid-bbl-overlap', 'raid-bbl-cleared', 'raid-bbl-extra'):
        alert.write_text(valid.replace('raid-degraded', code))
        expected = None if code.endswith(('cleared','extra')) else dict(
            id=tag,code=code,severity='error',bay=None,acknowledged=True)
        assert check()['storage_alert']==expected
    alert.write_text(valid)
    Path('usr/lib/revival/storage-alert-cache.sh').unlink()
    assert check()['storage_alert'] is None
    print(f'PASS {checks} CGI cases, {paired} shell-equivalence byte comparisons, child/FD check per case')

if __name__=='__main__':
    os.umask(0o022)
    with tempfile.TemporaryDirectory() as name:
        os.chdir(name)
        try:
            run()
        finally:
            os.chdir(HERE)
