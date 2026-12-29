"""Read only counters and synthetic amounts. Durations in ns, ticks 10 ms."""
from pathlib import Path
import json,re,hashlib,sys
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
def get(folder):
    folder=Path(folder)
    for k,h in json.loads((folder/'end.json').read_text()).items():
        assert sha(folder/k)==h,k
    text=(folder/'console').read_text()
    assert 'FINISH rc=0' in text and 'VERIFIED LDMIA-U' in text
    assert 'System halted instead' in text and 'NEGATIVE-ABI' in text
    raw=json.loads((folder/'start.json').read_text())
    rows=[]
    for l in text.splitlines():
        if l.startswith(('OPT ','DOSE ','SLABS ')):rows.append(l.split())
    return dict(console_sha256=sha(folder/'console'),mode=raw['mode'],case=raw['case'],
                kernel=raw['boot']['kernel'],module=raw['kit']['raid1.ko'],
                guest_read_KiloBytes_s=[float(x) for x in re.findall(r'of size 8388608 as /tmp/transfer \(([0-9.]+) KiloBytes/sec',text)],
                evidence=[l.strip() for l in text.splitlines() if l.startswith(('BOUNDARY-','MIXED-','RETRY-','MemAvailable:', 'TAIL-PASS','FUNCTIONAL-PASS','CANCEL-RESUMED','MISMATCH ','WRITER-PASS','DELIVERY ', 'ORDINARY-OK','VERIFIED ','FINISH ','RECOVERY','FAULT-CLEAN'))],
                rows=rows)
PROFILES={'p1':'probe','pc':'probe-cache','r0':'ref','r1':'ref','o0':'obj','o1':'obj','b0':'cache','b1':'cache'}
def key(d):return ('direct' if d[2] else 'buffered')+('-4' if d[3] else '-128')+('-W' if d[1] else '-R')
def reduce(e):
    results={}
    for name,tag in PROFILES.items():
        rec=e[name]
        assert rec['mode']=='smoke' and rec['case']==['raid1',2,'1.0']
        rows=rec['rows']
        snap=[];doses=[]
        for row in rows:
            v=list(map(int,row[1:]))
            if row[0]=='OPT':
                assert v[0]==len(snap)%6 and len(v)==16
                assert v[1]==sum(v[2:5])==sum(v[8:])
                snap.append(v[1:])
            else:
                assert row[0]=='DOSE' and len(v)==11 and v[0]==len(doses)
                assert v[1]==1-v[0]%2 and v[4]==(2048 if v[3] else 64)
                assert v[7]>=v[8] and 0<v[9]<=v[10]<=v[7]
                doses.append(v)
        assert len(doses)==16 and len(snap)==(102 if tag.startswith('probe') else 0)
        assert list(map(key,doses))==[a+b+c for seq in [range(4),range(3,-1,-1)] for i in seq
                                     for a in ['direct' if i<2 else 'buffered'] for b in ['-4' if i%2 else '-128'] for c in ['-W','-R']]
        stats={}
        for i,d in enumerate(doses):
            m=stats.setdefault(key(d),dict(ticks=0,process=0,elapsed=0,drain=0,p95=[],max=[],events=[]))
            for k,v in zip(('ticks','process','elapsed','drain'),d[5:9]): m[k]+=v
            m['p95'].append(d[9]);m['max'].append(d[10])
            if snap:
                for j in range(6):
                    a,b=snap[i*6+j],snap[i*6+j+6]
                    delta=[y-x for x,y in zip(a,b)]
                    assert min(delta)>=0
                    if j>=len(m['events']):m['events'].append([0]*len(a))
                    m['events'][j]=[x+y for x,y in zip(m['events'][j],delta)]
        for m in stats.values():
            if m['events']:
                for a,b in zip(m['events'][::2],m['events'][1::2]):
                    assert a[0]==b[0]
                    if tag=='probe':assert a[4]==b[4]==0
            m['cpu_ms_MiB']=m['ticks']*10/16
            m['worker_ms_MiB']=m['process']/16e6
            m['rate_MiB_s']=16e9/m['elapsed']
        results[name]=stats
    return results
def summary(r):
    for k in r['r0']:
        print(k,' '.join('%s %.2f/%.2f/%.2f/%.2f'%(t,r[t][k]['worker_ms_MiB'],r[t][k]['cpu_ms_MiB'],max(r[t][k]['p95'])/1e6,max(r[t][k]['max'])/1e6) for t in ('r0','o0','b0','b1','o1','r1')))
        for t in ('p1','pc'):
            e=r[t][k]['events']
            print(t, [i[0] for i in e[::2]], [i[4] for i in e[::2]], [round(sum(j[5]-j[6] for j in e[i:i+2])/16e6,4) for i in (0,2,4)])
if __name__=='__main__':
    data={name:get(name) for name in PROFILES}
    summary(reduce(data))
