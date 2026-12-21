#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline X0D prior, single-engine and single CPU, exclusive of live trials."""
import argparse, hashlib, json, sys
from pathlib import Path
if sys.flags.optimize: raise RuntimeError("Run without -O")
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('repo',type=Path)
p.add_argument('--quantum-ns',type=int,default=500_000)
p.add_argument('--horizon-ms',type=int,default=500)
p.add_argument('--common-ms',type=int,default=50)
args=p.parse_args()
root = args.repo.resolve()
sim = root
qk=sim/'tools/kirkwood-sim/qk01'
sys.path.insert(0,str(qk))
from mem03.model import Core, Slice, split, simulate
from mem03.probe.plan import reduced
from math import ceil
arch=sim/'wiki/docs/testing/evidence/qk01/mem03-xor-turn-v1/qd.json'
pins={}
def pinned(path, want=None):
    raw=path.read_bytes()
    h=hashlib.sha256(raw).hexdigest()
    if want: assert h==want
    pins[str(path.relative_to(root))]=h
    return raw

for f in (qk/'mem03/model.py',qk/'mem03/probe/plan.py',qk.parent/'core/clock.py',
          qk/'mem03/probe/count/v3-count.patch', qk/'mem03/probe/xor_lab_v3.c'):
    pinned(f)
old=reduced()
data=json.loads(pinned(arch,'87422b801f7432a6f114c47c0eea5af48532a1cd2fcfe9252ccb64cb3db68b60'))
rows={}
arms=('cpu','qd1','qd2')
sizes=(16384,262144)
for i,(l,k) in enumerate(zip(data['rows'],old['cases'],strict=True),1):
    r=dict(zip(data['fields'],l,strict=True))
    assert r['seq']==i and r['verified'] and not (r['error'] or r['held'] or r['sealed'])
    if k['phase']!='matrix' or r['size_B'] not in sizes: continue
    arm='cpu' if r['mode']=='cpu' else 'qd'+str(r['depth'])
    assert k['command']==f"{r['mode']} xor3 {r['size_B']} {r['reps']} 00 reuse8 {r['depth']}"
    assert r['logical_B']==16777216 and r['checked']==r['completed']==r['reps']
    assert r['src_offset']==r['dst_offset']==0 and r['pattern']=='reuse8' and r['slots']==8
    if arm!='cpu':
        assert r['mode']=='dma0' and r['issued']==r['callbacks']==r['reps']
        assert r['waves']==sum(r['pending_at_last_return'])==r['reps']//r['depth']
        assert r['maps']==r['unmaps']==r['reps']*4
    rows[r['size_B'], k['replica'],arm]=r
assert len(rows)==18

