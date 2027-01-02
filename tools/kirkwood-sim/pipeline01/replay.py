# SPDX-License-Identifier: GPL-3.0-or-later
"""PIPELINE-01. Public inputs only. No imports from physical controllers."""
from pathlib import Path
import json
from subprocess import check_output
from itertools import accumulate
from read04.first import require,sha
from read04.front import service, M, MS
from .chain import simulate

HERE=Path(__file__).parent
REF='48dbb568ffedd322ef8634f4c25f8de92a6c4c49'
BASE='ed3ebf46e35db57bac6e08a6a190edb514dc081b'
DIR='wiki/docs/testing/evidence/'
INPUTS={
    'single':'nfs-read-01-v1/nfs.json','multi':'nfs-read-01b-v1/data.json',
    'prior':'services-v1/nfs.json','local':'services-v1/local.json'}
def source(commit,path):
    return check_output(['git','show',commit+':'+path],cwd=HERE)

def archived():
    manifest=[]
    data={}
    for key,file in INPUTS.items():
        path=DIR+'grow512-191/'+file
        raw=source(REF,path)
        check=source(REF,path.rsplit('/',1)[0]+'/SHA256SUMS.txt').decode()
        require(sha(raw)+'  '+path.split('/')[-1] in check.splitlines(),'checksum '+path)
        manifest.append(dict(commit=REF,path=path,sha256=sha(raw)))
        data[key]=json.loads(raw)
    path=DIR+'raid1-read-04/nfs-v1/analysis.json'
    raw=source(BASE,path)
    manifest.append(dict(commit=BASE,path=path,sha256=sha(raw)))
    ram={n:v for n,v in json.loads(raw)['physical'].items() if n.startswith('ram')}
    rows={}
    for group,tests in data.items():
        for r in tests:
            if group=='prior' and 'read' not in r:
                require(r['test']=='nfs-1-counter-contract-veto','unexpected veto')
                continue
            if group=='local':
                if r['test'] not in ('long-a','long-b'):
                    continue
                t=list(accumulate(r['step_ns']))
            else:
                require(r['verified'],'payload')
                t=r['delivery_ns']
            if len(t)!=264:
                require(group=='multi' and 'read' not in r,'dose')
                continue # Outside full dose, retained in source data
            elapsed=r.get('elapsed_ns',t[-1])
            require(t[0]>0 and elapsed>=t[-1] and all(x<y for x,y in zip(t,t[1:])), 'clock')
            gaps=sorted(y-x for x,y in zip(t,t[1:]))
            members=r['blocks'] if group=='local' else r['members']
            disks=[members[d] for d in ('rd0','rd1')]
            x=dict(group=group,MiB_s=264e9/elapsed,rest_MiB_s=263e9/(t[-1]-t[0]),
                   after16_MiB_s=248e9/(t[-1]-t[15]),first_ms=t[0]/MS,
                   p99_ms=gaps[260]/MS,max_ms=gaps[-1]/MS,
                   member_reads=[d[0] for d in disks],member_sectors=[d[1 if group=='single' else 2] for d in disks],
                   irq=r.get('irq'), refault=r.get('vm',{}).get('workingset_refault_file'))
            # Descriptive partition. Keep all slow steps and the full dose.
            # Remove both their bytes and time from the complementary rate.
            steps=[t[0]]+[b-a for a,b in zip(t,t[1:])]
            long=[(i,round(v/MS,5)) for i,v in enumerate(steps,1) if v>350*MS]
            other=[v for v in steps if v<=350*MS]
            x.update(over350_MiB_ms=long,other_steps_MiB_s=round(len(other)*1e9/sum(other),5)
                     if other else None,trailer_ms=(elapsed-t[-1])/MS)
            if 'cpu' in r:
                x['global_cpu_ms_MiB']=sum(r['cpu'][i] for i in [0,1,2,5,6,7])*10/264
            if 'read' in r:
                rpc=r['read']
                require(not any(rpc[k] for k in ('extra_transmissions','errors','major_timeouts')),'RPC error')
                op=rpc['operations']
                payload=r['client_B']/1024/op
                depth=rpc['response_ms']*MS/elapsed
                x.update(ops=op,KiB_rpc=payload,ms_rpc=rpc['response_ms']/op,
                         response_depth=depth,execute_depth=rpc['execute_ms']*MS/elapsed,
                         proxy_KiB=depth*payload,client_KiB=r['client_B']/1024)
            rows[r['test']]={k:round(v,5) if isinstance(v,float) else v for k,v in x.items()}
    return dict(sources=manifest,ram=ram,rows=rows)

