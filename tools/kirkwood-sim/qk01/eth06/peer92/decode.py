# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode private metadata. Require independent TAP agreement before analysis."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys
from ..analysis import require
from ..sequence import _distance, _options
from .guest import CASES, DOSE

PACKET = struct.Struct('<QIIIHHBBBB40s28x')
TIMER = struct.Struct('<QQQBBBB14IiII')
FIELDS = ('ns now expires kind pending ca cpu srtt8 packets una nxt mss cwnd ssthresh '
          'lost sacked retrans high rto seq endseq err bits wnd').split()
NAMES = {3:'schedule_enter',4:'schedule_exit',5:'probe_enter',6:'probe_exit',7:'retransmit'}
BLOCK = DOSE-65536


def decode(raw,meta,port):
    end=meta['stopped']
    require(end['client_port']==port and end['tuple_bound'] and end['reason']=='stop'
            and meta['ready']['record_size']==96 and len(raw)==end['bytes']
            and hashlib.sha256(raw).hexdigest()==end['sha256']
            and not (end['drop_count'] or end['invalid']),'capture')
    c=end['counters']
    require(not any(c[x] for x in ('bad','lost','fragment','nonlinear','other')) and
            c['seen']*96==len(raw),'coverage')
    packets,timers=[],[]
    for off in range(0,len(raw),96):
        kind=raw[off+24]
        if kind in (1,2):
            ns,seq,ack,length,win,gso,_,flags,n,cpu,opt=PACKET.unpack_from(raw,off)
            require(n<=40 and not n%4,'options')
            _options(opt[:n],flags)
            packets.append(dict(kind=kind,ns=ns,seq=seq,ack=ack,length=length,
                                win=win,gso=gso,flags=flags,cpu=cpu,opts=opt[:n].hex()))
        else:
            require(kind in NAMES,'event kind')
            timers.append(dict(zip(FIELDS,TIMER.unpack_from(raw,off),strict=True)))
        require(meta['ready']['monotonic_ns']<=struct.unpack_from('<Q',raw,off)[0]
                <=end['monotonic_ns'],'outside guard')
    kinds=Counter(e['kind'] for e in packets)
    require((kinds[1],kinds[2],len(timers))==(c['rx'],c['tx'],c['timer']),'event counts')
    return (sorted(packets,key=lambda x:x['ns']),sorted(timers,key=lambda x:x['ns']))


def witness(packets,tap):
    """Match both directions independently. TAP is before ingress and after egress."""
    out={}
    for kind in (1,2):
        a=[x for x in packets if x['kind']==kind]
        b=[x for x in tap if x['kind']==kind]
        require(a and len(a)==len(b),'packet count')
        spans=[]
        for x,y in zip(a,b,strict=True):
            require(all(x[k]==v for k,v in y.items() if k!='ns'),'TAP header')
            spans.append((x['ns']-y['ns'])*(1 if kind==1 else -1))
        require(min(spans)>=0,'TAP order')
        out['rx' if kind==1 else 'tx']=dict(count=len(a),max_span_ns=max(spans),
            gso_multi=sum(x['gso']>1 for x in a))
    return out


def timeline(events,base,origin):
    """Emit relative sequences only. A second successful setter need not move expiry."""
    rows=[]
    arm=fire=None
    for e in events:
        k=e['kind']
        r={key:e[key] for key in ('packets','mss','ca','cwnd','ssthresh','lost','sacked',
                                  'retrans','rto','pending','wnd')}
        r.update(event=NAMES[k],ns=e['ns']-base,srtt_us=e['srtt8']/8,
                 una=_distance(e['una'],origin),nxt=_distance(e['nxt'],origin),
                 tick=e['now']-events[0]['now'],tlp_retrans=bool(e['bits']&4),
                 expires_tick=e['expires']-events[0]['now'] if e['pending'] else None)
        if k==3:
            require(arm is None,'unpaired schedule')
            arm=e
        if k==4:
            require(arm is not None,'missing schedule')
            r['accepted']=bool(e['bits']&2)
            r['armed']=r['accepted'] and e['pending']==5
            if r['armed']:
                r.update(rearm=arm['pending']==5,
                         expiry_delta_ticks=e['expires']-e['now'],
                         deadline_changed=arm['expires']!=e['expires'])
            arm=None
        if k==5:
            require(fire is None,'unpaired fire')
            fire=r
            fire.update(retransmit_B=0)
        if k==7:
            r.update(err=e['err'],seq=_distance(e['seq'],origin),
                     end=_distance(e['endseq'],origin),in_probe=fire is not None)
            if fire is not None and not e['err']:
                fire['retransmit_B']+=r['end']-r['seq']
        if k==6:
            require(fire is not None,'missing fire')
            fire.update(new_B=r['nxt']-fire['nxt'])
            fire=None
        rows.append(r)
    require(arm is None and fire is None,'open event')
    return rows


def review(directory,evidence):
    cases=[]
    pins={}
    def read(path):
        data=path.read_bytes()
        pins[path.name]=hashlib.sha256(data).hexdigest()
        return data
    for i,scenario in enumerate(CASES*3):
        port=10001+i
        r=json.loads(read(directory/f'tap-{port}.json'))
        require((r['prefix'],r['immediate'],r['hold_ns'])==scenario and
                r['on']==(4<=i<8) and r['port']==port and r['verified_B']==DOSE,'plan')
        tap=r['tap']
        base=next(x['ns'] for x in tap if x['kind']==2 and x['length'] and
                  _distance(x['seq'],r['origin'])==BLOCK+r['prefix'])
        delta={k:r['post'][k]-r['pre'][k] for k in ('total_retrans','bytes_retrans',
               'total_rto','dsack_dups','data_segs_out','bytes_acked')}
        require(delta['bytes_acked']==65536-r['prefix'],'dose')
        out=dict(index=i+1,phase=['OFF1','ON','OFF2'][i//4],prefix_B=r['prefix'],
                 immediate=r['immediate'],hold_ns=r['hold_ns'],delta=delta,
                 srtt_us=r['pre']['srtt_us'],sent_pending=r['sent']['unacked'],
                 ack_ns=next(x['ns']-base for x in tap if x['kind']==1 and x['ns']>=base
                             and _distance(x['ack'],r['origin'])==DOSE),
                 warmup_ns=base-r['start_ns'],rx_delta=r['rx']['delta'],
                 transcript=r['transcript'])
        if r['on']:
            meta=json.loads(read(evidence/f'{port}.json'))
            pkt,events=decode(read(evidence/f'{port}.bin'),meta,r['client'])
            out['verified']=witness(pkt,tap)
            tl=timeline(events,base,(r['origin']+BLOCK)%2**32)
            out['arms']=sum(e.get('armed',False) for e in tl)
            out['rearms']=sum(e.get('rearm',False) for e in tl)
            out['fires']=sum(e['event']=='probe_enter' for e in tl)
            out['timeline']=[e for e in tl if e['nxt']>=r['prefix']]
        cases.append(out)
    return dict(schema='eth06-peer92-guest-v1',fit_allowed=False,selection_allowed=False,
                cases=cases,pins=pins)


if __name__=='__main__':
    print(json.dumps(review(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