Q=args.quantum_ns
H=args.horizon_ms*10**6
G=args.common_ms*10**6
assert 0<G<H<=1_000_000_000 and Q>0
def run(cnt, cpu, path, depth, priority):
    """Infinite ready sentinel at equal work quantum. FIFO or ready writer first."""
    c=Core()
    app=[]
    returned_times=[]
    context='deferred' if priority else 'task'
    def serve():
        t=c.now
        def end():
            app.append(c.now-t)
            returned_times.append(c.now)
            if c.now<1_000_000_000 or not engine_cpu: serve()
        c.submit('app','task',lambda:Slice(Q,0,end))
    # Sentinel already runnable, no simulated disruption of cache from a boot.
    done=issued=callbacks=engine_end=peak=wake=both=overlap=blocked=readywait=0
    engine_cpu=[]
    sleeping=None
    last=None
    def wave():
        nonlocal issued,engine_end,peak,wake,both,overlap,sleeping,last
        if done==cnt:
            engine_cpu.append((c.now,c.app))
            return
        if path is None:
            c.submit('scalar',context, lambda:Slice(cpu,0,retire))
            return
        assert done==callbacks==issued and cnt%depth==0
        # Both maps belong to the same writer. No artificial yield inside a wave.
        def sent():
            nonlocal issued,engine_end,peak,both,sleeping,last
            issued+=1
            start=max(c.now,engine_end)
            engine_end=start+path.engine
            ident=issued
            def begin():
                assert not c.running_device
                c.running_device=True
            def finish():
                assert c.running_device
                c.running_device=False
                c.submit('callback','irq',lambda:Slice(path.callback,path.callback,lambda:returned(ident)))
            c.at(start,'engine',begin)
            c.at(engine_end,'done',finish)
            peak=max(peak,issued-callbacks)
            if issued%depth:
                submit()
            else:
                sleeping=c.now
                if issued-callbacks==2:
                    both+=1
                    last=c.now
        def submit():
            c.submit('map',context,lambda:Slice(path.submit,0,sent))
        submit()
    def retire():
        nonlocal done
        done+=depth
        # CPU-only arm remains runnable. Model an equal share in chunks, not
        # unbounded writer starvation of the reader under strict IRQ priority.
        if path is None and priority and done<cnt and done%max(1,5_000_000//cpu)==0:
            c.at(c.now+(5_000_000//cpu or 1)*cpu,'yield',wave)
        else:
            wave()
    def returned(ident):
        nonlocal wake,callbacks,sleeping,blocked,readywait,last,overlap
        callbacks+=1
        assert callbacks==ident and callbacks<=issued
        if last is not None:
            overlap+=c.now-last
            last=None
        if sleeping is not None:
            wake+=1
            blocked+=c.now-sleeping
            sleeping=None
            notified=c.now
            def resume():
                nonlocal sleeping,readywait
                readywait+=c.now-notified
                if callbacks<issued:
                    sleeping=c.now
                    return Slice(0,0,lambda:None)
                return Slice(path.reclaim*depth,0,retire)
            c.submit('wake',context,resume)
    serve()
    wave()
    c.run(G)
    common_n=len(app)
    c.run(H)
    appcpu=c.app
    obs=app[:]
    c.run(1_000_000_000)
    one_second=app[:]
    while c.events:
        assert not c.stopped
        c.run(c.events[0][0])
    assert done==cnt and not c.ready and not c.current and not c.running_device and len(engine_cpu)==1
    assert callbacks==issued==(cnt if path else 0)
    wall,at_end=engine_cpu[0]
    cost=(path.host if path else cpu)*cnt
    assert c.busy-c.app==cost and wall-at_end==cost and c.device==(path.engine*cnt if path else 0)
    if path:
        assert blocked+readywait+cost-path.callback*cnt<=wall
        assert 0<=both<=cnt//depth and 0<=overlap<=wall
    assert G<wall and obs
    def p95(sample): return sorted(sample)[ceil(.95*len(sample))-1] if sample else None
    concurrent=[v for t,v in zip(returned_times,app,strict=True) if t<=wall]
    return dict(xor_wall_ns=wall,xor_cpu_ns=cost,callback_cpu_ns=cnt*path.callback if path else 0,
        device_ns=c.device,blocked_ns=blocked,runnable_after_wake_ns=readywait,
        application_cpu_H_ns=appcpu,system_busy_H_ns=H,idle_H_ns=0,
        completed_common=common_n,completed_H=len(obs),p95_gap_H_ns=p95(obs),
        p95_gap_xor_ns=p95(concurrent),max_gap_H_ns=max(obs),
        completed_1s=len(one_second),p95_gap_1s_ns=p95(one_second),
        cpu_parity_H_ns=H-appcpu,reader_B_common=common_n*131072,
        writer_model_cpu_ns=cost-(cnt*path.callback if path else 0),
        completed_xor=sum(t<=wall for t in returned_times),p95_gap_common_ns=p95(obs[:common_n]),
        parity_done_by_horizon=wall<=H,reader_bytes_H=131072*len(obs),
        writer_map_prep_submit_ns=(path.submit*cnt if path else 0),
        writer_reclaim_residual_ns=(path.reclaim*cnt if path else 0),
        writer_scalar_ns=(cost if not path else 0),
        wake_events=wake,callbacks=callbacks,irq_assumed=callbacks,peak_pending=peak,
        waves_both=both,waves=cnt//depth if path else 0,both_pending_ns=overlap)
order=[]
out=[]
for rep in (1,2,3):
    for size in sizes:
        a=rows[size,rep,'cpu']
        q=rows[size,rep,'qd1']
        n=a['reps']
        cpu=round((a['end_ns']-a['start_ns'])/n)
        d=dict(wall_ns=(q['end_ns']-q['start_ns'])/n,phases_ns={
            k:q[k]/n for k in ('map_ns','prep_ns','submit_to_cb_ns','unmap_ns')})
        for arm in arms[rep-1:]+arms[:rep-1]:
            r=rows[size,rep,arm]
            order.append(dict(id=f"mem03-ready-{len(order)+1:02d}",replica=rep,size_B=size,arm=arm,command=old['cases'][r['seq']-1]['command']))
        for share,priority in ((10,True),(10,False),(40,True)):
            for idx,arm in enumerate(arms):
                path=split(d,share) if idx else None
                trial=run(n,cpu,path,idx or 1,priority)
                # Cross-check unmodified MEM-03 baseline with no application.
                noapp=simulate(cpu,path,depth=idx or 1,count=32,load=0,size=size)
                assert noapp['cpu_work_ns']*n==trial['xor_cpu_ns']*32
                out.append(dict(id=next(t["id"] for t in order if t["replica"]==rep and t["size_B"]==size and t["arm"]==arm),replica=rep,size_B=size,arm=arm,share_pct=share,
                    priority=priority,prior_cpu_seq=a['seq'],prior_qd1_seq=q['seq'],
                    noapp_32_ns=noapp['work_end_ns'],**trial))
assert len(order)==18 and len(out)==54
print(json.dumps(dict(schema='mem03-md-prior-v1',fit_allowed=False,source_kind='simulated',
    main='6fdc09c06b732a261fc7050324d702f64ff1c979',simulator='c3812640cf93079dc8aeda8e22f5e2f77a595277',
    primary=dict(share_pct=10,priority=True),quantum_ns=Q,horizon_ns=H,common_ns=G,
    prior_manifest_sha256="a37ac00c4b39201b05f8e69d4fff06b0d031f951915392144c549e0c01bde1a6",
    reader_B=131072,simulator_inputs=pins,
    predictions=sorted((r for r in out if r["priority"] and r["share_pct"]==10),
                       key=lambda r:r["id"])),sort_keys=True,indent=2))
