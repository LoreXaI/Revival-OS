#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Independent split check. No fitting and no hardware time prediction."""
from hashlib import sha256
from pathlib import Path
import json
import sys

N, PAGE, MSS = 262144,4096,1448
ORDER = 'rpc xdr128 rpc112 xdr112 continuous m0 m8 m12 m16 m20 m24 m28 half matched packed pages112 xdrpages pages'.split()


def geometry(mode):
    p = 0 if mode=='continuous' else (116 if mode in ('rpc112','xdr112') else 132)
    d = 128 if mode=='xdr128' else (112 if mode=='xdr112' else 0)
    edges = {0,N,*range(PAGE-d,N,PAGE)}
    if mode=='pages112':
        edges.update(range(PAGE-112,N,PAGE))
    if mode=='xdrpages':
        edges.update(range(PAGE-128,N,PAGE))
    if mode not in ('pages','xdrpages','pages112'):
        edges.update(range(MSS-p,N,MSS))
    starts = sorted(edges)[:-1]
    h = int(mode[1:]) if mode.startswith('m') and mode!='matched' else (6 if mode=='half' else 4)
    phases = [((i+112)%32,i%32) if mode=='pages112' else (i%32,(i+d)%32) if mode in ('packed','matched','pages','xdrpages')
              else (((i+p)%MSS+h)%32,(i+d)%32) for i in starts]
    return (len(starts),sum((a|b)%4==0 for a,b in phases),
            sum(a==b for a,b in phases), sum(a==b==0 for a,b in phases))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path,engine):
    header,*body,last=path.read_text().splitlines()
    if header!=f'RXCOPY2 {engine} 262144 64' or last!='DONE' or len(body)!=2*len(ORDER):
        raise ValueError('incomplete')
    result=[]
    for mode,line in zip(ORDER+ORDER[::-1],body):
        name,*values=line.split()
        n,w,eq,aligned,cpu,wall,faults,vol,inv=map(int,values)
        if name!=mode or (n,w,eq,aligned)!=geometry(mode) or min(cpu,wall)<=0 or min(faults,vol,inv)<0:
            raise ValueError(line)
        result.append(dict(mode=mode,cpu_ns=cpu,wall_ns=wall,minflt=faults,nvcsw=vol,nivcsw=inv))
    return result


def main(directory):
    report=dict(schema='RXCOPY2',payload_B=N,repeat=64,integrity='warmup + final, host corrupted veto',
                geometry_fields=['calls','word','equal_phase','both_line'],
                geometry={k:geometry(k) for k in ORDER},results={},sha256={})
    for key,engine,system in [('host','host-libc','host'),('arm','linux-arm','qemu-user-arm926')]:
        report['results'][system]=read(directory/(key+'.txt'),engine)
    for name in ('arm','host','text.bin','arm.txt','host.txt','negative.log'):
        report['sha256'][name]=digest(directory/name)
    if not (directory/'negative.log').read_text().startswith('VETO '):
        raise ValueError('negative control')
    print(json.dumps(report,indent=2,sort_keys=True))


def verify(path):
    report=json.loads(path.read_text())
    if (report['schema'],report['payload_B'],report['repeat'])!=('RXCOPY2',N,64):
        raise ValueError('dose')
    if report['geometry']!={k:list(geometry(k)) for k in ORDER}:
        raise ValueError('geometry')
    if report['sha256']['text.bin']!='3d04ae24c53fe42b5ce257413de40b62db6c205680f47bb34ad22ea10d940834':
        raise ValueError('primitive')
    for platform in ('host','qemu-user-arm926'):
        rows=report['results'][platform]
        if [r['mode'] for r in rows]!=ORDER+ORDER[::-1]:
            raise ValueError('order')
        if any(min(r['cpu_ns'],r['wall_ns'])<=0 or
               min(r['minflt'],r['nvcsw'],r['nivcsw'])<0 for r in rows):
            raise ValueError('timing')
    print("PASS RXCOPY2 geometries, dose, order, primitive pin")


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--verify':
        verify(Path(sys.argv[2]))
    else:
        main(Path(sys.argv[1]))
