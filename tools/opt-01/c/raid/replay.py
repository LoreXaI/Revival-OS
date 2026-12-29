"""Recompute the guest metrics without access to the build tree or any devices."""
from pathlib import Path
import json,sys
from reduce_raid import PROFILES,reduce,get,key,sha
ROOT=Path(__file__).resolve().parent
SLAB={'ar':'slab-ref','ao':'slab-obj','ab':'slab-cache'}
GUARDS={
 'functional':['MISMATCH check 512','MISMATCH repair 512','TAIL-PASS 8 8','CANCEL-RESUMED','RECOVERY-VERIFIED','FUNCTIONAL-PASS'],
 'writer':['WRITER-PASS'],'services':['DELIVERY SMB311','DELIVERY NFS3'],
 'edge':['BOUNDARY-OK','MIXED-OK'],'fault0':['ORDINARY-OK','RETRY-OK']}
ALL={**PROFILES,**SLAB,**{f'{v}-{k}':v for v in ('obj','cache') for k in GUARDS}}
def extract():
    data={}
    for name,v in ALL.items():
        rec=get(name)
        assert rec['module']==sha(Path(v)/'U.ko') and rec['kernel']==sha(Path(v)/'native')
        data[name]=rec
    return data

def evaluate(data):
    assert set(ALL)==set(data)
    for name,v in ALL.items():
        rec=data[name]
        assert rec['evidence'].count('FINISH rc=0')==1
        assert 'VERIFIED LDMIA-U '+rec['mode']+' '+' '.join(map(str,rec['case'])) in rec['evidence']
        if rec['mode']!='smoke':
            mode=rec['mode']
            assert name==v+'-'+mode and mode in GUARDS
            assert rec['case']==['raid1',2,'1.2' if mode=='edge' else '1.0']
            assert all(s in rec['evidence'] for s in GUARDS[mode])
            assert rec['module']==data['o0' if v=='obj' else 'b0']['module']
            assert rec['kernel']==data['o0' if v=='obj' else 'b0']['kernel']
            if mode=='edge':
                mem=[int(s.split()[1]) for s in rec['evidence'] if s.startswith('MemAvailable:')]
                assert len(mem)==3 and mem[0]-mem[1] >= 128*1024
    stats=reduce(data)
    report={}
    for name,rows in stats.items():
        ns=sum(r['elapsed'] for r in rows.values())
        report[name]=dict(tick_ms_MiB=sum(r['ticks'] for r in rows.values())*10/128,
                          process_ms_MiB=sum(r['process'] for r in rows.values())/128e6,
                          payload_MiB_s=128e9/ns,loads=rows)
    for name in ('p1','pc'):
        for r in stats[name].values():
            assert all(ev[2]==ev[0] for ev in r['events'][1::2])
            assert all(ev[4]==(ev[0] if name=='pc' else 0) for ev in r['events'][2:])
    for name in SLAB:
        lines=data[name]['rows']
        assert len(lines)==33
        ops={}
        for i in range(16):
            a,d,b=lines[2*i:2*i+3]
            assert a[0]==b[0]=='SLABS' and d[0]=='DOSE' and int(d[1])==i
            assert len(a)==len(b)==7
            delta=[int(y)-int(x) for x,y in zip(a[1:],b[1:])]
            assert min(delta)>=0 and not any(delta[3:])
            k=key(list(map(int,d[1:])))
            ops[k]=[x+y for x,y in zip(ops.get(k,[0,0,0]),delta[:3])]
        report[name]=dict(calls=ops,total=list(map(sum,zip(*ops.values()))))
    assert report['ar']['calls']['direct-128-R']==[128,128,128]
    assert report['ar']['calls']['direct-4-R']==[4096,4096,4096]
    return report

def dumps(d):
    return json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+'\n'

if __name__=='__main__':
    if sys.flags.optimize:raise SystemExit('requires assertions')
    if sys.argv[1:]==['--extract']:
        print(dumps(extract()),end='')
    elif len(sys.argv)==1:
        data=json.loads((ROOT/'data.json').read_text())
        result=evaluate(data)
        assert dumps(result)==(ROOT/'report.json').read_text()
        print('RAID PASS',len(data),'boots',len(PROFILES)*16,'timed and instrumented phases')
    else: raise SystemExit('replay.py [--extract]')
