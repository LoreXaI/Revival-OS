# SPDX-License-Identifier: GPL-3.0-or-later
"""Check frozen QK-TCP wire, socket and guest data. No QEMU or network needed."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

PIN = 'd6e4d460b947c520e966bd160ffa9d30bd81b6606d2a59826c5dc026c2692b1e'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify_case(row, timer, prefix, immediate):
    require(row['reader']==('immediate' if immediate else 'after_covering_ack')
            and row['prefix_B']==prefix and (row['timer_snapshot'] is not None)==timer,
            'case order')
    require(row['exact'] and row['verified_B']==9*65536 and
            row['negotiated']==[dict(ts=True,sack_permitted=True)]*2, 'profile')
    for name in ('tx_guest','rx_guest','tx_socket'):
        group=row[name]
        for k,v in group['delta'].items():
            require(v==group['post'][k]-group['pre'][k] and v>=0, 'counter '+k)
    s=row['tx_socket']
    for sample in ('pre','sent','post'):
        require(s[sample]['mss_B']==1448 and not s[sample]['notsent_B'], 'socket profile')
    require(not s['pre']['total_retrans'] and not s['pre']['unacked']
            and not s['post']['unacked'], 'drain')
    events=row['events']
    require(events[0]['ns']==0 and events==sorted(events,key=lambda e:e['ns']), 'clock')
    sent=[e for e in events if 'seq' in e]
    fresh=[(e['seq'],e['end']) for e in sent if not e['repeat']]
    require(fresh==[(k,min(65536,k+1448)) for k in range(prefix,65536,1448)], 'geometry')
    repeated=[e for e in sent if e['repeat']]
    n=len(repeated)
    require(n<=1 and s['delta']==dict(bytes_retrans=376*n,bytes_acked=65536-prefix,
            total_retrans=n,total_rto=0,data_segs_out=len(sent),dsack_dups=n), 'TCP_INFO')
    acks=[e for e in events if 'ack' in e]
    require(acks[-1]['ack']==65536 and sum(e['dsack'] for e in acks)==n, 'ACK sequence')
    tx=row['tx_guest']['delta']
    rx=row['rx_guest']['delta']
    require({k:v for k,v in tx.items() if v}==({'TCPLossProbes':1} if n else {}), 'sender MIB')
    require(rx['DelayedACKs'] in (0,1), 'ACK timer')
    expected={'DelayedACKLost':1,'TCPDSACKOldSent':1} if n else {}
    if rx['DelayedACKs']:
        expected['DelayedACKs']=1
    require({k:v for k,v in rx.items() if v}==expected, 'receiver MIB')
    result=dict(prefix_B=prefix, reader=row['reader'], intermediate_ack_B=[e['ack'] for e in acks[:-1]],
                probes=tx['TCPLossProbes'], delayed_acks=rx['DelayedACKs'],
                unacked_after_write=s['sent']['unacked'], timer=row['timer_snapshot'])
    if n:
        first,copy=sent[-2:]
        ack,=acks
        require(not first['repeat'] and copy['repeat']==376 and all(
            e['seq']==65160 and e['end']==65536 and e['flags']==24 and 8 in e['options']
            for e in (first,copy)), 'repeated tail')
        require(copy['ts_delta']>first['ts_delta'] and first['ns']<copy['ns']<ack['ns']
                and ack['dsack'] and ack['sacks']==[[65160,65536]], 'DSACK order')
        result.update(tail_to_repeat_ns=copy['ns']-first['ns'],
                      repeat_to_dsack_ns=ack['ns']-copy['ns'],
                      tsval_advance=copy['ts_delta']-first['ts_delta'])
    return result


def check(raw):
    require(sha256(raw).hexdigest()==PIN, 'receipt')
    data=json.loads(raw)
    require(data['hz']==100 and not data['fit_allowed'], 'guest clock')
    for name in ('f6_native.py','f6_native.c','f6_guest.py','qk_tcp/endpoint.c',
                 'qk_tcp/run.py','sequence.py'):
        source=Path(__file__).parent/name
        require(sha256(source.read_bytes()).hexdigest()==data['pins'][name], name)
    plan=product((False,True),(5792,65160),(False,True))
    return [verify_case(r,*p) for r,p in zip(data['rows'], plan, strict=True)]


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]).read_bytes()),sort_keys=True,indent=2))
