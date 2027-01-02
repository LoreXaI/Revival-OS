"""Offline summaries. Pass historical or current dose.json and *-reader.json paths."""
from pathlib import Path
import hashlib, json, math, sys
from itertools import accumulate
M = 1<<20
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def time_summary(ns, total, size):
    # NFS-READ-01 delivery_ns cumulative. Local step_ns excludes tail.
    assert len(ns)==size//M and total>0 and (not ns or total>=ns[-1])
    intervals=[b-a for a,b in zip([0]+ns, ns)]
    assert all(v>0 for v in intervals)
    d=dict(MiB_s=size/M*1e9/total,elapsed_ns=total,first_ms=ns[0]/1e6 if ns else None,
           stalls=[(i,x/1e6) for i,x in enumerate(intervals,1) if x>=350000000])
    if size%M:
        d['partial_tail_ms']=(total-(ns[-1] if ns else 0))/1e6
    for drop in (1,16,32):
        if len(ns)>drop:
            d[f'after{drop}_MiB_s']=(len(ns)-drop)*1e9/(ns[-1]-ns[drop-1])
    if len(ns)>1:
        steps=intervals[1:]
        for q in (95,99):
            d[f'p{q}_ms']=sorted(steps)[math.ceil(q*len(steps)/100)-1]/1e6
        d.update(max_ms=max(steps)/1e6,max_MiB=steps.index(max(steps))+2)
    return d

def server(f, local, result):
    if local:
        prefix=f.name[:-len('-reader.json')]
        files=[f.with_name(prefix+'.stdout')]*2
        names=['before','drained']
    else:
        files=[f.with_name('nas-'+name+'.stdout') for name in ('before','post')]
        names=['nfs-before','http-drained' if f.parent.name.startswith('P6-') else 'nfs-drained']
    frames=[]
    for p,label in zip(files,names):
        if not p.is_file():return
        result.setdefault('frame_sha256',{})[p.name]=sha(p)
        lines=p.read_text().splitlines()
        first=next((i for i,l in enumerate(lines) if l.startswith('FRAME '+label+' ')),None)
        if first is None or 'END_FRAME '+label not in lines[first:]:return
        window=lines[first+1:lines.index('END_FRAME '+label,first)]
        fields={'uptime':float(lines[first].split()[2])}
        for l in window:
            if l.startswith(('BLOCK ','VM ','CPU ','NFSD ')):
                _,k,*values=l.split()
                fields[k]=list(map(int,values))
            if l.startswith('IRQ ') and 'sata_mv[0000:01:00.0]' in l:
                fields['sata']=[int(l.split()[2])]
        frames.append(fields)
    a,b=frames
    def delta(k,j=0):return b[k][j]-a[k][j]
    result['frame_s']=b['uptime']-a['uptime']
    result['vm']={k:delta(k) for k in a.keys()&b.keys() if k.startswith(('allocstall','pgscan','pgsteal','workingset_refault','pgmajfault'))}
    if 'cpu' in a and 'cpu' in b:
        result['busy_ticks']=sum(delta('cpu',i) for i in [0,1,2,5,6,7])
        result['busy_ms_MiB']=result['busy_ticks']*10/result['MiB']
        result['iowait_ticks']=delta('cpu',4)
    if 'sata' in a and 'sata' in b:result['irq']=delta('sata')
    if 'io' in a and 'io' in b:result['nfsd_read_B']=delta('io')
    if 'proc3' in a and 'proc3' in b:result['nfsd_READ']=delta('proc3',7)
    if all(k in a and k in b for k in ('rd0','rd1')):
        m={k:[delta(k,i) for i in (0,2,4,6)] for k in ('rd0','rd1')}
        nr=sum(t[0] for t in m.values())
        kib=sum(t[1] for t in m.values())/2
        result.update(members=m,reads=nr,reads_MiB=nr/result['MiB'],
                      mean_disk_KiB=kib/nr if nr else None,raw_surplus_KiB=kib-result['MiB']*1024)

def score(f):
    d=json.loads(f.read_bytes())
    local='step_ns' in d
    size=d['dose_B']
    out=dict(test=f.stem if local else f.parent.name,source_sha256=sha(f),MiB=size/M,offset_B=d.get('offset_B'))
    if local:
        t=list(accumulate(d['step_ns']))
        span=d['last_ns']-d['start_ns']
        assert sum(d['step_ns'])+d['tail_ns']==span
        out.update(request_KiB=d['request_KiB'],server_pages=d['pre_pages'],post_pages=d['post_pages'],
                   reader_ok=d['ok'] and d['close_rc']==0 and size==d['bytes_B'],
                   reader_cpu_ms_MiB=d['cpu_ns']/1e6/out['MiB'])
    else:
        t=d['delivery_ns']
        span=d['end_ns']-d['start_ns']
        out.update(request_KiB=d['read_size_B']/1024,advice=d.get('advice'),calls=d.get('syscall_count'),
                   client_pages=d.get('client_resident_before_pages'),server_pages=d.get('server_resident_before_pages'),
                   verified=d.get('integrity_verified'),comparable=d.get('comparable'))
        read=d.get('rpc_delta',{}).get('READ',{})
        rpc=read.get('operations')
        payload=d.get('payload_delta',{}).get('server_read')
        out.update(READ=rpc,client_B=payload,retrans=read.get('extra_transmissions'),
                   errors=read.get('errors'),timeouts=read.get('major_timeouts'))
        if rpc and payload is not None:
            out.update(payload_KiB=payload/1024/rpc,client_excess_KiB=(payload-size)/1024)
        if read.get('response_ms') is not None:
            out['concurrency']=read['response_ms']*1e6/span
    out.update(time_summary(t,span,size))
    server(f,local,out)
    return out

if __name__=='__main__':
    for name in sys.argv[1:]:
        print(json.dumps(score(Path(name)),sort_keys=True))
