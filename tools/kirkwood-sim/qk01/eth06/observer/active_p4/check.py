# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual persistent fixture with synthetic time, no physical paths."""
from pathlib import Path
import json
import select
import subprocess
import sys
import tempfile

if not __debug__ or len(sys.argv)<3:
    raise SystemExit('check.py PREPARED [EMU OPTIONS] FIXTURE')
folder = Path(sys.argv[1]).resolve()
tree = folder/'source'
cmd = sys.argv[2:]
sys.path[:0] = [str(folder), str(tree/'health'), str(tree/'listener')]
from decode import decode, diagnostic_decoder
from fixture import args, create_health, locked, digest
from listener_fixture import create_listener


def publish(path, text):
    tmp = path.with_suffix('.next')
    tmp.write_text(text+'\n')
    tmp.chmod(0o644)
    tmp.replace(path)


def exercise(case, verdict, stop):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        create_listener(root)
        create_health(root)
        data = root/'run/revival-storage-health'
        prot = root/'run/revival-storage-protection'
        therm = root/'run/revival-thermal/state'
        tpl = therm.read_text().split('uptime_s=')[0]
        gate = prot/'gate'
        stamps = [3200,3190]
        updates = [0,0]
        consumer = build(diagnostic_decoder) if 'build' in globals() else None
        previous = None
        with locked(root), subprocess.Popen(cmd+args(root), stdin=-1, stdout=-1,
                                           stderr=-1) as proc:
            try:
                for seq in range(1,stop+1):
                    now = 3210+(seq-1)*4
                    publish(root/'proc/uptime', f'{now}.50 25.11')
                    publish(therm,tpl+f'uptime_s={now}')
                    if seq==1 or (seq-1)%8==0 or seq==stop:
                        publish(gate,f'v1 {now} 0 0 0 0 0')
                        rev = 1000+seq
                        block = rev-1 if case=='blocked' and seq==stop else 0
                        publish(prot/'gate-proof',
                                f'v1 {rev} {gate.stat().st_ino} {now} 0 0 0 0 0 {block} 0 0 0 0')
                        for i in range(2):
                            if now-stamps[i]>=210 and case!='missing-renewal':
                                stamps[i]=now
                                updates[i]+=1
                        mode, temp = 'spinning', '38'
                        actual = stamps.copy()
                        if seq==stop:
                            if case=='regression': actual[1]-=1
                            if case=='future': actual[0]=now+1
                            if case=='age-300': actual[0]=stamps[0]=now-300
                            if case=='age-301': actual[1]=now-301
                            if case=='rewrite': temp='39'
                            if case=='warm': temp='49'
                            if case=='new-temp':
                                actual[1]=stamps[1]=now
                                actual[0]=stamps[0]=now
                                temp='39'
                            if case=='hot': temp='50'
                            if case=='missing-temp': temp='-'
                            if case=='invalid-temp': temp='0'
                            if case=='standby': mode='standby'
                            if case=='unknown': mode='unknown'
                            if case=='pending': (prot/'pending').touch()
                            if case=='overflow': (prot/'overflow').touch()
                        rows=[]
                        for i in range(2):
                            key = 81+i
                            stamp = actual[i]
                            diag = stamp - (i==1 and case=='different' and seq==stop)
                            publish(data/f'diagnostic-{i}', f'{key} passed good {diag} yes\n{{}}')
                            rows.append(f'{key} x {mode if i else "spinning"} {stamp} {temp} passed good x x')
                        if seq==stop and case=='foreign':
                            rows.append(f'83 x spinning {now} 38 passed good x x')
                        publish(data/'protection-input',str(now)+'\n'+'\n'.join(rows))
                    proc.stdin.write(f'{seq}\n'.encode())
                    proc.stdin.flush()
                    assert select.select([proc.stdout],[],[],5)[0]
                    line = proc.stdout.readline()
                    assert line.endswith(b'\n') and len(line)<256,(case,seq,line)
                    if consumer:
                        previous,row = consumer(line[:-1],'health',seq,digest(root),baseline,previous)
                        if seq==stop and verdict:
                            assert row['failure']=='remote-storage' and row['storage_veto']['first']['code']==verdict
                        else:
                            assert 'failure' not in row and row['attributes_s']==stamps
                    if seq==stop and verdict:
                        assert decode(line[:-1],seq)['first']['code']==verdict,(case,seq,line)
                    else:
                        assert f' spinning={now},'.encode() in line,(case,seq,line)
                        assert f',300 81,{stamps[0]} 82,{stamps[1]} '.encode() in line
                out,err = proc.communicate(timeout=5)
                assert not out and not err and proc.returncode==int(bool(verdict))
            finally:
                if proc.poll() is None:
                    proc.kill()
    if case=='refresh':
        assert updates==[2,2]
    return dict(renewals=updates, frames=stop,elapsed_s=(stop-1)*4,expected=verdict or 'admitted')


cases=[
    ('refresh',None,136),('age-300',None,1),('age-301','ATTR_STALE',1),
    ('missing-renewal','ATTR_STALE',72),('future','ATTR_TIME',1),
    ('hot','TEMP',1),('missing-temp','TEMP',1),('invalid-temp','TEMP',1),
    ('standby','POWER',2),('unknown','POWER',2),('foreign','UNKNOWN_MEMBER',2),
    ('regression','STAMP_CHANGED',2),('different','DIAG_SAMPLE',2),
    ('warm',None,1),('rewrite','TEMP_CHANGED',2),('new-temp',None,2),
    ('blocked','PROOF_BLOCK',3),('pending','PENDING',2),('overflow','OVERFLOW',2)]
print(json.dumps({name:exercise(name,v,n) for name,v,n in cases},indent=2,sort_keys=True))
