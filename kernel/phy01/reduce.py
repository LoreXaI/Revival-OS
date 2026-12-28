#!/usr/bin/env python3
"""PY01 v1. Decode private raw captures. Never use a rejected trace as complete."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SCHEMA = {}
for group in ('12','34','5','67'):
    for key, fields in json.loads((HERE/f's{group}.json').read_text()).items():
        if key in SCHEMA or not 1<=len(fields)<=13 or len(set(fields[1:]))!=len(fields)-1:
            raise ValueError(key)
        SCHEMA[key]=fields

def require(test, why):
    if not test:
        raise ValueError(why)

def decode(data, mask, port, *, partial=False):
    require(64 <= len(data) <= 4194304,'size')
    magic,abi,bits,p,cap,n,lost,reason,start,deadline,end,generation=struct.unpack_from('<8I4Q',data)
    require(magic==0x31305950 and abi==1 and generation,'identity')
    require(0<bits<=127 and mask==bits and port==p and p<=65535 and
            bool(bits & 12)==bool(p),'scope')
    require(0<=n<=cap<=65535 and cap and len(data)==(1+n)*64,'length')
    require(start<=end<=deadline and 0<deadline-start<=30000000000,'clock')
    require((reason==1 and end<deadline) or (reason==2 and end==deadline),'stop')
    require(not lost or n==cap,'invalid losses')
    require(partial or (not lost and reason==1),'incomplete')
    prior=start
    rows=[]
    for ns,pid,g,e,*args in struct.iter_unpack('<QIHH12I',data[64:]):
        key=f'{g}.{e}'
        require(key in SCHEMA and (bits & (1<<(g-1))),'disabled or unknown event')
        tag,*names=SCHEMA[key]
        require(prior<=ns<=end and ns<deadline,'timestamp')
        require(not any(args[len(names):]),'unexpected field')
        vals=dict(zip(names,args))
        if g in (3,4):
            require(p in (vals['ports']>>16, vals['ports']&65535),'wrong port')
        rows.append((ns,pid,tag,vals))
        prior=ns
    return dict(abi=abi,mask=bits,port=p,generation=generation,capacity=cap,records=n,
                lost=lost,reason=reason,start_ns=start,end_ns=end,deadline_ns=deadline,
                sha256=hashlib.sha256(data).hexdigest(),
                counts=dict(Counter(r[2] for r in rows))),rows

def md(rows):
    # Start recording before check. Discard left-censored wait and speed samples.
    hz={}
    waits={}
    speeds=slow=marks=unanchored=0
    sample=[]
    arrays=[]
    for t,pid,tag,x in rows:
        k=(pid,x.get('minor'))
        if tag=='md_begin':
            hz[k]=x['hz']
            arrays.append(dict(max_sectors=(x['max_hi'] << 32) | x['max_lo'],
                               start_sector=(x['start_hi'] << 32) | x['start_lo'],
                               window_sectors=x['window'],depth=x['depth'],hz=x['hz']))
        if tag=='md_mark':
            marks+=1
        if tag=='md_speed':
            if k not in hz:
                unanchored+=1
                continue
            require(hz[k]>0,"MD clock")
            seconds=((x['jiffies']-x['mark']) & 0xffffffff)//hz[k]+1
            speed=((x['done_lo']-x['mark_cnt_lo']) & 0xffffffff)//2//seconds+1
            require(speed==x['currspeed'],'MD arithmetic')
            speeds+=1
            if speed>x['speed_min'] and speed>x['speed_max_checked']:
                slow+=1
        if tag=='md_wait_enter':
            require(k not in waits,'nested MD wait')
            waits[k]=[x['reason'],t,None,None,None]
        elif tag in ('sched_wake','sched_switch'):
            for (tid,_),w in waits.items():
                if tag=='sched_switch' and x['prev']==tid and w[2] is None:
                    w[2]=t
                elif tag=='sched_wake' and x['task']==tid and w[2] is not None and w[3] is None:
                    w[3]=t
                elif tag=='sched_switch' and x['next']==tid and w[3] is not None and w[4] is None:
                    w[4]=t
        elif tag=='md_wait_exit' and k in waits:
            why,at,out,wake,resume=waits.pop(k)
            require(x['reason']==why,'MD wait pairing')
            sample.append(dict(reason=why,elapsed_ns=t-at,
                               first_blocked_ns=None if wake is None else wake-out,
                               first_ready_ns=None if resume is None else resume-wake))
    return dict(arrays=arrays,checked=speeds,unanchored=unanchored,over_limit=slow,marks=marks,
                waits=sample,open_at_end=len(waits))

def rearm(rows):
    # A result can follow an IRQ that arrived immediately after writel().
    pending = {}
    counts = Counter()
    for ns, _, tag, x in rows:
        if tag == 'napi_request':
            port = x['ifindex']
            require(port not in pending, 'overlapping NAPI decisions')
            pending[port] = ns
        elif tag == 'napi_result':
            require(x['granted'] in (0,1), 'completion')
            require(x['granted'] or not x['mask_written'], 'forbidden rearm')
            if pending.pop(x['ifindex'], None) is None:
                counts['left_open'] += 1
            else:
                counts['granted' if x['granted'] else 'denied'] += 1
    return dict(counts, right_open=len(pending))


def rings(rows):
    # S2-only or S1+S2. Never pair an unsuccessful attempt by ordinal alone.
    pending={}
    durations=[]
    left=0
    for ns,_,tag,x in rows:
        if tag not in ('tx_ring','tx_reclaimed','tx_status','tx_drop','tx_map_error'):
            continue
        key=(x['ifindex'],x['queue'],x['ordinal'])
        if tag=='tx_ring':
            require(0<x['descriptors']<=x['occupied']<=x['ring_size'] and
                    x['first_slot']<x['ring_size'],'occupancy')
            for n in range(x['descriptors']):
                slot=key+((x['first_slot']+n)%x['ring_size'],)
                require(slot not in pending,'ambiguous generation')
                pending[slot]=(ns,None)
        elif tag in ('tx_map_error','tx_drop'):
            raise ValueError('failed transmission')
        else:
            slot=key+(x['slot'],)
            if tag=='tx_status':
                require(not x['force'] and not (x['cmd_sts']&1),'force or error')
                if slot in pending and not x['cmd_sts']>>31:
                    pending[slot]=(pending[slot][0],ns)
            elif slot in pending:
                begin,observed=pending.pop(slot)
                require(observed is not None,'missing returned ownership')
                durations.append(observed-begin)
            else:
                left+=1
    return dict(matched=len(durations),left_open=left,right_open=len(pending),
                max_publish_observation_ns=max(durations,default=None))

def summary(data,mask,port):
    report,rows=decode(data,mask,port)
    if mask&1:
        report['napi']=rearm(rows)
    if mask&16:
        report['md']=md(rows)
    if mask&2:
        report['tx']=rings(rows)
    if mask&12:
        report['tcp']=dict(head_B=dict(Counter(x['truesize'] for _,_,tag,x in rows if tag=='tcp_head')),
                           cookies=len({(x['cookie_lo'],x['cookie_hi']) for _,_,_,x in rows if 'cookie_lo' in x}),
                           fin_without_data=sum(bool(x['flags']&1) and not x['payload_bytes']
                                                for _,_,tag,x in rows if tag=='tcp_xmit_try'))
    return report

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('capture',type=Path)
    cli.add_argument('mask',type=int)
    cli.add_argument('port',type=int)
    a=cli.parse_args()
    require(a.capture.is_file() and a.capture.stat().st_size<=4194304,'regular bounded file')
    print(json.dumps(summary(a.capture.read_bytes(),a.mask,a.port),indent=2,sort_keys=True))
