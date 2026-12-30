"""ASYM-01. Read-only replay. Distinguish application events from link slots."""
import argparse
import collections
import hashlib
import itertools
import json
from pathlib import Path

M=1<<20
PINS={
'eth06/turn84-v1/plateau-84a.json':'8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065',
'opt02/v1/records.json':'fae885364113b8757feecd9607b1cc998df349a591cd546ac64548e58f423fa0',
'opt02phy/v1/http.json':'12e9f00ce31942e674ac6a4fdb0488f7d3c9fbd4cb4034a526d5552a4ce74341',
'sim07/v1/sim07-arm926-b01.json':'040ea843e7c37fa756bdc0123de779a34673862ebcb9896ed8b957da6dc57611',
'sim07/v1/sim07-arm926-b02.json':'9b8fa45d176158bd03eb5c0bdd0c3c750e30692cf482bb460eb17af02c50c3e3',
'tools/kirkwood-sim/opt02phy/nfs-review/samples.json':'8065f280e19c3fcd0895a5849603b7c53f7a49c1f2ef8e0c4123f752eade5a18'}

def need(ok):
    if not ok:
        raise ValueError('incompatible sample')

def q95(g):
    return sorted(g)[(95*len(g)-1)//100]

def long_gaps(g,t=0):
    threshold=q95(g)
    out=[]
    for gap in g:
        if gap>=threshold:
            out.append((t,t+gap))
        t+=gap
    return out

def count(windows,events,shift=0):
    return sum(a<t+shift<=b for a,b in windows for t in events)

def ceiling(windows,events):
    # For integer phase d, a < t+d <= b gives a-t+1 <= d < b-t+1.
    steps=collections.Counter()
    for a,b in windows:
        for t in events:
            steps[a-t+1]+=1
            steps[b-t+1]-=1
    best=active=0
    for d,change in sorted(steps.items()):
        active+=change
        best=max(best,active)
    need(active==0 and best<=len(events))
    return best

def bounds(g,h,step):
    holes=long_gaps(g)
    events=list(itertools.accumulate(h))
    return dict(n=len(holes),gap_sum_ns=sum(b-a for a,b in holes),
                shifted_max_B=ceiling(holes,events)*step,
                if_same_start_B=count(holes,events)*step)

def nfs(data):
    cases={}
    for run in ['up','down','duo']:
        d=data['runs'][run]
        need(d['kit']['probe']==data['runs']['up']['kit']['probe'])
        need(d['boot']['kernel']==data['runs']['up']['boot']['kernel'])
        for key,*v in d['records']:
            if key=='LIVE':
                size=int(v[1])//1024
            if key=='DOSE':
                name=v[0]
                dose,ns,cpu=map(int,v[1:])
            if key=='GAPS' and name in ('cold','peer1','peer2') and size in (32,64,256):
                g=list(map(int,v))
                need(len(g)==128 and sum(g)==ns and dose==8*M and min(g)>0)
                c=cases.setdefault(size,{})
                c[run if name=='cold' else name]=g
                c.setdefault('clients',{})[run if name=='cold' else name]=cpu
            if key=='READ:' and run=='duo':
                need(v[0]==v[1] and int(v[2])==int(v[-1])==0)
                cases[size]['pair_rpc']=int(v[0])
    out={}
    for size,c in cases.items():
        labels=['up','down','peer1','peer2']
        a,b,g,h=[c[k] for k in labels]
        lower=max(sum(g),sum(h))
        # Two repetitions of a single file are a sensitivity, not a second isolated file.
        out[size]=dict(elapsed_ns=[sum(c[k]) for k in labels],
            p95_ns=[q95(c[k]) for k in labels],client_cpu_ns=[c['clients'][k] for k in labels],
            pair_duration_floor_ns=lower,aggregate_ceiling_MiB_s=round(16e9/lower,3),
            pair_rpc=c['pair_rpc'],max_skew_for_gain_ns=[2*min(sum(a),sum(b))-sum(v) for v in (g,h)],
            first=bounds(g,h,65536),second=bounds(h,g,65536))
    return out

def http(data):
    out=[]
    for boot,d in data.items():
        if not d['fast']:
            continue
        for key,*row in d['rows']:
            if key=='PROFILE':
                app,ra=row
            if key=='GET':
                mode=row[0]
                size,ns,check=map(int,[row[2],row[4],row[5]])
            if key=='GAPS' and mode in ('one','two'):
                x=list(map(int,row))
                need(sum(x)==ns and size==32*M and min(x)>0)
                if mode=='one':
                    g=x
                    first=check
                else:
                    need(len(g)==32 and len(x)==256)
                    out.append(dict(boot=boot,app=app,ra_KiB=int(ra),elapsed_ns=[sum(g),sum(x)],
                        validation_wall_ns=[first,check],first=bounds(g,x,131072),second=bounds(x,g,M)))
    need(len(out)==32)
    return out

def mixed(data):
    out=[]
    for boot,run in data.items():
        for s in run['records']:
            key,*v=s.split()
            if key=='TEST':
                arm=v[0]
                sync=[]
                stamps=[]
            if key=='RUN':
                mode=v[0]
                start,end=map(int,v[2:4])
            if key=='GAPS':
                g=list(map(int,v))
                if mode=='RD':
                    holes=long_gaps(g,start)
                    need(sum(g)==end-start)
                else:
                    writer=g
            if key=='SYNC':
                sync.append(tuple(map(int,v)))
            if key=='STAMP':
                stamps.append((int(v[0]),int(v[1]),int(v[11])))
            if key=='WRITE-OK':
                need(arm==v[0] and len(sync)==8 and len(stamps)==9)
                events=[]
                t=start
                for i,(a,b) in enumerate(sync):
                    events.extend(list(itertools.accumulate(writer[16*i:16*i+16],initial=t))[1:])
                    need(events[-1]==a and a<=b<=stamps[i+1][0])
                    t=stamps[i+1][1]
                need(t==end and len(events)==128)
                # A bracketed counter increase establishes dispatch inside a gap
                # only if both entire samples lie inside that same gap.
                inside=[]
                for a,b in holes:
                    obs=[w for x,y,w in stamps if a<x<=y<=b]
                    if len(obs)>=2:
                        inside.append(obs[-1]-obs[0])
                out.append(dict(boot=boot,arm=arm,n=len(holes),write_accepted_B=65536*count(holes,events),
                    fsync_complete=count(holes,[y for _,y in sync]),dispatch_observable=len(inside),
                    dispatch_lower=sum(inside),gap_sum_ns=sum(b-a for a,b in holes),
                    gap_overlap_fsync_ns=sum(max(0,min(b,y)-max(a,x)) for a,b in holes for x,y in sync)))
    need(len(out)==14)
    return out

def sim07(data):
    out=[]
    for r in data['observed']['windows']:
        need(r['bytes']==M and sum(r['gaps_ns'])==r['elapsed_ns'])
        last=credited=0
        for req in r['requests']:
            work=req['cumulative_work']
            need(work>=last)
            credited+=(work-last) if req['pause'] else 0
            last=work
        need(last==r['work_completed'])
        out.append(dict(arm=r['arm'],elapsed_ns=r['elapsed_ns'],client_ns=r['client']['cpu_ns'],
                        pauses=r['pauses'],credits_on_pauses=credited,total_credits=last,
                        retrans_before_close=r['retrans_before_close']))
    return out

def slots(second=16,wait=4,serial=False,shared=False,rx=0,ack=0):
    """Illustrative QD1 stop/go. One slot to emit and deliver one quantum.
    Primary eligible after receive+ACK. A queued secondary is independent.
    rx extends primary reception after a secondary transmission. ack models
    delayed primary ACK under concurrency, without modifying receive times.
    """
    need(min(second,wait,rx,ack)>=0)
    t=ready=blocked=0
    sent=[0,0]
    delivered=[[],[]]
    occupancy=[]
    available=[32,second]
    while sent!=available:
        if t>=100000:
            raise ValueError('no progress')
        if t<blocked:
            which=None
        elif sent[0]<32 and t>=ready:
            which=0
        elif sent[1]<second and (not serial or sent[0]==32):
            which=1
        else:
            which=None
        t+=1
        occupancy.append(which)
        if which is None:
            continue
        sent[which]+=1
        arrival=t
        if which==0:
            arrival+=rx if t>1 and occupancy[-2]==1 else 0
            ready=arrival+(wait if sent[0]%4==0 else 0)
            if sent[1]<second and not serial:
                ready+=ack
            if shared and sent[0]<32:
                blocked=ready
        delivered[which].append(arrival)
    need(sent==available and list(map(len,delivered))==available)
    p=delivered[0]
    gaps=[b-a for a,b in zip([0]+p,p)]
    # Fixed 5-slot threshold set by the reference (4 idle + one transfer).
    holes=[(a,b) for a,b in zip([0]+p,p) if b-a>=5]
    finish=max(max(p),max(delivered[1],default=0))
    return dict(primary_end=p[-1],finish=finish,primary_p95=q95(gaps),primary_max=max(gaps),
                pause_slots=sum(b-a for a,b in holes),secondary_in_pauses=count(holes,delivered[1]),
                secondary_in_reference_idle=sum(o==1 and i<32+7*wait and i%(4+wait)>=4
                                                for i,o in enumerate(occupancy)),
                active_slots=len(occupancy)-occupancy.count(None),offered=available,
                sent=sent,delivered=list(map(len,delivered)))

def study():
    return {k:slots(**v) for k,v in {
        'isolated':dict(second=0),'serial':dict(serial=True),'independent':{},
        'common_stop':dict(shared=True),'rx_penalty':dict(rx=3),'ack_delayed':dict(ack=2),
        'saturated':dict(wait=0)}.items()}

def matched(holes,events,start,stop):
    # Only complete gaps within simultaneous transfers. No repeated marking.
    inner=[(a,b) for a,b in holes if start<=a<b<=stop]
    steps=[t for t in events if start<t<=stop]
    seen=sum(b-a for a,b in inner)
    credited=count(inner,steps)
    need(credited==sum(any(a<t<=b for a,b in inner) for t in steps))
    # Deterministic phase controls. Not an empirical distribution or test.
    controls=[count(inner,[start+1+(t-start-1+(stop-start)*i//16)%(stop-start)
                          for t in steps]) for i in range(1,16)]
    # Per connected gap, unknown progress since last 1 MiB mark
    # at entry and exit changes the total by strictly less than 1 MiB.
    components=[]
    for a,b in inner:
        if components and components[-1][1]==a:
            components[-1]=(components[-1][0],b)
        else:
            components.append((a,b))
    k=[count([(a,b)],steps) for a,b in components]
    return dict(n=len(inner),ns=seen,peer_marks=credited,
        peer_lower_MiB=sum(max(0,x-1) for x in k),peer_upper_MiB=min(256,sum(x+1 for x in k)),
        peer_marks_in_common=len(steps),unrelated_uniform=round(len(steps)*seen/(stop-start),2),
        marks_phase_min_max=[min(controls),max(controls)])

def ports(d):
    need(d['origin']=='physical' and not d['fit_allowed'] and d['md_no_io']
         and d['returned']['status']=='pass' and len(d['rows'])==8)
    streams={}
    for r in d['rows']:
        _,first,last,drain=r['time']
        g=[b-a for a,b in zip([0]+r['progress'],r['progress'])]
        role=r['role']
        need(min(g)>=0 and len(g)==256 and sum(g)==last-first and last<=drain)
        need(r['size_B']==256*M==r['tx']['tcp']['bytes_acked']==r['rx']['tcp']['bytes_received'])
        need(r['port']==r['sender' if role=='tx' else 'receiver'])
        arm='dual' if '-dual-' in r['id'] else 'solo'
        key=role,arm,r['port']
        need(key not in streams)
        streams[key]=dict(start=first,end=last,drain=drain,g=g,
                        metrics=dict(body_ns=sum(g),drained_ns=drain-first,
                        p95_ns=q95(g),max_ns=max(g),retrans=r['tx']['tcp']['total_retrans'],
                        dsack=r['tx']['tcp']['dsack_dups'],rto=r['tx']['tcp']['total_rto'],
                        rx_process_ns=r['rx']['cpu_ns'],tx_process_ns=r['tx']['cpu_ns']))
    out={}
    for role in ('tx','rx'):
        a,b=[streams[role,'dual',p] for p in ('ge0','ge1')]
        start,stop=max(a['start'],b['start']),min(a['end'],b['end'])
        need(start<stop)
        duration=max(a['end'],b['end'])-min(a['start'],b['start'])
        serial=sum(streams[role,'solo',p]['metrics']['body_ns'] for p in ('ge0','ge1'))
        stats=dict(common_ns=stop-start,elapsed_ns=duration,serial_ns=serial,
                   aggregate_MiB_s=round(512e9/duration,3),
                   drained_ns=max(a['drain'],b['drain'])-min(a['start'],b['start']))
        for p,v,w in [('ge0',a,b),('ge1',b,a)]:
            iso=streams[role,'solo',p]
            steps=list(itertools.accumulate(w['g'],initial=w['start']))[1:]
            holes=long_gaps(v['g'],v['start'])
            bounds=list(itertools.accumulate(v['g'],initial=v['start']))
            ref=[(x,y) for x,y in zip(bounds,bounds[1:]) if y-x>=q95(iso['g'])]
            stats[p]=dict(solo=iso['metrics'],dual=v['metrics'],
                          tail=matched(holes,steps,start,stop),
                          above_solo_p95=matched(ref,steps,start,stop))
        out[role]=stats
    return out

def report(root):
    def load(rel):
        p=root/rel if rel.startswith('tools/') else root/'wiki/docs/testing/evidence'/rel
        blob=p.read_bytes()
        need(hashlib.sha256(blob).hexdigest()==PINS[rel])
        return json.loads(blob)
    return dict(inputs=PINS,physical84a=ports(load('eth06/turn84-v1/plateau-84a.json')),readers=nfs(load('opt02/v1/records.json')),
                ranges=http(load('opt02phy/v1/http.json')),
                mixed=mixed(load('tools/kirkwood-sim/opt02phy/nfs-review/samples.json')),
                competition=sim07(load('sim07/v1/sim07-arm926-b01.json')),
                delayed=sim07(load('sim07/v1/sim07-arm926-b02.json')),
                illustration=study())

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[4])
    args=p.parse_args()
    print(json.dumps(report(args.root),indent=2,sort_keys=True))
