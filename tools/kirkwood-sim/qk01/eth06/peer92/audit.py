# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, repeatable audit of the sealed first successful TAP delivery."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from .decode import decode, review, BLOCK, DOSE
from .replay import flow, join_ranges
from ..analysis import require

DELIVERY='13f3673c003129d5fdb2a73f5c8517d62b018c86d072193e8d1c0429b7b34644'


def check(directory,evidence):
    def pinned(file,digest):
        raw=file.read_bytes()
        require(sha256(raw).hexdigest()==digest,'private delivery')
        return raw
    receipt=json.loads(pinned(evidence/'delivery.json',DELIVERY))
    require(receipt['state']=='complete' and len(receipt['cases'])==12,'closure')
    close=json.loads(pinned(evidence/'guest-closure.json',receipt['guest_closure_sha256']))
    require(close['guest_rc']==0 and close['captures']==4,'reap')
    for line in pinned(evidence/'SHA256SUMS',receipt['captures_sha256']).decode().splitlines():
        h,f=line.split()
        require(Path(f).name==f,'file')
        pinned(evidence/f,h)
    result=review(directory,evidence)
    for r,case in zip(result['cases'],receipt['cases'],strict=True):
        port=case['port']
        require(port==10000+r['index'] and case['bytes']==DOSE and case['on']==(r['phase']=='ON'),'slot')
        t=json.loads(pinned(directory/f'tap-{port}.json',case['sha256']))
        tail=[x for x in r['transcript'] if x.get('seq')==65160]
        require(tail and tail[0]['end']==65536,'tail')
        r['first_tail_to_ack_ns']=r['ack_ns']-tail[0]['ns']
        r['duplicate_to_ack_ns']=r['ack_ns']-tail[1]['ns'] if len(tail)>1 else None
        r['acks_before_end']=[x['ack'] for x in r['transcript'] if x.get('ack',65536)<65536]
        r['hold_actual_ns']=t['release_ns']-t['due_ns']+t['hold_ns']
        if not case['on']:
            continue
        meta=json.loads((evidence/f'{port}.json').read_text())
        pkts,_=decode((evidence/f'{port}.bin').read_bytes(),meta,t['client'])
        tx,rx=flow(pkts)
        copies=list(join_ranges(tx,[(BLOCK+65160,DOSE)]))[0]
        require(tx['unique_B']==DOSE and not tx['open_gap'],'byte coverage')
        probe=[x for x in r['timeline'] if x['event']=='probe_enter']
        arms=[x for x in r['timeline'] if x.get('armed') and x['nxt']==65536]
        retrans=[x for x in r['timeline'] if x['event']=='retransmit' and x['in_probe']]
        count=int(port in (10005,10008))
        require(len(arms)==1 and arms[0]['packets']==(1 if port==10007 else 42)
                and len(probe)==len(retrans)==r['fires']==count and
                len(copies)==count+1 and not r['acks_before_end'],'scenario')
        require(not r['delta']['total_rto'] and
                r['delta']['total_retrans']==r['delta']['dsack_dups']==rx['dsack_packets']==count
                and r['delta']['bytes_retrans']==376*count,'socket')
        require(r['rx_delta']['TCPDSACKOldSent']==r['rx_delta']['DelayedACKLost']==count,
                'guest counters')
        if count:
            a,p,s=arms[0],probe[0],retrans[0]
            require(p['new_B']==0 and p['retransmit_B']==376 and s['err']==0
                    and (s['seq'],s['end'])==(65160,65536) and
                    p['tick']>=a['expires_tick'] and p['ns']<tail[1]['ns']<r['ack_ns']
                    and any(e.get('dsack') and e['sacks']==[[65160,65536]]
                            for e in r['transcript']),'positive')
        r['tail_arm']=arms[0]
        r['arm_to_fire_ns']=probe[0]['ns']-arms[0]['ns'] if probe else None
    result.update(delivery_sha256=DELIVERY, qualification='guest replay only',hz=1000)
    return result


if __name__=='__main__':
    print(json.dumps(check(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
