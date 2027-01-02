"""Offline only. Python 3.10+. Usage: python3 -B series.py ROOT LABEL > OUT.json"""
import json,re,sys
from itertools import accumulate
from pathlib import Path
from reduce import score,M,sha,time_summary,server
from compare import compare

def stream(f,d):
    paired='large' in d
    primary=d['large'] if paired else d
    size=primary['bytes_B'] if paired else primary['delivered_B']
    span=primary['end_ns']-primary['start_ns']
    a=dict(test=f.parent.name,source_sha256=sha(f),MiB=size/M,offset_B=d.get('offset_B'),verified=d['integrity_verified'],server_pages=d['primary_server_pages'])
    a.update(time_summary(primary['delivery_ns'],span,size))
    if paired:
        mini=d['mini']
        delay=mini['start_ns']-primary['start_ns']
        end=mini['end_ns']-primary['start_ns']
        p=primary['delivery_ns']
        prior=sum(t<=delay for t in p)
        during=sum(delay<t<=end for t in p)
        # Intervals whose interiors cross the secondary reader's lifetime.
        concurrent=[(t-v)/1e6 for v,t in zip([0]+p,p) if t>delay and v<end]
        a.update(request_KiB=primary['read_size_B']/1024,calls=primary['syscall_count'],
                 pair_MiB=(size+mini['bytes_B'])/M,client_pages=d['client_resident_before_pages'],
                 mini_server_pages=d['mini_server_pages'],secondary_MiB=mini['bytes_B']/M,
                 secondary_offset_ms=d['schedule_ms'],secondary_lag_ms=d['secondary_lag_ms'],
                 secondary_ms=mini['delivery_ns'][0]/1e6,overlap_ms=d['overlap_ns']/1e6,
                 primary_before_MiB=prior,primary_marks_during=during,max_crossing_ms=max(concurrent,default=None),
                 paired_ok=primary['verified'] and mini['verified'] and d['server_drained'] and not d['comparison_limited'])
        t,u=[d['client_'+s]['counters'] for s in ('before','after')]
        def diff(k):return u['rpc']['READ'][k]-t['rpc']['READ'][k]
        n=diff('operations')
        client=u['bytes']['server_read']-t['bytes']['server_read']
        a.update(READ=n,retrans=diff('transmissions')-n,errors=diff('errors'),timeouts=diff('major_timeouts'),
                 client_B=client,payload_KiB=client/n/1024 if n else None,client_excess_KiB=client/1024-a['pair_MiB']*1024,
                 concurrency=diff('response_ms')*1e6/(max(mini['end_ns'],primary['end_ns'])-primary['start_ns']))
    else:
        a.update(status=d['status'],closure=d['closure'],first_body_ms=d['first_body_ns']/1e6)
    server(f,False,a)
    if paired:
        for key in ('busy_ms_MiB','reads_MiB'):
            if key in a:a[key]*=a['MiB']/a['pair_MiB']
        if 'raw_surplus_KiB' in a:a['raw_surplus_KiB']-=mini['bytes_B']/1024
    return a

def sample(f):
    d=json.loads(f.read_bytes())
    local='step_ns' in d
    a=stream(f,d) if f.name=='stream.json' else score(f)
    if local:
        a['profile']='P1'
        a['delivery_ns']=list(accumulate(d['step_ns']))
    else:
        a['profile']=a['test'].split('-')[0]
        a['delivery_ns']=d.get('large',d)['delivery_ns']
        if 'bdi_kib' in d:a['bdi_KiB']=d['bdi_kib']
        if d.get('interruption'):
            a['planned_stop_ms']=d['interruption']['wait_ns']/1e6
            a['arrival_MiB']=d['arrival_MiB']
        if f.with_name('partial-warm-reader.json').exists():
            a['warmup_MiB']=json.loads(f.with_name('partial-warm-reader.json').read_text())['bytes_B']/M
            h=f.with_name('partial-warm-reader.json')
            if h.exists():
                def snapshot(name):
                    file=f.with_name(name+'.stdout')
                    lines=file.read_text().splitlines()
                    cpu=next(l for l in lines if l.startswith('CPU cpu ')).split()[2:]
                    disk=[list(map(int,next(l for l in lines if l.startswith('BLOCK '+role+' ')).split()[2:])) for role in ['rd0','rd1']]
                    return [sum(int(cpu[i]) for i in [0,1,2,5,6,7])]+[sum(d[i] for d in disk) for i in [0,2,4,6]]+[int(cpu[3]),int(cpu[4])]
                first,warm,end=map(snapshot,['nas-before','partial-warm','nas-post'])
                a['warm_frame_sha256']=sha(f.with_name('partial-warm.stdout'))
                a['edges']=[]
                for name in ['nas-before','partial-warm','nas-post']:
                    lines=f.with_name(name+'.stdout').read_text().splitlines()
                    up=float(next(l for l in lines if l.startswith('FRAME ')).split()[2])
                    a['edges'].append(dict(uptime_s=up,rd1=list(map(int,next(l for l in lines if l.startswith('BLOCK rd1 ')).split()[2:]))))
                for name,x,y in [('preload',first,warm),('delivery',warm,end)]:
                    a[name]=dict(zip(['busy_ticks','reads','read_sectors','writes','written_sectors','idle_ticks','iowait_ticks'],[j-i for i,j in zip(x,y)]))
                assert end[0]-first[0]==a['busy_ticks'] and end[1]-first[1]==a['reads']
                a['warmup_sha256']=sha(h)
                a['warmup_offset_B']=json.loads(h.read_text())['offset_B']
                a['warmup_pre_pages']=json.loads(h.read_text())['pre_pages']
                a['warmup_post_pages']=json.loads(h.read_text())['post_pages']
    return a

def main(root,label):
    assert re.fullmatch('[a-zA-Z0-9_-]+',label)
    files=list(root.glob('large/long-*-reader.json'))+list(root.glob('P*-*/dose.json'))+list(root.glob('P*-*/stream.json'))
    assert files and all(re.fullmatch(r'P[0-9]+(?:mix)?-[0-9]+/(dose|stream).json|large/long-[a-z0-9-]+-reader.json',str(f.relative_to(root))) for f in files)
    rows=[sample(f) for f in sorted(files,key=lambda f:f.stat().st_mtime_ns)]
    groups={}
    for a in rows:groups.setdefault(a['profile'],[]).append(a)
    out=dict(series=label,rows=rows,AA={},gaps=[])
    for key,g in groups.items():
        if len(g)>=2:
            out['AA'][key]={k:{'range':max(v['G512'])-min(v['G512']),'resolution':v['step']} for k,v in compare(g).items()}
    for two,four,five in zip(*(groups.get(k,[]) for k in ('P2','P4','P5'))):
        metrics={}
        for k in ('MiB_s','after16_MiB_s','after32_MiB_s'):
            x,y,z=[a[k] for a in (two,four,five)]
            metrics[k]={'abs24':abs(y-x),'abs25':abs(z-x),'spread':max(x,y,z)-min(x,y,z)}
        out['gaps'].append(dict(samples=[a['test'] for a in (two,four,five)],metrics=metrics))
    out['scripts']={f.name:sha(f) for f in (Path(__file__).with_name(k) for k in ('series.py','reduce.py','compare.py'))}
    print(json.dumps(out,sort_keys=True,allow_nan=False,indent=2))
if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])
