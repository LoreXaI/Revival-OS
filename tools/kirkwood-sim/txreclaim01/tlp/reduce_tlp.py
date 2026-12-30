# SPDX-License-Identifier: GPL-2.0
"""TX-RECLAIM-01. Delta per socket, contatori host e geometrie compatibili."""
import argparse
from hashlib import sha256
import json
from math import gcd
import os
from pathlib import Path
import subprocess

SHA = '9a8e73e16184e16a1b5879b95654eea0cff85bab'
RING = '32ac9874ee041d58bc73e54ec7714f5bf17f6b01'
BLOCK = 65536
MSS = 1448
PEER = ('TCPLossProbes TCPLossProbeRecovery TCPFastRetrans TCPTimeouts TCPSpuriousRTOs '
        'TCPLossFailures TCPDSACKRecv TCPDSACKRecvSegs TCPDSACKIgnoredNoUndo').split()
NAS = 'TCPDSACKOldSent TCPOFOQueue TCPToZeroWindowAdv'.split()
SOCKET = ('total_retrans dsack_dups bytes_retrans total_rto total_rto_recoveries '
          'rwnd_limited_us busy_time_us').split()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def read(path, pins, rev=SHA):
    ref = rev+':wiki/docs/testing/evidence/'+path
    raw = subprocess.check_output(['git', '--no-replace-objects', 'show', ref],
                                  env=dict(os.environ, GIT_NO_LAZY_FETCH='1'))
    pins[ref] = sha256(raw).hexdigest()
    return json.loads(raw)


def select(d, keys):
    result = {k:d[k] for k in keys}
    check(all(type(n) is int and n >= 0 for n in result.values()), 'delta')
    return result


def filtered(d, turn):
    s, r = d['sender'], d['receiver']['delta']
    frame = d['edge'] if turn=='v5' else d['frame']
    full = d['stats']['full_match'] if turn=='v5' else d['full_match']
    check(full and s['drained'] and len(d['rx']['gaps'])==4095 and
          s['delta']['bytes_acked'] >= 2**28 and r['bytes_received'] >= 2**28 and
          s['gauges']['snd_mss']==[MSS,MSS], 'FULL and MSS')
    return dict(case=turn+'-'+str(d['index']),rx=d['cap'],mode=d['mode'],keeper_drained=d['drained'],
                sender=select(s['delta'], SOCKET),
                enqueue=select(d['enqueue']['delta'], SOCKET[:3]),
                segment_gap=s['delta']['data_segs_out']-r['data_segs_in'],
                ooo=r['rcv_ooopack'], peer=select(d['peer_tcp_ext'],PEER),
                nas=select(frame['TcpExt'],NAS), rx_errors=frame['ge1']['rx_errors'])


def extract(samples):
    check(samples['mode']=='REF' and samples['same_boot'] and samples['tx_ring']==512, 'REF')
    return [filtered(d, k) for k in 'ab' for d in samples[k]['rows']]


def sum_fields(rows, key, fields):
    return {f:sum(x[key][f] for x in rows) for f in fields}


def summary(rows):
    for d in rows:
        check(all(d['enqueue'][k]<=d['sender'][k] for k in SOCKET[:3]), 'drain monotonicity')
    s = sum_fields(rows,'sender',SOCKET)
    enq = sum_fields(rows,'enqueue',SOCKET[:3])
    return dict(full=len(rows),keeper_drained=sum(d['keeper_drained'] for d in rows),
                sender=s,after_enqueue={k:s[k]-v for k,v in enq.items()},
                peer=sum_fields(rows,'peer',PEER),nas=sum_fields(rows,'nas',NAS),
                segment_gap=sum(d['segment_gap'] for d in rows),
                ooo=sum(d['ooo'] for d in rows),rx_errors=sum(d['rx_errors'] for d in rows))


def geometry(rows):
    period = MSS//gcd(MSS,BLOCK)
    first = {n*BLOCK%MSS:n for n in range(1,period+1)}
    singles = []
    for row in rows:
        if row['sender']['total_retrans']==1:
            size = row['sender']['bytes_retrans']
            singles.append(dict(case=row['case'],payload_B=size,
                                first_blocks=first.get(size%MSS) if 0<size<=MSS else None))
    return dict(snd_mss_edges_B=MSS,block_B=BLOCK,period_blocks=period,
                residuals_1_to_8_B=[i*BLOCK%MSS for i in range(1,9)],
                singles=singles)


def opt03(data):
    out = {}
    for key in ('native','event'):
        rows = []
        for d in data[key]['doses']:
            rx = d['rx']
            check(rx['mib']==256,'OPT03 dose')
            rows.append(dict(mode=d['mode'],profile=d['profile'],
                             sender=select(d['sender'],SOCKET[:4]),
                             complete_cycles=len(d['match']['complete']),
                             cycle_ns=d['match']['duration_ns'],
                             slow_2ms=rx['tails']['2'],p99_ns=rx['p99_ns'],
                             observed_family=d.get('scheduled',{}).get('family')))
        out[key] = dict(phase_qualified=data[key]['phase_qualification'],rows=rows)
    return out


def build():
    pins = {}
    v5 = [filtered(d,'v5') for file in ('first','tail')
          for d in read('asym-01-phy/v5/'+file+'.json',pins)['rows']]
    hr = [filtered(d,'hr') for d in read('hr-softirq-01/ge1-v1/samples.json',pins)['rows']]
    check([d['case'] for d in v5]==['v5-'+str(i) for i in range(8)] and
          [d['case'] for d in hr]==['hr-0','hr-1'], 'order')
    ring = extract(read('hr-softirq-01/ge1-v2/samples.json',pins,RING))
    check([x['case'] for x in ring]==[k+'-'+str(i) for k in 'ab' for i in range(6)], 'pairs')
    old = v5[1:]+hr
    check(v5[0]['rx_errors']==30 and not any(x['rx_errors'] for x in old+ring),'MAC')
    return dict(schema='tx-reclaim-tlp-v1',fit_allowed=False,
                sources=pins,
                hist=dict(rows=old,summary=summary(old),
                          keeper_only=summary([x for x in old if x['keeper_drained']])),
                mac_excluded=v5[0],ring=dict(rows=ring,summary=summary(ring)),
                geometry=geometry(old+ring),opt03_ge0=opt03(read('opt-03/load-v1/report.json',pins)),
                unavailable=['per_probe_sequence','per_probe_payload','ACK_timestamps',
                             'peer_TcpExt_OPT03','GE1_S9'])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--verify',type=Path,help='confronto esatto con tlp.json')
    args = cli.parse_args()
    output = json.dumps(build(),sort_keys=True,indent=2)+'\n'
    if args.verify:
        check(args.verify.read_bytes()==output.encode(),'tlp.json')
    else:
        print(output,end='')
