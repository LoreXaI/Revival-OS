"""Numerical reconstruction. The process intervals enclose different actions."""
from pathlib import Path
import json, hashlib, re, sys
from prior import numbers, delta, segment, summary

HERE=Path(__file__).resolve().parent
SIZES=['64','256','512','256ra','512ra','r256ra','w256ra']
PAYLOAD=8388608

def need(ok,key):
    if not ok:
        raise ValueError(key)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract(folder,order):
    receipt=json.loads((folder/'end.json').read_text())
    need(receipt=={k:sha(folder/k) for k in ('console','start.json')},'receipt')
    meta=json.loads((folder/'start.json').read_text())
    need(meta['case']==['raid1',2,'1.0'] and meta['tag']=='LDMIA-U','profile')
    service=(HERE/'services.sh').read_text().replace('@ORDER@',order).replace('@SUITE@','write')
    need(hashlib.sha256(service.encode()).hexdigest()==meta['kit']['services.sh'],'workload')
    lines=[]
    for line in (folder/'console').read_text().splitlines():
        s=' '.join(line.split())
        if re.fullmatch(r'(?:TEST|START|RUN|GAPS|RPC proc3|proc3|IO io|MD|B|C|CPU cpu|MEM MemAvailable:|READ:|WRITE:|COMMIT:|FSINFO:|bytes:|RESTORED|RA-RESTORED|WRITE-OK|STAMP|SYNC) [a-zA-Z0-9. ]+',s):
            lines.append(s)
        elif s in ('VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','END-RUN'):
            lines.append(s)
        elif ' /tmp/nfs-read nfs ' in s:
            fields=s.split()[3].split(',')
            need('vers=3' in fields and 'proto=tcp' in fields and 'rw' in fields,'NFSv3 TCP')
            lines.append('MOUNT '+' '.join(str(int(next(x.split('=')[1] for x in fields if x.startswith(k+'=')))) for k in ('rsize','wsize')))
    return dict(pins=receipt,receipt=sha(folder/'end.json'),kernel=meta['boot']['kernel'],
                kit={k:meta['kit'][k] for k in ('payload','probe','raid1.ko','services.sh')},records=lines)

def strict(r0,r1,stamps):
    """Bounds of the counter acquisition must BOTH fall inside the read dose."""
    interior=[v for v in stamps if r0<v[0]<=v[1]<r1]
    result={'strict_samples':len(interior),'rpc_WRITE':None,'rpc_COMMIT':None}
    if len(interior)>=2:
        for idx,key in ((8,'rpc_WRITE'),(22,'rpc_COMMIT')):
            result[key]=interior[-1][idx+2]-interior[0][idx+2]
        result['min_inner_ms']=(interior[-1][0]-interior[0][1])/1e6
    return result

