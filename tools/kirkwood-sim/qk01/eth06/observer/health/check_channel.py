"""Public synthetic wire check. Optional two original decoder files, by digest."""
import hashlib
from pathlib import Path
import runpy
import select
import subprocess as sp
import sys
import tempfile
from fixture import args, create_health, locked, digest, MD
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'listener'))
from listener_fixture import create_listener
if not __debug__ or len(sys.argv) not in (2,4):
    raise SystemExit('usage: check_channel.py HOST_FIXTURE_ELF [DECODER ADAPTER]')
legacy=None
if len(sys.argv)==4:
    originals=[]
    for path,pin in zip(sys.argv[2:],['9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996',
                                    '8d8d622eb4817c6225cfb1554335d76804c3d0a7d3f78743ae3e9b45262309ed'],strict=True):
        assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==pin
        originals.append(runpy.run_path(path))
    legacy,adapter=originals
with tempfile.TemporaryDirectory(dir=HERE) as name:
    root=Path(name)
    create_listener(root)
    create_health(root)
    key=digest(root)
    command=[sys.argv[1]]+args(root)
    def stream(fault=None):
        trace=root/'trace'
        previous=None
        if legacy:
            anchors={}
            receive=adapter['decoder'](legacy['decode'],anchors)
            baseline=legacy['Sample'].parse('3209.00,10,0,0,0','irq')
        proc=sp.Popen(['strace','-qq','-f','-e','trace=clone,clone3,fork,vfork,execve,execveat','-o',str(trace),*command],
                      stdin=sp.PIPE,stdout=sp.PIPE)
        try:
            for seq in range(1,3):
                up=3210+(seq-1)*4
                (root/'proc/uptime').write_text(f'{up}.50 25.11\n')
                unhandled=int(seq==2 and fault=='unhandled-one-observed')
                (root/'proc/irq/30/spurious').write_text(f'count 0\nunhandled {unhandled}\nlast_unhandled 0 ms\n')
                uuid='changed' if seq==2 and fault=='identity-mismatch' else 'md-test'
                (root/MD/'uuid').write_text(uuid+'\n')
                proc.stdin.write(f'{seq}\n'.encode())
                proc.stdin.flush()
                assert select.select([proc.stdout],[],[],4)[0]
                msg=proc.stdout.readline(257)
                assert len(msg)<=256 and msg.endswith(b'\n')
                f=msg.decode('ascii').split()
                if seq==1:assert f.pop(0)=='a=407,1000'
                assert f[0]==str(seq) and len(f[1])==64 and (f[1]==key)==(uuid=='md-test')
                assert f[2:]==[f'passed,good,{up-3200}',f'passed,good,{up-3190}',f'obs={up}.50,-,0,{unhandled},0']
                if legacy:
                    previous,event=receive(msg[:-1],'health',seq,key,baseline,previous)
                    assert event.get('failure')==(None if seq==1 else fault),event
                    assert anchors=={'health':(407,1000)}
            proc.stdin.close()
            assert proc.wait(timeout=4)==0 and not proc.stdout.read()
        finally:
            if proc.poll() is None:proc.kill()
            proc.wait()
            proc.stdout.close()
            proc.stdin.close()
        lines=trace.read_text().splitlines()
        assert len(lines)==1 and 'execve(' in lines[0]
    with locked(root):
        stream()
        stream('identity-mismatch')
        stream('unhandled-one-observed')
print('3 streams x 2 replies, no process creation after initial exec, host decoder '+('verified' if legacy else 'not loaded'))
