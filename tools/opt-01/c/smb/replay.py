# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the nine GET rows, including the stock return. No live input."""
import hashlib, json, math, csv, statistics
from pathlib import Path
M=1<<20
def check(value,why):
    if not value: raise ValueError(why)
def replay(data):
    q=[('REF',8192),('REF',1024),('CTR',1024),('CTR',8192)]
    check(data['restored'] and (data['nfsv3_guest_max_B'], data['nfsd_threads'])==(32768,2),'guest')
    result=[]
    for (mode,cap),row in zip(q+q[::-1]+[('stock',8192)],data['runs'],strict=True):
        check((row['mode'],row['cap_KiB'])==(mode,cap),'order')
        check(row['put_verified'] and row['get_sha256']=='aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62' and row['cipher_id']==1,'integrity')
        check(row['daemon']==('/usr/sbin/smbd' if mode=='stock' else '/usr/libexec/revival/samba-s1/smbd'),'daemon')
        prev=last=0
        duration=row['duration_ns']
        gaps=[]
        geometry=[]
        for off,n,submit,recv,sink in row['reads']:
            check(off==last and n==min(cap*1024,49*M-off),'offset')
            check(0<submit<=recv<=sink<=duration and prev<sink,'timeline')
            last+=n
            gaps.append((sink-prev)/1e6)
            prev=sink
            batches=math.ceil((n+144)/122880)
            geometry.append([n+80,0,batches,batches,n+144,n+96,122880,122816,n+80,122912])
        check(last==49*M and (row['route']==[] if mode=='stock' else sorted(row['route'])==sorted(geometry)),'Direct120')
        a,b=row['begin'],row['end']
        ticks=[y-x for x,y in zip(a['cpu_ticks'],b['cpu_ticks'],strict=True)]
        check(min(ticks)>=0,'cpu')
        depth=max(sum(s<=t<r for _,_,s,r,_ in row['reads']) for _,_,t,_,_ in row['reads'])
        check(depth==(2 if cap==8192 else 16),'client depth')
        check(100352<=b['md0_stat'][2]-a['md0_stat'][2]<=100356,'MD dose')
        result.append(dict(peak_pending=depth,md_written_sectors=b['md0_stat'][6]-a['md0_stat'][6],mode=mode,cap_KiB=cap,reads=len(gaps),rate_MiB_s=49e9/duration,
            p95_ms=sorted(gaps)[math.ceil(.95*len(gaps))-1],max_ms=max(max(gaps),(duration-prev)/1e6),
            busy_ms_MiB=(sum(ticks)-ticks[3]-ticks[4])*10/49,md_sectors=b['md0_stat'][2]-a['md0_stat'][2],
            gathered_B=sum(r[7] for r in row['route']),zeroed_B=sum(r[9] for r in row['route'])))
    return result
def costs():
    with Path(__file__).with_name('cost.csv').open() as f:
        rows=[{k:int(v) for k,v in x.items()} for x in csv.DictReader(f)]
    series={}
    for i,r in enumerate(rows):
        mode=r['mode']
        test=i//5
        check((r['round'],mode)==(test,(i%5) if test%2 else 4-i%5),'order')
        check(r['count']==(32768 if mode<2 else 256) and r['cpu_ns']>0,'dose')
        if not test: continue
        series[test,mode]=r['cpu_ns']/r['count']
    check(len(series)==40,'coverage')
    out={'same_address_after_first':sum(r['same_address'] for r in rows if r['round'] and r['mode']==1),
         'pairs_after_first':8*(32768-1)}
    for label,a,b in [('alloc_free',1,0),('alloc_free_with_wipe',3,2),('copy',4,0)]:
        v=[series[i,a]-series[i,b] for i in range(1,9)]
        out[label]=dict(median_ns=statistics.median(v),min_ns=min(v),max_ns=max(v),
                        seven_ms=statistics.median(v)*7e-6,forty_nine_ms=statistics.median(v)*49e-6)
    return out

if __name__=='__main__':
    raw=Path(__file__).with_name('data.json').read_bytes()
    check(hashlib.sha256(raw).hexdigest()=='7edc237acd952232da0b4df7868eb58611fb63edc09b601d09a4b78938cf614e','digest')
    print(json.dumps(dict(guest=replay(json.loads(raw)),qemu_user=costs()),indent=2,sort_keys=True))
