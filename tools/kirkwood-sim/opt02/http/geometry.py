# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometric lower bounds for Linux 6.12.119 filemap splice, no timing fit."""
import hashlib
import json
from pathlib import Path
import sys

PAGE=4096
LIMIT=256*1024
MIB=1024**2
def require(cond,why):
    if not cond: raise ValueError(why)
def segments(payload,header,align):
    first=LIMIT-header
    if align and payload>=4*LIMIT and 0<header<PAGE and not LIMIT-PAGE<payload%LIMIT<=first:
        first=LIMIT-PAGE
    result=[min(first,payload)]
    q,r=divmod(payload-result[0],LIMIT)
    return result+[LIMIT]*q+([r] if r else [])
def model(sizes,offset=0):
    pgs=[]
    for n in sizes:
        require(type(n)==int and n>0,'positive sendfile result')
        pgs.append(((offset%PAGE)+n+PAGE-1)//PAGE)
        offset+=n
    return dict(payload_B=sum(sizes),positive=len(sizes),page_refs=sum(pgs),
                passes={str(cap):sum((n+cap-1)//cap for n in pgs) for cap in (16,32,64,128)},
                socket_min=sum((n+15)//16 for n in pgs))

def reduce(paths,report,media):
    require(hashlib.sha256(paths.read_bytes()).hexdigest()=='a6b5860d13668d0b38983d959ac6648e651e2dbefaa40e348f71a8a867d6d94b','paths-88-v1')
    ref=json.loads(paths.read_bytes())['cases']['http']
    require(ref['socket_writes_after_open']==[['writev',253]],'historical header')
    parts=[n for call,n in ref['file_io'] if call=='sendfile64']
    require(parts==segments(4*MIB,253,False),'historical geometry')
    base=model(parts)
    align=model(segments(4*MIB,253,True))
    require(base['page_refs']==1040 and align['page_refs']==1024,'page accounting')
    require(list(base['passes'].values())==[80,48,32,17] and list(align['passes'].values())==[65,33,17,17],'passes')
    cases={}
    for d in json.loads(report.read_bytes()):
        case=d['case']
        v=d['variant']
        k=v+'/'+case
        require(d['verified'] is True and k not in cases,'verified unique case')
        hdr=d['writev_B'][0]
        sf=d['sendfile_B']
        if case in ('standard','odd','edge','keep'):
            dose={'odd':4*MIB+193,'edge':4*MIB-1024}.get(case,4*MIB)
            require(sf==segments(dose,hdr,v=='alt'),'geometric parity '+k)
        if case=='short': require(not sf,'short in writev')
        if case=='range': require(sf[0]+hdr==LIMIT and sum(sf)==3800001,'range offset 123')
        if case=='fallback': require(sum(sf)==4*MIB-16384,'fallback')
        if case=='shortsend': require(sf[0]==8191 and sum(sf)==4*MIB,'partial sendfile')
        if case in ('intr','eagain'): require(sf==[LIMIT]*16,'resume whole turn')
        cases[k]=dict(epoll_between_sends=d['between_sends_epoll'],geometry=(
            model(sf,123 if case=='range' else 16384 if case=='fallback' else 0)
            if sf and case!='abort' else None))
    normal=['standard','odd','short','edge','range','keep','slow','abort']
    require(set(cases)=={v+'/'+n for v in ('p1','ref','alt') for n in
        normal+([] if v=='p1' else ['fallback','shortsend','eagain','intr'])},'complete test matrix')
    require(hashlib.sha256(media.read_bytes()).hexdigest()=='2fe480b4850c18ac4401b29c249227d6ab0362bf34d29f812b2ff9276c3b2b11','ReadyMedia 16 rows')
    return dict(historical=base,aligned=align,arm_user=cases,
        media_unmodified={k:model([n],off) for k,n,off in [('video',4*MIB,0),('seek',3*MIB,123)]})
if __name__=='__main__':
    print(json.dumps(reduce(*map(Path,sys.argv[1:])),sort_keys=True,indent=2))
