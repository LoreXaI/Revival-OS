#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""NFS-04. Observed RPC totals and conditional ARM copy geometries."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

REV = '9b26a3348e6188a10e50f35fa5820e375d6f7bf5'
PATH = 'wiki/docs/testing/evidence/opt-02-phy/v6/samples.json'
PIN = 'd91261294ca0c9f24edf520584e3a55ad1e23378d7dafd91d0272eb188c4cbe0'
PAGE, MSS, MARKER, XDR, HEAD, STRIDE = 4096, 1448, 4, 128, 100, 1824
SIZE = 1048613


def need(test):
    if not test:
        raise ValueError('NFS-04 geometry invariant')


def measure(samples):
    observed = {}
    for row, kib in zip(samples, [64,256,512,512,256,64], strict=True):
        events = row['client']
        mount = [e for e in events if e['event']=='mount'][-1]
        need(mount['profile_kib']==kib)
        dose = [e['size'] for e in events if e['event']=='transfer'][-1]
        delta, = [e['operations']['WRITE'] for e in events if e['event']=='rpc_delta'
                  and e['interval']=='transfer' and e['operations']['WRITE']['operations']]
        count, sent = delta['operations'], delta['bytes_sent']
        need(mount['geometry']['wsize']==kib*1024 and dose==SIZE)
        need(count==delta['transmissions'] and not (delta['errors'] or delta['major_timeouts']))
        # Minimum count, but individual sizes and RPC header lengths are unobserved.
        need(count==(dose+1024*kib-1)//(1024*kib))
        overhead = sent-dose
        value = dict(payload_B=dose, sent_B=sent, rpc=count, excess_B=overhead,
                     mean_excess_B=round(overhead/count,6))
        need(value==observed.setdefault(kib,value))
    return observed


def split(size, phase=0):
    # Single record. Marker consumed separately via kvec. Body includes header and pad.
    length = XDR+size+(-size)%4
    first = phase+MARKER
    a = {0, length, *range(PAGE,length,PAGE), *range(MSS-first%MSS,length,MSS)}
    b = {0, size, *range(PAGE-XDR,size,PAGE), *range(PAGE,size,PAGE)}
    def tcp(i):
        slot,offset=divmod(first+i,MSS)
        return slot*STRIDE+HEAD+offset
    def pairs(boundaries,src):
        points=sorted(boundaries)
        return [(src(i),i,j-i) for i,j in zip(points,points[1:])]
    return pairs(a,tcp),pairs(b,lambda i:i+XDR)


def stats(parts):
    def hist(col):
        return {mod:dict(sorted(Counter(p[col]%mod for p in parts).items()))
                for mod in (4,8,32,PAGE)}
    return dict(calls=len(parts),B=sum(p[2] for p in parts),
                same_line_phase=sum((s-d)%32==0 for s,d,n in parts),
                src=hist(0),dst=hist(1),length=hist(2))


def model(kib,obs):
    width=1024*kib
    sizes=[min(width,SIZE-i) for i in range(0,SIZE,width)]
    pad=sum((-n)%4 for n in sizes)
    need((obs['excess_B']-pad)==(MARKER+XDR)*len(sizes))
    a,b=[],[]
    phase=continuous=0
    for n in sizes:
        x,y=split(n)
        a.extend(x)
        b.extend(y)
        continuous+=len(split(n,phase)[0])
        phase=(phase+MARKER+XDR+n+(-n)%4)%MSS
    pages=sum((XDR+n+(-n)%4+PAGE-1)//PAGE for n in sizes)
    need(sum(c for s,d,c in a)==obs['sent_B']-len(sizes)*MARKER)
    need(sum(c for s,d,c in b)==SIZE)
    need(all(s%4==d%4==0 and d%PAGE+n<=PAGE for s,d,n in a+b))
    need(all(s%PAGE+n<=PAGE for s,d,n in b))
    return dict(assumed_pad_B=pad, inferred_fixed_mean_B=(obs['excess_B']-pad)//len(sizes),
                bvec_pages=pages, dst_pages=(SIZE+PAGE-1)//PAGE,
                body_continuous_calls=continuous,body=stats(a),file=stats(b))


def main():
    raw=Path(sys.argv[1]).read_bytes() if len(sys.argv)>1 else subprocess.check_output(
        ['git','show',REV+':'+PATH])
    need(hashlib.sha256(raw).hexdigest()==PIN)
    observed=measure(json.loads(raw))
    total_rpc=sum(r['rpc'] for r in observed.values())*2
    total_excess=sum(r['excess_B'] for r in observed.values())*2
    result=dict(total_rpc=total_rpc, total_excess_B=total_excess,
                pooled_mean_excess_B=total_excess/total_rpc,source=REV+':'+PATH,sha256=PIN,observed_pairs=observed,
                assumptions_B=dict(page=PAGE,mss=MSS,marker=MARKER,xdr=XDR,
                                   tcp_payload_offset=HEAD,synthetic_stride=STRIDE),
                one_transfer_per_profile={k:model(k,v) for k,v in observed.items()})
    need([len(split(n)[1]) for n in (37,3968,3969,4096,4097)]==[1,1,2,2,3])
    need([len(x) for x in split(256*1024)]==[246,128])
    print(json.dumps(result,sort_keys=True,separators=(',',':')))


if __name__=='__main__':
    main()
