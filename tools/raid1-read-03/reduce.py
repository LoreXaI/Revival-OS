"""Reduce only sealed ARM926 boots. Read sector deltas include filesystem metadata."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from guest import P1_ID

WORDS = "version mode hits grants first breaks conflicts other last small resumes gaps low busy md cap sync unexpected rejected maxgap".split()
TIMING = "calls total first_MiB median p95 p99 max".split()
KERNEL = "6d10339affc4895cf23f7eed057e24882b4a8b44b508fd099f2ae6be8dbc3f4d"
PILOT = "f48441d405b0cb43ca4810591969ddb4d5d5a50d24ac3bf402e1d8e3b9cff4c6"

def need(ok):
    if not ok:
        raise ValueError('inconsistent guest evidence')

def rows(text, prefix):
    return [list(map(int, x.split()[1:])) for x in text if x.startswith(prefix)]

def dose(label, text):
    service,mode,ra,kib,step = label.split()
    mode,ra,kib,step = map(int,(mode,ra,kib,step))
    need('PASS-CONTENT' in text)
    cpu = rows(text, 'cpu ')
    disk = [list(map(int,x.split())) for x in text if re.fullmatch(r'\d+(?: +\d+){16}',x)]
    need(len(cpu)==2 and len(disk)==4)
    d = [[b-a for a,b in zip(u,v,strict=True)] for u,v in zip(disk[:2],disk[2:])]
    ticks = [b-a for a,b in zip(*cpu,strict=True)]
    o = dict(service=service,mode=mode,md_kib=ra,read_merge_sector=[r[:3] for r in d],
             ticks=ticks[:8])
    snapshots=rows(text,'RA ')
    need(snapshots[0][:3]==[0,3,0] and all(len(x)==21 and x[1]==3 for x in snapshots))
    pts=[x for x in snapshots if x[0]]
    need(pts and all(x[2]==mode for x in pts))
    if kib<4:
        o['checks']=[s for s in text if s.startswith('PASS-') and s!='PASS-CONTENT']
        need(o['checks'])
        o['states']=pts
        return o
    need(snapshots[-1][:3]==[0,3,0] and pts[-1][0]==kib)
    tm,=rows(text,'TIME_US ')
    need(tm[0]*step==kib and 0<tm[3]<=tm[4]<=tm[5]<=tm[6]<=tm[1])
    o.update(kib=kib,step_kib=step,time_us=dict(zip(TIMING,tm,strict=True)),
             guest_MiB_s=round(kib*1e6/1024/tm[1],3),
             busy_ticks_MiB=round(sum(ticks[i] for i in [0,1,2,5,6,7])*1024/kib,4),
             excess_kib=sum(r[2] for r in d)/2-kib)
    if mode:
        last=dict(zip(WORDS,pts[-1][1:],strict=True))
        need(not last['conflicts'] and last['breaks']==sum(last[i] for i in ['sync','unexpected','rejected']))
        o.update(final=last,checkpoints_kib_grants=[[x[0],x[4]] for x in pts],
                 nominal_kib=last['grants']*(1024 if mode==1 else 512)-last['small']*256)
    if rows(text,'CACHE '):
        o['cache']=rows(text,'CACHE ')
    return o

def reduce(folder):
    run=folder/'run'
    raw=(run/'console').read_bytes()
    start=(run/'start.json').read_bytes()
    pins=json.loads(start)
    seal=json.loads((run/'end.json').read_bytes())
    need(seal['console']==sha256(raw).hexdigest() and seal['start.json']==sha256(start).hexdigest())
    need(pins['boot']['root_md']==P1_ID and pins['boot']['kernel'] in (KERNEL,PILOT))
    need(pins['case']==['raid1',2,'1.0'] and pins['tag']=='LDMIA-U')
    text=[x.strip() for x in raw.decode().splitlines() if x.strip()]
    need(all(x in text for x in ('NEGATIVE-ABI','FINISH rc=0','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0')))
    result=[]
    for i,line in enumerate(text):
        if line.startswith('BEGIN '):
            label=line[6:]
            end=text.index('END '+label,i+1)
            o=dose(label,text[i+1:end])
            if o['service']=='nfs' and pins['boot']['kernel']==KERNEL:
                need(text[i-1].startswith('READ: 0 ') and text[end+1].startswith('READ: '))
                o['client_reads']=int(text[end+1].split()[1])
            result.append(o)
    need(len(result)==text.count('PASS-CONTENT') and result)
    return dict(seal=seal,boot=pins['boot'],runner=pins['runner'],kit=pins['kit'],
                source={n:sha256((folder/n).read_bytes()).hexdigest() for n in ('guest.py','probe.c','services.sh')},
                vmstat=[s for s in text if s.startswith(('MemTotal:', 'pgscan_', 'oom_kill '))],
                doses=result)

if __name__=='__main__':
    data={Path(f).name:reduce(Path(f)) for f in sys.argv[1:]}
    need(len(data)==len(sys.argv)-1 and len(data)>0)
    print(json.dumps(dict(runs=data,words=WORDS,scope='ARM926 loopback, ext4 md0, verification included, no physical performance estimate',
                          units='4 KiB pages, sectors 512 B, ticks HZ100 /proc/stat (8 fields), client READ counts, cache rows KiB pgscan_kswapd pgscan_direct free inactive_file'),indent=2))
