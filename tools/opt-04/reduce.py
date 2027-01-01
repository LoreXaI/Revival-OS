"""Reproduce the OPT-04 guest decision from a sealed private run."""
import hashlib
import json
from pathlib import Path
import statistics
import sys

def require(test, label):
    if not test:
        raise ValueError(label)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def summarize(rows):
    return {key:dict(median=statistics.median(v), maximum=max(v), minimum=min(v))
            for key in rows[0] for v in [[row[key] for row in rows]]}

def reduce(run, build):
    end=json.loads((run/'end.json').read_text())
    for name in ('console','start.json'):
        require(end[name]==sha(run/name),name)
    start=json.loads((run/'start.json').read_text())
    pins={}
    for name,tail in [('policy','-p'),('energy','')]:
        p=json.loads((build/(name+'-ram')/'pins.json').read_text())
        require(start['boot']['root_md']==p['p1']=='bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe','baseline')
        for key,f in [('trial',build/name),('keeper',build/(name+'-ram')/'keeper')]:
            require(start['kit'][key+tail]==p[key]==sha(f),key)
        pins[name]=p
    for f in (build/'kit').iterdir():
        require(sha(f)==start['kit'][f.name],f.name)
    lines=(run/'console').read_text().splitlines()
    for flag in ('FINISH rc=0','OPT04-OK','VERIFIED LDMIA-U bbl raid1 2 1.0',
                 'PASS process, custody, cancellation, identity, PM, SG_IO and mock timeout',
                 'PASS 256 power values, 256 ATA status bytes, truncations and malformed replies'):
        require(lines.count(flag)==1,flag)
    for check in ('owner','quit','eof','expire','crash','wrong bytes',
                  'veto /run/revival-storage-health/sample.lock','veto /run/revival-raid-startup.lock',
                  'veto /run/revival-storage-health/stopping'):
        require(lines.count('keeper '+check+' PASS')==2,check)
    require(lines.count('OPT04 RAM keeper PASS')==2,'RAM')
    require(lines.count('SAT16 60000')==8,'smartctl command count')
    pairs=[s.split() for s in lines if s.startswith('SAME ')]
    valid=['valid','reverse','valid2','reverse2','valid3','reverse3']
    expected={k:['45','60'] for k in ['warm']+valid}
    expected.update({'timer-'+s:['45',s] for s in ['off','30','90','120']})
    expected.update({'timer-31':['45','invalid'],'maintenance':['45','default'],
                     'readonly':['30','invalid'],'absent':['30','default']})
    expected.update({k:['30','30'] for k in ['mode','malformed','bound','timer','link']})
    require(len(pairs)==len(expected) and {k:v for _,k,*v in pairs}==expected,'policy outputs')
    pol={'ref':[], 'new':[]}
    seen=set()
    for _,key,side,native,count,wall,user,children,rss in (s.split() for s in lines if s.startswith('OPT04 ') and s!='OPT04 RAM keeper PASS'):
        require((key,side) not in seen and key in expected and side in pol,'sample')
        seen.add((key,side))
        fast=side=='new' and key not in ('mode','malformed','bound','link','timer-31','readonly','absent')
        require(int(native)==int(fast),key)
        if key in valid:
            pol[side].append(dict(wall_us=int(wall), cpu_us=int(user)+int(children),
                                  children_us=int(children), system_births=int(count), self_maxrss_KiB=int(rss)))
    require(len(seen)==2*len(expected),'policy samples')
    power={'ref':[], 'new':[]}
    events=[]
    for _,idx,native,active,wall,user,children in (s.split() for s in lines if s.startswith('PROBE ')):
        events.append((int(idx),int(native),int(active)))
        power[['ref','new'][int(native)]].append(dict(wall_us=int(wall),cpu_us=int(user)+int(children),
                                                      children_us=int(children)))
    require(events==[(i,(i//2+j)%2,i%2) for i in range(8) for j in range(2)],'probe pairs')
    return dict(guest='VersatilePB ARM926, 256 MiB, 6.12.119-opt01, synthetic p2 and ATA, no network',
                evidence=end,boot=start['boot'],pins=pins,policy_pairs=len(pairs),
                policy={s:summarize(rows) for s,rows in pol.items()},
                probes={s:summarize(rows) for s,rows in power.items()},
                samples=dict(policy=pol,probes=power), physical_ata_us=None,
                limit='Includes mock, loader and timeout overhead. No hardware latency or standby evidence.')

if __name__=='__main__':
    print(json.dumps(reduce(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
