"""Reconcile directions and clocks, without inferring feedback from marginal counts."""
from collections import Counter
import json
from hashlib import sha256
from qk01.eth06.sustained.review84 import group
from .network import ROOT, _read

PINS = {
 'f6-86-v1/ack-counters':'d4e98ac136c900f74f0f31175e5f537906148fe3b7007990a5ea754e27a53dd9',
 'f6-86-v1/block189':'376ded2651a3ab43397f43d04498450e65afacd5c3a987cb9e380ae41f1ab606',
 'live-92-v1/audit':'9e875d22fdb1c0c18787bbd8f773f04a6d620c9eb3ba0e426e60decac15db370',
 'physical-94-v1/igb':'1d6078c34372a316a8518cdf15fe6ec0ed127a357fdd3626c2422f06855e22d4',
 'turn84-v1/ladder-84':'45704c76773927c118bddf9e17c1f91b4031a8c198f2411ee5435bb61c3d639f',
}


def data(key):
    raw = (ROOT/(key+'.json')).read_bytes()
    if sha256(raw).hexdigest()!=PINS[key] or json.loads(raw)['fit_allowed'] is not False:
        raise ValueError(key)
    return json.loads(raw)


def signatures():
    result = {'tx':Counter(),'rx':Counter()}
    for w in data('f6-86-v1/ack-counters')['windows']:
        if w['status'] != 'complete':
            continue
        tx = w['sender']
        rx = 'pc' if tx=='nas' else 'nas'
        bucket = result[w['case'][:2]]
        bucket['windows'] += 1
        for key in ('TCPFastRetrans','TCPLossProbes'):
            bucket['host_'+key] += w['global_delta'][tx][key]
        for pair in w['flows']:
            for key in ('bytes_retrans','total_retrans','total_rto','dsack_dups','data_segs_out'):
                bucket[key] += pair[tx]['delta'][key]
            bucket['receiver_ooo'] += pair[rx]['delta']['rcv_ooopack']
    return result


def offer():
    rows = data('turn84-v1/ladder-84')['rows']
    out = {}
    for direction in ('rx','tx'):
        for cap in (8,0):
            pair = [r for r in rows if r['role']==direction and r['offer_MiB_s']==cap]
            if len(pair)!=2 or any(r['size_B']!=64<<20 for r in pair):
                raise ValueError('geometry')
            g = group(pair)
            out[direction+'_'+str(cap or 'free')] = {k:g[k] for k in (
                'body_MiB_s','drain_MiB_s','overlap_fraction','total_retrans','dsack_dups','total_rto')}
    return out


def report():
    seq = data('f6-86-v1/block189')['timeline']
    first, again = [r['offset_ns'] for r in seq if r['kind']=='rx' and r['length_B']==376]
    ack = min(r['offset_ns'] for r in seq if r['kind']=='tx' and r['ack_relative_B']==0)
    guest = []
    for r in data('live-92-v1/audit')['cases']:
        if r['phase'] == 'ON':
            arm = r['tail_arm']
            guest.append(dict(index=r['index'],hold_ns=r['hold_ns'],immediate=r['immediate'],
                              packets=arm['packets'],srtt_us=arm['srtt_us'],fires=r['fires'],
                              ticks=arm['expiry_delta_ticks'],delta=r['delta']))
    r = next(r for r in _read('live-92-v1/physical')['admitted'] if r['slot']=='b2')
    tx = r['tcp']['nas']
    gaps = [b-a for a,b in zip([0]+r['delivery_ns'],r['delivery_ns'])]
    obs = data('physical-94-v1/igb')['observer']
    peak = max(obs['delivery'],key=lambda x:x['gap_ns'])
    holes = [d['read'] for d in obs['delivery'] if any(
        d['range_B'][0] < h['end'] and h['start'] < d['range_B'][1] for h in obs['holes'])]
    return dict(schema='sim07-tcp-v1', historical=True, fit=False, sources=PINS,
                signatures85=signatures(), matched84=offer(),
                tail_B={str(k): k*1024%1448 for k in (32,64,128)},
                window7=dict(repeat_ns=again-first,cover_ns=ack-first,after_duplicate_ns=ack-again),
                qk92_on=guest,
                b2=dict(read=gaps.index(max(gaps))+1,max_gap_ns=max(gaps),sender=tx,
                        repeat_mean_B=tx['bytes_retrans']/tx['total_retrans']),
                igb=dict(reads_with_holes=holes,holes=len(obs['holes']),gap_ns=obs['gaps_ns']['maximum'],
                         peak=peak,drop=obs['drop_count']))
