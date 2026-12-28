"""Private host-only functional test. No production transport, credentials or NAS paths."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from fixture import BLOCK, DOSE, fixture

HERE=Path(__file__).resolve().parent
EXPECTED="ed20bb07afae0eb24c543d6231a475f502ac679b98472b6f884cc11cf120d44d"
RO=os.O_RDONLY|os.O_NOFOLLOW|os.O_NOATIME
assert __debug__ and re.fullmatch(r'v[0-9]+', sys.argv[1])
os.umask(0o077)
out=HERE/sys.argv[1]
assert out.resolve()==out
assert not (out/'results.json').exists()
qemu=os.environ["QEMU"]
suite={"fixture_sha256":EXPECTED,"host_functional_only":True,"arms":{}}
with tempfile.TemporaryDirectory(dir=out) as name:
    work=Path(name)
    path,digest=fixture(work)
    assert digest==EXPECTED
    baseline=path.stat()
    identity=[str(baseline.st_dev),str(baseline.st_ino)]
    for target in ['host','arm']:
        summary={'veto':{},'series':{}}
        suite['arms'][target]=summary
        def invoke(label, arm='N', cache='warm', *, expect=None, patharg=path,
                   flags=RO, ident=None, offset=0, fault=None, trace=False, pipe=True):
            fd=os.open(patharg,flags)
            assert fd==3
            if offset: os.lseek(fd,offset,0)
            prefix=[qemu,'-cpu','arm926'] if target=='arm' else []
            if trace:
                prefix+=['-strace'] if target=='arm' else ['strace','-qq','-s','1']
            exe=out/(('fault-' if fault else 'reader-')+target)
            cmd=prefix+[exe,arm,cache,*(identity if ident is None else ident)]
            try:
                result=subprocess.run(cmd,pass_fds=(fd,),stdout=subprocess.PIPE if pipe else subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=12,
                    env={'PATH':'/usr/bin:/bin','LC_ALL':'C','FAULT':fault or ''})
            finally:
                os.close(fd)
            if not pipe:
                assert result.returncode==3
                summary['veto'][label]='channel'
                return
            assert len(result.stdout)<=4096 and result.stdout.count(b'\n')==1,(label,result)
            report=json.loads(result.stdout)
            assert report['schema']=='phy01-read-v1'
            if expect:
                assert result.returncode==2 and report['ok'] is False and report['stage']==expect,(label,result)
                assert report['close_rc']==(-1 if fault=='close' else 0)
                summary['veto'][label]=report
                return report
            assert result.returncode==0 and report['ok'] and report['arm']==arm,(label,result)
            assert report['pre_pages']==(0 if cache=='cold' else 32768)
            assert report['verified_B']==DOSE
            assert 0<report['start_ns']<report['last_ns']<=report['closed_ns']
            dt=report['step_ns']
            assert len(dt)==128 and min(dt)>0 and sum(dt)==report['last_ns']-report['start_ns']
            assert report['cpu_ns']>0
            if trace:
                text=result.stderr.decode()
                assert len(re.findall(r'\bread\(3,',text))==1024
                assert len(re.findall(r'\bclose\(3\)',text))==1
                assert len(re.findall(r'\bwrite\(1,',text))==1
                assert len(re.findall(r'\bwrite\(',text))==1
                assert len(re.findall(r'\b(?:arm_fadvise64_64|fadvise64)\(3,',text))==int(arm=='S')
                assert not re.search(r'\b(?:mount|reboot|open|openat|ftruncate|pwrite64|sendto|socket|connect|unlink|fsync)\(',text)
                summary.setdefault('trace',{})[arm]=dict(read=1024,close=1,write_pipe=1,advice=int(arm=='S'))
            else:
                assert not result.stderr
            return report
        def warm():
            with os.fdopen(os.open(path,RO),'rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==EXPECTED
        def cold():
            with os.fdopen(os.open(path,RO),'rb') as f:
                # Local disposable synthetic file only. Never in the reader.
                os.posix_fadvise(f.fileno(),0,0,os.POSIX_FADV_DONTNEED)
        warm()
        for arm in 'NS': invoke('trace',arm,trace=True)
        for cache in ['warm','cold']:
            rows=summary['series'][cache]=[]
            for arm in 'NNNSSN':
                if cache=='cold': cold()
                rows.append(invoke('positive',arm,cache))
        warm()
        after=path.stat()
        assert all(getattr(baseline,k)==getattr(after,k) for k in (
            'st_mode','st_dev','st_ino','st_atime_ns','st_mtime_ns','st_ctime_ns','st_size','st_blocks'))
        summary['immutable']=True
        invoke('untrusted-channel',pipe=False)
        invoke('unknown-arm','D',expect='args')
        invoke('invalid-cache',cache='mixed',expect='args')
        invoke('bad-number',ident=['1x',identity[1]],expect='args')
        invoke('wrong-device',ident=[str(baseline.st_dev+1),identity[1]],expect='identity')
        invoke('wrong-inode',ident=[identity[0],str(baseline.st_ino+1)],expect='identity')
        invoke('writable',flags=RO|os.O_RDWR,expect='flags')
        invoke('atime',flags=RO&~os.O_NOATIME,expect='flags')
        invoke('follow',flags=RO&~os.O_NOFOLLOW,expect='flags')
        invoke('seek',offset=1,expect='offset')
        invoke('cache',cache='cold',expect='cache')
        extra=work/'extra'
        extra.hardlink_to(path)
        invoke('hardlink',expect='fixture')
        extra.unlink()
        path.chmod(0o640)
        invoke('mode',expect='fixture')
        path.chmod(0o600)
        for fault,stage in [('readerr','read'),('short','read'),('before','mincore-before'),
                            ('after','mincore-after'),('hint','advice'),('changed','changed'),('close','close')]:
            invoke(fault,'S',fault=fault,expect=stage)
        extra.touch(exist_ok=False)
        s=extra.stat()
        args=[str(s.st_dev),str(s.st_ino)]
        invoke('wrong-size',patharg=extra,ident=args,expect='fixture')
        with extra.open('r+b') as f:
            f.truncate(DOSE)
        invoke('sparse',patharg=extra,ident=args,expect='fixture')
        extra.unlink()
        with path.open('r+b') as f:
            f.seek(BLOCK)
            backup=f.read(1)
            f.seek(BLOCK)
            f.write(b'\xff')
        assert invoke('bad-data',expect='content')['verified_B']==BLOCK
        with path.open('r+b') as f:
            f.seek(BLOCK)
            f.write(backup)
            f.flush()
            os.fsync(f.fileno())
        warm()
        baseline=path.stat()
        print(target,'A/A+ABBA x2, veto',len(summary['veto']),summary['trace'])
with (out/'results.json').open('x') as f:
    json.dump(suite,f,sort_keys=True,indent=2)
    f.write('\n')