def compare(data):
    # Scales from separate native local and warm transfers. Keep all cold
    # network timings for falsification, without tuning on their residuals.
    r=data['rows']
    local=r['long-b']['rest_MiB_s']
    # Preserve the fixed 50us/command as part of service, not on top of
    # the observed local envelope. Only a conditional pace, not disk timing.
    rate=.5/(.5/local-50e-6)
    forecasts={}
    hot={}
    for rpc,name in ((128,'bdi-4-128'),(256,'bdi-3-256')):
        # A global NAS observation, not the marginal cost of a new worker.
        # Never charge these ticks again as IRQ, protocol or storage time.
        warm=r[name]
        cpu=warm['global_cpu_ms_MiB']
        hot[rpc]=dict(source=name,cpu_ms_MiB=cpu,warm_rest_MiB_s=warm['rest_MiB_s'],
                      effective_core_fraction=cpu*warm['MiB_s']/1000,
                      additional_ms_MiB_at_98=1000/98-cpu,
                      sensitivity_MiB_s={str(delta):round(min(warm['rest_MiB_s'],local,1000/(cpu+delta)),3)
                                          for delta in (0,1,2,3,4)})
        wire=warm['rest_MiB_s']
        for phase in (-128,0):
            forecasts[f'{rpc}-{phase}']=simulate(rpc=rpc,disk=rate,wire=wire,phase=phase)
    errors={}
    for name,row in r.items():
        if row['group']!='single':
            continue
        rpc=128 if row['ops']==2112 else 256
        # Treat SEQ as near-256 explicitly; 1057 RPCs are not 1056.
        estimates=[forecasts[f'{rpc}-{p}']['MiB_s'] for p in (-128,0)]
        errors[name]=dict(observed_minus_model_MiB_s=[round(row['MiB_s']-e,3) for e in estimates],
                          modeled_ops=264*M//rpc,actual_ops=row['ops'])
    return dict(local=local,hot=hot,rate=rate,forecast=forecasts,errors=errors)

def phase_delay(index):
    return 128 if not index & 32 else 0

def suite():
    data=archived()
    screen={}
    for rpc in (128,256):
        for delta in (-128,-64,0,64):
            for depth in (1,2,3,4):
                opts=dict(phase=delta,depth=depth,rpc=rpc)
                s=simulate(**opts,trace=True)
                screen[f'{rpc}-{delta}-{depth}']=s
    rows={}
    for start in (0,64,128,192):
        for phase in (-128,-64,0,64):
            index=(start+16768+phase-128)//4
            rows[f'{start}-{phase}']=dict(absolute_marker=index,
                REF=simulate(256,phase=phase)['MiB_s'],
                aligned=simulate(256,phase=phase+phase_delay(index))['MiB_s'],
                constant=simulate(256,phase=phase+128)['MiB_s'])
    # Transport payload quota is not Linux sk_sndbuf or advertised window.
    quota=(64,128,192,256,320,384,512,1024)
    budgets={}
    for rpc in (128,256):
        for workers in (1,2):
            for phase in (-128,0):
                for cell in (4,64):
                    for ack in (200,2000):
                        key=f'{rpc}-{workers}-{phase}-{cell}-{ack}'
                        budgets[key]=[simulate(rpc,phase=phase,cell=cell,workers=workers,
                                               socket=q,ack_us=ack,stop=32*M)['MiB_s'] for q in quota]
    stress={}
    for rpc in (128,256):
        for fault in ('park','spin','allocstall','lost','tlp','reorder','loss','disconnect','EIO',None):
            stress[f'{rpc}-{fault}']=simulate(rpc,fault=fault)
        for label,kwargs in dict(slow=dict(wire=25),RAM=dict(disk=0),slow_media=dict(disk=40),
                                 client=dict(client_us=800),single=dict(workers=1),
                                 serial=dict(depth=1),socket=dict(socket=128),
                                 ack=dict(socket=128,ack_us=2000)).items():
            stress[f'{rpc}-{label}']=simulate(rpc,phase=-128,**kwargs)
    lead={}
    for rpc in (128,256):
        for q in (0,64,128,192,256,320,384):
            lead[f'{rpc}-{q}']=[simulate(rpc,lead=q,wait_marker=b) for b in (False,True)]
    transport={str(q):service('one',cap=110,queue_kib=q) for q in (0,*quota)}
    stops={}
    for p in (0,-128,-64,64):
        for size in (16384,16576,16768,16896,17408,20480):
            s=simulate(64,phase=p,stop=size)
            stops[f'{p}-{size}']=[s['grants'],s['unused_KiB']]
    return dict(physical=data,comparison=compare(data),screen=screen,phase=rows,stops=stops,
                quota_KiB=quota,budgets=budgets,stress=stress,lead=lead,delivery=transport)

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    print(json.dumps(suite(),sort_keys=True,indent=1))
