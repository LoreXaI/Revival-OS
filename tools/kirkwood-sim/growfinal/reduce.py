# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce isolated guest logs. No timing is a Kirkwood measurement."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from .variants import MODES, require
from .md import P1, MOD, digest
from align01.admission.capture import events

M=1<<20
TESTS=['local','drain','queue','edge','cache','perm','seq']
KEYS=[f'{p} {n}' for p,values in zip(TESTS,[(128,256)]*3+[range(1,16),(0,32,128),range(8),(128,256)],strict=True) for n in values]
WATCH=['disk 128','long 128','swap 128','long 256']
LONG=['disk 128','exact 128','exact 256','swap 128','long 256']
COUNTS={1:M//2,2:16*M,3:130*M//8,4:40*M,5:40*M,9:20*M+4096,11:40*M,12:20*M+M//8,13:40*M,14:40*M,15:18*M}

def stat(body):
    data=[]
    for block in ('\n'+body).split('\ncpu ')[1:]:
        cpu,d0,d1,*_=block.splitlines()
        total=list(map(int,cpu.split()))
        row=[sum(total[:3]+total[5:8])]
        for d in (d0,d1):
            values=list(map(int,d.split()))
            row+=values[:3]
        data.append(row)
    require(len(data)==2,'statistics')
    delta=[a-b for a,b in zip(data[1],data[0],strict=True)]
    for key in ['pgscan_direct','pgscan_kswapd','workingset_refault_file','oom_kill']:
        a,b=map(int,re.findall('^'+key+' ([0-9]+)$',body,re.M))
        delta.append(b-a)
    require(delta[-1]==0 and min(delta)>=0,'vm')
    return delta

def one(key,body,m,large,watch=False):
    p,n=key.split()
    n=int(n)
    size=COUNTS.get(n,20*M) if p=='edge' else (264 if large and p!='exact' else 20)*M
    require(re.findall('^DATA-OK (.*)$',body,re.M)==[str(size)],key)
    if key=='edge 15':
        require('RESTORED-40' in body,'truncate')
    r=dict(counters=stat(body),bytes=size)
    r['elapsed_ns'],r['self_us']=map(int,re.findall(r'^COST (\d+) (\d+)$',body,re.M)[-1])
    peer=list(map(int,re.findall(r'^PEER (\d+)$',body,re.M)))
    require(len(peer)==(32 if key=='edge 8' else 0),'peer')
    if peer:
        r['peer_ns']=peer
    if large:
        gaps=list(map(int,re.findall(r'^GAP (\d+)$',body,re.M)))
        require(len(gaps)==size//M and sum(gaps)==r['elapsed_ns'],'intervals')
        r['gap_ns']=gaps
    if p=='cache':
        require(f'RESIDENT {n} 4352 {384 if n else 0} 5120' in body,'mincore')
    if p in ('local','drain','queue','seq','cache'):
        edges=re.findall(r'^EDGE (\d+) (\d+) (\d+) (\d+)$',body,re.M)
        require(len(edges)==(32 if p=='cache' or n==128 else 16),'edges')
        r['edges_ns']=[int(b)-int(a) for a,b,_,_ in edges]
    e=events(body)
    require(not any(k=='end' and a for k,i,a,b in e),'io')
    r['bio_pages']=dict(Counter(str(a) for k,i,a,b in e if k=='bio'))
    if p=='cache' and n:
        # The kernel log also contains the warmup. Keep it separate from
        # whole-dose device counters whose left edge is after the warmup.
        r['bio_pages_with_seed']=r['bio_pages']
        r['bio_pages']=None
    r['issues']=[[i,a,b] for k,i,a,b in e if k=='grow']
    ev=[(t,*map(int,line.split())) for t,line in re.findall(r'^EV (\w) (.*)$',body,re.M)]
    require(len(ev)==int(re.search('TRACE ([0-9]+)',body)[1])<=(8192 if watch else 4096),'lost')
    require(bool(ev)==(watch or not large),'scope')
    if large:
        require(not e,'40 MiB probe')
        r['issues']=r['bio_pages']=None
        if not watch:
            r.update(grants=None,readers=None,events=None,breaks=None)
            return r
    decisions=[x for x in ev if x[0] not in 'IBP']
    r['events']=dict(Counter(x[0] for x in ev))
    r['readers']=len({x[1] for x in ev if x[0] in 'BP'}) if not watch else None
    r['breaks']=[[x[0],x[3],x[4],x[8],x[9],x[10]] for x in decisions
                 if x[0] not in 'CG' and x[10] and x[3]>16]
    r['grants']=[x[3] for x in decisions if x[0]=='G']
    early=m.startswith('E')
    expected=[]
    for t,pid,fd,i,req,pages,w,a,s,prev,c in decisions:
        if t in 'GC':
            require(0<req<=32 and pages==w==a==32 and s==i and 0<=i-prev<=32
                    and c%32==0 and (t=='G')==(c>=4096),'shape')
        if t=='G':
            require(c==4096 or (early and c==4128),'credit')
            at=i+(64 if c==4128 else 32)
            require(i+(192 if early else 160)<=(272 if watch else 40)*256,'EOF')
            if 3968<=i<4864:
                expected.append([i,at,at+(64 if early else 96)])
    if watch:
        r['openings']=sum(x[0]=='I' for x in ev)
        r['after_117']=sum(i>=117*256 for i in r['grants'])
        r['workers_at_decision']=len({x[1] for x in decisions})
    else:
        require(expected==r['issues'],'marker')
    if key=='edge 14':
        veto=4224 if early else 4256
        require([x[3] for x in decisions if x[0]=='L' and x[3]<4300]==[veto],'veto')
        after=next(x for x in decisions if x[3]>veto)
        require((after[0],after[3],after[-1])==('C',4288,0),'reentry')
    return r

def check(rows,m):
    r=m.endswith('-R')
    early=m.startswith('E')
    first=4224 if early else 4256
    wide=[4128]+list(range(first,5120,128))
    for k in ['local 128','drain 128','drain 256','queue 128','queue 256','cache 0','perm 0','perm 6']:
        require(rows[k]['grants']==wide,(k,m))
    for k in ['local 256','perm 2','perm 3','perm 7','edge 1','edge 2']:
        require(not rows[k]['grants'],(k,m))
    for k in ['edge 3','edge 9','edge 10','edge 12','edge 15']:
        require(rows[k]['grants']==[4128],(k,m))
    for k in ['edge 9','edge 10']:
        require(['L',first] in [e[:2] for e in rows[k]['breaks']],'writer')
    for k,start in [('perm 1',4192),('perm 5',4256)]:
        grants=rows[k]['grants']
        require((bool(grants)==r and (not r or grants[0]==start)),(k,m))
    require(rows['perm 4']['grants']==(wide if early else [4128]),'mature')
    for k,i in [('edge 6',4161),('edge 7',4192)]:
        require(rows[k]['grants'][0]==i,'offset')
    for k in ['edge 11','edge 13','edge 14']:
        require(rows[k]['grants'][1]>=8320,'reentry')
    require(rows['edge 4']['grants']==[4128]+list(range(first,10240-(192 if early else 160)+1,128)),'EOF')
    require(sum(rows['edge 5']['counters'][7:9])>0,'pressure')

def boot(root,m,suite):
    watch=suite=='record'
    if watch:
        root=root/'watch'
    folder=root/m/suite
    path=folder/'trial'
    pins=json.loads((root/m/'build.json').read_text())
    for name,pin in json.loads((path/'end.json').read_text()).items():
        require(digest(path/name)==pin,name)
    meta=json.loads((path/'start.json').read_text())
    require(meta['boot']['kernel']==pins['native']==digest(root/m/'native') and
            meta['kit']['raid1.ko']==MOD and meta['boot']['root_md']==P1,'pins')
    text=(path/'console').read_bytes().decode().replace('\r','')
    for s in ['RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0',
              'FINISH rc=0','System halted instead','rsize=262144']:
        require(s in text,s)
    require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',text),'kernel')
    large=suite!='test1'
    pairs=re.findall(r'^GF (.+?)\n(.*?)^DONE \1$',text,re.S|re.M)
    require([k for k,_ in pairs]==(WATCH if watch else LONG if large else KEYS),'matrix')
    rows={k:one(k,b,m,large,watch) for k,b in pairs}
    raw=[list(map(int,x.split())) for x in re.findall(r'^\s*READ:\s+(.+)$',text,re.M)]
    targets=WATCH[1:] if watch else LONG[1:] if large else KEYS[-10:]
    require(len(raw)==len(targets),'rpc count')
    prev=[0]*9
    for k,x in zip(targets,raw,strict=True):
        calls,xmit,to,_,recv=[a-b for a,b in zip(x,prev,strict=True)][:5]
        require(calls==xmit and to==0 and recv>=rows[k]['bytes'],'rpc')
        rows[k]['rpc']=[calls,xmit,recv]
        prev=x
    if not large:
        require([rows[k]['rpc'][0] for k in targets[:8]]==[160]*8,'controlled')
        check(rows,m)
    else:
        # Fixed application chunks need not be indivisible RPCs above RAM.
        # Treat RPC count as a measurement. Check the payload independently.
        for k,ideal in zip(targets,([2112,2112,1056] if watch else [160,80,2112,1056]),strict=True):
            calls,_,recv=rows[k]['rpc']
            require(recv-128*calls==rows[k]['bytes'],'RPC body')
            rows[k]['rpc_count_delta']=calls-ideal
        if not watch:
            require([rows[k]['rpc'][0] for k in targets[:2]]==[160,80],'exact')
    return dict(kernel=pins,boot=meta['boot'],inputs={k:digest(folder/k)for k in
                ['probe.c','services.sh','guest.py','trial/console','trial/end.json']},rows=rows)

def report(root):
    return dict(counters='busy_ticks rd0_ios rd0_merges rd0_sectors rd1_ios rd1_merges rd1_sectors direct kswapd refault_file oom',
                breaks='event index req start prev credit',issues='index first_page next_marker',
                rpc='calls transmissions received_bytes_with_headers',
                modes={m:{k:boot(root,m,k) for k in ['test1','large','record']} for m in MODES})

if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1])),sort_keys=True,separators=(',',':')))
