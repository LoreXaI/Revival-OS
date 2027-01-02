# SPDX-License-Identifier: GPL-3.0-or-later
"""Quantify first encounters separately from readahead attempts."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from .episodes import event
from .native import MODES, NATIVE
from .previews import LENGTHS
from .reduce import KEYS, COUNTS, M, MOD, P1, require, digest, stat, events

SMALL = [f'brief {n}' for n in (*LENGTHS,1,2)] + KEYS
LARGE = ['disk 512','exact 128','long 128','shed 128','long 256']
BAND = ('before117','from117')


def use(text):
    v=list(map(int,text.split()))
    require(len(v)==24 and min(v)>=0,'counter length')
    return dict(first=[v[i:i+3] for i in range(0,15,5)],locks=v[3:15:5],ns=v[4:15:5],
                jobs=v[15:17],sectors=v[17:19],repeat=v[19],skip=v[20],
                skipped_marker=v[21],alloc=v[22],insert=v[23])


def row(k,b,m,large):
    credit = 256*int(m[1:]) if m.startswith('M') else 4096
    p,n=k.split()
    n=int(n)
    size=20*M
    if p=='brief':
        size=4*M if n<3 else n*1024
    if p=='edge':
        size=COUNTS.get(n,size)
    if large and p!='exact':
        size=(2 if p=='disk' else 264)*M
    require(re.findall('^DATA-OK (.*)$',b,re.M)==[str(size)],k)
    if k=='edge 15':
        require('RESTORED-40' in b,k)
    if p=='cache':
        require(f'RESIDENT {n} 4352 {384 if n else 0} 5120' in b,k)
    c=stat(b)
    elapsed,cpu=map(int,re.findall(r'^COST (\d+) (\d+)$',b,re.M)[-1])
    v=[event(s) for s in re.findall('^EV (.*)$',b,re.M)]
    require(len(v)==int(re.search('TRACE ([0-9]+)',b)[1])<=(8192 if large else 4096),'lost')
    grants=[x for x in v if x.kind=='G']
    for x in grants:
        require(x.pages==32 and 0<x.req<=32 and 0<=x.index-x.prev<=32,'guards')
        if m in NATIVE:
            require((x.size,x.tail) in [(32,32),(128,NATIVE[m])] and
                    x.index==x.start+x.size-x.tail and x.start+x.size+128<=(272 if large else 40)*256,k)
        else:
            require(x.index==x.start and x.size==x.tail==32 and x.credit in (credit,credit+32),k)
    g=[x.index for x in grants]
    d=dict(bytes=size,counts=c,ns=elapsed,self_us=cpu,member_ios=c[1]+c[4],
           extra_KiB=(c[3]+c[6])/2-size/1024,grants=g,events=dict(Counter(x.kind for x in v)),
           workers=len({x.pid for x in v if x.kind!='I'}))
    if large:
        gaps=list(map(int,re.findall(r'^GAP (\d+)$',b,re.M)))
        require(len(gaps)==size//M and sum(gaps)==elapsed,'timing')
        d['gap_ns']=gaps
        totals=re.findall(r'^USE ([01]) (.*)$',b,re.M)
        require([i for i,_ in totals]==['0','1'],'bands')
        for i,s in totals:
            band=use(s)
            band['grants']=sum(int(t>=117*256)==int(i) for t in g)
            pages=sum(map(sum,band['first']))
            expected=(max(0,size//4096-117*256) if int(i) else min(size//4096,117*256))
            require(0<=pages<=expected,(k,i,pages,expected))
            # The batch retrieved inside sync fallback has no first-lookup sample.
            band['unclassified']=expected-pages
            d[BAND[int(i)]]=band
        if p=='disk':
            d['first_events']=[list(x) for x in v[:8]]
        return d
    plx=events(b)
    require(not any(a for t,i,a,u in plx if t=='end'),'io status')
    if p!='cache' or n==0:
        d['bio_pages']=dict(Counter(str(a) for t,i,a,u in plx if t=='bio'))
    if k=='edge 8':
        d['peer_ns']=list(map(int,re.findall('^PEER (.*)$',b,re.M)))
        require(len(d['peer_ns'])==32,k)
    if k in ('edge 9','edge 10','edge 14'):
        d['veto']=[x.index for x in v if x.kind=='L']
        require(d['veto'],k)
        if k=='edge 14':
            require(d['veto'][0]==dict(NE=128,NG=160,G512=4256).get(m,credit+128),k)
            require(g[1]==(192 if m in NATIVE else 2*credit+192),'resumption')
        else:
            require(not any(4160<=i<4480 for i in g),'writer')
    if p=='brief' and n in (4,64,128,132,16384):
        require(bool(g)==((m in NATIVE and n>128) or (m.startswith('M') and n>credit*4+128)),k)
    if k=='local 256':
        require(not g,'already large')
    return d


def boot(archive,root,m,large):
    base=root/'scope'/m if large else (archive if m in MODES and m not in NATIVE else root)/m
    out=root/'scope'/m/'use' if large else root/m/'brief'
    t=out/'trial'
    meta=json.loads((t/'start.json').read_text())
    pins=json.loads((base/'build.json').read_text())
    require(pins['native']==meta['boot']['kernel']==digest(base/'native')
            and meta['kit']['raid1.ko']==MOD and meta['boot']['root_md']==P1,'pins')
    require(json.loads((t/'end.json').read_text())==
            {name:digest(t/name) for name in ('console','start.json')},'closure')
    text=(t/'console').read_bytes().decode().replace('\r','')
    for s in ('RA-RESTORED','PASS-READ03','VERIFIED LDMIA-U services raid1 2 1.0',
              'FINISH rc=0','System halted instead','rsize=262144'):
        require(s in text,s)
    require(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED|GF overflow',text),'guest')
    blocks=re.findall(r'^GF (.+?)\n(.*?)^DONE \1$',text,re.S|re.M)
    require([k for k,_ in blocks]==(LARGE if large else SMALL),'doses')
    rows={k:row(k,b,m,large) for k,b in blocks}
    raw=[list(map(int,x.split())) for x in re.findall(r'^\s*READ:\s+(.+)$',text,re.M)]
    prev=[0]*9
    for k,x in zip(LARGE[1:] if large else KEYS[-10:],raw,strict=True):
        calls,tx,to,_,recv=[a-b for a,b in zip(x,prev,strict=True)][:5]
        require(tx==calls and to==0 and recv>=rows[k]['bytes'],'rpc')
        if large or k.startswith('perm'):
            require(recv-128*calls==rows[k]['bytes'],'payload')
        rows[k]['rpc']=[calls,tx,recv]
        prev=x
    return dict(rows=rows,boot=meta['boot'],kernel=pins,
                inputs={k:digest(out/k) for k in ('guest.py','services.sh','probe.c','trial/console','trial/end.json')})


def report(archive,root,large):
    return dict(modes={m:boot(archive,root,m,large) for m in (*MODES,'M1')},
                counts='busy_ticks rd0_ios rd0_merges rd0_sectors rd1_ios rd1_merges rd1_sectors direct kswapd refault_file oom',
                first='first page lookup, rows no BIO / native BIO / GROW BIO, columns ready / not up to date / missing',
                locks='wait calls and ns by first state ready / pending / missing',
                sectors='512 B per sector, native / GROW, BIO by first index, sectors by page',
                rpc='calls transmissions received_bytes_with_headers')


if __name__=='__main__':
    a,r,which=sys.argv[1:]
    require(which in ('brief','use'),'scope')
    print(json.dumps(report(Path(a),Path(r),which=='use'),sort_keys=True,separators=(',',':')))
