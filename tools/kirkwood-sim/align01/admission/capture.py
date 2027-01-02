# SPDX-License-Identifier: GPL-3.0-or-later
"""Only laboratory files. No device, client connections or physical launcher."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from read04.mdcheck.replay import digest, require

EVIDENCE=Path(__file__).resolve().parents[4]/'wiki/docs/testing/evidence'
ORDER=('ref','W','E','pG','pE')
FIELDS='branch worker opening index req ra_pages size async_size start prev_page credit_before'

def events(body):
    return [(e,int(i),int(a),int(b)) for e,i,a,b in
            re.findall(r'^PLX \d+ (\w+) (\d+) (\d+) (\d+)$',body,re.M)]

def history(lab):
    src=EVIDENCE/'align-01/v1'
    results={}
    for name,file,folder in [('G','guest',lab/'pipeline-01/arm'),
                            ('W','guest',lab/'align-01/arm'),
                            ('E','guest-clean',lab/'align-01/clean'),
                            ('early','guest-early',lab/'align-01/early'),
                            ('veto','guest-veto',lab/'align-01/veto'),
                            ('fixed','guest-fixed',lab/'align-01/fixed')]:
        receipt=((EVIDENCE/'pipeline-01/v1' if name=='G' else src)/(file+'.json')).read_text()
        for console in sorted(folder.glob('run*/trial/console')):
            pin=digest(console)
            require(pin in receipt,'history')
            raw=console.read_bytes().decode().replace('\r','')
            rows=[]
            for path,k,body in re.findall(r'^BEGIN (local|queue|drain|nfs) (\d+)\n(.*?)^END \1 \2$',raw,re.M|re.S):
                ev=events(body)
                require(ev and 'DATA-OK 20971520' in body,'old trace')
                actors=[i for e,i,a,b in ev if e=='actor']
                rows.append(dict(path=path,kib=int(k),markers=[i for e,i,a,b in ev if e=='marker'],
                       req=sorted({b for e,i,a,b in ev if e=='marker'}),
                       grants=[i for e,i,a,b in ev if e=='grow'],
                       backward=[[x,y] for x,y in zip(actors,actors[1:]) if y<x]))
            require(len(rows)==8,'old doses')
            results[name+'-'+console.parents[1].name]=dict(console=pin,rows=rows)
    require(len(results)==12,'old boots')
    cache=json.loads((src/'cache.json').read_text())
    require(digest(lab/'align-01/cache/run/trial/console')==cache['inputs']['trial/console'],'cache')
    return dict(observed=[3968,4864],boots=results,
                cache=[[r['start_mib'],r['stride_kib'],r['request_kib'],r['resident_pages'],
                        len(r['grant_pages'])]for r in cache['rows']])

def raw_events(body,opens):
    rows=[]
    workers={}
    for line in body.splitlines():
        if line.startswith('EV '):
            _,branch,pid,*args=line.split()
            rows.append([branch,workers.setdefault(pid,len(workers)),*map(int,args)])
    require(len(rows)==int(re.search('TRACE ([0-9]+)',body)[1])<=1024,'trace loss')
    require(rows[0][0]=='I' and sum(e[0]=='I' for e in rows)==opens and
            len({e[2] for e in rows})==opens,'opening')
    return rows

def reduce(body,path,kind):
    require('DATA-OK 20971520' in body,'payload')
    shared=int(kind) in (6,7)
    all_events=raw_events(body,2 if shared else 1)
    r=[e for e in all_events if e[2]==all_events[0][2]]
    helper=[e for e in all_events if e[2]!=r[0][2]]
    if shared:
        require([e[3] for e in helper if e[0]=='S']==[7168 if kind=='6' else 2560],'second opening')
    marks=[(j,e) for j,e in enumerate(r) if e[0] not in 'IPB']
    grow=[e[3] for j,e in marks if e[0]=='G']
    ev=events(body)
    require([i for k,i,a,b in ev if k=='grow']==[g for g in grow if 3968<=g<4864],'growth')
    require(not any(k=='end' and a for k,i,a,b in ev),'read error')
    for j,e in marks:
        if e[0] in ('G','C'):
            require(e[4] in range(1,33) and e[5:8]==[32]*3 and e[3]==e[8]
                    and 0<=e[3]-e[9]<=32 and e[-1]%32==0,'admission')
            require((e[-1]>=4096)==(e[0]=='G'),'threshold')
    first_loss=next((j for j,e in marks if e[0] not in 'GC' and e[-1]>0),None)
    # Store every discontinuity, all grants and the first/last successful hit of each run.
    compact=[]
    for j,e in marks:
        if e[0]=='C' and compact and compact[-1][1][0]=='C':
            compact[-1][0]+=1
            compact[-1][-1]=e
        else:
            compact.append([1,e,e])
    return dict(path=path,case=int(kind),opening=r[0][2],helper=helper,events=len(r),
                workers=len({e[1] for e in r}),branches=dict(Counter(e[0] for _,e in marks)),
                bio_pages=dict(Counter(str(a) for k,i,a,b in ev if k=='bio')),
                first_exception=None if first_loss is None else r[max(0,first_loss-5):first_loss+12],
                grants=grow,steps=compact,peak=max(e[-1]&~3 for e in r),
                marker_req=sorted({e[4] for _,e in marks if e[0]!='S'}))

def boot(root,scenario):
    folder=root/scenario
    trial=folder/'trial'
    pins=json.loads((root/'build.json').read_text())
    for name,pin in json.loads((trial/'end.json').read_text()).items():
        require(digest(trial/name)==pin,name)
    meta=json.loads((trial/'start.json').read_text())
    require(meta['boot']['kernel']==pins['native'] and meta['kit']['raid1.ko']==
            '6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6'
            and meta['boot']['root_md']=='67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa','kernel md p1')
    for name in ['filemap.c','readahead.c']:
        require(digest(root/'base/source/mm'/name)==pins[name],name)
    raw=(trial/'console').read_bytes().decode().replace('\r','')
    require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',raw),'warning')
    for s in ['RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','System halted instead']:
        require(s in raw,s)
    rows=[]
    for path,k,body in re.findall(r'^BEGIN (local|drain|nfs) (\d+)\n(.*?)^END \1 \2$',raw,re.M|re.S):
        rows.append(reduce(body,path,k))
    ctrl=scenario!='run0'
    n=2 if scenario=='shared' else 6
    require(len(rows)==({"shared":6,"ordered":8,"run0":10}[scenario]),'doses')
    rpc=[int(x) for x in re.findall(r'^\s*READ:\s+(\d+)\s',raw,re.M)]
    reads=[a-b for a,b in zip(rpc,[0]+rpc)][:n]
    require(reads==([160]*n if ctrl else [161,81]*3),'RPC geometry')
    threads=list(map(int,re.findall('^THREADS ([0-9]+)$',raw,re.M)))
    require(threads==([] if ctrl else [2,1,2]),'workers')
    for i,r in enumerate(rows[-n:]):
        require(r['path']=='nfs','sequence')
        r.update(threads=2 if ctrl else threads[i//2],rpc=reads[i])
    return dict(kernel=pins,boot=meta['boot'],inputs={k:digest(folder/k)for k in
                ['probe.c','services.sh','guest.py','trial/console','trial/end.json']},rows=rows)

def extract(lab,root=None):
    root=root or lab/'align-01b'
    return dict(fields=FIELDS,history=history(lab),shared=boot(root/'ref','shared'),
                standard={m:boot(root/m,'run0')for m in ('ref','W','E','pG')},
                ordered={m:boot(root/m,'ordered')for m in ORDER})

if __name__=='__main__':
    print(json.dumps(extract(*map(Path,sys.argv[1:])),sort_keys=True,separators=(',',':')))
