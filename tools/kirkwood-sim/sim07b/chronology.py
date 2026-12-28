# SPDX-License-Identifier: GPL-3.0-or-later
"""Local pre-GRO / ACK timing. Only relative time, block numbers and counts."""
from collections import Counter
import json
from math import cos, sin, tau, hypot
from hashlib import sha256
from pathlib import Path
from statistics import median
from sim07.network import ROOT
from sim07.score import PUBLIC
from qk01.eth06.t0_85 import ack85

ACK='b910c3ffe88e2cd72123381ffa101c1b39caa7bea8fc2081f427ca1a2c11067b'
PIN='209dae8236dfdaee0a38a4c5b3f5d24de9ff236d990c5d4fd139b5db741c9f86'
BLOCK=65536
FILE=PUBLIC.parent/'v2/rx-clock.json'


def extract(root):
    close,origins,_=ack85.load(root)
    w=close['windows'][6]
    alias,manifest,_=origins[w['id']]
    def part(file):
        key=w['id']+'/capture/'+file
        return ack85.read(root/alias/key,manifest[key])
    stream=part('bank2.bin')
    proof=ack85.manual_rx(part('events.txt'),stream)
    events=ack85.decode_v2.decode(stream, proof['metadata'])['events']
    summary=ack85.boundaries(events,32<<20,BLOCK)
    rx={}
    covers={}
    ack=0
    for e in events:
        if e['kind']=='rx' and e['payload_B']:
            rx.setdefault(e['seq']//BLOCK+1,[]).append(e)
        if e['kind']=='tx':
            if e['ack']//BLOCK>ack//BLOCK:
                covers[e['ack']//BLOCK]=(e,e['ack']-ack)
            ack=e['ack']
    base=rx[1][0]['ns']
    rows=[]
    for i,delay in enumerate(summary['first_tail_to_ack_ns'],1):
        block=rx[i]
        tail=next(e for e in block if e['end']==i*BLOCK)
        cover,advance=covers[i]
        stop=next(e for e in events[tail['id']+1:tail['id']+150] if 'work_done' in e)
        if cover['ns']-tail['ns']!=delay or stop['begin_id']!=tail['begin_id']:
            raise ValueError('unaligned stream')
        rows.append([block[0]['ns']-base,tail['ns']-base,stop['ns']-base,
                     cover['ns']-base,advance,len(set(e['begin_id'] for e in block[:46]))])
    return dict(schema='sim07b-rx-clock-v1',sha256=proof['stream_sha256'],
                fields=['first_ns','tail_ns','tail_poll_end_ns','ack_ns','ack_advance_B','data_polls'],
                rows=rows)


def report():
    raw=FILE.read_bytes()
    archived=(ROOT/'t0-85-v1/ack.json').read_bytes()
    if sha256(raw).hexdigest()!=PIN or sha256(archived).hexdigest()!=ACK:
        raise ValueError('RX witness')
    doc=json.loads(raw)
    check=json.loads(archived)
    rows=doc['rows']
    lag=[r[3]-r[1] for r in rows]
    if (lag!=check['first_tail_to_ack_ns'] or doc['sha256']!=check['stream_sha256']
        or len(lag)!=512 or any(a>b or b>c for a,b,c,*_ in rows)):
        raise ValueError('wrong RX chronology')
    def concentration(times,period):
        # Circular mean length, with arbitrary zero. No claim of independence.
        angle=[tau*(t%period)/period for t in times]
        return round(hypot(sum(map(cos,angle)),sum(map(sin,angle)))/len(times),5)
    def describe(ids):
        selected=[rows[i] for i in ids]
        after=[max(0,r[3]-r[2]) for r in selected]
        phases={str(ms):dict(tail=concentration([r[1] for r in selected],ms*1000000),
                              ack=concentration([r[3] for r in selected],ms*1000000))
                for ms in (1,9,10,11,100,250)} if len(ids)>=10 else None
        return dict(n=len(selected),phase_by_ms=phases,over_1ms=sum(lag[i]>=1000000 for i in ids),
                    post_poll_fraction=sum(after)/sum(lag[i] for i in ids),
                    median_burst_ns=median(r[1]-r[0] for r in selected),
                    median_poll_remaining_ns=median(r[2]-r[1] for r in selected),
                    polls=dict(Counter(str(r[5]) for r in selected)),
                    advance_B=dict(Counter(str(r[4]) for r in selected)))
    def slow(limit):
        hit=[i for i,t in enumerate(lag) if t>=limit]
        return dict(ids=[i+1 for i in hit],adjacent_pairs=sum(i+1 in hit for i in hit),
                    phases_mod16=[sum(i%16==j for i in hit) for j in range(16)],
                    same_phase_pairs=sum(i+16 in hit for i in hit),
                    first_half=sum(i<256 for i in hit),summary=describe(hit))
    return dict(schema='sim07b-rx-phase-v1',ack_sha256=ACK,clock_sha256=PIN,fit=False,
                all=describe(range(512)),above_ns={str(n):slow(n) for n in (500000,1000000,2000000,3000000)},
                no_intermediate=describe([i for i,r in enumerate(rows) if r[4]==BLOCK]),
                block189=describe([188]),same_advance=describe([i for i,r in enumerate(rows) if r[4]==59744]))


if __name__=='__main__':
    import sys
    print(json.dumps(extract(Path(sys.argv[1])),sort_keys=True,indent=2))