def analyze(block):
    _,key,limit,ra=block[0].split()
    n=512 if key[0] in 'rw' else int(key.removesuffix('ra'))
    need(int(limit)==n*1024 and int(ra)==(256 if key.endswith('ra') else 128),'server')
    expected=[(256 if key.startswith(m) else n)*1024 for m in 'rw']
    need(numbers(block,'MOUNT')==[expected],'mount')
    need(block.count('WRITE-OK '+key)==1,'durability')
    rd,wr=segment(block,'RD'),segment(block,'WR')
    nr,r0,r1,rcpu=numbers(rd,'RUN RD')[0]
    nw,w0,w1,wcpu=numbers(wr,'RUN WR')[0]
    need(nr==nw==PAYLOAD,'dose')
    rg,wg=numbers(rd,'GAPS')[0],numbers(wr,'GAPS')[0]
    need(len(rg)==len(wg)==128 and min(rg+wg)>0 and sum(rg)==r1-r0,'delivery')
    stamps=[list(map(int,l.replace(' proc3 ',' ').split()[1:])) for l in wr if l.startswith('STAMP ')]
    sync=numbers(wr,'SYNC')
    need(len(sync)==8 and len(stamps)==9,'groups')
    need(all(len(v)==25 and v[2]==22 and v[0]<=v[1] for v in stamps),'stamps')
    need(stamps[0][1]<=w0 and stamps[-1][1]==w1,'edges')
    elapsed=w0
    for i,((a,b),s) in enumerate(zip(sync,stamps[1:])):
        need(elapsed+sum(wg[i*16:i*16+16])==a and a<=b<=s[0],'clock')
        elapsed=s[1]
    first,last=numbers(block,'proc3')
    for idx in (7,8,22):
        series=[first[idx]]+[s[idx+2] for s in stamps]+[last[idx]]
        need(series==sorted(series),'RPC monotone')
    clients=[numbers(block,k+':')[0] for k in ('READ','WRITE','COMMIT')]
    rpc=[last[i]-first[i] for i in (7,8,22)]
    need([v[0] for v in clients]==rpc,'mountstats')
    need(all(x[0]==x[1] and x[2]==0 and x[-1]==0 for x in clients),'transport')
    need(numbers(block,'bytes:')[0][4:6]==[nr,nw],'NFS byte counters')
    rd_rpc=delta(rd,'RPC proc3')
    w=delta(wr,'RPC proc3')
    need(w[8]==rpc[1] and w[22]==rpc[2],'WR counts')
    queued=strict(r0,r1,stamps)
    inside=sum(1 for a,b in sync if r0<a<=b<r1)
    elapsed_sync=sum(b-a for a,b in sync)
    elapsed_meter=sum(s[1]-s[0] for s in stamps[1:])
    # Time-weighted overlap. A reader gap may span multiple fsync phases.
    def overlap(a,b):
        return sum(max(0,min(b,y)-max(a,x)) for x,y in sync)
    longest_index=max(range(len(rg)),key=rg.__getitem__)
    pause_at=r0+sum(rg[:longest_index])
    def ticks(role):
        u,v=numbers(role,'CPU cpu')
        return [sum(c[:8])-sum(c[3:5]) for c in (u,v)]
    a,b=ticks(rd)
    c,d=ticks(wr)
    return dict(profile=key,server_KiB=n,ra_KiB=int(ra),rsize_wsize_B=expected,
                paired_read_write_commit=rpc,strict=queued,sync_inside=inside,
                write_rd_outer=rd_rpc[8],commit_rd_outer=rd_rpc[22],
                rd_ms=(r1-r0)/1e6,wr_ms=(w1-w0)/1e6,client_cpu_ms=[rcpu/1e6,wcpu/1e6],
                fsync_ms=elapsed_sync/1e6,write_steps_ms=sum(wg)/1e6,
                reader_during_fsync_ms=overlap(r0,r1)/1e6,
                longest_read_during_fsync_ms=overlap(pause_at,pause_at+rg[longest_index])/1e6,
                pair_cpu_ticks_union_edges=max(b,d)-min(a,c),
                sampled_proc_ms=elapsed_meter/1e6,
                fsync_to_sample_ms=sum(s[0]-b for (_,b),s in zip(sync,stamps[1:],strict=True))/1e6,
                pair_ms=(max(w1,r1)-min(w0,r0))/1e6,
                start_skew_ms=(w0-r0)/1e6,
                overlap_ms=max(0,min(w1,r1)-max(w0,r0))/1e6,
                reader_p50_90_95_99_max_ms_by_KiB=summary(rg))

def run(raw,order):
    lines=raw['records']
    need(lines[:1]==['START 0 0'] and lines[-4:]==['RA-RESTORED 128','RESTORED 32768',
         'VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'],'restore')
    idx=[i for i,l in enumerate(lines) if l.startswith('TEST ')]+[len(lines)-4]
    results=[analyze(lines[a:b]) for a,b in zip(idx,idx[1:])]
    need([r['profile'] for r in results]==(SIZES if order=='up' else SIZES[::-1]),'order')
    return results

if __name__=='__main__':
    points=HERE/'samples.json'
    if len(sys.argv)==3 and sys.argv[1]=='extract':
        raw={order:extract(Path(sys.argv[2])/order,order) for order in ('up','down')}
        points.write_text(json.dumps(raw,sort_keys=True,indent=2)+'\n')
    elif len(sys.argv)!=1:
        raise SystemExit('overlap.py [extract DIR]')
    raw=json.loads(points.read_text())
    results={k:run(raw[k],k) for k in ('up','down')}
    print(json.dumps(results,sort_keys=True,indent=2))
